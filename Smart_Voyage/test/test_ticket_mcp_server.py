import asyncio

from langchain_mcp_adapters.tools import load_mcp_tools
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
from create_logger import logger

server_url = "http://127.0.0.1:8001/mcp"
async def test_weather_mcp_server():
    try:
        # TODO 1.创建客户端Client
        async with streamable_http_client(server_url) as (reader, writer, _):
            # TODO 2.创建会话管理Session
            async with ClientSession(reader, writer) as session:
                # TODO 3.初始化会话管理
                await session.initialize()
                logger.info("会话管理初始化完成")
                # TODO 4.获取工具列表
                tools = await load_mcp_tools(session)
                logger.info(f"获取到MCP工具列表: {tools}")

                # TODO 5.执行SQL查询
                # 查询机票
                sql1 = "SELECT * FROM flight_tickets WHERE departure_city = '上海' AND arrival_city = '北京' AND DATE(departure_time) = '2026-12-27' AND cabin_type = '公务舱'"
                result1 = await session.call_tool("query_ticket", {"sql": sql1})
                logger.info(f"机票查询结果: {result1}")

                # 查询火车票
                sql2 = "SELECT * FROM train_tickets WHERE departure_city = '北京' AND arrival_city = '上海' AND DATE(departure_time) = '2026-11-25' AND seat_type = '商务座'"
                result2 = await session.call_tool("query_ticket", {"sql": sql2})
                logger.info(f"火车票查询结果: {result2}")

                # 查询演唱会票
                sql3 = "SELECT * FROM concert_tickets WHERE city = '北京' AND artist = '刀郎' AND DATE(start_time) = '2026-11-28' AND ticket_type = '看台'"
                result3 = await session.call_tool("query_ticket", {"sql": sql3})
                logger.info(f"演唱会票查询结果: {result3}")

    except Exception as e:
        logger.error(f"发送错误: {e}")

if __name__ == '__main__':
    # 在运行前，确保天气MCP服务端和天气A2A服务端均已启动
    asyncio.run(test_weather_mcp_server())
    