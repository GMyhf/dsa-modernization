"""纯题目版 Markdown 是生成物：必须与题库源文件同步，且不漏题、不露答案。"""
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import build_questions_md as bq  # noqa: E402


class TestQuestionsMarkdown(unittest.TestCase):
    def test_committed_file_is_current(self):
        self.assertEqual(bq.OUTPUT.read_text(encoding="utf-8"), bq.render(),
                         "请运行 python3 tools/build_questions_md.py")

    def test_every_question_kept_and_no_answer_left(self):
        source, out = bq.SOURCE.read_text(encoding="utf-8"), bq.render()
        number = re.compile(r"(?m)^\*\*(?:\d+-)?\d+\.\*\*")
        self.assertEqual(number.findall(out), number.findall(source))
        self.assertNotRegex(out, r"(?m)^\s*>")
        self.assertNotIn("**答", out)


if __name__ == "__main__":
    unittest.main()
