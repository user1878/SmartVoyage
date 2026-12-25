# SmartVoyage 智能旅行助手

> 基于 **A2A（Agent-to-Agent）+ MCP（Model Context Protocol）** 协议的多 Agent 协作旅行助手

[![Python](https://img.shields.io/badge/Python-3.12-blue)](https://www.python.org/)
[![LangChain](https://img.shields.io/badge/LangChain-1.x-green)](https://python.langchain.com/)
[![MCP](https://img.shields.io/badge/MCP-Streamable%20HTTP-purple)](https://modelcontextprotocol.io/)
[![A2A](https://img.shields.io/badge/A2A-Python%20A2A-orange)](https://github.com/google/A2A)
[![Streamlit](https://img.shields.io/badge/Streamlit-1.x-red)](https://streamlit.io/)
[![License](https://img.shields.io/badge/License-MIT-yellow)](LICENSE)

---

## 项目简介

SmartVoyage 是一个基于多 Agent 协作架构的智能旅行助手，支持**天气查询、火车/机票/演唱会票务查询与预订、景点推荐**等旅行场景。系统拆分为 **MCP 工具服务层 + A2A 业务 Agent 层 + 主控编排层 + Streamlit 前端**四层，覆盖「意图识别 → 路由 → 工具调用 → LLM 润色 → 前端展示」完整链路。

本项目完整实践了当前大模型应用开发中的核心工程模式：

- **协议分层**：MCP 负责工具能力标准化，A2A 负责 Agent 间任务协作，主控层仅做编排
- **工具与业务解耦**：新增业务能力只需「加一个 MCP 工具 + 注册一个 Agent」，编排层无需改动
- **Text-to-SQL 链路**：LLM 按表结构 Schema 生成 SQL，参数化执行，覆盖 4 张业务表
- **LLM 输出可靠性**：解析层防御式设计（正则剥离、候选校验、类型断言）+ 调用层 fallback
- **同步/异步混合架构**：Flask 同步请求线程 + asyncio 异步客户端，全局事件循环桥接

---

## 功能特性

| 功能                | 说明                                                              |
| ------------------- | ----------------------------------------------------------------- |
| 🌤️ **天气查询**     | 按城市和日期查询天气，支持「今天 / 明天 / 未来 N 天」自然语言表达 |
| 🚄 **火车票查询**    | 按出发城市、到达城市、日期、座位类型查询余票                      |
| ✈️ **机票查询**      | 按出发城市、到达城市、日期、舱位查询余票                          |
| 🎤 **演唱会票查询** | 按城市、艺人、日期、票档查询余票                                  |
| 🎫 **票务预订**     | 根据余票信息调用订票工具完成预订                                  |
| 🗺️ **景点推荐**     | 按城市和偏好生成景点推荐                                          |
| 💬 **多意图识别**   | 单轮对话可同时处理多个意图（如「查天气 + 订车票」）               |
| 🔄 **追问兜底**     | 信息不全时自动追问，非旅行领域问题礼貌回复                        |
| 📊 **实时状态展示** | Streamlit 前端展示处理进度和响应耗时                              |

---

## 系统架构

```mermaid
graph TD
    User(["👤 用户"])
    UI["Streamlit 前端<br/>app.py · st.chat_input<br/>:8501"]

    subgraph MAIN["主控编排层 · main.py"]
        Intent["意图识别<br/>LLM 结构化输出"]
        Route["路由表匹配<br/>意图 → Agent"]
        Assemble["回复组装<br/>多意图合并"]
    end

    subgraph A2A["A2A Agent 层"]
        WeatherAgent["WeatherQueryAgent<br/>:5005"]
        TicketQueryAgent["TicketQueryAgent<br/>:5006"]
        OrderAgent["OrderAgent<br/>:5007"]
    end

    subgraph MCP["MCP 工具层 · Streamable HTTP"]
        MCPWeather["mcp_weather<br/>:8002 · query_weather"]
        MCPTicket["mcp_ticket<br/>:8001 · query_ticket"]
        MCPOrder["mcp_order<br/>:8003 · order_train/order_flight/order_concert"]
    end

    subgraph DB["MySQL 8.0 · travel_rag"]
        TWeather[("weather_data")]
        TTrain[("train_tickets")]
        TFlight[("flight_tickets")]
        TConcert[("concert_tickets")]
    end

    LLM(["🧠 LLM · Qwen3:8b<br/>Ollama :11434"])

    User --> UI
    UI --> Intent
    Intent --> Route
    Route --> Assemble
    Route -->|weather| WeatherAgent
    Route -->|train/flight/concert| TicketQueryAgent
    Route -->|order| OrderAgent

    WeatherAgent --> MCPWeather
    TicketQueryAgent --> MCPTicket
    OrderAgent --> MCPOrder

    MCPWeather --> TWeather
    MCPTicket --> TTrain
    MCPTicket --> TFlight
    MCPTicket --> TConcert
    MCPOrder --> TTrain
    MCPOrder --> TFlight
    MCPOrder --> TConcert

    Intent -.->|意图识别| LLM
    MCPTicket -.->|Text-to-SQL| LLM
    Assemble -.->|润色| LLM

    classDef frontend fill:#E3F2FD,stroke:#1976D2,stroke-width:2px
    classDef main fill:#FFF3E0,stroke:#F57C00,stroke-width:2px
    classDef agent fill:#E8F5E9,stroke:#388E3C,stroke-width:2px
    classDef mcp fill:#F3E5F5,stroke:#7B1FA2,stroke-width:2px
    classDef db fill:#FCE4EC,stroke:#C2185B,stroke-width:2px
    classDef llm fill:#FFF9C4,stroke:#FBC02D,stroke-width:2px

    class UI frontend
    class Intent,Route,Assemble main
    class WeatherAgent,TicketQueryAgent,OrderAgent agent
    class MCPWeather,MCPTicket,MCPOrder mcp
    class TWeather,TTrain,TFlight,TConcert db
    class LLM llm
```

### 端口分配

| 服务                    | 端口 | 协议                | 说明                         |
| ----------------------- | ---- | ------------------- | ---------------------------- |
| `mcp_ticket_server.py`  | 8001 | MCP Streamable HTTP | 票务 SQL 查询工具            |
| `mcp_weather_server.py` | 8002 | MCP Streamable HTTP | 天气 SQL 查询工具            |
| `mcp_order_server.py`   | 8003 | MCP Streamable HTTP | 订票工具（火车/机票/演唱会） |
| `weather_server.py`     | 5005 | A2A                 | 天气查询 Agent               |
| `ticket_server.py`      | 5006 | A2A                 | 票务查询 Agent               |
| `order_server.py`       | 5007 | A2A                 | 票务预订 Agent               |
| `app.py`                | 8501 | Streamlit           | 前端展示                     |

---

## 技术栈

| 类别           | 技术                                                 |
| -------------- | ---------------------------------------------------- |
| **语言**       | Python 3.12                                          |
| **Agent 框架** | LangChain 1.4.7+、langchain-core、langchain-openai   |
| **协议**       | MCP（Model Context Protocol）、A2A（Agent-to-Agent） |
| **MCP 适配**   | `mcp`、`langchain-mcp-adapters`                      |
| **A2A 适配**   | `python-a2a`                                         |
| **LLM**        | 本地 Ollama 部署 Qwen3:8b（OpenAI 兼容接口）         |
| **数据库**     | MySQL 8.0、mysql-connector-python                    |
| **Web 框架**   | Flask（python-a2a 内置）                             |
| **前端**       | Streamlit 1.x                                        |
| **日志**       | logging（`create_logger.py` 统一配置）               |

---

## 项目结构
```text
Smart_Voyage/
├── app.py # Streamlit 前端
├── main.py # 主控编排层
├── main_prompts.py # 提示词模板（意图识别 / 润色 / 景点推荐）
├── config.py # 全局配置（base_url / api_key / model_name）
├── create_logger.py # 日志配置
├── run_all.py # 多服务一键启动脚本
├── requirements.txt # 依赖清单
├── Procfile # honcho 进程配置（可选）
├── .env # 环境变量（PYTHONPATH 等）
│
├── mcp_server/ # MCP 工具服务层
│ ├── mcp_ticket_server.py # 8001 · 票务 SQL 查询工具
│ ├── mcp_weather_server.py # 8002 · 天气 SQL 查询工具
│ └── mcp_order_server.py # 8003 · 订票工具
│
├── a2a_server/ # A2A 业务 Agent 层
│ ├── weather_server.py # 5005 · 天气查询 Agent
│ ├── ticket_server.py # 5006 · 票务查询 Agent
│ └── order_server.py # 5007 · 票务预订 Agent
│
├── data/
│ └── init.sql # 数据库初始化脚本（建表 + 示例数据）
│
├── logs/ # 服务日志目录（运行时生成）
└── README.md
```

---

## 快速开始

### 1. 环境准备

**前置条件**：

- Python 3.12+
- MySQL 8.0+（运行在 `localhost:3306`，或修改 `config.py`）
- [Ollama](https://ollama.com/) 已安装并拉取 Qwen3:8b 模型：
  ```bash
  ollama pull qwen3:8b
  ollama serve
  ```

### 2. 创建虚拟环境并安装依赖

```bash
conda create -n lang_env python=3.12
conda activate lang_env
pip install -r requirements.txt
```

### 3. 初始化数据库

```bash
# 登录 MySQL 后执行
mysql -u root -p -e "CREATE DATABASE IF NOT EXISTS travel_rag CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;"
mysql -u root -p travel_rag < data/init.sql
```

`data/init.sql` 会创建 4 张业务表并插入示例数据：

| 表                | 说明         | 示例数据量 |
| ----------------- | ------------ | ---------- |
| `weather_data`    | 城市天气预报 | 4城市×30天 |
| `train_tickets`   | 火车票信息   | 120条      |
| `flight_tickets`  | 机票信息     | 120条      |
| `concert_tickets` | 演唱会门票   | 100条      |

### 4. 配置本地模型地址

在 `config.py` 中确认以下配置指向你的 Ollama 服务：

```python
class Config:
   def __init__(self):
       self.base_url = "http://localhost:11434/v1"   # Ollama OpenAI 兼容地址
       self.api_key = "ollama"                        # Ollama 不校验，填非空值即可
       self.model_name = "qwen3:8b"
```

### 5. 启动所有后端服务

**方式一：一键启动脚本（推荐）**

```bash
python run_all.py
```

脚本会按依赖顺序启动 6 个服务（3 个 MCP → 3 个 A2A），基于端口就绪轮询确认就绪，`Ctrl+C` 逆序优雅停止。日志输出到 `logs/` 目录。

**方式二：手动逐个启动（调试用）**

```bash
# 终端 1-3：先启动 MCP 工具层
python mcp_server/mcp_ticket_server.py     # 8001
python mcp_server/mcp_weather_server.py    # 8002
python mcp_server/mcp_order_server.py      # 8003

# 终端 4-6：再启动 A2A Agent 层
python a2a_server/weather_server.py        # 5005
python a2a_server/ticket_server.py         # 5006
python a2a_server/order_server.py          # 5007
```

**方式三：Procfile + honcho（可选）**

```bash
pip install honcho
honcho start
```

> ⚠️ honcho 不保证启动顺序，首次调用可能因 MCP 未就绪而失败，建议调试用方式二，日常用方式一。

### 6. 启动 Streamlit 前端

```
streamlit run app.py
```

浏览器访问 `http://localhost:8501`。

### 7. 命令行交互模式（可选）

```bash
python main.py
```

进入命令行对话循环，支持 `quit` 退出、`cards` 查看代理卡片。

## 使用示例

### 示例 1：天气查询

```text
用户：北京明天的天气如何？
助手：北京明天（2026-11-20）多云，气温 0~10℃，湿度 30%，
 白天西北风 1-3 级，无明显降水，适合出行。
```

### 示例 2：票务查询

```text
用户：帮我查一下 2026-11-07 从北京到上海的火车票，二等座
助手：为您找到 1 个匹配车次：
 G703 · 北京→上海 · 2026-11-07 20:36 出发 · 22:36 到达
 二等座 · 余票 183 张 · ¥167.85
```

### 示例 3：票务预订

```text
用户：订一张 2026-11-07 北京到上海的 G703 二等座
助手：您的火车票已成功预订！
 🚄 车次：G703
 📅 日期：2026-11-07
 📍 北京 → 上海
 🪑 座位：二等座
 💰 价格：167.85 元
```

### 示例 4：多意图

```text
用户：帮我订一张去上海的火车票，顺便看看上海后天的天气
助手：[票务] 已为您预订 G703 次列车，北京→上海，2026-11-07，二等座。
 [天气] 上海后天（2026-11-09）多云转晴，气温 18~24℃。
```

### 示例 5：追问兜底

```text
用户：北京的天气
助手：请提供具体日期，例如「2026-11-20」。
```

## 核心设计

### 1. 协议分层：A2A 与 MCP 各司其职

- **MCP（Model Context Protocol）** 负责工具能力的标准化暴露与动态发现：工具用 `@mcp.tool` 声明，schema 自动生成，Agent 通过 `load_mcp_tools` 动态获取，主控层不硬编码函数签名。

- **A2A（Agent-to-Agent）** 负责 Agent 间的任务协作：`AgentCard` 声明能力，`AgentNetwork` 做注册发现，`Task` 封装请求与状态机。

- **主控编排层** 只做「意图识别 + 路由 + 回复组装」，不关心工具实现和 Agent 内部逻辑。

**收益**：新增业务能力只需「加一个 MCP 工具 + 注册一个 Agent」，编排层无需改动。

### 2. Text-to-SQL 链路

票务查询和天气查询都采用 Text-to-SQL 方案：

```text
用户问题 → LLM 按表结构生成 SQL → 正则提取 → 类型校验 → MCP 参数化执行 → 结果格式化
```

关键设计：

- **表结构注入 Prompt**：在 `sql_prompt` 中嵌入 `CREATE TABLE` 语句，保证 LLM 生成的 SQL 字段名正确

- **类型契约显式化**：`generate_sql` 返回 `{"status": "sql" | "input_required", "sql": str}`，在 `handle_task` 中用 `isinstance(sql, str)` 断言

- **参数化执行**：SQL 通过 `%s` 占位符执行，防注入

- **追问兜底**：信息不全时 LLM 返回 `{"status": "input_required", "message": "..."}`

### 3. LLM 输出可靠性：防御式设计

模型输出不稳定（markdown 包裹 JSON、字段缺失、返回类型漂移）是 Agent 开发的核心痛点。本项目在解析层做了三层防御：

| 问题                                       | 防御手段                                            |
| ------------------------------------------ | --------------------------------------------------- |
| Qwen3 返回 ` ```json ... ``` ` 包裹的 JSON | 正则剥离代码块围栏后解析                            |
| Agent 名大小写不一致、带空格               | 候选列表校验 + 大小写/子串归一化                    |
| `sql = lines[1:]` 返回 list 而非 str       | `isinstance(sql, str)` 断言 + `" ".join(lines[1:])` |
| 路由解析失败                               | 返回带原始输出的错误，不静默 fallback               |

### 4. 同步/异步混合架构：全局事件循环

`python-a2a` 的 `A2AServer` 基于 Flask（同步），而 MCP 客户端和 A2A 客户端是异步的。在 Flask 请求线程中连续调用 `asyncio.run()` 会导致事件循环反复创建/销毁、`httpx` 连接池失效，触发 `Event loop is closed`。

**解决方案**：全局事件循环 + 守护线程 + `run_coroutine_threadsafe`：

```python
_global_loop = asyncio.new_event_loop()

def _run_loop_forever():
	asyncio.set_event_loop(_global_loop)
	_global_loop.run_forever()
	
threading.Thread(target=_run_loop_forever, daemon=True).start()

def run_async(coro):
	future = asyncio.run_coroutine_threadsafe(coro, loop=_global_loop)
	return future.result()
```

Flask 同步线程调用 `run_async(order_ticket(...))`，协程被投递到后台常驻循环执行，结果通过 `Future` 回传。异步资源（连接池、session）的生命周期与全局循环一致，不再失效。

### 一次完整请求的时序

```mermaid
sequenceDiagram
    autonumber
    actor User as 👤 用户
    participant UI as Streamlit<br/>app.py
    participant Main as 主控编排层<br/>main.py
    participant LLM as 🧠 Qwen3:8b
    participant Agent as A2A Agent<br/>(5005/5006/5007)
    participant MCP as MCP 服务<br/>(8001/8002/8003)
    participant DB as MySQL

    User->>UI: 输入问题
    UI->>Main: process_user_input(prompt)

    Main->>LLM: 意图识别（结构化 JSON 输出）
    LLM-->>Main: intents + user_queries

    alt 超出范围 / 需要追问
        Main-->>UI: follow_up_message
        UI-->>User: 直接回复
    else 正常意图
        Main->>Main: 路由表匹配 agent_name
        Main->>Agent: 发送 Task（A2A 协议 · send_task_async）
        Agent->>LLM: Text-to-SQL 生成
        LLM-->>Agent: SQL 字符串
        Agent->>MCP: call_tool(query_xxx, {sql})
        MCP->>DB: 参数化执行 SQL
        DB-->>MCP: 查询结果
        MCP-->>Agent: JSON 结果
        Agent->>LLM: 结果润色
        LLM-->>Agent: 自然语言回复
        Agent-->>Main: Task 结果（COMPLETED）
        Main->>LLM: 组装 / 润色
        LLM-->>Main: 最终回复
        Main-->>UI: response
        UI-->>User: 展示回复 + 耗时
    end
```

### 全局事件循环桥接机制

```mermaid
graph LR
    subgraph FlaskThread["Flask 请求线程（同步）"]
        Req["handle_task()"]
        Block["future.result()<br/>阻塞等待"]
    end

    subgraph Bridge["桥接层 run_async()"]
        Submit["run_coroutine_threadsafe<br/>线程安全投递"]
    end

    subgraph GlobalLoop["后台守护线程 · 全局事件循环"]
        Loop["_global_loop.run_forever()"]
        Coro["await order_ticket()"]
        Pool["httpx 连接池<br/>生命周期与 loop 一致"]
    end

    Result["返回值 / 异常"]

    Req --> Submit
    Submit --> Loop
    Loop --> Coro
    Coro --> Pool
    Coro --> Result
    Result --> Block
    Block --> Req

    classDef sync fill:#FFEBEE,stroke:#C62828,stroke-width:2px
    classDef bridge fill:#FFF9C4,stroke:#F9A825,stroke-width:2px
    classDef async fill:#E8F5E9,stroke:#2E7D32,stroke-width:2px

    class Req,Block sync
    class Submit bridge
    class Loop,Coro,Pool async
```

## 踩坑记录

项目开发过程中遇到并解决的问题，供参考：

| 问题                                                  | 根因                                                                                                                 | 解决方案                                                  |
| ----------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------- |
| `mcp` 报 `ImportError: eval_type_backport`            | `mcp` 旧版本引用 `pydantic._internal._typing_extra.eval_type_backport`，该函数在 pydantic 2.14+ 被移除               | 降级 pydantic 到 `<2.14` 或升级 mcp 到兼容版本            |
| MCP 客户端报 `Session terminated`                     | `streamable_http_client` 连到根路径 `/`，服务端 404                                                                  | URL 改为 `http://localhost:800X/mcp`，带 `/mcp` 路径      |
| LangChain 0.3 → 1.x 迁移报 `Cannot import Tool class` | `python-a2a` 的 `to_langchain_tool` 硬编码 `from langchain.tools import Tool`，1.x 中该类移到 `langchain_core.tools` | 自研 `StructuredTool` 转换层，绕开旧导入路径              |
| Flask 500 但看不到 traceback                          | `Debug mode: off` 时 Flask 不打印未捕获异常                                                                          | 在 `handle_task` 外层加 `try/except` + `logger.exception` |
| `task.artifacts` 序列化 500                           | 把 `AIMessage` 对象塞进 `artifacts.text`，Flask 序列化 JSON 时抛 `TypeError`                                         | 从 `response["messages"][-1].content` 提取字符串          |
| `WinError 10048` 端口占用                             | Windows 下 `Ctrl+C` 未杀干净子进程，残留进程占用端口                                                                 | `netstat -ano                                             |
| 日志文件乱码                                          | Windows 子进程默认 GBK 输出，日志文件用 UTF-8 打开                                                                   | `PYTHONIOENCODING=utf-8` 环境变量统一编码                 |

## 项目亮点

- **完整的协议分层实践**：A2A + MCP 双协议协作，非单 Agent 调函数的 demo

- **生产级问题排查经验**：LangChain 大版本迁移、异步事件循环、LLM 输出可靠性、进程管理——均形成「看日志 → 二分定位 → 根因修复」的排查习惯

- **可迁移的方法论**：从工业 CV 项目（机制砂云母含量检测）迁移的误差驱动迭代方法，与本项目的防御式解析层一脉相承

- **Streamlit 前端**：会话状态管理 + 处理进度可视化 + 响应耗时统计

## 已知限制

- **单事件循环串行**：全局事件循环是单线程的，高并发请求会串行处理；生产环境需迁移到 FastAPI + 异步框架

- **连接不复用**：每次请求新建 MCP 连接，未做连接池复用

- **本地模型依赖**：Qwen3:8b 在路由置信度和输出格式上偶有波动，需防御式解析兜底

- **未做 RAG**：景点推荐当前走 LLM 直接生成，后续可接入 RAG 知识库（POI 主题块切分 + metadata 过滤）

## License

MIT © 2026 Song

## 致谢

- [LangChain](https://github.com/langchain-ai/langchain) · [Model Context Protocol](https://modelcontextprotocol.io/) · [A2A Protocol](https://github.com/google/A2A)

- [python-a2a](https://github.com/python-a2a/python-a2a) · [Ollama](https://ollama.com/) · [Streamlit](https://streamlit.io/)
