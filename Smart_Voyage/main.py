"""
整个项目的主函数
"""
import asyncio
import json
import threading
import traceback
import uuid
from datetime import datetime

import pytz
from langchain_core.output_parsers import StrOutputParser
from langchain_openai import ChatOpenAI
from python_a2a import AgentNetwork, Message, TextContent, MessageRole, Task, TaskState
from config import Config
from main_prompts import SmartVoyagePrompts
from create_logger import logger

config = Config()

# 全局循环
_global_loop = asyncio.new_event_loop()

# 持久运行全局循环
def _run_loop_forever():
    asyncio.set_event_loop(_global_loop)
    _global_loop.run_forever()

# 启动守护线程
threading.Thread(target=_run_loop_forever, daemon=True).start()

# 将协程coro放在全局循环上运行
def run_async(coro):
    future = asyncio.run_coroutine_threadsafe(coro, loop=_global_loop)
    return future.result()

# TODO 1.初始化全局变量，用于模拟会话状态
# 消息列表，代理网络，大模型，代理URL信息，对话历史
messages = []
agent_network = None
llm = None
agent_urls = {}
conversation_history = ""

# TODO 2.初始化代理网络和相关组件
def initialize_system():
    # 让函数内的修改会影响全局变量
    global agent_network, agent_urls, llm

    # TODO 3.存储代理URL信息
    agent_urls = {
        "WeatherQueryAgent":"http://localhost:5005",
        "TicketQueryAgent":"http://localhost:5006",
        "TicketOrderAgent":"http://localhost:5007",
    }
    logger.info(f"代理URL信息: {agent_urls}")

    # TODO 4.创建代理网络
    agent_network = AgentNetwork(name="旅游助手网络")
    agent_network.add("WeatherQueryAgent",agent_urls["WeatherQueryAgent"])
    agent_network.add("TicketQueryAgent",agent_urls["TicketQueryAgent"])
    agent_network.add("TicketOrderAgent",agent_urls["TicketOrderAgent"])
    logger.info("代理网络创建成功")

    # TODO 5.加载配置并创建LLM
    llm = ChatOpenAI(
        base_url=config.base_url,
        api_key=config.api_key,
        model=config.model_name,
        temperature=0.1,
    )
    logger.info(" LLM 初始化成功")

# TODO 6.意图识别agent
def intent_agent(user_input):
    # 全局变量
    global conversation_history, llm
    # TODO 7.创建意图识别Chain
    chain = SmartVoyagePrompts.intent_prompt() | llm | StrOutputParser()
    # TODO 8.获取意图识别结果
    # 获取当前日期
    current_date = datetime.now(pytz.timezone("Asia/Shanghai")).strftime("%Y-%m-%d")
    # 截取最后六条聊天记录
    conversation_history = conversation_history.split("\n")[-6:] # 字符串转列表截取最后六个元素
    conversation_history = "\n".join(conversation_history) # 列表再转回字符串
    logger.info("正在进行意图识别")
    intent_result = chain.invoke({
        "current_date": current_date,
        "conversation_history": conversation_history,
        "query": user_input,
    })
    logger.info(f"原始响应结果: {intent_result}")
    # TODO 9.格式化意图识别结果
    intent_result = json.loads(intent_result)
    # TODO 10.提取并返回各类结果
    intents = intent_result.get("intents", [])
    user_queries = intent_result.get("user_queries", {})
    follow_up_message = intent_result.get("follow_up_message", "")
    logger.info(f"提取到: intents: {intents}, user_queries: {user_queries}, follow_up_message: {follow_up_message}")

    return intents, user_queries, follow_up_message

# TODO 11.处理用户输入
def process_user_input(prompt):
    # 全局变量
    global conversation_history, llm, messages, agent_network
    # 记录对话历史和消息列表
    logger.info(f"接收到用户输入: {prompt}")
    conversation_history += f"\nUser: {prompt}"
    messages.append({"role":"user", "content":prompt})
    try:
        # TODO 12.进行意图识别
        logger.info("正在进行意图识别")
        intents, user_queries, follow_up_message = intent_agent(prompt)
        logger.info(f"识别到用户意图: {intents}")
        """
        输出示例：
            {{"intents": ["weather"], "user_queries": {{"weather": "今天北京天气如何"}}, "follow_up_message": ""}}
            {{"intents": ["weather"], "user_queries": {{}}, "follow_up_message": "你问的是今天北京天气状况吗"}}
            {{"intents": ["weather", "flight"], "user_queries": {{"weather": "今天北京天气如何", "flight": "查询一下10月28日，从北京飞往杭州的机票"}}, "follow_up_message": ""}}
            {{"intents": ["out_of_scope"], "user_queries": {{}}, "follow_up_message": "你好，我是智能旅行助手，欢迎您向我提问"}}
        """
        # TODO 13.处理意图识别意外情况
        # 识别到超出范围的意图 或 模型直接回复不为空
        if ("out_of_scope" in intents) or (follow_up_message != ""):
            # 意图识别agent直接回复
            response = follow_up_message
            logger.info(f"意图识别结果超出范围，模型直接回复: {response}")
            conversation_history += f"\nAssistant: {response}"
            messages.append({"role":"assistant", "content":response})
        else:
            # 记录每个意图的响应和路由到的agent
            responses = []
            routed_agents = []
            # TODO 14.处理用户的每个意图
            for intent in intents:
                logger.info(f"开始处理意图: {intent}")
                # TODO 15.提取用户需求
                query_str = user_queries.get(intent)
                logger.info(f"提取到用户需求: {query_str}")

                # TODO 16.匹配对应agent
                agent_match_table = {
                    "weather":"WeatherQueryAgent",
                    "train":"TicketQueryAgent",
                    "flight":"TicketQueryAgent",
                    "concert":"TicketQueryAgent",
                    "order":"TicketOrderAgent",
                }
                # 匹配agent
                agent_name = agent_match_table.get(intent)
                # TODO 17.处理景点推荐需求
                if intent == "attraction": # 需求是景点推荐
                    chain = SmartVoyagePrompts.attraction_prompt() | llm | StrOutputParser()
                    final_response = chain.invoke({"query": query_str})
                    logger.info(f"模型回复: {final_response}")
                elif agent_name: # 如果匹配到了对应agent(除景点推荐外的需求)
                    logger.info(f"路由到智能体: {agent_name}")
                    agent = agent_network.get_agent(agent_name)
                    # TODO 18.agent生成响应
                    message = Message(content=TextContent(query_str), role=MessageRole.USER)
                    task_id = f"task-{uuid.uuid4()}"
                    task = Task(id=task_id, message=message.to_dict())
                    logger.info(f"正在向 {agent_name} 发送任务")
                    task_result = run_async(agent.send_task_async(task))
                    # TODO 19.处理生成响应的意外情况
                    if task_result.status.state != TaskState.COMPLETED:
                        final_response = task_result.status.message["content"]["text"]
                        logger.error(f"{agent_name} 任务未完成: {final_response}")
                    # TODO 20.提取响应内容
                    else:
                        response = task_result.artifacts[0].get("parts")[0].get("text")
                        logger.info(f"{agent_name} 原始响应: {response}")
                        # TODO 21.生成最终回复(LLM润色)
                        if agent_name == "WeatherQueryAgent": # 如果是天气查询
                            chain = SmartVoyagePrompts.summarize_weather_prompt() | llm | StrOutputParser()
                            final_response = chain.invoke({"query": query_str, "raw_response": response})
                        elif agent_name == "TicketQueryAgent": # 如果是票务查询
                            chain = SmartVoyagePrompts.summarize_ticket_prompt() | llm | StrOutputParser()
                            final_response = chain.invoke({"query": query_str, "raw_response": response})
                        else: # 其他类型意图
                            final_response = response
                        logger.info(f"{agent_name} 润色后回复: {final_response}")
                # TODO 22.处理意外意图
                else: # 既不是景点推荐，又不在其他意图范围内
                    final_response = "暂不支持该意图"
                    logger.info(f"{final_response}: {intent}")
                # TODO 23.记录agent响应和路由到的agent
                responses.append(final_response)
                routed_agents.append(agent_name)
            # TODO 24.拼接所有需求的最终回复
            merged_response = "\n\n".join(responses)
            conversation_history += f"\nAssistant: {merged_response}"
            messages.append({"role":"assistant", "content":merged_response})
            if routed_agents:
                logger.info(f"路由到代理: {routed_agents}")
            logger.info(f"助手回复: {merged_response}")
            print(f"助手回复: {merged_response}")

    # TODO 25.处理意外情况
    except Exception as e:
        logger.error(f"发生错误: {e}")
        traceback.print_exc()

# TODO 26.展示代理卡片信息
def display_agent_cards():
    global agent_network
    print("Agent Cards:")
    for agent_name in agent_network.agents.keys():
        # 获取agent_card
        agent_card = agent_network.get_agent_card(agent_name)
        print(f"--- Agent: {agent_name} ---")
        print(f"技能: {agent_card.skills}")
        print(f"描述: {agent_card.description}")
        print(f"地址: {agent_card.url}")
        print(f"状态: 在线")

# TODO 27.主程序
def main():
    initialize_system()
    print("欢迎使用智能旅行助手SmartVoyage")
    display_agent_cards()
    print("输入问题, 按回车提交; 输入'quit'退出; 输入'cards'查看代理卡片.")
    while True:
        prompt = input("请输入您的问题: ")
        if prompt == "quit":
            break
        elif prompt == "cards":
            display_agent_cards()
            continue
        elif prompt is None: # 空输入跳过
            continue
        else:
            process_user_input(prompt)
    print("感谢您使用智能旅行助手，期待与您的下次见面")
    print("Powered by Song | 基于A2A和MCP的智能旅行助手 v1.0")

if __name__ == "__main__":
    # 请确保以下文件已在运行中
    # ../a2a_server/ weather_server.py ticket_server.py order_server.py
    # ../mcp_server/ mcp_weather_server.py mcp_ticket_server.py mcp_order_server.py
    # 在项目根目录执行python run_all.py
    main()

    # 初始化
    # initialize_system()

    # # 测试意图识别agent
    # query = "查询一下明天北京的天气，并订购一张明天从上海到北京的火车票，二等座就行"
    # intent_results, user_queries, follow_up_message = intent_agent(query)
    # print(intent_results, user_queries, follow_up_message)

