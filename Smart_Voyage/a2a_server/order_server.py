"""
订票A2A服务端

要做的事:
编写MCP调用函数:连接MCP服务端，获取工具列表，创建agent，agent根据传入的query智能调用工具
创建A2AServer类，从task提取query，将query包装为Task对象异步发送到票务查询A2A服务端，
根据票务查询结果调用MCP进行票务预定，根据票务预定结果填充task

"""
import asyncio
import uuid
import threading

from langchain.agents import create_agent
from langchain_mcp_adapters.tools import load_mcp_tools
from langchain_openai import ChatOpenAI
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
from python_a2a import Message, TextContent, MessageRole, Task, A2AServer, AgentCard, AgentSkill, TaskStatus, TaskState, \
    run_server
from python_a2a.client import A2AClient

from config import Config
from create_logger import logger

# TODO 1.基础配置
config = Config()

llm = ChatOpenAI(
    base_url=config.base_url,
    api_key=config.api_key,
    model=config.model_name
)

agent_card = AgentCard(
    name="OrderAgent",
    description="订票代理",
    version="1.0.0",
    url="http://localhost:5007",
    capabilities={
        "streaming": True,
        "memory":True
    },
    skills=[
        AgentSkill(
            name="order ticket",
            description="预定指定的票务，包括火车票，机票和演唱会门票",
            examples=[
                "北京 到 上海 2025-11-15 火车票 二等座 1张",
                "上海 到 北京 2025-12-11 飞机票 公务舱 2张"
            ]
        )
    ]
)

"""
    在 handle_task 中连续调用了两次 asyncio.run(), 导致 Event loop is closed 错误
    
    Flask 是同步的，每个请求一个线程；MCP / A2AClient 是异步的，需要事件循环。
    如果每个请求都 asyncio.run() 一次，事件循环用完就关，底层 httpx 连接池、
    A2AClient 持有的异步资源会绑定在已关闭的循环上，第二次再用就报 Event loop is closed。
    
    解决方案:
    在进程启动时创建一个常驻的事件循环，跑在一个后台线程里，所有请求都把自己的协程“扔”到这个循环上执行。 
    循环永远不关，资源永远有效。
"""
# 1.创建全局事件循环
# 新建一个事件循环对象，但不启动它。这个循环对象是全局唯一的，后面所有请求共用它。
_global_loop = asyncio.new_event_loop()

# 2.在后台线程里让循环永远运行
def _run_loop_forever():
    """在后台线程中永久运行事件循环"""
    # 把当前线程的“默认事件循环”设为 _global_loop。
    # 设置之后，这个后台线程就“认领”了 _global_loop，后续在这个线程里运行的异步代码都统一使用它。
    asyncio.set_event_loop(_global_loop)
    # run_forever() 会阻塞当前线程，让事件循环一直运行，不断从任务队列里取出协程、调度执行、等待 IO，直到有人调用 loop.stop()。
    _global_loop.run_forever()

# 3.启动后台线程
# target=_run_loop_forever：线程启动后执行上面那个函数，也就是让循环跑起来。
# daemon=True：守护线程。主程序退出时，这个线程会被强制结束，不会阻止进程退出。
# 如果不设 daemon=True，主线程结束后 Python 会等这个线程结束，
# 而 run_forever() 永远不会自己结束，进程就卡住退不出了。
# .start()：真正启动线程。从此之后，_global_loop 在后台线程里持续运行。
threading.Thread(target=_run_loop_forever, daemon=True).start()

# 4.把协程提交到循环上执行
def run_async(coro):
    """将协程提交到全局事件循环执行，并同步等待结果"""
    """
    asyncio.run_coroutine_threadsafe(coro, _global_loop)
    这是 asyncio 专门为“跨线程提交协程”设计的 API。它做三件事：
    
    1.把 coro 包装成一个任务，线程安全地塞进 _global_loop 的任务队列；
    2.返回一个 concurrent.futures.Future 对象（注意：不是 asyncio.Future，是线程安全的那个）；
    3.后台线程的 run_forever() 会从队列里取出这个任务并执行。

    run_coroutine_threadsafe 的名字就说明了它的用途：从别的线程安全地运行协程。
    """
    future = asyncio.run_coroutine_threadsafe(coro, loop=_global_loop)
    # future.result()
    # 这是一个阻塞调用。主线程（Flask 请求线程）会停在这里，直到后台线程把协程执行完，把返回值填进 future。
    return future.result()


# TODO 2.调用MCP函数
async def order_ticket(query:str) -> dict:
    # TODO 3.连接MCP服务端并获取工具列表
    async with streamable_http_client("http://127.0.0.1:8003/mcp") as (reader, writer, _):
        async with ClientSession(reader, writer) as session:
            try:
                await session.initialize()
                tools = await load_mcp_tools(session)
                logger.info(f"获取到工具列表: {tools}")

                # TODO 4.创建agent并获取响应
                agent = create_agent(
                    model=llm,
                    tools=tools,
                    system_prompt="""
                        你是一个智能订票助手，能够根据余票信息和用户需求，调用对应的订票工具函数进行票务预定，
                        并将票务预定结果以简洁大方的方式返回给用户
                    """
                )
                messages = {
                    "messages":[{
                        "role":"user", "content":query
                    }]
                }
                response = await agent.ainvoke(messages)
                # 提取模型回复
                data = response["messages"][-1].content
                return {"status":"success", "data":data}
            except Exception as e:
                logger.error(f"连接或会话初始化时发生错误: {e}")
                return {"status":"error", "message":f"连接或会话初始化时发生错误: {e}"}

# TODO 5.包装为Task对象并发送的函数
async def send_task_to_server(query:str, client:A2AClient) -> Task:
    message = Message(content=TextContent(query), role=MessageRole.USER)
    task_id = f"task-{uuid.uuid4()}"
    task = Task(id=task_id, message=message.to_dict())
    result_task = await client.send_task_async(task)
    return result_task

# TODO 6.提取Task的artifacts文本内容函数
def get_text(task:Task) -> str:
    content = task.artifacts[0].get("parts")[0]
    if content.get("type") == "text":
        return content.get("text")
    else:
        return "No Data"

# TODO 7.创建A2AServer类
class OrderServer(A2AServer):
    def __init__(self):
        super().__init__(agent_card=agent_card)
        # 连接票务查询A2A服务端
        self.client = A2AClient("http://localhost:5006")

    def handle_task(self, task):
        try:
            # TODO 8.从task提取query
            query = (task.message or {}).get("content", {}).get("text", "")
            logger.info(f"提取到用户需求: {query}")
            # TODO 9.发送Task并提取文本内容
            logger.info("正在查询余票信息")
            task_result = run_async(send_task_to_server(query=query, client=self.client))
            if task_result.status.state == TaskState.COMPLETED:
                text = get_text(task_result)
                logger.info(f"查询到余票信息: {text}")
            else:
                message = f"查询余票失败: {task_result.status.message}"
                task.status = TaskStatus(
                    state=TaskState.FAILED,
                    message={"role": "agent", "content": {"type": "text", "text": message}}
                )
                return task
            # TODO 10.根据余票查询结果调用MCP预定票务
            # 合并余票信息和用户需求
            combined_query = f"余票信息: {text} 用户需求: {query}"
            logger.info(f"正在执行票务预定: {combined_query}")
            result = run_async(order_ticket(query=combined_query))
            # TODO 11.根据票务预定结果填充Task
            if result.get("status") == "success":
                data = result.get("data")
                logger.info(f"票务预定结果: {data}")
                task.status = TaskStatus(state=TaskState.COMPLETED)
                task.artifacts = [{
                    "parts":[{
                        "type":"text","text":data
                    }]
                }]
            else:
                message = result.get("message")
                logger.error(message)
                task.status = TaskStatus(
                    state=TaskState.FAILED,
                    message={"role": "agent", "content": {"type": "text", "text": message}}
                )
            return task
        except Exception as e:
            message = f"订票时发生错误: {e}"
            logger.error(message)
            task.status = TaskStatus(
                state=TaskState.FAILED,
                message={"role": "agent", "content": {"type": "text", "text": message}}
            )

# TODO 12.收尾工作
if __name__ == "__main__":
    server = OrderServer()
    logger.info(f"A2A 服务端名称: {server.agent_card.name}")
    logger.info(f"A2A 服务端描述: {server.agent_card.description}")
    logger.info(f"A2A 服务端技能: {server.agent_card.skills}")
    logger.info(f"A2A 服务端已启动，运行在: {server.agent_card.url}")
    run_server(server, host="127.0.0.1", port=5007)
