#!/usr/bin/env python3
"""由 `book/期末复习题库.md` 生成纯题目版 `book/期末复习题库-纯题目.md`（去掉答案与速查表）。

剥答案的规则与「纯题目」PDF 是同一个函数（`build_book_pdf.strip_answers`），两者内容一致。
**生成物不要手改**：改题改源文件，再跑本脚本；`--check` 只核对是否过期（测试里也核）。
单独成一个脚本而不并进 `build_book_pdf.py`：后者进了每份 PDF 的指纹，一改就要全部重出。
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_book_pdf import strip_answers  # noqa: E402

BOOK = Path(__file__).resolve().parent.parent / "book"
SOURCE = BOOK / "期末复习题库.md"
OUTPUT = BOOK / "期末复习题库-纯题目.md"
NOTE = "<!-- 由 tools/build_questions_md.py 从「期末复习题库.md」生成，请勿手改 -->\n\n"


def render() -> str:
    title, rest = strip_answers(SOURCE.read_text(encoding="utf-8")).split("\n", 1)
    return f"{title}\n\n{NOTE}{rest.strip()}\n"


def main() -> int:
    parser = argparse.ArgumentParser(description="生成期末复习题库的纯题目版 Markdown")
    parser.add_argument("--check", action="store_true", help="只检查生成物是否与源文件一致")
    opts = parser.parse_args()
    text = render()
    if opts.check:
        if not OUTPUT.is_file() or OUTPUT.read_text(encoding="utf-8") != text:
            print(f"❌ {OUTPUT.name} 已过期，请运行 python3 tools/build_questions_md.py")
            return 1
        print(f"✅ {OUTPUT.name} 与源文件一致")
        return 0
    OUTPUT.write_text(text, encoding="utf-8")
    print(f"wrote {OUTPUT.name} ({len(text.splitlines())} lines)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
