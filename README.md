# LightAI Learning Demo

面向人教版九年级上册数学的可运行学习诊断 demo。项目沿用原 AI 微课堂“Python 标准库、无前端构建步骤”的沙盒风格，但作为独立应用保存，不修改原仓库。

## 已完成

- 人教版九年级上册第 21～25 章目录结构
- 第二十一章“一元二次方程”17 个知识点、20 条依赖关系
- 24 道依据资料知识结构重新编写的演示题
- BKT 掌握度更新，明确区分“未评估”和“未掌握”
- 规则型 CAT 自适应选题与选题理由
- SVG 知识图谱、诊断报告、错因解释入口
- 华为 AgentArts 运行时 API 客户端
- 无密钥可运行的 Mock 模式
- SQLite 作答、掌握度和审计记录

## 启动

需要 Python 3.10+，不需要 pip 安装依赖。

```powershell
cd E:\pytest\lightAI\learning-demo
python run.py
```

打开 <http://127.0.0.1:7901>。

执行测试：

```powershell
python -m unittest discover -s tests -v
```

## 接入 AgentArts

默认 `AGENTARTS_MODE=mock`，页面会明确显示 Mock。完成 [AgentArts 配置](docs/agentarts-setup.md) 后，在 PowerShell 中设置：

```powershell
$env:AGENTARTS_MODE = 'live'
$env:AGENTARTS_ENDPOINT = '控制台复制的完整调用地址'
$env:AGENTARTS_API_KEY = '仅保存在本机的密钥'
python run.py
```

不要提交 `.env` 或真实密钥。

## 数据边界

原始 PDF 不复制进项目。教材目录和第 21 章知识结构来自用户提供资料，演示题依据其知识结构重新编写，并标记为待数学教师复核。详见 [数据来源说明](docs/data-provenance.md)。

## 下一步

1. 在 AgentArts 创建知识库和工作流并完成真实联调。
2. 由教师复核知识点关系、答案和难度。
3. 扩充每个核心知识点至少 5 道题，再做题目曝光控制。
4. 有真实作答日志后校准 BKT 参数；在此之前参数仅用于 demo。
