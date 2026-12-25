"""
票务查询A2A服务器

处理逻辑:
客户端发来task，交给服务端的handle_task()处理:
提取task中的query，根据query生成sql，用sql调用MCP服务，根据MCP的调用结果填充task

要做的事:
创建AgentCard和A2A服务器，编写生成sql的函数，编写调用MCP服务的函数，
创建A2AServer类，编写handle_task(提取query，生成sql，调用MCP，填充task)
"""
import asyncio
import json
from datetime import datetime

import pytz
from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import ChatPromptTemplate
from langchain_mcp_adapters.tools import load_mcp_tools
from langchain_openai import ChatOpenAI
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
from python_a2a import AgentCard, AgentSkill, A2AServer, TaskStatus, TaskState, run_server

from config import Config
from create_logger import logger

# TODO 1.基础配置
config = Config()

llm = ChatOpenAI(
    base_url=config.base_url,
    api_key=config.api_key,
    model=config.model_name
)

# 生成SQL提示词
sql_prompt = ChatPromptTemplate.from_template(
    """
    系统提示：你是一个专业的票务SQL生成器，需要从对话历史（含用户的问题）中提取用户的意图以及关键信息，然后基于train_tickets、flight_tickets、concert_tickets表生成SELECT语句。
根据对话历史：
1. 提取用户的意图，意图有3种（train: 火车/高铁, flight: 机票, concert: 演唱会），输出：{{"type": "train/flight/concert"}}；如果无法识别意图，或者意图不在这3种内，则模仿最后1个示例回复即可。
2. 根据用户的意图，生成对应表的 SELECT 语句，仅查询指定字段：
- train_tickets: id, departure_city, arrival_city, departure_time, arrival_time, train_number, seat_type, price, remaining_seats
- flight_tickets: id, departure_city, arrival_city, departure_time, arrival_time, flight_number, cabin_type, price, remaining_seats
- concert_tickets: id, artist, city, venue, start_time, end_time, ticket_type, price, remaining_seats
3. 如果用户在查询票务信息时，缺少必要信息，则输出：{{"status": "input_required", "message": "请提供票务类型（如火车票、机票、演唱会）和必要信息（如城市、日期）。"}} ，如示例所示；如果对话历史中信息齐全，则输出纯SQL即可。
其中，每种意图必要的信息有：
- flight/train: 【departure_city (出发城市), arrival_city (到达城市), date (日期)】 或 【train_number/flight_number (车次)】
- concert: city (城市), artist (艺人), date (日期)。
4. 按要求输出两行数据或一行数据即可，不需要输出其他内容。


示例：
- 对话: user: 火车票 北京 上海 2025-07-31 硬卧
输出: 
{{"type": "train"}}
SELECT id, departure_city, arrival_city, departure_time, arrival_time, train_number, seat_type, price, remaining_seats FROM train_tickets WHERE departure_city = '北京' AND arrival_city = '上海' AND DATE(departure_time) = '2025-07-31' AND seat_type = '硬卧'

- 对话: user: 机票 上海 广州 2025-09-11 头等舱
输出: 
{{"type": "flight"}}
SELECT id, departure_city, arrival_city, departure_time, arrival_time, flight_number, cabin_type, price, remaining_seats FROM flight_tickets WHERE departure_city = '上海' AND arrival_city = '广州' AND DATE(departure_time) = '2025-09-11' AND cabin_type = '头等舱'

- 对话: user: 演唱会 北京 刀郎 2025-08-23 看台
输出: 
{{"type": "concert"}}
SELECT id, artist, city, venue, start_time, end_time, ticket_type, price, remaining_seats FROM concert_tickets WHERE city = '北京' AND artist = '刀郎' AND DATE(start_time) = '2025-08-23' AND ticket_type = '看台'

- 对话: user: 火车票
输出: 
{{"status": "input_required", "message": "请提供票务类型（如火车票、机票、演唱会）和必要信息（如城市、日期）。"}}

- 对话: user: 你好
输出: 
{{"status": "input_required", "message": "请提供票务类型（如火车票、机票、演唱会）和必要信息（如城市、日期）。"}} 

表结构：{table_schema_string}
对话历史: {conversation}
当前日期: {current_date} (Asia/Shanghai)
    """
)

# 建表语句
table_schema_string = """  # 定义票务表SQL schema字符串，用于Prompt上下文
CREATE TABLE train_tickets (
    id INT AUTO_INCREMENT PRIMARY KEY COMMENT '主键，自增，唯一标识每条记录',
    departure_city VARCHAR(50) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci NOT NULL COMMENT '出发城市（如“北京”）',
    arrival_city VARCHAR(50) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci NOT NULL COMMENT '到达城市（如“上海”）',
    departure_time DATETIME NOT NULL COMMENT '出发时间（如“2025-08-12 07:00:00”）',
    arrival_time DATETIME NOT NULL COMMENT '到达时间（如“2025-08-12 11:30:00”）',
    train_number VARCHAR(20) NOT NULL COMMENT '火车车次（如“G1001”）',
    seat_type VARCHAR(20) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci NOT NULL COMMENT '座位类型（如“二等座”）',
    total_seats INT NOT NULL COMMENT '总座位数（如 1000）',
    remaining_seats INT NOT NULL COMMENT '剩余座位数（如 50）',
    price DECIMAL(10, 2) NOT NULL COMMENT '票价（如 553.50）',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间，自动记录插入时间',
    UNIQUE KEY unique_train (departure_time, train_number)
) COMMENT='火车票信息表';

-- 机票表
CREATE TABLE flight_tickets (
    id INT AUTO_INCREMENT PRIMARY KEY COMMENT '主键，自增，唯一标识每条记录',
    departure_city VARCHAR(50) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci NOT NULL COMMENT '出发城市（如“北京”）',
    arrival_city VARCHAR(50) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci NOT NULL COMMENT '到达城市（如“上海”）',
    departure_time DATETIME NOT NULL COMMENT '出发时间（如“2025-08-12 08:00:00”）',
    arrival_time DATETIME NOT NULL COMMENT '到达时间（如“2025-08-12 10:30:00”）',
    flight_number VARCHAR(20) NOT NULL COMMENT '航班号（如“CA1234”）',
    cabin_type VARCHAR(20) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci NOT NULL COMMENT '舱位类型（如“经济舱”）',
    total_seats INT NOT NULL COMMENT '总座位数（如 200）',
    remaining_seats INT NOT NULL COMMENT '剩余座位数（如 10）',
    price DECIMAL(10, 2) NOT NULL COMMENT '票价（如 1200.00）',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间，自动记录插入时间',
    UNIQUE KEY unique_flight (departure_time, flight_number)
) COMMENT='航班机票信息表';

-- 演唱会票表
CREATE TABLE concert_tickets (
    id INT AUTO_INCREMENT PRIMARY KEY COMMENT '主键，自增，唯一标识每条记录',
    artist VARCHAR(100) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci NOT NULL COMMENT '艺人名称（如“周杰伦”）',
    city VARCHAR(50) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci NOT NULL COMMENT '举办城市（如“上海”）',
    venue VARCHAR(100) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci NOT NULL COMMENT '场馆（如“上海体育场”）',
    start_time DATETIME NOT NULL COMMENT '开始时间（如“2025-08-12 19:00:00”）',
    end_time DATETIME NOT NULL COMMENT '结束时间（如“2025-08-12 22:00:00”）',
    ticket_type VARCHAR(20) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci NOT NULL COMMENT '票类型（如“VIP”）',
    total_seats INT NOT NULL COMMENT '总座位数（如 5000）',
    remaining_seats INT NOT NULL COMMENT '剩余座位数（如 100）',
    price DECIMAL(10, 2) NOT NULL COMMENT '票价（如 880.00）',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间，自动记录插入时间',
    UNIQUE KEY unique_concert (start_time, artist, ticket_type)
) COMMENT='演唱会门票信息表';
"""

# TODO 2.创建AgentCard
agent_card = AgentCard(
    name="TicketQueryAgent",
    description="查询票务的代理，包括火车票，机票，演唱会门票",
    url="http://localhost:5006",
    version="1.0.0",
    capabilities={"streaming": True, "memory": True},
    skills=[
        AgentSkill(
            name="execute query ticket",
            description="执行票务查询",
            examples=[
                "北京 到 上海 2026-11-22 火车票 二等座 1张",
                "上海 到 北京 2026-11-23 飞机票 公务舱 2张"
            ]
        )
    ]
)
# TODO 3.调用MCP函数
async def query_ticket(sql:str):
    """
    执行SQL语句，查询票务
    :param sql: SQL语句
    :return: 查询结果
    """
    async with streamable_http_client("http://localhost:8001/mcp") as (reader, writer, _):
        async with ClientSession(reader, writer) as session:
            await session.initialize()
            try:
                tools = await load_mcp_tools(session)
                logger.info(f"获取到工具列表: {tools}")
                result = await session.call_tool("query_ticket", {"sql": sql})
                # print(result) # 查看result数据结构
                """
                result形如:
                meta=None 
                content=[
                    TextContent(
                        type='text', 
                        text='{
                            "status": "success", 
                            "data": [{
                                        "id": 1, "departure_city": "北京", "arrival_city": "上海", "departure_time": "2026-11-07 20:36:00", "arrival_time": "2026-11-07 22:36:00", "train_number": "G703", "seat_type": "二等座", "price": 167.85, "remaining_seats": 183
                                    }]
                            }', 
                        annotations=None, 
                        meta=None
                        )
                    ] 
                structuredContent={'result': '{"status": "success", "data": [{"id": 1, "departure_city": "北京", "arrival_city": "上海", "departure_time": "2026-11-07 20:36:00", "arrival_time": "2026-11-07 22:36:00", "train_number": "G703", "seat_type": "二等座", "price": 167.85, "remaining_seats": 183}]}'} 
                isError=False
                """
                # 提取其中的数据部分
                text = result.content[0].text
                # 将字符串解析为字典
                text = json.loads(text)
                logger.info(f"提取到票务信息: {text}")
                """
                text形如:
                {
                    "status": "success",
                    "data": [{...}]
                }
                """
            except Exception as e:
                logger.error(f"连接或初始化时发生错误: {e}")
                text = {"status": "error", "message": f"连接或初始化时发生错误: {e}"}
    return text

# TODO 4.创建A2AServer类
class TicketBookServer(A2AServer):
    def __init__(self):
        super().__init__(agent_card=agent_card)
        self.llm = llm
        self.sql_prompt = sql_prompt
        self.schema = table_schema_string

    # TODO 5.生成SQL函数
    def generate_sql(self, conversation:str):
        """
        根据对话内容，生成查询票务的sql语句
        :param conversation:
        :return: 查询结果
        """
        # 获取上海时区的当前日期并格式化为字符串
        current_date = datetime.now(pytz.timezone("Asia/Shanghai")).strftime("%Y-%m-%d")
        chain = self.sql_prompt | self.llm | StrOutputParser()
        response = chain.invoke({
            "table_schema_string": self.schema,
            "conversation": conversation,
            "current_date":current_date
        })
        """
        response形如:
        {{"type": "train"}}
        SELECT ... FROM ...
        或
        {{"status": "input_required", "message": "请提供票务类型（如火车票、机票、演唱会）和必要信息（如城市、日期）。"}}
        """

        # 按行处理
        lines = response.split("\n")
        # 解析第一行为字典
        first_line = json.loads(lines[0])
        if first_line.get("status", None) == "input_required":
            logger.info("需要更详细的信息")
            return {"status":"input_required", "message":first_line.get("message")}
        elif first_line.get("type", None):
            # 取剩余行作为SQL语句
            # " ".join(...)得到以空格分隔的字符串
            # .strip()去掉多余符号
            sql = " ".join(lines[1:]).strip()
            logger.info(f"提取到SQL语句: {sql}")
            return {"status":"success", "type":first_line.get("type"), "sql":sql}
        else:
            logger.error(f"无效的 LLM 输出格式: {response}")
            return {"status":"input_required", "message":"无法解析查询类型或SQL，请提供更明确的信息"}

    def handle_task(self, task):
        # TODO 6.提取query内容
        query = (task.message or None).get("content", {}).get("text", "")
        # TODO 7.生成SQL并调用MCP
        gen_sql = self.generate_sql(query)
        if gen_sql.get("status", None) == "input_required":
            logger.info("需要更详细的输入信息")
            task.status = TaskStatus(state=TaskState.INPUT_REQUIRED, message=gen_sql.get("message"))
            return task

        # 提取票类型
        ticket_type = gen_sql.get("type", None)
        # 提取SQL
        sql = gen_sql.get("sql", None)
        # 调用MCP进行SQL查询
        ticket_query_result = asyncio.run(query_ticket(sql))

        # TODO 8.根据MCP结果填充task
        if ticket_query_result.get("status", None) == "success":
            data = ticket_query_result.get("data", [])
            text = f"票务类型:{ticket_type}, 票务信息:{data}"
            logger.info(f"票务查询成功: {text}")
            task.artifacts = [{
                "parts":[{
                    "type": "text","text":text
                }]
            }]
            task.status = TaskStatus(state=TaskState.COMPLETED)

        else: # status:error
            message = ticket_query_result.get("message")
            logger.error(f"调用MCP时出错: {message}")
            task.status = TaskStatus(state=TaskState.FAILED, message=message)

        return task

# TODO 9.收尾工作
if __name__ == "__main__":
    server = TicketBookServer()
    logger.info(f"A2A 服务器名称: {server.agent_card.name}")
    logger.info(f"A2A 服务器描述: {server.agent_card.description}")
    logger.info(f"A2A 服务器技能: {server.agent_card.skills}")
    logger.info(f"A2A 服务器已启动，运行在: {server.agent_card.url}")
    run_server(server, host="127.0.0.1", port=5006)
