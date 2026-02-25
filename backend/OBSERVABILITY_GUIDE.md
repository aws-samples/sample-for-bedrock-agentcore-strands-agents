# AgentCore Observability Guide

## 概述

本指南介绍如何使用 AgentCore 原生的 observability 功能监控 Agent 性能，特别是 TTFT (Time to First Token)。

## 🎯 三种监控方案

### 方案 1：本地日志（开发环境）✅ 推荐开始

**优点**：
- ✅ 无需额外配置
- ✅ 即时查看
- ✅ 适合开发调试

**配置**：
```bash
# .env
AGENTCORE_OBSERVABILITY_ENABLED=true
AGENTCORE_LOG_LEVEL=INFO
```

**使用**：
```bash
# 启动 AgentCore Runtime
agentcore launch --local

# 日志会输出到终端，包括：
# - Agent 初始化时间
# - 缓存命中/未命中
# - TTFT 性能指标
# - 工具调用耗时
```

**查看指标**：
日志中会自动输出性能指标：
```log
[app.services.agent_cache] Agent cache HIT: conversation=xxx, elapsed=8.2ms
[AgentCore Perf] Agent retrieval: 10.0ms
[AgentCore Perf] First event from agent: 1450.0ms
```

---

### 方案 2：CloudWatch Logs（生产环境推荐）

**优点**：
- ✅ 持久化存储
- ✅ 强大的查询和分析
- ✅ 告警和仪表板
- ✅ AWS 原生集成

**配置**：

1. **启用 CloudWatch**：
```bash
# .env
AWS_CLOUDWATCH_OBSERVABILITY_ENABLED=true
AWS_CLOUDWATCH_NAMESPACE=ZmeadAgentCore
```

2. **确保 IAM 权限**：
```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Effect": "Allow",
      "Action": [
        "logs:CreateLogGroup",
        "logs:CreateLogStream",
        "logs:PutLogEvents",
        "cloudwatch:PutMetricData"
      ],
      "Resource": "*"
    }
  ]
}
```

3. **查看日志**：
```bash
# AWS CLI
aws logs tail /aws/agentcore/zmead --follow

# 或在 AWS Console
# CloudWatch → Log groups → /aws/agentcore/zmead
```

4. **创建指标过滤器**：

在 CloudWatch 控制台：
- Log groups → /aws/agentcore/zmead
- Metric filters → Create metric filter

**过滤模式示例**：
```
[timestamp, level, ..., metric="Agent cache HIT", ..., elapsed]
```

**提取指标**：
- 指标命名空间：`ZmeadAgentCore`
- 指标名称：`CacheHitLatency`
- 指标值：`$elapsed`

5. **创建告警**：
```bash
aws cloudwatch put-metric-alarm \
  --alarm-name "High-TTFT-Alert" \
  --alarm-description "Alert when TTFT exceeds 2 seconds" \
  --metric-name "TimeToFirstToken" \
  --namespace "ZmeadAgentCore" \
  --statistic "Average" \
  --period 300 \
  --threshold 2000 \
  --comparison-operator "GreaterThanThreshold" \
  --evaluation-periods 2
```

---

### 方案 3：OpenTelemetry（企业级分布式追踪）

**优点**：
- ✅ 分布式追踪
- ✅ 跨服务关联
- ✅ 标准化协议
- ✅ 支持多种后端（Jaeger, Zipkin, Datadog 等）

**前置要求**：
- 部署 OpenTelemetry Collector
- 或使用托管服务（如 AWS X-Ray, Datadog, New Relic）

**配置**：

1. **安装依赖**：
```bash
pip install opentelemetry-api opentelemetry-sdk \
             opentelemetry-exporter-otlp \
             opentelemetry-instrumentation-fastapi
```

2. **配置环境变量**：
```bash
# .env
OTEL_TRACES_EXPORTER=otlp
OTEL_METRICS_EXPORTER=otlp
OTEL_SERVICE_NAME=zmead_agent
OTEL_EXPORTER_OTLP_ENDPOINT=http://otel-collector:4317
```

3. **集成到应用**（可选，AgentCore 会自动检测）：
```python
# app/main.py
from opentelemetry import trace
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor

# 自动 instrument FastAPI
FastAPIInstrumentor.instrument_app(app)
```

4. **查看追踪**：
- Jaeger UI: http://localhost:16686
- 或在托管服务的 Dashboard 中查看

---

## 📊 关键性能指标

### 1. TTFT (Time to First Token)

**定义**：从用户发送消息到收到第一个 token 的时间

**目标**：
- 冷启动（缓存未命中）：< 4 秒
- 热启动（缓存命中）：< 200ms

**监控**：
```log
[Perf][AgentCore] ⏱️  TTFT: 156.7ms
```

### 2. Agent 获取延迟

**定义**：获取（创建或从缓存获取）Agent 实例的时间

**目标**：
- 缓存未命中：< 4 秒
- 缓存命中：< 20ms

**监控**：
```log
[app.services.agent_cache] Agent cache HIT: conversation=xxx, elapsed=8.2ms
[AgentCore Perf] Agent retrieval: 10.0ms
```

### 3. 缓存命中率

**定义**：缓存命中次数 / 总请求次数

**目标**：> 90%

**监控**：
```bash
curl http://localhost:8000/api/admin/agent-cache/stats
```

**响应**：
```json
{
  "cache_hits": 142,
  "cache_misses": 18,
  "hit_rate": "88.8%"
}
```

### 4. 并行初始化时间

**定义**：DB、Redis、文件处理并行执行的时间

**目标**：< 100ms

**监控**：
```log
[Perf][AgentCore] Parallel initialization: 74.2ms
```

---

## 🔧 实战示例

### 场景 1：诊断 TTFT 过慢

**问题**：TTFT 超过 2 秒

**诊断步骤**：

1. **查看是否是缓存未命中**：
```log
[app.services.agent_cache] Agent cache MISS  ← 说明是冷启动
```

2. **检查 Agent 获取时间**：
```log
[AgentCore Perf] Agent retrieval: 3500.0ms  ← Agent 初始化很慢
```

3. **检查模型推理时间**：
```log
[AgentCore Perf] First event from agent: 1450.0ms  ← 模型推理较慢
```

**优化方向**：
- Agent 初始化慢 → 检查缓存是否生效
- 模型推理慢 → 考虑更快的模型或预热

### 场景 2：监控生产环境性能

**CloudWatch Dashboard 配置**：

1. **创建 Dashboard**：
```bash
aws cloudwatch put-dashboard --dashboard-name "Zmead-Agent-Performance" \
  --dashboard-body file://dashboard.json
```

2. **dashboard.json**：
```json
{
  "widgets": [
    {
      "type": "metric",
      "properties": {
        "metrics": [
          [ "ZmeadAgentCore", "TimeToFirstToken", { "stat": "Average" } ],
          [ ".", ".", { "stat": "p99" } ]
        ],
        "period": 300,
        "stat": "Average",
        "region": "us-west-2",
        "title": "TTFT Performance"
      }
    },
    {
      "type": "metric",
      "properties": {
        "metrics": [
          [ "ZmeadAgentCore", "CacheHitRate" ]
        ],
        "period": 300,
        "stat": "Average",
        "region": "us-west-2",
        "title": "Cache Hit Rate"
      }
    }
  ]
}
```

---

## 📈 性能优化检查清单

- [ ] Agent 缓存已启用（`agent_cache_enabled=true`）
- [ ] 缓存命中率 > 90%
- [ ] TTFT（缓存命中）< 200ms
- [ ] TTFT（缓存未命中）< 4秒
- [ ] CloudWatch 日志已配置（生产环境）
- [ ] 告警已设置（TTFT 阈值）
- [ ] Dashboard 已创建

---

## 🚨 故障排查

### 问题 1：看不到 AgentCore 日志

**原因**：AgentCore Runtime 是独立进程

**解决**：
1. 查看运行 `agentcore launch --local` 的终端窗口
2. 或启用 CloudWatch 集中查看日志

### 问题 2：缓存命中率低

**诊断**：
```bash
curl http://localhost:8000/api/admin/agent-cache/stats
```

**可能原因**：
- conversation_id 每次都变化
- TTL 设置过短（< 30分钟）
- 缓存大小过小（< 100）

### 问题 3：CloudWatch 无数据

**检查**：
1. IAM 权限是否正确
2. `AWS_CLOUDWATCH_OBSERVABILITY_ENABLED=true`
3. AWS 凭证是否配置

---

## 📚 相关资源

- [Agent Cache 实现](app/services/agent_cache.py)
- [WebSocket 性能优化](app/routers/websocket.py)
- [AgentCore 部署文档](app/agent/AGENTCORE_DEPLOYMENT.md)
- [AWS CloudWatch 文档](https://docs.aws.amazon.com/cloudwatch/)
- [OpenTelemetry Python](https://opentelemetry.io/docs/languages/python/)

---

## ✅ 推荐方案总结

| 环境 | 推荐方案 | 配置复杂度 | 功能 |
|------|---------|-----------|------|
| **开发** | 本地日志 | ⭐ 简单 | 基础性能指标 |
| **测试** | CloudWatch Logs | ⭐⭐ 中等 | 持久化 + 查询 |
| **生产** | CloudWatch + 告警 | ⭐⭐⭐ 中高 | 完整监控 + 告警 |
| **企业** | OpenTelemetry + Datadog | ⭐⭐⭐⭐ 高 | 分布式追踪 + APM |

**建议起步**：
1. 从本地日志开始（立即可用）
2. 验证性能优化效果
3. 逐步升级到 CloudWatch（生产环境）
