"""
测试A2A客户端

要做的事:
创建A2AClient连接A2AServer，创建Task对象异步发送给Server，
解析返回的Task对象中的文本，将文本交给chain总结后返回
"""
import asyncio
import uuid

from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import ChatPromptTemplate
from langchain_openai import ChatOpenAI
from python_a2a import Task, Message, TextContent, MessageRole
from python_a2a.client import A2AClient

from config import Config
from create_logger import logger

# TODO 1.初始化配置
config = Config()

llm = ChatOpenAI(
    base_url=config.base_url,
    api_key=config.api_key,
    model=config.model_name,
)

summarize_prompt = ChatPromptTemplate.from_template("""
    你是一个智能总结助手，能够总结票务信息，以简洁易懂的方式呈现给用户
    票务信息:{ticket_data}
""")

# TODO 2.创建Task对象并异步发送给Server的函数
async def send_task_to_server(query:str, client:A2AClient) -> Task:
    """
    创建
    :param query: 用户查询内容
    :param client: 连接了服务端的A2AClient
    :return: 服务端返回的Task对象
    """
    # 创建消息对象
    message = Message(content=TextContent(text=query), role=MessageRole.USER)
    # 任务id
    task_id = f"task-{uuid.uuid4()}"
    # 组装Task对象
    task = Task(id=task_id, message=message.to_dict())
    # 异步发送任务
    result_task = await client.send_task_async(task)
    return result_task

# TODO 3.提取Task对象中的文本的函数
def get_text(task:Task) -> str:
    content = task.artifacts[0].get("parts")[0]
    if content.get("type") == "text":
        return content.get("text")
    else:
        return "No Data"

def test_weather_server():
    # TODO 4.创建A2AClient
    client = A2AClient("http://127.0.0.1:5006")
    logger.info("已连接到服务端")
    # TODO 5.发送Task并解析文本
    query = "查询2026年11月7号，从北京到上海的二等座车票"
    logger.info(f"正在执行查询: {query}")
    task = asyncio.run(send_task_to_server(query, client))
    text = get_text(task)
    logger.info(f"查询成功! 原始查询结果: {text}")
    # TODO 6.创建chain并使用chain润色答案
    chain = summarize_prompt | llm | StrOutputParser()
    response = chain.invoke({"ticket_data": text})
    logger.info(f"大模型总结: {response}")
    return response

if __name__ == "__main__":
    # 运行前确保A2A票务查询服务端和MCP票务查询服务端已启动
    print(test_weather_server())
