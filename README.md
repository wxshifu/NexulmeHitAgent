# 📸 Batch OCR Tool v1.1.0

使用 OpenAI 兼容 API 调用多模态大语言模型（LLM），批量提取图片中的文字内容，输出结构化的 Markdown 文件。

**特性**：内置网络与 API 错误容错功能（支持单页最多重试 3 次，失败后自动跳过继续处理剩余图片）。

支持任何兼容 OpenAI API 协议的服务（OpenAI、DeepSeek、Ollama、vLLM、Azure OpenAI 等）。

## 🚀 快速开始

### 1. 安装依赖

```bash
pip install -r requirements.txt
```

### 2. 配置 API

```bash
cp .env.example .env
```

编辑 `.env` 文件：

```ini
# 必填
OPENAI_API_KEY=sk-your-api-key-here

# 可选：第三方兼容 API 地址
OPENAI_BASE_URL=https://api.deepseek.com/v1

# 可选：模型名称（默认 gpt-4o）
OPENAI_MODEL=gpt-4o

# 可选：OCR System Prompt 模板
# 完整默认值见 .env.example，支持 \n 换行，并保留 {book_prefix} 占位符
OCR_SYSTEM_PROMPT_TEMPLATE=...

# 可选：OCR User Prompt
# 支持 \n 换行
OCR_USER_PROMPT=请提取这张图片中的所有文字和内容，严格按照格式规范输出。
```

说明：

- `OCR_SYSTEM_PROMPT_TEMPLATE` 会在运行时把 `{book_prefix}` 替换成书名前缀，例如 `《高等数学》`。
- 如果你自定义了 `OCR_SYSTEM_PROMPT_TEMPLATE`，请保留 `{book_prefix}`，否则页码标题不会带书名。
- 两个 Prompt 都支持在 `.env` 中使用 `\n` 表示换行；如果不配置，就使用程序内置默认值。

### 3. 准备图片

将图片放入 `input/` 目录，或使用 `pdf2png.py` 从 PDF 转换：

```bash
python pdf2png.py document.pdf    # 输出到 input/001.png, 002.png, ...
python pdf2png.py -i ./pdfs -o ./input-batch
# 批量输出到 input-batch/<pdf文件名>/001.png, 002.png, ...
```

### 4. 运行 OCR

```bash
python ocr.py -b 高等数学          # 指定书名
python ocr.py                      # 交互式输入书名
python ocr.py -I ./input-batch     # 批量模式：子目录名作为图书名
```

## ⚙️ OCR 参数

| 参数 | 说明 | 默认值 |
|------|------|--------|
| `-i`, `--input` | 单本模式：输入图片目录 | `./input` |
| `-I`, `--input-root` | 批量模式：输入根目录，子目录名将作为图书名 | 无 |
| `-o`, `--output` | 输出目录 | `./output` |
| `-b`, `--book` | 单本模式下的书籍名称；未指定时会交互式询问 | 无 |
| `-r`, `--range` | 只处理指定页码范围，如 `5-10` | 全部 |
| `-n`, `--limit` | 最多处理前 N 页图片 | 不限制 |
| `-w`, `--workers` | 并发线程数 | `4` |
| `--api-key` | API Key | 从 `.env` 读取 |
| `--base-url` | API Base URL | 从 `.env` 读取 |
| `--model` | 模型名称 | 从 `.env` 读取，默认 `gpt-4o` |

说明：

- 单本模式下，输出文件名仍按页码范围命名，例如 `001-120.md`。
- 批量模式下，程序会扫描 `-I/--input-root` 下的每个子目录，将子目录名作为图书名，并输出同名 Markdown 文件。
- 例如 `input-batch/高等数学/001.png` 会输出为 `output/高等数学.md`。
- `-r/--range` 和 `-n/--limit` 同时出现时，程序会优先使用 `--range`。
- 页码来自图片文件名中的数字，例如 `015.png` 会被识别为第 `15` 页，`page_3.png` 会被识别为第 `3` 页。
- 支持的图片格式：`.png`、`.jpg`、`.jpeg`、`.gif`、`.webp`、`.bmp`、`.tiff`、`.tif`。
- 命令行参数优先级高于环境变量；`--api-key`、`--base-url`、`--model` 都可以覆盖 `.env` 中的设置。

```bash
# 处理第 60-100 页
python ocr.py -b 高等数学 -r 60-100

# 只处理前 5 页
python ocr.py -b 线性代数 -n 5

# 指定 8 个并发线程
python ocr.py -b 高等数学 -w 8

# 使用自定义兼容 API 服务和模型
python ocr.py -b 高等数学 --base-url http://localhost:11434/v1 --model qwen2.5-vl

# 批量处理多个图书目录，子目录名直接作为书名和输出文件名
python ocr.py -I ./input-batch -o ./output-batch
```

## 📄 输出格式

所有页面合并为一个 `.md` 文件，文件名按处理范围命名（如 `060-100.md`）。

LLM 从图片中识别印刷页码作为 `#` 标题，正文标题使用 `##` 及以下级别：

```markdown
# 《高等数学》第 60 页

## 第一章 函数与极限

正文内容...

---

# 《高等数学》第 61 页

正文内容...
```

如果图片中没有页码，标题为 `# 《高等数学》附言`。

## 📑 PDF 转 PNG

### 前置依赖

```bash
# macOS
brew install poppler

# Ubuntu / Debian
sudo apt-get install poppler-utils
```

### 参数

| 参数 | 说明 | 默认值 |
|------|------|--------|
| `pdf` | 单文件模式：PDF 文件路径 | 与 `-i` 二选一 |
| `-i`, `--input-dir` | 批量模式：输入 PDF 目录 | 无 |
| `-o`, `--output` | 输出目录 | `./input` |
| `-d`, `--dpi` | 图片 DPI | `300` |
| `--pattern` | 批量模式下匹配 PDF 的 glob 模式 | `*.pdf` |

说明：

- 单文件模式下，图片直接输出到 `-o/--output` 指定目录。
- 批量模式下，程序会扫描 `-i/--input-dir` 中匹配 `--pattern` 的 PDF 文件，并在输出根目录下按 PDF 文件名创建子目录。
- 例如 `lesson1.pdf` 会输出到 `output/lesson1/001.png`、`002.png` ...

### 完整工作流

```bash
python pdf2png.py document.pdf        # PDF → input/001.png, 002.png, ...
python pdf2png.py -i ./pdfs -o ./input-batch
# 批量 PDF → input-batch/文件名/001.png, 002.png, ...
python ocr.py -b 高等数学              # OCR → output/001-431.md
python ocr.py -b 高等数学 -r 60-100    # 仅处理指定范围 → output/060-100.md
python ocr.py -I ./input-batch -o ./output-batch
# 批量 OCR → output-batch/高等数学.md、output-batch/线性代数.md ...
```

## 📁 项目结构

```
.
├── ocr.py              # OCR 主脚本
├── pdf2png.py          # PDF 转 PNG 脚本
├── .env                # 配置文件（从 .env.example 复制）
├── .env.example        # 配置模板
├── requirements.txt    # Python 依赖
├── README.md           # 本文档
├── input/              # 图片目录（pdf2png 输出 / ocr 输入）
├── input-batch/        # 批量图片目录（子目录名即书名）
└── output/             # 合并后的 Markdown 文件
```
