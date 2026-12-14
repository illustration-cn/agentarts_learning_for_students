# 用教材原版 PDF 页面做视觉答疑

本路线不把教材全文当作 AgentArts 文字知识库。网页先确定册次与 PDF 页码，本地从原始 PDF 渲染页面 PNG，再让 AgentArts 图像理解工作流读取图片。页面文本只用来提出页码候选，不作为回答证据。学生可以在网页里直接指定页码；自动定位不确定时会要求手动选择。

## 本地验证

1. 确认六册原始 PDF 在 `TEXTBOOK_PDF_DIR`，文件名为 `数学七年级上册·人教版.pdf` 等。
2. `pip install -r requirements.txt`，并确保命令行可以运行 `pdftoppm -h`。
3. 启动 `python run.py`。在 AI 答疑中输入问题，选择教材册次、填写 **PDF 页码**（从文件第一页开始数），点击“查找页码”或直接发送。
4. 回答中的“查看原页”应显示 PDF 渲染出的原图。Mock 模式只检查选页、渲染和界面，不代表云端模型已读取图片。

控制台试运行可先上传 `kb_build/vision_preview/grade7_down_pdf10.png`，提问“看图 7.1-3，例 1 中 ∠2、∠3、∠4 分别是多少度？”。这张样例保留了原版图形和公式，适合与旧文字分片效果对照。

## AgentArts 工作流

新建**单独的任务型视觉工作流**，不修改原有诊断工作流：

1. 开始节点保留 `query`（String），增加 `image`，类型选 `Array<File> Image`，设为必填。
2. 大模型节点选择状态正常的**图像理解模型**。在新增的“视觉理解输入”中引用开始节点的 `image`；用户提示词引用 `query`。要求模型只依据页面可见内容作答，看不清的公式或图形明确说不确定。
3. 结束节点将大模型输出映射为 `responseContent`，或使用客户端支持的 `answer` / `result` 文本字段。
4. 试运行时可手动上传教材页面 PNG。成功后提交版本、部署，采用 API Key 鉴权，复制该视觉工作流的完整 `/invocations` 地址和运行时 API Key。

## API 调用所需的图片地址

AgentArts 的图像理解工作流 API 要求 `image` 是 **公网可访问的图片 URL 数组**，单张图片不超过 5 MB。代码使用 `/api/textbooks/{册次}/pages/{PDF页码}.png` 按需渲染，并生成有效期 10 分钟的 HMAC 签名 URL。没有公网地址时不能完成真实 API 调用；本地 Mock 和控制台手动上传图片仍可验证流程。

运行独立的图片服务：

```powershell
python -m app.page_gateway --port 7902
```

要联通云端，需让 `VISION_PUBLIC_BASE_URL` 指向可由 AgentArts 访问的 HTTPS 站点，且该站点**只转发到上述 7902 图片服务**。示例：`https://example.com`。不要填 `localhost` 或局域网 IP，也不要将含学生资料接口的主 demo（7901）直接公开。图片服务仅接受有效的短时签名 URL；仍需确认教材的使用授权范围。

配置 `.env`：

```dotenv
AGENTARTS_MODE=live
TEXTBOOK_QA_MODE=vision
TEXTBOOK_PDF_DIR=E:\大学\比赛\华为ICT
AGENTARTS_VISION_ENDPOINT=https://.../runtimes/.../invocations
AGENTARTS_VISION_API_KEY=视觉工作流的运行时API-Key
VISION_PUBLIC_BASE_URL=https://只转发到图片服务的公网域名
VISION_IMAGE_URL_SECRET=自行生成的长随机字符串
```

原诊断工作流继续使用 `AGENTARTS_ENDPOINT` 和 `AGENTARTS_API_KEY`。不要把密钥放到网页或 Git 仓库。

## 当前能力边界

- 自动页码定位使用本地抽取文本，只作候选检索；有些 PDF 提取文本错误，建议点开原页核对。手动指定页码最可靠。
- 目前每次向视觉模型发送一页。需要跨页论证或例题时，后续可扩成相邻两页，但会增加视觉模型费用和延迟。
- 学生上传资料仍使用原有的本地文字检索路径；本改动针对公共教材原版页面。
- 接入公网后，应限制页面访问频率并确认教材的使用授权范围。

参考：[华为云图像理解工作流 API](https://support.huaweicloud.com/bestpractice-agentarts/agentarts_06_0134.html)。
