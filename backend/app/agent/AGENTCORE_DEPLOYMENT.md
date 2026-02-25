# Zmead Agent - AgentCore Runtime 部署指南

## 概述

Zmead Agent 支持两种运行模式：
1. **直接模式**（默认）：FastAPI 直接实例化 ZmeadAgent
2. **AgentCore Runtime 模式**：FastAPI 作为 Gateway，调用 AgentCore Runtime

## 架构

### 直接模式（当前默认）
```
Frontend → FastAPI (WebSocket) → ZmeadAgent → Bedrock/Tools
```

### AgentCore Runtime 模式（推荐用于生产）
```
Frontend → FastAPI (WebSocket) → AgentCore Runtime → ZmeadAgent → Bedrock/Tools
           ↓                      ↓
        认证/DB/Redis          自动扩展/Session管理
```

## 快速开始

### 1. 安装 CLI

```bash
cd backend
source venv/bin/activate
pip install bedrock-agentcore-starter-toolkit
```

### 2. 配置 Agent

```bash
agentcore configure \
  --entrypoint app/agent/agentcore_app.py \
  --name zmead_agent \
  --runtime PYTHON_3_12 \
  --region us-west-2 \
  --non-interactive
```

### 3. 本地测试

```bash
# 终端 1: 启动 AgentCore Runtime
agentcore launch --local

# 终端 2: 启动 FastAPI（启用 AgentCore 模式）
# 先在 .env 中设置:
# AGENTCORE_RUNTIME_ENABLED=true
# AGENTCORE_LOCAL_MODE=true
uvicorn app.main:app --reload --port 8000
```

### 4. 部署到 AWS

```bash
# 部署 AgentCore Runtime
agentcore launch

# 获取 ARN
agentcore status

# 更新 .env
# AGENTCORE_RUNTIME_ENABLED=true
# AGENTCORE_LOCAL_MODE=false
# AGENTCORE_RUNTIME_ARN=arn:aws:bedrock-agentcore:us-west-2:xxx:agent/zmead_agent
```

## 配置说明

在 `backend/.env` 中添加：

```bash
# 启用 AgentCore Runtime 模式
AGENTCORE_RUNTIME_ENABLED=true

# 本地开发
AGENTCORE_LOCAL_MODE=true
AGENTCORE_RUNTIME_URL=http://localhost:8080

# 生产部署
AGENTCORE_LOCAL_MODE=false
AGENTCORE_RUNTIME_ARN=arn:aws:bedrock-agentcore:us-west-2:xxx:agent/zmead_agent
```

## 事件流

AgentCore Runtime 返回的事件格式与直接模式相同：

| 事件类型 | 说明 |
|---------|------|
| `thinking` | Agent 正在思考 |
| `step` | 执行步骤更新 |
| `text` | 文本内容流 |
| `tool_use` | 工具调用 |
| `tool_result` | 工具结果 |
| `file` | 文件/交付物创建 |
| `browser_event` | 浏览器事件 |
| `error` | 错误 |
| `complete` | 完成 |

## 优势

1. **自动扩展** - AgentCore Runtime 自动管理实例
2. **Session 管理** - 内置会话管理
3. **成本优化** - 按需计费
4. **隔离性** - 每个请求独立环境
5. **可观测性** - 内置监控和追踪

## 回退机制

如果 AgentCore Runtime 不可用，可以通过设置 `AGENTCORE_RUNTIME_ENABLED=false` 回退到直接模式。

## 故障排除

### AgentCore Runtime 连接失败
```bash
# 检查本地服务是否运行
curl http://localhost:8080/ping

# 检查日志
agentcore status --verbose
```

### 事件未收到
- 确认 WebSocket 连接正常
- 检查 FastAPI 日志中的 `[AgentCore]` 前缀日志
