# 学生资料自动识别

网站上传接口现在会自动选择处理方式：

1. `txt/md/csv/json/html/docx`：直接提取文字。
2. 带有效文本层的 PDF：逐页提取文本，不启动 OCR。
3. 扫描 PDF：逐页渲染后执行版面、中文文字和数学公式 OCR。
4. `png/jpg/jpeg/webp/bmp/tif/tiff`：执行版面、中文文字和数学公式 OCR。

识别结果只写入对应 `student_id` 的本地 SQLite 记录。聊天检索也始终带有该 `student_id` 条件，不会跨学生查询。

## 安装

教材处理时创建的 `.ocr-env` 可以直接复用。若换到新机器，按照 `docs/textbook-ocr.md` 安装 `requirements-ocr.txt`。

可选环境变量：

```dotenv
MATERIAL_OCR_PYTHON=E:\pytest\lightAI\learning-demo\.ocr-env\Scripts\python.exe
MATERIAL_OCR_TIMEOUT_SECONDS=900
MATERIAL_OCR_MAX_PAGES=80
MATERIAL_FORMULA_MODEL=PP-FormulaNet_plus-S
```

`PP-FormulaNet_plus-S` 速度较快，适合在线上传。若服务器算力较好且中文复杂公式的准确度优先，可改为 `PP-FormulaNet_plus-M`。

## 限制

- 单文件最大 20MB。
- 每名学生最多保存 12 份资料。
- 扫描 PDF 默认最多 80 页。
- 当前接口同步等待 OCR 完成；生产环境建议将 OCR 改为任务队列，并在前端轮询任务状态。
- 图片过暗、模糊、倾斜严重或手写公式潦草时，仍可能需要用户重拍。
- 不要把学生上传资料自动写入公共 AgentArts 教材知识库。公共教材与私人材料必须分开。

## 关键文件

- `app/materials.py`：格式判断、文本层检测、学生隔离存储与本地检索。
- `tools/recognize_student_material.py`：运行在专用 OCR 环境中的扫描件识别进程。
- `app/server.py`：`POST /api/materials` 上传接口。
- `app/static/app.js`：上传状态与识别方式展示。

