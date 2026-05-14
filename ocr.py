#!/usr/bin/env python3
"""
Batch OCR Tool — 使用 OpenAI 兼容 API 调用多模态 LLM 提取图片内容为 Markdown。
"""

import argparse
import base64
import os
import re
import sys
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from dotenv import load_dotenv
from openai import OpenAI

# ───────────────────────── 支持的图片格式 ─────────────────────────
SUPPORTED_EXTENSIONS = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".tiff", ".tif"}

# ───────────────────────── Prompt ─────────────────────────
DEFAULT_SYSTEM_PROMPT_TEMPLATE = """\
你是一个专业的 OCR 助手。你的任务是准确提取图片中的所有文字和内容，按照严格的格式规范输出。

输出格式规范：
1. 第一行必须是页码标题：从图片中找到印刷的页码数字，输出为 # {book_prefix}第 X 页（X 为你识别到的页码）。
2. 如果图片中没有可见的页码，则第一行输出：# {book_prefix}附言。
3. 页码标题之后空一行，然后输出提取到的正文内容。
4. 正文中的标题一律使用 ## 及以下级别（##、###、####），不要使用 #。
5. 保留原文结构：段落、列表、表格、公式等用对应的 Markdown 语法表示。
6. 表格用 Markdown 表格格式，代码用对应语言的代码块包裹。
7. 数学公式用 LaTeX 语法：行内公式用 $...$，独立公式用 $$...$$。
8. 不要输出任何解释、问候、总结或与提取结果无关的文字。
9. 正文中不要重复输出页码数字（页码仅出现在第一行的标题中）。
10. 将全部输出包裹在 ```markdown 和 ``` 之间。
11. 如果图片中没有可识别的文字，只输出：```markdown\n# {book_prefix}附言\n\n（无可识别内容）\n```"""

DEFAULT_USER_PROMPT = "请提取这张图片中的所有文字和内容，严格按照格式规范输出。"


# ───────────────────────── 工具函数 ─────────────────────────
def encode_image_base64(image_path: Path) -> str:
    """将图片文件编码为 base64 字符串。"""
    with open(image_path, "rb") as f:
        return base64.b64encode(f.read()).decode("utf-8")


def get_mime_type(ext: str) -> str:
    """根据扩展名返回 MIME 类型。"""
    mime_map = {
        ".png": "image/png",
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".gif": "image/gif",
        ".webp": "image/webp",
        ".bmp": "image/bmp",
        ".tiff": "image/tiff",
        ".tif": "image/tiff",
    }
    return mime_map.get(ext.lower(), "image/png")


def extract_markdown(response_text: str) -> str:
    """从 LLM 响应中提取 markdown 代码块内容；如果没有代码块则返回原始文本。"""
    pattern = r"```(?:markdown)?\s*\n(.*?)```"
    match = re.search(pattern, response_text, re.DOTALL)
    if match:
        return match.group(1).strip()
    return response_text.strip()


def get_page_number(image_path: Path) -> int:
    """从文件名中提取页码数字。如 '015.png' → 15, 'page_3.png' → 3。"""
    nums = re.findall(r"\d+", image_path.stem)
    if nums:
        return int(nums[-1])
    return 0


def collect_images(input_dir: Path) -> list[tuple[int, Path]]:
    """扫描输入目录，返回 (页码, 路径) 列表，按页码排序。"""
    items = []
    for p in input_dir.iterdir():
        if p.is_file() and p.suffix.lower() in SUPPORTED_EXTENSIONS:
            items.append((get_page_number(p), p))
    items.sort(key=lambda x: x[0])
    return items


def collect_book_dirs(input_root: Path) -> list[Path]:
    """扫描批量输入根目录，返回图书子目录列表。"""
    return sorted(p for p in input_root.iterdir() if p.is_dir())


def load_prompt_from_env(env_name: str, default: str) -> str:
    """从环境变量读取 prompt，兼容 \n 转义。"""
    value = os.getenv(env_name)
    if not value:
        return default
    return value.replace("\\n", "\n")


def build_system_prompt(book_name: str | None, system_prompt_template: str) -> str:
    """根据书籍名称生成 system prompt。"""
    if book_name:
        book_prefix = f"《{book_name}》"
    else:
        book_prefix = ""
    return system_prompt_template.replace("{book_prefix}", book_prefix)


def ocr_single_image(
    client: OpenAI,
    model: str,
    image_path: Path,
    system_prompt: str,
    user_prompt: str,
) -> str:
    """调用多模态 LLM 对单张图片进行 OCR，返回提取后的 Markdown 内容。"""
    b64 = encode_image_base64(image_path)
    mime = get_mime_type(image_path.suffix)
    data_url = f"data:{mime};base64,{b64}"

    response = client.chat.completions.create(
        model=model,
        messages=[
            {"role": "system", "content": system_prompt},
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": user_prompt},
                    {
                        "type": "image_url",
                        "image_url": {"url": data_url},
                    },
                ],
            },
        ],
    )

    raw = response.choices[0].message.content or ""
    return extract_markdown(raw)


def filter_images(
    all_images: list[tuple[int, Path]],
    page_range: str | None,
    limit: int | None,
) -> tuple[list[tuple[int, Path]], int | None, int | None]:
    """按页码范围或数量限制筛选图片。"""
    if page_range:
        try:
            parts = page_range.split("-")
            r_start = int(parts[0])
            r_end = int(parts[1])
            if r_start < 1 or r_end < r_start:
                raise ValueError
            images = [(pn, p) for pn, p in all_images if r_start <= pn <= r_end]
            return images, r_start, r_end
        except (ValueError, IndexError):
            print(f"❌ 错误：无效的范围格式 '{page_range}'，请使用如 5-10 的格式。")
            sys.exit(1)

    if limit and limit > 0:
        return all_images[:limit], None, None

    return all_images, None, None


def process_book(
    client: OpenAI,
    model: str,
    input_dir: Path,
    output_dir: Path,
    book_name: str | None,
    workers: int,
    page_range: str | None,
    limit: int | None,
    system_prompt_template: str,
    user_prompt: str,
    output_name: str | None = None,
) -> tuple[int, int, Path | None]:
    """处理单本书的图片目录并输出合并后的 Markdown。"""
    all_images = collect_images(input_dir)
    if not all_images:
        print(f"⚠️  输入目录中没有找到支持的图片文件 → {input_dir.resolve()}")
        print(f"   支持的格式: {', '.join(sorted(SUPPORTED_EXTENSIONS))}")
        return 0, 0, None

    total_found = len(all_images)
    images, r_start, r_end = filter_images(all_images, page_range, limit)
    if not images:
        print("⚠️  指定范围内没有图片可处理。")
        return 0, 0, None

    print(f"📂 输入目录: {input_dir.resolve()}")
    print(f"📂 输出目录: {output_dir.resolve()}")
    print(f"🤖 模型: {model}")
    if page_range:
        print(f"📄 页码范围: 第 {r_start}-{r_end} 页（共找到 {total_found} 张）")
    elif limit and limit > 0:
        print(f"📄 页数限制: {limit}（共找到 {total_found} 张）")
    print(f"🖼️  将处理 {len(images)} 张图片...\n")

    system_prompt = build_system_prompt(book_name or None, system_prompt_template)
    if book_name:
        print(f"📖 书籍: 《{book_name}》")
    print(f"🧵 线程数: {workers}")

    success_count = 0
    fail_count = 0
    lock = threading.Lock()
    results: dict[int, str | None] = {}

    def process_page(idx: int, page_num: int, img_path: Path) -> None:
        nonlocal success_count, fail_count
        max_attempts = 3
        for attempt in range(max_attempts):
            try:
                body = ocr_single_image(client, model, img_path, system_prompt, user_prompt)
                with lock:
                    results[idx] = body
                    success_count += 1
                    print(f"[{len(results)}/{len(images)}] 处理: {img_path.name} (第 {page_num} 页) → ✅")
                return
            except Exception as e:
                if attempt < max_attempts - 1:
                    print(
                        f"⚠️  处理: {img_path.name} (第 {page_num} 页) 发生错误，准备重试 "
                        f"({attempt + 1}/{max_attempts - 1}): {e}"
                    )
                else:
                    with lock:
                        results[idx] = None
                        fail_count += 1
                        print(f"[{len(results)}/{len(images)}] 处理: {img_path.name} (第 {page_num} 页) → ❌ 失败已跳过: {e}")

    with ThreadPoolExecutor(max_workers=workers) as executor:
        futures = []
        for idx, (page_num, img_path) in enumerate(images):
            futures.append(executor.submit(process_page, idx, page_num, img_path))
        for f in as_completed(futures):
            f.result()

    pages_content = [results[i] for i in range(len(images)) if results.get(i)]
    merged_file: Path | None = None
    if pages_content:
        if output_name:
            merged_name = output_name
        else:
            first_page = images[0][0]
            last_page = images[-1][0]
            merged_name = f"{first_page:03d}-{last_page:03d}.md"
        merged_file = output_dir / merged_name
        merged_file.write_text("\n\n---\n\n".join(pages_content) + "\n", encoding="utf-8")

    print(f"\n{'='*40}")
    print(f"✅ 成功: {success_count}  ❌ 失败: {fail_count}  📊 总计: {len(images)}")
    if pages_content and merged_file is not None:
        print(f"📁 输出文件: {merged_file.resolve()}")

    return success_count, fail_count, merged_file


# ───────────────────────── 主流程 ─────────────────────────
def main() -> None:
    load_dotenv()

    parser = argparse.ArgumentParser(
        description="批量 OCR 工具：使用多模态 LLM 提取图片内容为 Markdown 文件。"
    )
    parser.add_argument(
        "-i", "--input",
        type=str,
        default="./input",
        help="单本模式：输入图片目录（默认: ./input）",
    )
    parser.add_argument(
        "-I", "--input-root",
        type=str,
        default=None,
        help="批量模式：输入根目录，子目录名将作为图书名",
    )
    parser.add_argument(
        "-o", "--output",
        type=str,
        default="./output",
        help="输出 Markdown 目录（默认: ./output）",
    )
    parser.add_argument(
        "--api-key",
        type=str,
        default=None,
        help="OpenAI API Key（也可通过环境变量 OPENAI_API_KEY 设置）",
    )
    parser.add_argument(
        "--base-url",
        type=str,
        default=None,
        help="API Base URL（也可通过环境变量 OPENAI_BASE_URL 设置）",
    )
    parser.add_argument(
        "--model",
        type=str,
        default=None,
        help="模型名称（也可通过环境变量 OPENAI_MODEL 设置）",
    )
    parser.add_argument(
        "-n", "--limit",
        type=int,
        default=None,
        help="最多处理的页数（默认: 不限制）",
    )
    parser.add_argument(
        "-r", "--range",
        type=str,
        default=None,
        help="指定处理的页码范围，如 5-10（默认: 全部）",
    )
    parser.add_argument(
        "-b", "--book",
        type=str,
        default=None,
        help="单本模式下的书籍名称，用于页码标题前缀",
    )
    parser.add_argument(
        "-w", "--workers",
        type=int,
        default=4,
        help="并发线程数（默认: 4）",
    )
    args = parser.parse_args()

    api_key = args.api_key or os.getenv("OPENAI_API_KEY")
    base_url = args.base_url or os.getenv("OPENAI_BASE_URL")
    model = args.model or os.getenv("OPENAI_MODEL", "gpt-4o")
    system_prompt_template = load_prompt_from_env(
        "OCR_SYSTEM_PROMPT_TEMPLATE",
        DEFAULT_SYSTEM_PROMPT_TEMPLATE,
    )
    user_prompt = load_prompt_from_env("OCR_USER_PROMPT", DEFAULT_USER_PROMPT)

    if not api_key:
        print("❌ 错误：未配置 API Key。请通过 --api-key 参数或 .env 中的 OPENAI_API_KEY 设置。")
        sys.exit(1)

    client_kwargs = {"api_key": api_key}
    if base_url:
        client_kwargs["base_url"] = base_url
    client = OpenAI(**client_kwargs)

    output_dir = Path(args.output)
    output_dir.mkdir(parents=True, exist_ok=True)

    if args.input_root:
        input_root = Path(args.input_root)
        if not input_root.exists():
            print(f"❌ 错误：输入根目录不存在 → {input_root.resolve()}")
            sys.exit(1)
        if not input_root.is_dir():
            print(f"❌ 错误：输入根路径不是目录 → {input_root.resolve()}")
            sys.exit(1)

        book_dirs = collect_book_dirs(input_root)
        if not book_dirs:
            print(f"⚠️  输入根目录下没有找到任何图书子目录 → {input_root.resolve()}")
            sys.exit(0)

        total_success = 0
        total_fail = 0
        produced_files = 0
        print(f"📚 批量模式：共找到 {len(book_dirs)} 本书")
        print(f"📂 输入根目录: {input_root.resolve()}")
        print(f"📂 输出目录: {output_dir.resolve()}\n")

        for idx, book_dir in enumerate(book_dirs, start=1):
            book_name = book_dir.name
            print(f"\n{'=' * 48}")
            print(f"[{idx}/{len(book_dirs)}] 开始处理: {book_name}")
            success_count, fail_count, merged_file = process_book(
                client=client,
                model=model,
                input_dir=book_dir,
                output_dir=output_dir,
                book_name=book_name,
                workers=args.workers,
                page_range=args.range,
                limit=args.limit,
                system_prompt_template=system_prompt_template,
                user_prompt=user_prompt,
                output_name=f"{book_name}.md",
            )
            total_success += success_count
            total_fail += fail_count
            if merged_file is not None:
                produced_files += 1

        print(f"\n{'=' * 48}")
        print(f"✅ 批量完成！共输出 {produced_files} 个 Markdown 文件")
        print(f"📊 总成功页数: {total_success}  总失败页数: {total_fail}")
        return

    input_dir = Path(args.input)
    if not input_dir.exists():
        print(f"❌ 错误：输入目录不存在 → {input_dir.resolve()}")
        sys.exit(1)

    book_name = args.book
    if not book_name:
        book_name = input("📖 请输入书籍名称（用于页码标题，如 高等数学）: ").strip()
        if not book_name:
            print("⚠️  未输入书籍名称，页码标题将不含书名前缀。")

    process_book(
        client=client,
        model=model,
        input_dir=input_dir,
        output_dir=output_dir,
        book_name=book_name,
        workers=args.workers,
        page_range=args.range,
        limit=args.limit,
        system_prompt_template=system_prompt_template,
        user_prompt=user_prompt,
    )


if __name__ == "__main__":
    main()
