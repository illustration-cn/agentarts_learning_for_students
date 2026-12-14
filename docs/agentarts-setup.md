# AgentArts 接入说明

## 推荐方案

本 demo 把确定性算法留在本地：BKT、CAT、图谱遍历和数据存储不交给大模型。AgentArts 负责两个工作流：

1. `math-diagnosis`：根据薄弱知识点和正确率生成可解释诊断。
2. `math-knowledge-qa`：检索教材/讲义知识库后回答问题并返回出处。

## 工作流开始节点

为了与 `app/agentarts/client.py` 对齐，开始节点定义：

| 字段 | 类型 | 必填 | 说明 |
|---|---|---:|---|
| query | String | 是 | 用户问题或诊断指令 |
| task | String | 是 | diagnosis / knowledge_qa |
| context | Object | 是 | 本地算法产生的结构化上下文 |

建议结束节点统一输出：

```json
{
  "message": "面向学生的回答",
  "citations": [{"title": "来源标题", "location": "章节或页码"}],
  "risk_flags": []
}
```

## 知识库

上传合法使用的教材或自有讲义，开启文档解析。切块建议以“节标题 + 概念/例题”为边界，不要只按固定字符数切分。测试集至少覆盖：定义、一般形式、四种解法、判别式、根与系数关系、实际问题建模。

## 发布和调用

1. 在 AgentArts 调试工作流。
2. 发布工作流。
3. 从控制台复制完整运行时调用地址。
4. 选择 API Key 鉴权。
5. 在本机设置环境变量，不把密钥写进代码。
6. 将 `AGENTARTS_MODE` 改为 `live` 后重启。

客户端会发送 `Authorization: Bearer ...`、`x-hw-agentarts-session-id` 和 `X-Invoke-Mode`。如果控制台选择 IAM 或 OAuth，需要相应扩展鉴权实现，不能把 AK/SK 当 API Key 使用。

## 验收

- 页面右上角显示“AgentArts 已连接”。
- 诊断按钮返回云端结果，不出现 `local-mock`。
- 知识问答至少返回一条可核验教材出处。
- 工作流日志中可按 session id 找到调用链。
- 断开网络或密钥错误时界面显示失败，不静默回退并冒充云端结果。
