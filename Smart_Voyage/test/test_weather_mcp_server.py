import asyncio

from langchain_mcp_adapters.tools import load_mcp_tools
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
from create_logger import logger

# 不要漏掉末尾的/mcp
server_url = "http://127.0.0.1:8002/mcp"

async def test_weather_mcp_server():
    try:
        # 初始化客户端，获取读写通道
        async with streamable_http_client(server_url) as (reader, writer, _):
            # 创建会话管理
            async with ClientSession(reader, writer) as session:
                # 会话管理初始化，客户端与服务端首次握手
                logger.info("正在初始化Session")
                await session.initialize()
                logger.info("Session初始化成功")
                tools = await load_mcp_tools(session)
                logger.info(f"获取到工具列表: {tools}")

                sql1 = "SELECT * FROM weather_data WHERE city = '北京' AND fx_date BETWEEN '2026-11-16' AND '2026-11-18'"
                result1 = await session.call_tool("query_weather", {"sql":sql1})
                logger.info(f"未来三天天气情况为{result1}")

                sql2 = "SELECT * FROM weather_data WHERE city = '北京' AND fx_date = '2026-11-18'"
                result2 = await session.call_tool("query_weather", {"sql":sql2})
                logger.info(f"2026年11月18日的天气情况为: {result2}")

    except Exception as e:
        logger.error(f"连接或会话初始化时发送错误: {e}")
        logger.info(f"请确保mcp_weather_server.py运行在http://127.0.0.1:8002/mcp")
        raise e


if __name__ == "__main__":
    asyncio.run(test_weather_mcp_server())
