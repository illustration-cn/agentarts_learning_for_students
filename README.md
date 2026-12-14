# LightAI Learning Demo

面向初中七至九年级数学的可运行学习诊断 demo。项目沿用原 AI 微课堂“无前端构建步骤”的沙盒风格，但作为独立应用保存，不修改原仓库。

## 已完成

- 七至九年级核心能力筛查与分年级入口
- 学生私有资料上传、文本层检测、扫描件数学 OCR、隔离存储和本地片段召回
- 第二十一章“一元二次方程”17 个知识点、20 条依赖关系
- 24 道依据资料知识结构重新编写的演示题
- BKT 掌握度更新，明确区分“未评估”和“未掌握”
- 规则型 CAT 自适应选题与选题理由
- SVG 知识图谱、诊断报告、错因解释入口
- 华为 AgentArts 运行时 API 客户端
- 地区、年级及教材版本确认后，将本地教材上下册登记到学生资料库
- 从 LibreMath 开放内容生成独立的 AgentArts 初中数学知识库文件
- 教材原版 PDF 页码定位、页面渲染与 AgentArts 可选视觉工作流路径
- 无密钥可运行的 Mock 模式
- SQLite 作答、掌握度和审计记录

## 启动

需要 Python 3.10+。TXT、Markdown、DOCX 和带文本层 PDF 使用基础依赖：

```powershell
pip install -r requirements.txt
```

```powershell
cd E:\pytest\lightAI\learning-demo
python run.py
```

打开 <http://127.0.0.1:7901>。

学生上传扫描 PDF 或图片时会自动调用独立的 `.ocr-env`。安装与配置见
[学生资料自动识别](docs/student-material-ocr.md)。

执行测试：

```powershell
python -m unittest discover -s tests -v
```

## 教材答疑

现在默认直接检索[LibreMath 公开知识库](docs/open-math-kb.md)的本地副本，将相关内容交给 AgentArts 回答，无须选择 PDF 页码或配置 OBS。学生选择地区、年级并确认人教版后，七至九年级六册教材会加入个人资料库，当前年级置顶。本地原版 PDF 为可选项；无本地文件时，资料库仍提供人民教育出版社官网在线阅览入口。AgentArts 知识库由公开文字资料单独构建。视觉读原页作为可选路线，步骤见 [教材原页视觉答疑](docs/agentarts-vision-pages.md)。

## 旧版扫描教材知识库转换

旧版转换脚本仍可用于文字检索对照；几何图形和复杂公式的正式回答以原 PDF 页面为准。完整操作见 [扫描版教材 OCR](docs/textbook-ocr.md)。

## 接入 AgentArts

默认 `AGENTARTS_MODE=mock`，页面会明确显示 Mock。完成 [AgentArts 配置](docs/agentarts-setup.md) 后，复制 `.env.example` 为 `.env` 并填写：

```dotenv
AGENTARTS_MODE=live
AGENTARTS_ENDPOINT=https://完整调用地址/runtimes/agent-arts-xxx/invocations
AGENTARTS_API_KEY=仅保存在本机的运行时API-Key
AGENTARTS_INVOKE_MODE=published
# 工作流增加 student_context 输入后启用：
AGENTARTS_CONTEXT_INPUT=student_context
TEXTBOOK_QA_MODE=concepts
# 仅启用可选的教材原页视觉答疑时才需配置：
AGENTARTS_VISION_ENDPOINT=https://视觉工作流完整调用地址/runtimes/.../invocations
AGENTARTS_VISION_API_KEY=视觉工作流运行时API-Key
VISION_PUBLIC_BASE_URL=https://可供AgentArts访问的网站地址
VISION_IMAGE_URL_SECRET=长随机字符串
```

再运行 `python run.py`。项目启动时会自动读取 `.env`；系统环境变量优先级更高。不要提交 `.env` 或真实密钥。

## 数据边界

原始 PDF 不复制进项目。第21章知识结构来自用户提供资料；跨年级筛查题为演示性自编题，只用于验证流程，不能替代正式量表，发布前必须由数学教师复核并扩充。详见 [数据来源说明](docs/data-provenance.md)。

## 下一步

1. 在 AgentArts 创建知识库和工作流并完成真实联调。
2. 由教师复核知识点关系、答案和难度。
3. 扩充每个核心知识点至少 5 道题，再做题目曝光控制。
4. 有真实作答日志后校准 BKT 参数；在此之前参数仅用于 demo。
