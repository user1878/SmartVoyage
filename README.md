# SmartVoyage
SmartVoyage 是一个基于多 Agent 协作架构的智能旅行助手，支持天气查询、火车/机票/演唱会票务查询与预订、景点推荐等旅行场景。系统拆分为 MCP 工具服务层 + A2A 业务 Agent 层 + 主控编排层 + Streamlit 前端四层，覆盖「意图识别 → 路由 → 工具调用 → LLM 润色 → 前端展示」完整链路。
