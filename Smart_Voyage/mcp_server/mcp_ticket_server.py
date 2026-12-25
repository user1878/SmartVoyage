import json
from decimal import Decimal
from datetime import datetime, date, timedelta

from mcp.server import FastMCP

from my_utils.spider_weather import connect_db
from my_utils.format import default_encoder, DateEncoder
from create_logger import logger

# 创建票务查询Service类
class TicketService:
    # TODO 1.连接数据库
    def __init__(self):
        self.conn = connect_db()

    # TODO 2.执行SQL语句查询
    def execute_sql(self, sql):
        try:
            # dictionary=True确保返回字典列表
            cursor = self.conn.cursor(dictionary=True)
            logger.info(f"正在执行sql查询: {sql}")
            cursor.execute(sql)
            # 获取查询结果
            results = cursor.fetchall()
            cursor.close()

            # TODO 3.格式化查询结果
            for result in results:
                for key, value in result.items():
                    if isinstance(value, (datetime, date, timedelta, Decimal)):
                        result[key] = default_encoder(value)
            return json.dumps(
                {"status":"success", "data":results} if results else
                {"status":"no data", "message":"未找到票务数据，请确认查询条件"},
                cls=DateEncoder, ensure_ascii=False
            )
        except Exception as e:
            logger.error(f"查询票务时发生错误: {e}")
            # 返回错误响应
            return json.dumps({"status":"error", "message": str(e)}, ensure_ascii=False)

# 主函数
def create_ticket_mcp_server():
    # TODO 4.创建fastmcp对象
    ticket_mcp = FastMCP(
        name="TicketMCP",
        instructions="执行SQL语句查询票务，基于 train_tickets, flight_tickets, concert_tickets 表。",
        host="127.0.0.1",
        port=8001,
        log_level="ERROR"
    )
    # TODO 5.定义tool工具函数
    @ticket_mcp.tool()
    def query_ticket(sql:str) -> str:
        """
        执行SQL语句查询票务，基于 train_tickets, flight_tickets, concert_tickets 表
        :param sql: SQL语句
        :return: 票务查询结果
        """
        ticket_service = TicketService()
        return ticket_service.execute_sql(sql)

    # TODO 6.运行mcp服务器
    try:
        logger.info(f"MCP服务器名称: {ticket_mcp.name}")
        logger.info(f"MCP服务器描述: {ticket_mcp.instructions}")
        logger.info("服务器成功启动，运行在http://127.0.0.1:8001/mcp")
        ticket_mcp.run("streamable-http")
    except Exception as e:
        logger.error(f"服务器启动时发送错误: {e}")

if __name__ == "__main__":

    # service = TicketService()
    # sql = "SELECT * FROM flight_tickets WHERE departure_city = '上海' AND arrival_city = '北京' AND DATE(departure_time) = '2026-12-27' AND cabin_type = '公务舱'"
    # print(service.execute_sql(sql))

    create_ticket_mcp_server()


