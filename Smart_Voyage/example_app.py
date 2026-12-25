"""
SmartVoyage 旅游助手的 Streamlit 前端
运行：streamlit run example_app.py
前置：确保 python run_all.py 已启动所有 MCP 和 A2A 服务
"""
import asyncio
import json
import threading
import traceback
import uuid
from datetime import datetime

import pytz
import streamlit as st
from langchain_core.output_parsers import StrOutputParser
from langchain_openai import ChatOpenAI
from python_a2a import AgentNetwork, Message, TextContent, MessageRole, Task, TaskState

from config import Config
from main_prompts import SmartVoyagePrompts
from create_logger import logger

config = Config()

# ===== 全局事件循环（cache_resource 保证整个进程只创建一次）=====
@st.cache_resource
def get_global_loop():
    loop = asyncio.new_event_loop()

    def _run():
        asyncio.set_event_loop(loop)
        loop.run_forever()

    threading.Thread(target=_run, daemon=True).start()
    return loop


def run_async(coro):
    loop = get_global_loop()
    future = asyncio.run_coroutine_threadsafe(coro, loop=loop)
    return future.result()


# ===== 会话状态初始化 =====
def init_session_state():
    defaults = {
        "messages": [],                # [{"role": "user"/"assistant", "content": str}]
        "conversation_history": "",    # 用于意图识别的对话历史
        "agent_network": None,
        "llm": None,
        "agent_urls": {},
        "system_initialized": False,
    }
    for k, v in defaults.items():
        if k not in st.session_state:
            st.session_state[k] = v


# ===== 系统初始化（原 initialize_system）=====
def initialize_system():
    st.session_state.agent_urls = {
        "WeatherQueryAgent": "http://localhost:5005",
        "TicketQueryAgent": "http://localhost:5006",
        "TicketOrderAgent": "http://localhost:5007",
    }
    logger.info(f"代理URL信息: {st.session_state.agent_urls}")

    network = AgentNetwork(name="旅游助手网络")
    for name, url in st.session_state.agent_urls.items():
        network.add(name, url)
    st.session_state.agent_network = network
    logger.info("代理网络创建成功")

    st.session_state.llm = ChatOpenAI(
        base_url=config.base_url,
        api_key=config.api_key,
        model=config.model_name,
        temperature=0.1,
    )
    logger.info("LLM 初始化成功")
    st.session_state.system_initialized = True


# ===== 意图识别（原 intent_agent）=====
def intent_agent(user_input: str):
    llm = st.session_state.llm
    chain = SmartVoyagePrompts.intent_prompt() | llm | StrOutputParser()

    current_date = datetime.now(pytz.timezone("Asia/Shanghai")).strftime("%Y-%m-%d")
    # 截取最后六条聊天记录
    history_lines = st.session_state.conversation_history.split("\n")[-6:]
    history = "\n".join(history_lines)

    logger.info("正在进行意图识别")
    intent_result = chain.invoke({
        "current_date": current_date,
        "conversation_history": history,
        "query": user_input,
    })
    logger.info(f"原始响应结果: {intent_result}")

    intent_result = json.loads(intent_result)
    intents = intent_result.get("intents", [])
    user_queries = intent_result.get("user_queries", {})
    follow_up_message = intent_result.get("follow_up_message", "")
    logger.info(f"提取到: intents={intents}, user_queries={user_queries}, follow_up_message={follow_up_message}")
    return intents, user_queries, follow_up_message


# ===== 核心处理（原 process_user_input，改为返回 assistant 回复）=====
def process_user_input_streamlit(prompt: str, status) -> str:
    llm = st.session_state.llm
    network = st.session_state.agent_network

    # 更新对话历史（user 部分）
    st.session_state.conversation_history += f"\nUser: {prompt}"

    try:
        # 步骤 1：意图识别
        status.update(label="正在识别意图 ...", state="running")
        intents, user_queries, follow_up_message = intent_agent(prompt)
        logger.info(f"识别到用户意图: {intents}")

        # 步骤 2：处理超出范围 / 追问
        if ("out_of_scope" in intents) or (follow_up_message != ""):
            response = follow_up_message
            logger.info(f"意图识别结果超出范围，模型直接回复: {response}")
            st.session_state.conversation_history += f"\nAssistant: {response}"
            return response

        # 步骤 3：逐意图处理
        responses = []
        routed_agents = []
        agent_match_table = {
            "weather": "WeatherQueryAgent",
            "train": "TicketQueryAgent",
            "flight": "TicketQueryAgent",
            "concert": "TicketQueryAgent",
            "order": "TicketOrderAgent",
        }

        for intent in intents:
            logger.info(f"开始处理意图: {intent}")
            query_str = user_queries.get(intent)
            logger.info(f"提取到用户需求: {query_str}")

            status.update(label=f"正在处理意图：{intent}", state="running")

            # 景点推荐：直接走 LLM
            if intent == "attraction":
                chain = SmartVoyagePrompts.attraction_prompt() | llm | StrOutputParser()
                final_response = chain.invoke({"query": query_str})
                logger.info(f"景点推荐回复: {final_response}")

            # 其他意图：路由到 A2A Agent
            elif agent_match_table.get(intent):
                agent_name = agent_match_table[intent]
                logger.info(f"路由到智能体: {agent_name}")
                agent = network.get_agent(agent_name)

                message = Message(content=TextContent(query_str), role=MessageRole.USER)
                task = Task(id=f"task-{uuid.uuid4()}", message=message.to_dict())

                status.update(label=f"正在向 {agent_name} 发送请求 ...", state="running")
                task_result = run_async(agent.send_task_async(task))

                if task_result.status.state != TaskState.COMPLETED:
                    final_response = task_result.status.message["content"]["text"]
                    logger.error(f"{agent_name} 任务未完成: {final_response}")
                else:
                    raw = task_result.artifacts[0].get("parts")[0].get("text")
                    logger.info(f"{agent_name} 原始响应: {raw}")

                    status.update(label=f"正在润色 {agent_name} 的回复 ...", state="running")
                    if agent_name == "WeatherQueryAgent":
                        chain = SmartVoyagePrompts.summarize_weather_prompt() | llm | StrOutputParser()
                        final_response = chain.invoke({"query": query_str, "raw_response": raw})
                    elif agent_name == "TicketQueryAgent":
                        chain = SmartVoyagePrompts.summarize_ticket_prompt() | llm | StrOutputParser()
                        final_response = chain.invoke({"query": query_str, "raw_response": raw})
                    else:
                        final_response = raw

            # 未匹配意图
            else:
                final_response = f"暂不支持该意图：{intent}"
                logger.info(final_response)

            responses.append(final_response)
            routed_agents.append(agent_match_table.get(intent))

        merged_response = "\n\n".join(responses)
        st.session_state.conversation_history += f"\nAssistant: {merged_response}"
        logger.info(f"助手回复: {merged_response}")
        return merged_response

    except Exception as e:
        logger.error(f"处理用户输入时出错: {e}")
        logger.error(traceback.format_exc())
        return f"❌ 处理出错：{e}"


# ===== 侧边栏：代理卡片 + 操作按钮 =====
def render_sidebar():
    with st.sidebar:
        st.header("🤖 代理状态")

        network = st.session_state.agent_network
        if network is None:
            st.warning("代理网络未初始化")
        else:
            for agent_name in network.agents.keys():
                card = network.get_agent_card(agent_name)
                with st.expander(f"**{agent_name}**", expanded=False):
                    st.markdown(f"**描述**：{card.description}")
                    st.markdown(f"**地址**：`{card.url}`")
                    if card.skills:
                        for skill in card.skills:
                            st.markdown(f"- {skill.name}：{skill.description}")
                    st.markdown("**状态**：🟢 在线")

        st.divider()
        st.header("⚙️ 配置")
        st.markdown(f"**模型**：`{config.model_name}`")
        st.markdown(f"**Base URL**：`{config.base_url}`")

        st.divider()
        if st.button("🗑️ 清空对话", use_container_width=True):
            st.session_state.messages = []
            st.session_state.conversation_history = ""
            st.rerun()


# ===== 主界面 =====
def main():
    st.set_page_config(
        page_title="SmartVoyage 智能旅行助手",
        page_icon="✈️",
        layout="wide",
    )

    init_session_state()

    # 首次运行初始化系统
    if not st.session_state.system_initialized:
        with st.spinner("正在初始化代理网络和大模型 ..."):
            initialize_system()

    st.title("✈️ SmartVoyage 智能旅行助手")
    st.caption("基于 A2A 与 MCP 的智能旅行助手 v1.0 · Powered by Song")

    render_sidebar()

    # 渲染历史消息
    for msg in st.session_state.messages:
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])

    # 接收新输入
    if prompt := st.chat_input("请输入您的问题，例如：北京明天天气如何？帮我订一张去上海的火车票"):
        # 立即渲染用户消息
        st.session_state.messages.append({"role": "user", "content": prompt})
        with st.chat_message("user"):
            st.markdown(prompt)

        # 处理并渲染助手回复
        with st.chat_message("assistant"):
            with st.status("正在处理您的请求 ...", expanded=True) as status:
                response = process_user_input_streamlit(prompt, status)
                status.update(label="处理完成 ✅", state="complete", expanded=False)
            st.markdown(response)

        st.session_state.messages.append({"role": "assistant", "content": response})


if __name__ == "__main__":
    main()