# 公开初中数学知识库与学生教材资料库

## 两类资料

- **学生教材资料库**：学生选择省级地区与年级，核对课本封面是人教版后，系统将七至九年级全部六册教材登记到该学生资料库，当前年级置顶。地区仅保存为学生信息，**不会推断该地区统一使用人教版**。当前 demo 只有人教版六册；本地 PDF 是可选的；没有本地文件时，学生仍可通过人民教育出版社官网目录在线阅览同名教材。原始 PDF 不上传 AgentArts。
- **AgentArts 公共知识库**：使用 LibreMath 的 CC BY 4.0 中文初中数学教辅内容，独立于学生的教材 PDF 与私人上传资料。资料来源：[LibreMath 开发者指南](https://libremath.cn/guide/developer/)；原页面 URL 保留在每篇文章中。它是教材同步教辅，**不是人教版教材原文**。

## 已生成文件

在 `kb_build/open_math_kb/` 下，直接上传以下三个 Markdown 文件即可：

1. `初中数学_7年级_LibreMath_CC-BY-4.0.md`
2. `初中数学_8年级_LibreMath_CC-BY-4.0.md`
3. `初中数学_9年级_LibreMath_CC-BY-4.0.md`

生成时从 2026-12-13 版公开数据中筛出 259 篇：通用概念、定理、公式、数学模型，以及人教版七至九年级教材同步页；已去除明确标为典例、练习、自测、FAQ 的章节。`manifest.json` 记录版本和数量。三个文件共用一个知识库，低于当前账号一次最多五个文件的限制。构建命令：`python tools/build_open_math_kb.py`。运行时 demo 只使用本地已生成文件，不向 LibreMath 发起逐题请求。

## AgentArts 操作

1. 在 **托管与运行 → 知识库 → 创建知识库 → 创建平台知识库** 中，新建 `junior-math-open`。描述可填：`初中数学七至九年级公开教辅；来源 LibreMath，CC BY 4.0；不含学生资料和原版教材 PDF。` [官方创建说明](https://support.huaweicloud.com/highcode-agentarts/agentarts_10_207.html)
2. 使用平台可用的向量模型与精排模型。文件为 Markdown 文字，OCR 增强、图片解析、页眉页脚解析和目录页解析均不需要。建议先用**层级分段**、自动解析，标题深度 2、保留多级标题组合、关闭跨标题合并，预计分段长度 700–1000 字。若试解析将相邻文章并成一块，改用自动分段并检查切片。这里的长度是本项目的起点，需要以命中测试调整。[官方分段选项](https://support.huaweicloud.com/highcode-agentarts/agentarts_10_207.html)
3. 创建后进入该知识库，选择 **添加知识 → 知识文档上传**，上传上面三个 `.md` 文件，等待文件解析状态为“成功”。不需要 OBS。[官方上传说明](https://support.huaweicloud.com/highcode-agentarts/agentarts_10_208.html)
4. 用知识库的**命中测试**分别问：`一元二次方程的判别式`、`勾股定理的适用条件`、`反比例函数的图象性质`。查看语义与混合检索的切片是否来自相应文章，并核对公式和 URL。
5. 在现有答疑工作流的**知识检索**节点中，将旧 OCR 教材库换成 `junior-math-open`，输入引用开始节点的 `query`，TopK 先设 3–5。大模型节点接收检索的 `output_list` 和学生问题，提示词要求：区分公开教辅、学生资料；引用原页面 URL；没有命中时不要杜撰教材原文或页码。保存、试运行、提交并部署。 [官方工作流说明](https://support.huaweicloud.com/highcode-agentarts/agentarts_10_077.html)

学生上传的资料仍由 demo 本地隔离保存，只把与当前问题相关的片段随调用传入工作流；不要混入公共知识库。当前平台调用路径和运行时 API Key 继续放在本地 `.env` 中。
