import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
from novel_check import (
    analyze,
    longest_common_span,
    longest_common_span_detail,
    main,
    read_text_auto,
    sentences,
)


class TestNovelCheckCore(unittest.TestCase):
    def test_verbatim_rate(self):
        orig = "他推开门走了进去。屋里很安静。她抬起头看着他。"
        rev = "他推开门走了进去。屋里静得能听见呼吸。她抬眼，望向他。"
        r = analyze(rev, orig)
        self.assertEqual(r["verbatim_sentences"], 1)
        self.assertEqual(r["sentences"], 3)

    def test_near_copy_verdict(self):
        text = "第一句话在这里。第二句话也在这里。第三句话还是在这里。"
        self.assertTrue(analyze(text, text)["verdict"].startswith("near-copy"))

    def test_duplicates(self):
        r = analyze("他笑了笑没有说话。他笑了笑没有说话。她转身离开了。")
        self.assertEqual(len(r["duplicate_sentences"]), 1)

    def test_longest_span(self):
        self.assertEqual(longest_common_span("abcde", "xbcdf"), 3)
        self.assertEqual(longest_common_span("中文测试文本", "这是中文测试啊"), 4)
        span_len, snippet = longest_common_span_detail("中文测试文本", "这是中文测试啊")
        self.assertEqual(span_len, 4)
        self.assertEqual(snippet, "中文测试")

    def test_sentences_skip_short(self):
        self.assertEqual(sentences("好。走吧，我们去吃饭。"), ["走吧，我们去吃饭。"])

    def test_sentences_keep_closing_quotes_and_ellipsis(self):
        self.assertEqual(
            sentences("“你疯了吗？”他冷冷地问。她没有回答。"),
            ["“你疯了吗？”", "他冷冷地问。", "她没有回答。"],
        )
        self.assertEqual(
            sentences("他沉默了……不知道说什么。"),
            ["他沉默了……", "不知道说什么。"],
        )

    def test_non_overlapping_ai_markers(self):
        r = analyze("他嘴角勾起一抹冷笑，眼中闪过寒光。")
        self.assertEqual(r["ai_markers"].get("嘴角勾起一抹"), 1)
        self.assertNotIn("嘴角勾起", r["ai_markers"])
        self.assertEqual(r["ai_markers"].get("眼中闪过"), 1)

    def test_read_text_auto_encodings(self):
        sample = "第一章 暴雨夜\n“你回来了？”\n"
        with tempfile.TemporaryDirectory() as tmp:
            for name, enc in [("bom.txt", "utf-8-sig"), ("gbk.txt", "gb18030"), ("u16.txt", "utf-16")]:
                p = Path(tmp) / name
                p.write_bytes(sample.replace("\n", "\r\n").encode(enc))
                self.assertEqual(read_text_auto(p), sample)

    def test_cli_gates_exit_codes(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "ch1.txt"
            p.write_text("他推开门走了进去。屋里很安静。她抬起头看着他。", encoding="utf-8")
            self.assertEqual(main([str(p), "--min-chars", "10"]), 0)
            self.assertEqual(main([str(p), "--min-chars", "500"]), 1)
            self.assertEqual(main([str(p), "--original", str(p), "--max-verbatim-rate", "0.2"]), 1)


if __name__ == "__main__":
    unittest.main()
