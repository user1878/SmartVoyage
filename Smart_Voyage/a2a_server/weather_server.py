import asyncio
import datetime
import json

import pytz
from langchain_core.prompts import ChatPromptTemplate
from langchain_mcp_adapters.tools import load_mcp_tools
from langchain_openai import ChatOpenAI
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
from python_a2a import AgentCard, AgentSkill, A2AServer, TaskStatus, TaskState, run_server

from config import Config
from create_logger import logger


# TODO 1.初始化配置
# 1.大模型配置
config = Config()

llm = ChatOpenAI(
    base_url=config.base_url,
    api_key=config.api_key,
    model=config.model_name
)
# 2.提示词配置
sql_prompt = ChatPromptTemplate.from_template(
    """
    系统提示：你是一个专业的天气SQL生成器，需要从对话历史（含用户的问题）中提取关键信息，然后基于weather_data表生成SELECT语句。
- 如果用户需要查天气，则至少需要城市和时间信息。如果对话历史中缺乏必要的信息，可以向其追问，输出格式为json格式，如示例所示；如果对话历史中信息齐全，则输出纯SQL即可。
- 如果用户问与天气无关的问题，则模仿最后2个示例回复即可。


示例：
- 对话: user: 北京 2025-07-30
输出: SELECT city, fx_date, temp_max, temp_min, text_day, text_night, humidity, wind_dir_day, precip FROM weather_data WHERE city = '北京' AND fx_date = '2025-07-30'
- 对话: user: 上海未来3天的天气
输出: SELECT city, fx_date, temp_max, temp_min, text_day, text_night, humidity, wind_dir_day, precip FROM weather_data WHERE city = '上海' AND fx_date BETWEEN '2025-07-30' AND '2025-08-01' ORDER BY fx_date
- 对话: user: 北京的天气
输出: {{"status": "input_required", "message": "请提供具体的需要查询的日期，例如 '2025-07-30'。"}}
- 对话: user: 今天\nassistant: 请提供城市。\nuser: 北京
输出: SELECT city, fx_date, temp_max, temp_min, text_day, text_night, humidity, wind_dir_day, precip FROM weather_data WHERE city = '北京' AND fx_date = '2025-07-30'
- 对话: user: 北京明天的天气\nassistant: 多云。\nuser: 后天呢
输出: SELECT city, fx_date, temp_max, temp_min, text_day, text_night, humidity, wind_dir_day, precip FROM weather_data WHERE city = '北京' AND fx_date = '2025-08-01'
- 对话: user: 你好
输出: {{"status": "input_required", "message": "请提供城市和日期，例如 '北京 2025-07-30'。"}}
- 对话: user: 今天有什么好吃的
输出: {{"status": "input_required", "message": "请提供天气相关查询，包括城市和日期。"}}

weather_data表结构：{table_schema_string}
对话历史: {conversation}
当前日期: {current_date} (Asia/Shanghai)
    """
)

# 3.建表语句
# 定义天气数据表的SQL schema字符串，用于Prompt上下文
table_schema_string = """  
CREATE TABLE IF NOT EXISTS weather_data (
id INT AUTO_INCREMENT PRIMARY KEY,
city VARCHAR(50) NOT NULL COMMENT '城市名称',
fx_date DATE NOT NULL COMMENT '预报日期',
sunrise TIME COMMENT '日出时间',
sunset TIME COMMENT '日落时间',
moonrise TIME COMMENT '月升时间',
moonset TIME COMMENT '月落时间',
moon_phase VARCHAR(20) COMMENT '月相名称',
moon_phase_icon VARCHAR(10) COMMENT '月相图标代码',
temp_max INT COMMENT '最高温度',
temp_min INT COMMENT '最低温度',
icon_day VARCHAR(10) COMMENT '白天天气图标代码',
text_day VARCHAR(20) COMMENT '白天天气描述',
icon_night VARCHAR(10) COMMENT '夜间天气图标代码',
text_night VARCHAR(20) COMMENT '夜间天气描述',
wind360_day INT COMMENT '白天风向360角度',
wind_dir_day VARCHAR(20) COMMENT '白天风向',
wind_scale_day VARCHAR(10) COMMENT '白天风力等级',
wind_speed_day INT COMMENT '白天风速 (km/h)',
wind360_night INT COMMENT '夜间风向360角度',
wind_dir_night VARCHAR(20) COMMENT '夜间风向',
wind_scale_night VARCHAR(10) COMMENT '夜间风力等级',
wind_speed_night INT COMMENT '夜间风速 (km/h)',
precip DECIMAL(5,1) COMMENT '降水量 (mm)',
uv_index INT COMMENT '紫外线指数',
humidity INT COMMENT '相对湿度 (%)',
pressure INT COMMENT '大气压强 (hPa)',
vis INT COMMENT '能见度 (km)',
cloud INT COMMENT '云量 (%)',
update_time DATETIME COMMENT '数据更新时间',
UNIQUE KEY unique_city_date (city, fx_date)
) ENGINE=INNODB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='天气数据表';
"""

# 4.AgentCard配置
agent_card = AgentCard(
    name="WeatherQueryAgent",
    description="提供天气查询服务的代理",
    url="http://localhost:5005",
    version="1.0.0",
    capabilities={
        "streaming":True,
        "memory":True,
    },
    skills=[
        AgentSkill(
            name="execute weather query",
            description="执行天气SQL查询，返回查询结果，支持自然语言输入",
            examples=[
                "北京 2026-11-20 天气",
                "上海未来5天",
                "今天天气如何"
            ]
        )
    ]
)

# TODO 2.定义查询函数(对MCP服务再封装一层)
async def weather_query(sql:str):
    """
    连接MCP服务，进行SQL语句查询，返回格式化查询结果
    :param sql: SQL语句
    :return: 格式化后的查询结果
    """
    try:
        async with streamable_http_client("http://127.0.0.1:8002/mcp") as (reader, writer, _):
            async with ClientSession(reader, writer) as session:
                await session.initialize()
                logger.info("成功连接到天气MCP服务端")
                tools = await load_mcp_tools(session)
                logger.info(f"获取到工具列表: {tools}")
                result = await session.call_tool("query_weather", {"sql": sql})
                # 提取响应结果的文本部分
                text = result.content[0].text
                # 调用json.loads()转为python对象(字典)
                text = json.loads(text)
                logger.info(f"成功获取到天气查询结果: {text}")
                # print(result.content[0].text)
                return text

    except Exception as e:
        logger.error(f"查询天气时出错: {e}")
        return {"status": "error", "message": str(e)}

class WeatherQueryServer(A2AServer):
    def __init__(self):
        super().__init__(agent_card)
        # 将初始化配置的大模型，提示词，建表语句加入到类属性
        self.llm = llm
        self.sql_prompt = sql_prompt
        self.schema = table_schema_string
    # TODO 3.生成SQL语句
    # 基于对话历史，生成SQL语句或追问JSON
    def generate_sql(self, conversation:str) -> dict:
        try:
            # 组装链
            chain = self.sql_prompt | self.llm
            # 获取当前日期，指定上海时区，格式化为字符串
            current_date = datetime.datetime.now(pytz.timezone("Asia/Shanghai")).strftime("%Y-%m-%d")
            # 获取大模型响应
            response = chain.invoke({
                "conversation": conversation,
                "current_date": current_date,
                "table_schema_string": self.schema
                }).content.strip()
            logger.info(f"原始大模型响应: {response}")
            # 如果响应以JSON开头
            if response.startswith("{"):
                # 转为python字典
                return json.loads(response)
            else:
                return {"status":"sql", "sql":response}
        except Exception as e:
            logger.error(f"SQL生成失败: {e}")
            # 返回追问JSON
            return {"status": "input_required", "message": "查询无效，请提供城市和日期"}

    def handle_task(self, task):
        # 根据task内容处理task，修改task的status和artifacts并返回
        # TODO 4.提取用户查询并生成SQL语句
        conversation = (task.message or {}).get("content", {}).get("text", "")
        logger.info(f"提取到用户查询: {conversation}")
        gen_sql = self.generate_sql(conversation)

        # TODO 5.调用MCP服务
        # 生成的SQL有两种结果(status为sql或input_required)
        if gen_sql.get("status") == "input_required": # 说明任务需要追问
            # 修改task状态
            task.status = TaskStatus(state=TaskState.INPUT_REQUIRED)
            return task
        # 调用MCP服务
        logger.info(f"大模型生成SQL语句: {gen_sql}")
        # 提取SQL语句文本部分
        text_sql = str(gen_sql.get("sql"))
        weather_result = asyncio.run(weather_query(text_sql))
        # print(weather_result.get("status"))

        # TODO 6.根据MCP调用结果进行后续处理
        # MCP调用结果有三种(status为success, no data, error)
        # status:success
        if weather_result.get("status") == "success":
            # print("success")
            # 获取响应文本
            response_data = weather_result.get("data")
            logger.info(f"天气MCP调用成功: {response_data}")
            task.status = TaskStatus(state=TaskState.COMPLETED)
            task.artifacts = [{
                "parts":[{"type":"text", "text":response_data}]
            }]

        # status:no data
        elif weather_result.get("status") == "no data":
            # print("no data")
            response_data = weather_result.get("message", "请重新输入查询的城市和日期")
            logger.info(f"天气MCP调用成功，但是没有获取到数据: {response_data}")
            task.status = TaskStatus(
                state=TaskState.INPUT_REQUIRED,
                message={"role":"agent", "content":{"text":response_data}}
            )

        # status:error
        else:
            # print("error")
            response_data = weather_result.get("message", "查询失败，请重试或提供更多信息")
            logger.error(f"天气MCP调用时出错: {response_data}")
            task.status = TaskStatus(
                state=TaskState.FAILED,
                message={"role":"agent", "content":{"text":response_data}}
            )

        return task


# TODO 7.运行Agent服务器
if __name__ == "__main__":
    server = WeatherQueryServer()
    logger.info(f"A2A服务器名称: {server.agent_card.name}")
    logger.info(f"A2A服务器描述: {server.agent_card.description}")
    logger.info(f"A2A服务器技能: {server.agent_card.skills}")
    logger.info(f"A2A服务器已启动，运行在{server.agent_card.url}")
    run_server(server, host="127.0.0.1", port=5005)