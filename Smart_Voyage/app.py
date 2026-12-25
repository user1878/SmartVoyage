"""
使用方法:
在SmartVoyage目录下，打开两个terminal
在第一个terminal中，运行: python run_all.py 等待出现"所有服务已启动"提示后
在第二个terminal在，运行: streamlit run app.py 等待浏览器页面打开即可
退出时，在第一个terminal中按Ctrl+C停止
"""

import asyncio
import json
import threading
import uuid
import time
from datetime import datetime
from traceback import print_exc

import pytz
import streamlit as st
from langchain_core.output_parsers import StrOutputParser
from langchain_openai import ChatOpenAI
from python_a2a import AgentNetwork, Message, TextContent, MessageRole, Task, TaskState
from streamlit.elements.lib.mutable_status_container import StatusContainer

from config import Config
from create_logger import logger
from main_prompts import SmartVoyagePrompts

config = Config()


# TODO 1.函数:创建全局循环
# Streamlit 每次交互都会重跑整个脚本
# 用 @st.cache_resource 包住 get_global_loop()，保证整个进程只创建一次 loop
@st.cache_resource
def get_global_loop():
    # 创建循环
    loop = asyncio.new_event_loop()
    def run(): # 持久运行循环
        asyncio.set_event_loop(loop)
        loop.run_forever()
    # 在守护线程上跑循环
    threading.Thread(target=run, daemon=True).start()
    return loop
# TODO 2.函数:异步运行协程
def run_async(coro):
    loop = get_global_loop()
    # 将协程coro放到循环上运行
    future = asyncio.run_coroutine_threadsafe(coro, loop)
    return future.result()

# TODO 3.函数:会话状态初始化
def initialize_session_state():
    # 这里要初始化一些全局变量，因为streamlit界面每一次用户交互，都会重新运行脚本
    # 所以需要session_state来存储全局变量，避免重新运行时清空了这些变量
    default = {
        "messages": [],
        "conversation_history": "",
        "llm": None,
        "agent_urls":{},
        "agent_network": None,
        "system_initialized": False,
    }
    for key, value in default.items():
        if key not in st.session_state:
            st.session_state[key] = value

# TODO 4.函数:系统初始化
def initialize_system():
    # TODO 4.1.填充agent_urls
    st.session_state.agent_urls = {
        "WeatherQueryAgent": "http://localhost:5005",
        "TicketQueryAgent": "http://localhost:5006",
        "TicketOrderAgent": "http://localhost:5007",
    }
    logger.info(f"Agent 代理地址信息: {st.session_state.agent_urls}")

    # TODO 4.2.创建agent_network
    network = AgentNetwork(name="Smart Voyage Network")
    for key, value in st.session_state.agent_urls.items():
        network.add(key, value)
    st.session_state.agent_network = network
    logger.info("代理网络创建成功")

    # TODO 4.3.初始化llm
    st.session_state.llm = ChatOpenAI(
        base_url=config.base_url,
        api_key=config.api_key,
        model=config.model_name,
        temperature=0.1,
    )
    logger.info("LLM 初始化成功")
    # TODO 4.4.改变初始化状态
    st.session_state.system_initialized = True

# TODO 5.函数: 意图识别
def intent_agent(user_input:str):
    # TODO 5.1.构建意图识别chain
    llm = st.session_state.llm
    chain = SmartVoyagePrompts.intent_prompt() | llm | StrOutputParser()
    # TODO 5.2.获取当前时间和最后六条聊天记录
    current_date = datetime.now(pytz.timezone("Asia/Shanghai")).strftime("%Y-%m-%d")
    history = st.session_state.conversation_history
    # 转为列表并取最后六个值
    history = history.split("\n")[-6:]
    # 列表转回字符串
    history = "\n".join(history)
    # TODO 5.3.进行意图识别
    response = chain.invoke({
        "current_date": current_date,
        "conversation_history": history,
        "query": user_input,
    })
    # TODO 5.4.提取意图识别结果并返回
    response = json.loads(response)
    intents = response.get("intents", [])
    user_queries = response.get("user_queries", {})
    follow_up_message = response.get("follow_up_message", "")
    return intents, user_queries, follow_up_message


# TODO 6.函数: 核心处理
def process_user_input(prompt:str, status:StatusContainer):
    # TODO 6.1.初始化变量并更新对话历史
    llm = st.session_state.llm
    # history不要赋值给其他变量，因为history是实时更新的，必须使用原本的session_state
    network = st.session_state.agent_network
    st.session_state.conversation_history += f"\nUser: {prompt}"
    logger.info(f"收到用户询问")
    try:
        # TODO 6.2.进行意图识别并更新状态栏
        status.update(label="正在识别意图...", state="running")
        intents, user_queries, follow_up_message = intent_agent(prompt)
        logger.info(f"识别到用户意图: {intents}")
        # TODO 6.3.处理意图识别意外情况
        if ("out_of_scope" in user_queries) or (follow_up_message != ""):
            final_response = follow_up_message
            st.session_state.conversation_history += f"\nAssistant: {final_response}"
            logger.info(f"意图识别超出范围，模型直接回复: {final_response}")
            return final_response
        else:
            # TODO 6.4.记录每个意图的代理响应和代理名称
            responses = []
            agents = []
            # TODO 6.5.建立代理映射表
            agent_table = {
                "weather": "WeatherQueryAgent",
                "train": "TicketQueryAgent",
                "flight": "TicketQueryAgent",
                "concert": "TicketQueryAgent",
                "order": "TicketOrderAgent",
            }
            # TODO 6.6.开始依次处理每个意图并更新状态栏
            for intent in intents:
                status.update(label=f"正在处理意图: {intent}", state="running")
                logger.info(f"正在处理意图: {intent}")
                # TODO 6.7.提取用户需求并路由相关代理
                user_query = user_queries.get(intent, "")
                routed_agent = agent_table.get(intent, None)
                # TODO 6.8.处理景点推荐意图
                if intent == "attraction":
                    chain = SmartVoyagePrompts.attraction_prompt() | llm | StrOutputParser()
                    final_response = chain.invoke({"query": user_query})
                    logger.info(f"识别到景点推荐意图，大模型直接回复: {final_response}")

                elif routed_agent:
                    # TODO 6.9.获取路由到的对应代理
                    agent = network.get_agent(routed_agent)
                    # TODO 6.10.构建Task并异步发送给对应代理
                    status.update(label=f"正在向 {routed_agent} 发送任务", state="running")
                    message = Message(content=TextContent(user_query), role=MessageRole.USER)
                    task_id = f"task-{uuid.uuid4()}"
                    task = Task(id=task_id, message=message.to_dict())
                    result_task = run_async(agent.send_task_async(task))
                    # TODO 6.11.处理任务未完成的情况
                    if result_task.status.state != TaskState.COMPLETED:
                        error_message = result_task.status.message
                        logger.error(f"任务未能正确完成: {error_message}")
                        response = f"任务未能正确完成: {error_message}"

                    # TODO 6.12.提取任务完成结果
                    else:
                        content = result_task.artifacts[0].get("parts", {})[0]
                        if content.get("type") == "text":
                            response = content.get("text")
                            logger.error(f"大模型直接响应: {response}")
                        else:
                            response = f"未提取到有效文本内容: {content}"
                            logger.error(f"未提取到有效文本内容: {content}")
                    # TODO 6.13.润色结果
                    status.update(label=f"正在润色 {routed_agent} 的响应结果", state="running")
                    if routed_agent == "WeatherQueryAgent":
                        chain = SmartVoyagePrompts.summarize_weather_prompt() | llm | StrOutputParser()
                        final_response = chain.invoke({
                            "query": user_query,
                            "raw_response": response,
                        })
                    elif routed_agent == "TicketQueryAgent":
                        chain = SmartVoyagePrompts.summarize_ticket_prompt() | llm | StrOutputParser()
                        final_response = chain.invoke({
                            "query": user_query,
                            "raw_response": response,
                        })
                    else:
                        final_response = response
                    logger.info(f"润色后响应: {final_response}")

                # TODO 6.14.处理意外意图
                else: # 既不是景点推荐，也不是路由表里的其他意图
                    logger.error(f"无法处理的意图: {intent}")
                    final_response = f"无法处理的意图: {intent}"
                # TODO 6.15 记录本次意图的处理结果
                responses.append(final_response)
                agents.append(routed_agent)
            # TODO 6.15.合并所有意图的响应
            merged_response = "\n\n".join(responses)
            st.session_state.conversation_history += f"\nAssistant: {merged_response}"
            logger.info(f"助手回复: {merged_response}")
            logger.info(f"路由到的代理: {agents}")
            return merged_response
    # TODO 6.16.处理出错情况
    except Exception as e:
        logger.error(f"处理用户输入时出错: {e}")
        print_exc()


# TODO 7.函数: 渲染侧边栏
def render_sidebar():
    with st.sidebar:
        # TODO 7.1.设置侧边栏标题
        st.header("🤖 代理状态")
        # TODO 7.2.获取network
        network = st.session_state.agent_network
        # TODO 7.3.处理未初始化网络的情况
        if network is None:
            st.warning("代理网络未初始化")
        else:
            # TODO 7.4.获取agent_name和agent_card
            for agent_name in network.agents.keys():
                card = network.get_agent_card(agent_name)
                # TODO 7.5.用可折叠模块打印agent_card相关信息
                # expanded=False默认不折叠状态
                with st.expander(label=f"**{agent_name}**", expanded=False):
                    st.markdown(f"**描述**: {card.description}")
                    st.markdown(f"**地址**: {card.url}")
                    if card.skills:
                        for skill in card.skills:
                            st.markdown(f"- {skill.name}: {skill.description}")
                    st.markdown(f"**状态**: 🟢 在线")
        # TODO 7.6.打印LLM相关配置信息
        # 分割线
        st.divider()
        st.header("⚙️ 配置")
        st.markdown(f"**模型**: {config.model_name}")
        st.markdown(f"**Base URL**: {config.base_url}")
        # TODO 7.7.清空对话历史功能
        st.divider()
        # use_container_width=True 拓展按钮宽度，填充它所在的容器
        if st.button(label="🗑️ 清空对话", use_container_width=True):
            st.session_state.conversation_history = ""
            st.session_state.messages = []
            # 重新运行以刷新页面
            st.rerun()

# TODO 8.函数: 主函数
def main():
    # TODO 8.1.设置页面配置
    st.set_page_config(
        page_title="SmartVoyage 智能旅行助手", # 页面标题
        page_icon="✈️", # 页面图标(logo)
        layout="wide", # 页面布局
    )
    # TODO 8.2.初始化session_state
    initialize_session_state()
    # TODO 8.3.首次运行初始化整个系统
    if not st.session_state.system_initialized:
        # 添加加载动画，优化用户体验
        with st.spinner("正在初始化代理网络和大模型"):
            initialize_system()
    # TODO 8.4.设置标题和版权信息
    st.title("✈️ SmartVoyage 智能旅行助手")
    st.caption("基于 A2A 与 MCP 的智能旅行助手 v1.0 · Powered by Song")
    # TODO 8.5.设置侧边栏
    render_sidebar()
    # TODO 8.6.渲染历史信息
    for message in st.session_state.messages:
        # 插入聊天消息容器
        with st.chat_message(message["role"]):
            # 打印聊天消息内容
            st.markdown(message["content"])
            # 如果记录了耗时时长
            if message.get("elapsed") is not None:
                st.caption(f"⏱️ ️响应耗时: {message['elapsed']:.2f} 秒")
    # TODO 8.7.接收用户输入并渲染用户消息
    if prompt := st.chat_input("请输入您的问题，例如：北京明天天气如何？帮我订一张去上海的火车票"):
        # 添加到消息列表
        st.session_state.messages.append({"role":"user", "content":prompt})
        with st.chat_message("user"):
            st.markdown(prompt)
        # TODO 8.8.助手处理用户输入并渲染助手消息
        with st.chat_message("assistant"):
            start_time = time.time() # 记录开始时间
            # 添加一个状态对象，优化用户等待体验
            with st.status("正在处理您的请求 ...", expanded=True) as status:
                response = process_user_input(prompt, status)
                elapsed = time.time() - start_time # 计算总耗时
                status.update(label=f"处理完成 ✅️ 总耗时 {elapsed:.2f} 秒", state="complete", expanded=False)
            # 渲染模型回复
            st.markdown(response)
            # 显示耗时时间
            st.caption(f"⏱️ ️响应耗时: {elapsed:.2f} 秒")

        # 添加到消息列表
        st.session_state.messages.append({"role":"assistant", "content":response, "elapsed":elapsed})

if __name__ == "__main__":
    main()