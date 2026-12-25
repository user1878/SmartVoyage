"""
测试天气A2A服务端
创建与天气A2A服务端连接的A2A客户端，然后包装用户提问为Task对象，异步发送Task到A2A服务端，得到响应结果后进行相应处理
如果成功获取到A2A服务端的响应结果，再创建一个答案润色的chain，将响应结果润色后，最终返回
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

config = Config()
# TODO 1.初始化各项配置
# 天气总结提示词
summary_prompt = ChatPromptTemplate.from_template(
    """
    你是一个天气信息总结助手，能够总结并润色接收到的天气信息，最终以简洁易懂的文本呈现给用户
    天气信息:{weather_data}
    """
)

llm = ChatOpenAI(
    base_url=config.base_url,
    api_key=config.api_key,
    model=config.model_name,
)

async def send_task_to_server(query:str, client:A2AClient) -> Task:
    """
    将用户查询包装为Task对象，发送给服务端，返回服务端响应的Task对象
    :param query: 用户查询
    :param client: 连接服务端的客户端
    :return: 服务端返回的Task对象
    """
    # 构建Message对象
    message = Message(content=TextContent(query), role=MessageRole.USER)
    # 构建id
    task_id = f"task-{uuid.uuid4()}"
    # 构建Task对象
    task = Task(message=message.to_dict(), id=task_id)
    # 异步发送任务
    logger.info("已发送任务请求到A2A服务端")
    processed_task = await client.send_task_async(task)
    return processed_task


def get_text(task:Task) -> str:
    """
    提取并返回Task对象中artifacts的文本内容
    :param task: 待提取的Task对象
    :return: 提取出的文本内容
    """
    content = task.artifacts[0].get("parts")[0]
    if content.get("type") == "text":
        text = content.get("text")
    else:
        text = "no data"
    return text


def test_weather_server():
    # TODO 2.创建A2A客户端
    client = A2AClient("http://127.0.0.1:5005")
    logger.info("已创建A2A天气客户端")
    # TODO 3.包装Task对象并发送给A2A服务端
    query = "北京未来三天的天气如何?"
    logger.info(f"用户提问: {query}")
    task = asyncio.run(send_task_to_server(query, client))
    # TODO 4.处理A2A返回的Task对象
    text = get_text(task)
    if text == "no data":
        logger.error("无法得到天气信息，请检查城市或日期")
        raise "无法得到天气信息，请检查城市或日期"
    # TODO 5.创建chain并润色答案
    chain = summary_prompt | llm | StrOutputParser()
    result = chain.invoke({"weather_data": text})
    return result

# TODO 6.最终收尾
if __name__ == "__main__":
    print(test_weather_server())
