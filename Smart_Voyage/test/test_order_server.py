"""
测试订票A2A服务端

要做的事:
编写异步发送Task的函数，编写提取Task的artifacts文本的函数
创建A2A客户端连接订票A2A服务端，发送Task并提取结果文本1
"""
import asyncio
import uuid

from python_a2a import A2AClient, Message, TextContent, MessageRole, Task, TaskState

from create_logger import logger
# TODO 1.基础配置
# 暂无基础配置

# TODO 2.异步发送Task的函数
async def send_task_to_server(query:str, client:A2AClient) -> Task:
    message = Message(content=TextContent(query), role=MessageRole.USER)
    task_id = f"task-{uuid.uuid4()}"
    task = Task(id=task_id, message=message.to_dict())
    result_task = await client.send_task_async(task)
    return result_task

# TODO 3.提取Task的artifacts文本的函数
def get_text(task:Task) -> str:
    content = task.artifacts[0].get("parts")[0]
    if content.get("type") == "text":
        return content.get("text")
    else:
        return "No Data"

def test_order_server():
    # TODO 4.创建A2A客户端
    client = A2AClient("http://127.0.0.1:5007")
    # TODO 5.发送Task并提取文本
    query = "订一张2026年11月7号从北京到上海的火车票，二等座就行"
    result_task = asyncio.run(send_task_to_server(query, client))
    if result_task.status.state == TaskState.COMPLETED:
        text = get_text(result_task)
        logger.info(f"票务预订结果: {text}")
    else:
        message = result_task.status.message
        logger.error(message)

# TODO 6.收尾工作
if __name__ == "__main__":
    # 运行前确保票务查询MCP和A2A服务端,订票MCP和A2A服务端都处于运行状态
    # mcp_ticket server.py
    # mcp_order_server.py
    # ticket_server.py
    # order_server.py
    test_order_server()