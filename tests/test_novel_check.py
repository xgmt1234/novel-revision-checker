import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
from novel_check import (
    analyze,
    check_intro_duplication,
    extract_key_numbers,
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

    def test_punctuation_swap_caught_as_near_copy(self):
        orig = "他推开门，缓缓走进屋里，看着桌上的信，久久没有说话。窗外雨下得很大。"
        rev = "他推开门——缓缓走进屋里；看着桌上的信，久久没有说话！窗外雨下得很大！"
        r = analyze(rev, orig)
        self.assertEqual(r["verbatim_sentences"], 0)
        self.assertEqual(r["near_verbatim_sentences"], 2)
        self.assertEqual(r["effective_copy_rate"], 1.0)
        self.assertTrue(r["verdict"].startswith("near-copy"))

    def test_fuzzy_near_copy_caught(self):
        orig = "林默把那张皱巴巴的欠条拍在柜台上，指节发白。"
        rev = "林默把那张皱巴巴的欠条拍在柜台上，指节泛白。"
        r = analyze(rev, orig, near_threshold=0.85)
        self.assertEqual(r["near_verbatim_sentences"], 1)
        self.assertEqual(r["near_verbatim_matches"][0]["kind"], "near_copy")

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

    def test_intro_body_duplication_explicit_and_auto(self):
        text = (
            "导语：\n"
            "暴雨砸在青石板上，陈屿攥着半张染血的当票站在当铺门口。\n"
            "---\n"
            "第一章 暴雨夜\n"
            "暴雨砸在青石板上，陈屿攥着半张染血的当票站在当铺门前。\n"
            "屋里的油灯晃了晃，老掌柜没抬头。\n"
        )
        hits = check_intro_duplication(text, threshold=0.85)
        self.assertEqual(len(hits), 1)
        self.assertGreaterEqual(hits[0]["similarity"], 0.85)

    def test_fidelity_numbers_and_names(self):
        orig = (
            "1998年冬夜，林默盯着账本上的三万两白银，沉声说道：“第七层机关我来开。”\n"
            "林默转身看向苏晴，苏晴点头说道：“带好青铜钥匙。”\n"
        )
        rev = (
            "那年冬夜，主角看着账本上的3万两银子，小声说机关由他来开。\n"
            "他回头看身旁的女子，女子没有作声。\n"
        )
        nums = extract_key_numbers(orig)
        self.assertIn("30000两", nums)
        r = analyze(rev, orig, keep_terms=["青铜钥匙"])
        # 30000两 is preserved via 3万两 equivalence; 1998年 and 第7层 are lost
        self.assertIn("1998年", r["lost_numbers"])
        self.assertIn("第七层", r["lost_numbers"])
        self.assertNotIn("三万两", r["lost_numbers"])
        self.assertEqual(r["lost_terms"], ["青铜钥匙"])
        self.assertIn("林默", r["suspected_lost_names"])
        self.assertLess(r["dialogue_ratio_delta"], 0)

    def test_hard_degeneration_and_formatting(self):
        bad = (
            "好的，以下是改写后的正文：\n"
            "**林默**推开门，前文提到的玉佩还在怀里。\n"
            "“你没听懂吗？\n"
            "一。\n二。\n三。\n四。\n五。\n"
            + "这是一句很长的凑字数句子没有停顿一直往下写。" * 20
            + "\n故事到这里才刚刚开始，没有犹豫，没有退缩，最后半截停在"
        )
        r = analyze(bad)
        codes = {b["code"] for b in r["blocking_issues"]}
        self.assertIn("chat_residue", codes)
        self.assertIn("markdown_leak", codes)
        self.assertIn("meta_discourse", codes)
        self.assertIn("unmatched_pair", codes)
        self.assertIn("abrupt_truncation", codes)
        warn_codes = {w["code"] for w in r["formatting_warnings"]}
        self.assertIn("brick_wall_paragraph", warn_codes)
        self.assertEqual(r["trailer_endings"].get("才刚刚开始"), 1)
        self.assertEqual(r["negation_parade"], 1)

    def test_burstiness_cv_difference(self):
        uniform = "他走过去打开了房门。她转过身看着他的脸。桌上的茶杯已经凉透。窗外的风声越来越大。"
        varied = "门开了。他靠在潮湿发霉的门框边，盯着地板上那一串一直延伸到楼梯拐角的泥脚印，半晌没动弹。风卷进屋。茶早就凉了。"
        r_uni = analyze(uniform)
        r_var = analyze(varied)
        self.assertLess(r_uni["sentence_len_cv"], r_var["sentence_len_cv"])

    def test_cli_gates_exit_codes(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "ch1.txt"
            p.write_text("好的，以下是改写后的正文：\n他推开门走了进去。屋里很安静。", encoding="utf-8")
            self.assertEqual(main([str(p), "--min-chars", "10"]), 0)
            self.assertEqual(main([str(p), "--min-chars", "500"]), 1)
            self.assertEqual(main([str(p), "--original", str(p), "--max-verbatim-rate", "0.2"]), 1)
            self.assertEqual(main([str(p), "--fail-on-blocking"]), 1)


if __name__ == "__main__":
    unittest.main()
