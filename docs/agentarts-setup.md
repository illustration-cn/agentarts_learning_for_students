# AgentArts 接入说明

## 推荐方案

本 demo 把确定性算法留在本地：BKT、CAT、图谱遍历和数据存储不交给大模型。AgentArts 负责两个工作流：

1. `math-diagnosis`：根据薄弱知识点和正确率生成可解释诊断。
2. `math-textbook-vision`：按页阅读七至九年级教材原版 PDF 的渲染图片，并结合学生私有资料回答问题。配置见 [教材原页视觉答疑](agentarts-vision-pages.md)。

## 工作流开始节点

为了与 `app/agentarts/client.py` 对齐，开始节点定义：

| 字段 | 类型 | 必填 | 说明 |
|---|---|---:|---|
| query | String | 是 | 用户原始问题，知识检索节点只引用这个字段 |
| student_context | String | 否 | 本地召回的学生私有资料片段，只传给大模型节点 |

下文描述的是旧的文字知识库工作流，只有设置 `TEXTBOOK_QA_MODE=legacy` 时才使用。视觉工作流另需 `image` 输入，客户端会将学生资料随 `query` 发送；详见视觉答疑说明。

建议结束节点统一输出：

```json
{
  "message": "面向学生的回答",
  "citations": [{"title": "来源标题", "location": "章节或页码"}],
  "risk_flags": []
}
```

## 知识库

上传合法使用的七、八、九年级教材或自有讲义，按年级和章节设置文档标签。切块建议以“节标题 + 概念/例题”为边界，不要只按固定字符数切分。学生个人资料不要上传到这个公共知识库，本Demo会在本机隔离保存并只召回与当前问题相关的片段。

## 发布和调用

1. 在 AgentArts 调试工作流。
2. 发布工作流。
3. 从控制台复制完整运行时调用地址。
4. 选择 API Key 鉴权。
5. 在本机设置环境变量，不把密钥写进代码。
6. 将 `AGENTARTS_MODE` 改为 `live` 后重启。

客户端会以 UTF-8 发送 `inputs.query`，并设置 `Authorization: Bearer ...`、`x-hw-agentarts-session-id` 和 `X-Invoke-Mode`。当前发布的工作流只需要在开始节点声明 `query`；本地诊断上下文会序列化后附加到 query 中。AgentArts 返回 SSE 事件流，客户端只读取 `workflow_finished.outputs.responseContent`，不会把模型的 `reasoning_content` 暴露给前端。如果控制台选择 IAM 或 OAuth，需要相应扩展鉴权实现，不能把 AK/SK 当 API Key 使用。

## 验收

- 页面右上角显示“AgentArts 已连接”。
- 诊断按钮返回云端结果，不出现 `local-mock`。
- 知识问答至少返回一条可核验教材出处。
- 工作流日志中可按 session id 找到调用链。
- 断开网络或密钥错误时界面显示失败，不静默回退并冒充云端结果。
