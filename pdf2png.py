#!/usr/bin/env python3
"""
PDF to PNG — 将 PDF 文件按页码拆分为 PNG 图片。
"""

import argparse
import sys
from pathlib import Path

from pdf2image import convert_from_path


def convert_single_pdf(pdf_path: Path, output_dir: Path, dpi: int) -> int:
    """将单个 PDF 转换为 PNG，返回导出的页数。"""
    output_dir.mkdir(parents=True, exist_ok=True)

    print(f"📄 PDF: {pdf_path}")
    print(f"📂 输出目录: {output_dir.resolve()}")
    print(f"🔍 DPI: {dpi}")
    print("⏳ 正在转换...\n")

    pages = convert_from_path(pdf_path, dpi=dpi)

    for i, page in enumerate(pages, start=1):
        filename = f"{i:03d}.png"
        out_path = output_dir / filename
        page.save(out_path, "PNG")
        print(f"  [{i}/{len(pages)}] → {filename}")

    print(f"\n✅ 完成！共导出 {len(pages)} 页到 {output_dir.resolve()}")
    return len(pages)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="将 PDF 按页码拆分为 PNG 图片。"
    )
    parser.add_argument(
        "pdf",
        type=str,
        nargs="?",
        help="输入的 PDF 文件路径",
    )
    parser.add_argument(
        "-i", "--input-dir",
        type=str,
        default=None,
        help="批量模式：输入 PDF 目录",
    )
    parser.add_argument(
        "-o", "--output",
        type=str,
        default="./input",
        help="输出图片目录（默认: ./input，与 ocr.py 配合使用）",
    )
    parser.add_argument(
        "-d", "--dpi",
        type=int,
        default=300,
        help="输出图片 DPI（默认: 300）",
    )
    parser.add_argument(
        "--pattern",
        type=str,
        default="*.pdf",
        help="批量模式下匹配 PDF 的 glob 模式（默认: *.pdf）",
    )
    args = parser.parse_args()

    output_dir = Path(args.output)
    input_dir = Path(args.input_dir) if args.input_dir else None

    if bool(args.pdf) == bool(input_dir):
        print("❌ 错误：请二选一传入单个 PDF 文件路径，或使用 -i/--input-dir 指定 PDF 目录。")
        sys.exit(1)

    if args.pdf:
        pdf_path = Path(args.pdf)
        if not pdf_path.exists():
            print(f"❌ 错误：PDF 文件不存在 → {pdf_path}")
            sys.exit(1)
        if not pdf_path.is_file():
            print(f"❌ 错误：输入路径不是文件 → {pdf_path}")
            sys.exit(1)
        convert_single_pdf(pdf_path, output_dir, args.dpi)
        return

    if not input_dir.exists():
        print(f"❌ 错误：PDF 目录不存在 → {input_dir}")
        sys.exit(1)
    if not input_dir.is_dir():
        print(f"❌ 错误：输入路径不是目录 → {input_dir}")
        sys.exit(1)

    pdf_files = sorted(
        p for p in input_dir.glob(args.pattern)
        if p.is_file() and p.suffix.lower() == ".pdf"
    )
    if not pdf_files:
        print(f"⚠️  在目录中没有找到匹配的 PDF 文件 → {input_dir.resolve()}")
        print(f"   当前匹配模式: {args.pattern}")
        sys.exit(0)

    output_dir.mkdir(parents=True, exist_ok=True)
    print(f"📂 PDF 目录: {input_dir.resolve()}")
    print(f"📂 输出根目录: {output_dir.resolve()}")
    print(f"🔎 匹配模式: {args.pattern}")
    print(f"🔍 DPI: {args.dpi}")
    print(f"📚 共找到 {len(pdf_files)} 个 PDF 文件\n")

    total_pages = 0
    for idx, pdf_path in enumerate(pdf_files, start=1):
        pdf_output_dir = output_dir / pdf_path.stem
        print(f"\n{'=' * 48}")
        print(f"[{idx}/{len(pdf_files)}] 开始处理: {pdf_path.name}")
        total_pages += convert_single_pdf(pdf_path, pdf_output_dir, args.dpi)

    print(f"\n{'=' * 48}")
    print(f"✅ 批量完成！共处理 {len(pdf_files)} 个 PDF，导出 {total_pages} 页")
    print(f"📁 输出根目录: {output_dir.resolve()}")


if __name__ == "__main__":
    main()
