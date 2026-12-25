import asyncio

from langchain.agents import create_agent
from langchain_mcp_adapters.tools import load_mcp_tools
from langchain_openai import ChatOpenAI
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

from config import Config
from create_logger import logger

config = Config()

# TODO 1.初始化大模型
llm = ChatOpenAI(
    base_url=config.base_url,
    api_key=config.api_key,
    model=config.model_name,
    temperature=0.1
)
server_url = "http://127.0.0.1:8003/mcp"
async def test_order_mcp_server():
    try:
        # TODO 2.客户端与服务端建立连接
        async with streamable_http_client(server_url) as (reader, writer, _):
            async with ClientSession(reader, writer) as session:
                await session.initialize()
                logger.info("成功与服务端建立连接")
                tools = await load_mcp_tools(session)
                logger.info(f"获取到 MCP tools: {tools}")

                # TODO 3.创建Agent
                agent = create_agent(
                    model=llm,
                    tools=tools,
                    system_prompt="""
                    你是一个票务预定助手，能够调用工具来完成火车票、飞机票或演出票的预定。
                    你需要仔细分析工具需要的参数，然后从用户提供的信息中提取信息。
                    如果用户提供的信息不足以提取到调用工具所有必要参数，则向用户追问，以获取该信息。
                    不能自己编撰参数。
                    """
                )
                # TODO 4.Agent执行查询
                while True:
                    query = input("请输入您的订票请求(输入quit退出)")
                    if query == "quit":
                        break
                    messages = {
                        "messages":[{
                            "role":"user", "content":query
                        }]
                    }
                    logger.info("正在获取大模型响应...")
                    response = await agent.ainvoke(messages)
                    content = response["messages"][-1].content
                    logger.info(f"大模型响应: {content}")

    except Exception as err:
        logger.error(f"发生错误:{err}")


if __name__ == "__main__":

    asyncio.run(test_order_mcp_server())

