# 扫描版数学教材 OCR 与 AgentArts 入库

项目使用 PaddleOCR PP-StructureV3 处理扫描版教材，同时启用中文文字、版面、表格和公式识别。输出会保留原 PDF 文件名和页码锚点，再按章生成适合 AgentArts 的 Markdown。

## 1. 创建独立环境

当前主环境可能是 Python 3.14，PaddlePaddle 应使用独立的 Python 3.11 环境：

```powershell
cd E:\pytest\lightAI\learning-demo
conda create --prefix .ocr-env python=3.11 -y
conda activate .\.ocr-env
python -m pip install -r requirements-ocr.txt
```

第一次运行会从 Paddle 官方模型源下载多个模型。CPU 可以运行，但完整六册约 926 页，耗时可能达到数小时；有兼容 NVIDIA GPU 时可传 `--device gpu:0`。

## 2. 盘点教材

```powershell
python tools\inspect_textbooks.py "E:\大学\比赛\华为ICT"
```

必须识别出 `grade7_up` 至 `grade9_down` 六册。`kb_build/source_manifest.json` 记录源文件哈希、页数和文本层状态，不复制原始教材。

## 3. 小范围试跑

先处理一本，检查公式质量：

```powershell
python tools\ocr_textbooks.py "E:\大学\比赛\华为ICT" --book grade7_up --device cpu
```

检查 `kb_build/books/grade7_up/full.md` 和 `quality.json`。重点抽查根式、分式、上下标、方程组、几何图注。如果结果可接受，再运行全部六册：

```powershell
python tools\ocr_textbooks.py "E:\大学\比赛\华为ICT" --device cpu
```

已成功生成的整册文件默认跳过。需要重做时加 `--force`。

## 4. 生成 AgentArts 上传包

```powershell
python tools\build_agentarts_pack.py
```

最终上传 `kb_build/agentarts` 下的章节 Markdown，不上传原始扫描 PDF。`manifest.json` 给出文件大小、公式数量和异常字符比例。

## 5. 人工抽检门槛

- 每章至少检查 3 页：概念页、例题页、图形或公式密集页。
- 根式横线、分数线、指数、负号和相似符号必须逐一核对。
- 异常字符比例不是准确率，只是发现明显 OCR 故障的预警指标。
- 教材内容仅应在取得相应授权的范围内用于平台，公开或商用前确认版权许可。

