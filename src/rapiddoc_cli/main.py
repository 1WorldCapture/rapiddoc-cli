"""rapiddoc-cli — command-line entry point.

Wraps RapidAI/RapidDoc into a single `rapiddoc` command that parses
PDF / image / Office documents into Markdown / JSON / Word / HTML.

This module intentionally contains NO bootstrap logic: when installed via
pip / uv tool, rapid-doc and its extras are already present in the same
environment, so imports work directly.
"""
import argparse
import json
import logging
import sys
import time
from pathlib import Path

# Quiet RapidDoc's chatty INFO logs; keep warnings visible.
logging.getLogger().setLevel(logging.WARNING)


def parse_args(argv=None):
    p = argparse.ArgumentParser(
        prog="rapiddoc",
        description="Parse documents (PDF/图像/Office) → Markdown/JSON/Word/HTML "
                    "using RapidAI/RapidDoc.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "示例:\n"
            "  rapiddoc paper.pdf                      # 输出 paper.out.md\n"
            "  rapiddoc report.pdf -f json             # 输出 JSON\n"
            "  rapiddoc notes.docx -f word             # docx 原生解析 → Word\n"
            "  rapiddoc scan.png --no-formula          # 关闭公式识别,更快\n"
            "  rapiddoc book.pdf -o book.md --lang en  # 英文文档 + 自定义输出\n"
        ),
    )
    p.add_argument("input", help="输入文件路径(PDF/图像/docx/pptx/xlsx 等)")
    p.add_argument("-o", "--output", help="输出文件路径(默认:<输入名>.out.<格式扩展名>)")
    p.add_argument(
        "-f", "--format",
        choices=["md", "json", "word", "html"],
        default="md",
        help="输出格式(默认:md)",
    )
    p.add_argument("--lang", default="ch", help="OCR 语言(默认:ch;英文用 en)")
    p.add_argument("--no-formula", action="store_true", help="关闭公式识别(更快)")
    p.add_argument("--no-table", action="store_true", help="关闭表格识别(更快)")
    return p.parse_args(argv)


def default_output(input_path: Path, fmt: str) -> Path:
    ext = {"md": "md", "json": "json", "word": "docx", "html": "html"}[fmt]
    return input_path.with_suffix(f".out.{ext}")


def _build_engine(lang, formula, table, make_mode):
    """Construct a RapidDoc engine with the given options."""
    from rapid_doc import RapidDoc
    from rapid_doc.utils.enum_class import MakeMode

    return RapidDoc(
        lang=lang,
        formula_enable=formula,
        table_enable=table,
        make_md_mode=getattr(MakeMode, make_mode),  # 用枚举常量,勿用字面量 "mm_md"
        image_output_mode="url",
    )


def main(argv=None):
    args = parse_args(argv)
    src = Path(args.input)
    if not src.exists():
        sys.exit(f"错误:输入文件不存在 -> {src}")
    out_path = Path(args.output) if args.output else default_output(src, args.format)

    formula_on = not args.no_formula
    table_on = not args.no_table

    print(f"输入: {src}  ({src.stat().st_size / 1024:.1f} KB)")
    print(f"输出: {out_path}  (格式: {args.format})")
    print("加载引擎(首次需下载模型,请耐心等待)...", flush=True)

    try:
        engine = _build_engine(args.lang, formula_on, table_on, "MM_MD")
    except ImportError as e:
        sys.exit(f"错误:无法导入 rapid_doc,请确认 rapiddoc-cli 已正确安装。{e}")

    t0 = time.time()
    init_secs = time.time() - t0
    print(f"  引擎就绪: {init_secs:.1f}s")

    # ---- 解析出 Markdown(所有格式的基础)----
    print("解析中...", flush=True)
    t0 = time.time()
    input_bytes = src.read_bytes()
    result = engine(input_bytes)
    parse_secs = time.time() - t0
    md = result.markdown
    print(f"  解析完成: {parse_secs:.1f}s  (Markdown {len(md)} 字符, {len(result.images)} 张图)")

    # ---- 按格式输出 ----
    if args.format == "md":
        out_path.write_text(md, encoding="utf-8")

    elif args.format == "json":
        # 用 CONTENT_LIST 模式重新解析拿结构化 JSON
        engine_json = _build_engine(args.lang, formula_on, table_on, "CONTENT_LIST")
        result_json = engine_json(input_bytes)
        data = result_json.content_list_json or result_json.middle_json or {"markdown": md}
        out_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    elif args.format == "word":
        # Word/HTML 不是 MakeMode 的值,而是独立后处理模块
        from rapid_doc.utils.markdown_to_word import markdown_to_docx
        markdown_to_docx(md, str(out_path))

    elif args.format == "html":
        from rapid_doc.utils.markdown_to_html import markdown_to_html
        markdown_to_html(md, str(out_path))

    print(f"\n✓ 已写入 -> {out_path}  ({out_path.stat().st_size / 1024:.1f} KB)")


if __name__ == "__main__":
    main()
