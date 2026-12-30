import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
from novel_check import (
    DEFAULT_WORDLIST,
    _parse_toml_fallback,
    analyze,
    check_intro_duplication,
    extract_key_numbers,
    load_config,
    load_wordlist,
    longest_common_span,
    longest_common_span_detail,
    main,
    pair_original_file,
    read_text_auto,
    sentences,
)


def _run_cli(argv):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = main(argv)
    return code, out.getvalue(), err.getvalue()


class TestNovelCheckCore(unittest.TestCase):
    def test_spoken_reply_vs_editor_note(self):
        for line in ("“好的，妈，我明天就回家。”", "如果你需要，我可以帮你搬家。"):
            self.assertFalse(analyze(line)["blocking_issues"])
        self.assertEqual(analyze("好的，以下是改写后的正文：")["blocking_issues"][0]["code"], "chat_residue")

    def test_year_forms(self):
        self.assertIn("1998年", extract_key_numbers("一九九八年"))
        self.assertIn("2008年", extract_key_numbers("二〇〇八年"))
        self.assertIn("302室", extract_key_numbers("三〇二室"))
        self.assertEqual(analyze("二零零八年。", "一九九八年。")["lost_numbers"], ["一九九八年"])

    def test_missing_or_ambiguous_original_is_not_passed(self):
        with tempfile.TemporaryDirectory() as tmp:
            old = Path(tmp) / "old"
            new = Path(tmp) / "new"
            old.mkdir()
            new.mkdir()
            (new / "ch02.txt").write_text("他在门边等着。", encoding="utf-8")
            code, out, _ = _run_cli([str(new), "--original-dir", str(old), "--no-config", "--json"])
            self.assertEqual(code, 1)
            self.assertEqual(json.loads(out)["summary"]["passed"], 0)
            # Ambiguous same-chapter candidates in orig_dir must also fail
            (old / "第02章_甲.txt").write_text("他在门边等着。", encoding="utf-8")
            (old / "第02章_乙.txt").write_text("他在门边等着。", encoding="utf-8")
            code2, out2, _ = _run_cli([str(new), "--original-dir", str(old), "--no-config", "--json"])
            self.assertEqual(code2, 1)
            p2 = json.loads(out2)
            self.assertEqual(p2["summary"]["passed"], 0)
            self.assertIn("候选", p2["chapters"][0]["gate_failures"][0])

    def test_empty_input_cli_modes(self):
        with tempfile.TemporaryDirectory() as tmp:
            draft, empty = Path(tmp) / "a.txt", Path(tmp) / "empty.txt"
            draft.write_text("他在门外等她。", encoding="utf-8")
            empty.write_text("", encoding="utf-8")
            for a, b in ((draft, empty), (empty, draft)):
                code, out, _ = _run_cli([str(a), "--original", str(b), "--no-config"])
                self.assertEqual(code, 1)
                self.assertNotIn("thorough rewrite", out)
            code_single, _, _ = _run_cli([str(empty), "--no-config"])
            self.assertEqual(code_single, 1)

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

    def test_sentence_merge_caught_by_ngram_coverage(self):
        orig = "屋里只亮着一盏黄灯泡。周伯坐在高柜后头翻账本，老花镜滑到鼻尖上。"
        rev = "屋里只亮着一盏黄灯泡；老人坐在高柜后头翻账本，老花镜滑到鼻尖上！"
        r = analyze(rev, orig)
        self.assertGreaterEqual(r["ngram_copy_rate"], 0.8)
        self.assertGreaterEqual(r["effective_copy_rate"], 0.8)
        self.assertTrue(r["verdict"].startswith("near-copy"))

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

    def test_intro_body_duplication(self):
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
        self.assertLess(analyze(uniform)["sentence_len_cv"], analyze(varied)["sentence_len_cv"])

    def test_wordlist_builtin_and_custom_txt(self):
        self.assertTrue(DEFAULT_WORDLIST.is_file())
        wl = load_wordlist(DEFAULT_WORDLIST)
        r = analyze("第一章 全网最火的转运符必灵，快加微信领取。", wordlist=wl)
        cats = {h["category"] for h in r["review_hints"]}
        self.assertIn("标题党诱导词", cats)
        self.assertIn("站外导流/无关信息", cats)
        self.assertIn("封建迷信/伪科学宣扬提示", cats)

        with tempfile.TemporaryDirectory() as tmp:
            txt_wl = Path(tmp) / "custom.txt"
            txt_wl.write_text("# comment\n测试类:禁用短语\n裸词提示\n", encoding="utf-8")
            custom = load_wordlist(txt_wl)
            r2 = analyze("这里出现了禁用短语和裸词提示。", wordlist=custom)
            self.assertEqual(len(r2["review_hints"]), 2)

    def test_style_reference_comparison(self):
        ref = "门开了。“谁？”他压低声音。风卷着雨水灌进窄巷，墙角的灯笼晃了两下灭了。她没答话。"
        rev = "他缓缓推开门，微微皱起眉头。他顿时觉得空气仿佛凝固。他深吸一口气看着外面。他心中一震愣在原地。"
        r = analyze(rev, style_ref=ref)
        sc = r["style_comparison"]
        self.assertGreater(sc["metrics"]["ai_marker_density_per_1k"]["delta"], 0)
        self.assertLess(sc["metrics"]["dialogue_ratio"]["delta"], 0)
        self.assertTrue(len(sc["notes"]) >= 1)

    def test_toml_fallback_and_load_config(self):
        sample_toml = (
            '# project defaults\n'
            'min_chars = 2200\n'
            'max_verbatim_rate = 0.2\n'
            'fail_on_blocking = true\n'
            'keep_terms = ["林默", "苏晴"]\n'
            'extra_ai_markers = [\n  "深邃的眼眸",\n  "嘴角微扬"\n]\n'
        )
        parsed = _parse_toml_fallback(sample_toml)
        self.assertEqual(parsed["min_chars"], 2200)
        self.assertEqual(parsed["max_verbatim_rate"], 0.2)
        self.assertTrue(parsed["fail_on_blocking"])
        self.assertEqual(parsed["keep_terms"], ["林默", "苏晴"])
        self.assertEqual(parsed["extra_ai_markers"], ["深邃的眼眸", "嘴角微扬"])

        with tempfile.TemporaryDirectory() as tmp:
            cfg = Path(tmp) / ".novel-check.toml"
            cfg.write_text(sample_toml, encoding="utf-8")
            loaded = load_config(cfg)
            self.assertEqual(loaded["min_chars"], 2200)
            self.assertEqual(loaded["keep_terms"], ["林默", "苏晴"])

    def test_batch_directory_pairing_and_html_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            orig_dir = Path(tmp) / "orig"
            rev_dir = Path(tmp) / "rev"
            orig_dir.mkdir()
            rev_dir.mkdir()
            (orig_dir / "第1章.txt").write_text("他推开门走进屋里。桌上放着一封旧信。窗外暴雨倾盆。", encoding="utf-8")
            (orig_dir / "第2章.txt").write_text("天亮之后集市热闹起来。茶馆里坐满商客。老板擦着柜台。", encoding="utf-8")
            # Chapter 1 is near-copy; Chapter 2 is genuinely rewritten (and paired via chapter number!)
            (rev_dir / "ch01_改稿.txt").write_text("他推开门走进屋里！桌上放着一封旧信；窗外暴雨倾盆。", encoding="utf-8")
            (rev_dir / "ch02_改稿.txt").write_text("晨雾散尽，街口早点摊冒起白烟。挑担货郎排到桥头，老周拎着抹布把榆木柜台擦得发亮。", encoding="utf-8")
            self.assertEqual(pair_original_file(rev_dir / "ch01_改稿.txt", orig_dir), orig_dir / "第1章.txt")
            self.assertEqual(pair_original_file(rev_dir / "ch02_改稿.txt", orig_dir), orig_dir / "第2章.txt")

            html_out = Path(tmp) / "batch_report.html"
            code, out, _ = _run_cli([
                str(rev_dir), "--original-dir", str(orig_dir),
                "--max-verbatim-rate", "0.3", "--json", "--html", str(html_out), "--no-config",
            ])
            self.assertEqual(code, 1)
            payload = json.loads(out)
            self.assertEqual(payload["summary"]["chapters"], 2)
            self.assertEqual(payload["summary"]["passed"], 1)
            self.assertEqual(payload["summary"]["failed"], 1)
            html_text = html_out.read_text(encoding="utf-8")
            self.assertIn("novel-revision-checker 改稿核查报告", html_text)
            self.assertIn("hl-near", html_text)

    def test_cli_gates_and_config_override(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "ch1.txt"
            p.write_text("好的，以下是改写后的正文：\n他缓缓推开门，微微点头，眼中闪过寒光。", encoding="utf-8")
            cfg = Path(tmp) / "cfg.toml"
            cfg.write_text("min_chars = 500\nfail_on_blocking = true\n", encoding="utf-8")
            code1, _, _ = _run_cli([str(p), "--config", str(cfg)])
            self.assertEqual(code1, 1)
            # CLI --min-chars overrides config min_chars; still fails on fail_on_blocking
            code2, _, err2 = _run_cli([str(p), "--config", str(cfg), "--min-chars", "10"])
            self.assertEqual(code2, 1)
            self.assertIn("硬退化阻断", err2)
            code3, _, _ = _run_cli([str(p), "--no-config", "--min-chars", "10", "--max-ai-density", "5.0"])
            self.assertEqual(code3, 1)

    def test_empty_input_and_html_escaping(self):
        r = analyze("   \n\n  ")
        self.assertEqual(r["chars_excl_whitespace"], 0)
        self.assertEqual(r["sentences"], 0)
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "xss.txt"
            html_out = Path(tmp) / "out.html"
            p.write_text("<script>alert(1)</script>他缓缓推开门，眼神冰冷。", encoding="utf-8")
            code, _, _ = _run_cli([str(p), "--html", str(html_out), "--no-config"])
            self.assertEqual(code, 0)
            rendered = html_out.read_text(encoding="utf-8")
            self.assertNotIn("<script>alert(1)</script>", rendered)
            self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", rendered)

    def test_task_modes_and_proofread_relaxes_config_verbatim_gate(self):
        orig = "一九九八年冬夜，陈屿把旧账本锁进抽屉。窗外的雨一直下到天亮。"
        r_plain = analyze(orig, orig)
        self.assertNotIn("task_guidance", r_plain)
        self.assertEqual(r_plain["display_verdict"], "字面重合 ≥ 50%")

        r_proof = analyze(orig, orig, task="proofread")
        self.assertEqual(r_proof["task_guidance"]["label"], "校对")
        self.assertIn("高重合属正常", r_proof["display_verdict"])

        r_polish = analyze(orig, orig, task="polish")
        self.assertEqual(r_polish["task_guidance"]["label"], "润色")

        with tempfile.TemporaryDirectory() as tmp:
            o_path = Path(tmp) / "orig.txt"
            r_path = Path(tmp) / "rev.txt"
            cfg = Path(tmp) / ".novel-check.toml"
            o_path.write_text(orig, encoding="utf-8")
            r_path.write_text(orig, encoding="utf-8")
            cfg.write_text("max_verbatim_rate = 0.2\nfail_on_blocking = true\n", encoding="utf-8")

            # Proofread mode ignores config-only max_verbatim_rate so high-overlap proofreading passes
            code_p, out_p, _ = _run_cli([str(r_path), "--original", str(o_path), "--config", str(cfg), "--task", "proofread"])
            self.assertEqual(code_p, 0)
            self.assertIn("任务视角 [校对]", out_p)
            self.assertNotIn("not a real revision", out_p)

            # Rewrite mode enforces config max_verbatim_rate on the exact same high-overlap draft
            code_rw, out_rw, _ = _run_cli([str(r_path), "--original", str(o_path), "--config", str(cfg), "--task", "rewrite"])
            self.assertEqual(code_rw, 1)
            self.assertIn("高重合沿用", out_rw)

            # Explicit CLI --max-verbatim-rate is still respected even in proofread mode
            code_explicit, _, _ = _run_cli([
                str(r_path), "--original", str(o_path), "--config", str(cfg),
                "--task", "proofread", "--max-verbatim-rate", "0.2",
            ])
            self.assertEqual(code_explicit, 1)

    def test_fact_review_pairs_role_swap_negation_and_unlocated(self):
        # 1. Direct verb role swap ("谁借给谁")
        r_swap = analyze("周伯借给陈屿三万元。", "陈屿借给周伯三万元。")
        kinds_swap = [p["kind"] for p in r_swap["fact_review_pairs"]]
        self.assertIn("role_order_swap", kinds_swap)
        pair0 = next(p for p in r_swap["fact_review_pairs"] if p["kind"] == "role_order_swap")
        self.assertEqual((pair0["orig_line"], pair0["rev_line"], pair0["status"]), (1, 1, "paired"))

        # 2. Ba-construction role swap ("谁把欠条递给谁")
        r_ba = analyze("周伯把欠条递给林默。", "林默把欠条递给周伯。")
        self.assertIn("role_order_swap", [p["kind"] for p in r_ba["fact_review_pairs"]])

        # 3. Negation polarity flip ("没签变签了")
        r_neg = analyze("陈屿在转让书上签了字。", "陈屿没在转让书上签字。")
        self.assertIn("negation_flip", [p["kind"] for p in r_neg["fact_review_pairs"]])

        # 4. Benign compounds and subject-pause commas must NOT false-trigger negation_flip
        r_benign = analyze(
            "陈屿盯着账本，轻轻叹了口气，离开了众人，走向以后的路。",
            "陈屿看着账本，不禁叹了口气，告别了别人，走向未来的路。",
        )
        self.assertNotIn("negation_flip", [p["kind"] for p in r_benign["fact_review_pairs"]])
        r_comma_pause = analyze(
            "周伯把声音压成一条线，“账册早让当年的火吞干净了，第七层暗格的铜钥匙，早就不在永安当铺。”",
            "周伯压低声音，“那份旧账早就封存了，第七层暗格的铜钥匙也不在我手里。”",
        )
        self.assertNotIn("negation_flip", [p["kind"] for p in r_comma_pause["fact_review_pairs"]])
        r_multi_clause_flip = analyze(
            "临别时，陈屿在店铺转让书上签了字，随后独自推门走进风雪里。",
            "临走前，陈屿没在店铺转让书上签字，只把铜钥匙留给苏晴保管。",
        )
        self.assertIn("negation_flip", [p["kind"] for p in r_multi_clause_flip["fact_review_pairs"]])

        # 5. Altered year paired + completely deleted sentence marked as unlocated ("待定位")
        orig_multi = "一九九八年冬夜，陈屿站在当铺门口。\n独孤剑把九万八千两银票藏进暗格。"
        rev_multi = "二零零八年冬夜，陈屿站在当铺门口。\n天亮后码头上满是挑担货郎。"
        r_multi = analyze(rev_multi, orig_multi, keep_terms=["独孤剑"])
        by_line = {(p["kind"], p["orig_line"]): p for p in r_multi["fact_review_pairs"]}
        self.assertEqual(by_line[("number_change", 1)]["rev_line"], 1)
        self.assertEqual(by_line[("entity_missing", 2)]["status"], "unlocated")
        self.assertIsNone(by_line[("entity_missing", 2)]["rev_line"])

        with tempfile.TemporaryDirectory() as tmp:
            o_p, r_p, h_p = Path(tmp) / "o.txt", Path(tmp) / "r.txt", Path(tmp) / "rep.html"
            o_p.write_text(orig_multi, encoding="utf-8")
            r_p.write_text(rev_multi, encoding="utf-8")
            code, out, _ = _run_cli([str(r_p), "--original", str(o_p), "--keep-terms", "独孤剑", "--html", str(h_p), "--no-config"])
            self.assertEqual(code, 0)
            self.assertIn("改稿待定位", out)
            html_txt = h_p.read_text(encoding="utf-8")
            self.assertIn("关键事实与变更并排复核", html_txt)
            self.assertIn("待定位", html_txt)

    def test_feedback_summary_zero_manuscript_leakage(self):
        with tempfile.TemporaryDirectory() as tmp:
            secret_dir = Path(tmp) / "绝密书名目录"
            secret_dir.mkdir()
            orig_p = secret_dir / "绝密原稿_第99章.txt"
            rev_p = secret_dir / "绝密改稿_第99章.txt"
            wl_p = secret_dir / "私密词表.txt"
            orig_p.write_text("青龙山庄绝密剧情里，独孤求败特制名没签下98765两银票。", encoding="utf-8")
            rev_p.write_text("青龙山庄绝密剧情里，独孤求败特制名签下了88888两银票，内部暗语扫码。", encoding="utf-8")
            wl_p.write_text("私密分类:内部暗语扫码\n", encoding="utf-8")

            code, out, err = _run_cli([
                str(rev_p), "--original", str(orig_p), "--wordlist", str(wl_p),
                "--keep-terms", "独孤求败特制名", "--task", "rewrite",
                "--max-verbatim-rate", "0.2", "--feedback-summary", "--no-config",
            ])
            self.assertEqual(code, 1)
            self.assertIn("[novel-revision-checker 脱敏反馈摘要]", out)
            self.assertIn("gates=[max_verbatim_rate]", out)
            self.assertIn("wordlist_hits=1(L1)", out)
            combined = out + "\n" + err
            for canary in (
                "绝密书名目录", "绝密原稿", "绝密改稿", "第99章",
                "青龙山庄", "独孤求败特制名", "98765", "88888",
                "私密分类", "内部暗语扫码",
            ):
                self.assertNotIn(canary, combined)

    def test_missing_builtin_wordlist_errors_cleanly(self):
        import novel_check
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "ch.txt"
            p.write_text("他在门边等着。", encoding="utf-8")
            orig_wl = novel_check.DEFAULT_WORDLIST
            try:
                novel_check.DEFAULT_WORDLIST = Path(tmp) / "nonexistent_wordlist.json"
                code, _, err = _run_cli([str(p), "--builtin-wordlist", "--no-config"])
                self.assertEqual(code, 2)
                self.assertIn("内置词表缺失", err)
            finally:
                novel_check.DEFAULT_WORDLIST = orig_wl

    def test_web_js_engine_parity_and_capabilities(self):
        import shutil
        import subprocess
        node = shutil.which("node")
        if not node:
            self.skipTest("Node.js not available")
        repo = Path(__file__).parent.parent
        html_path = repo / "docs" / "index.html"
        js = r"""
const fs = require("node:fs"), vm = require("node:vm"), assert = require("node:assert");
const html = fs.readFileSync(process.argv[1], "utf8");
const src = html.split("<script>")[1].split("</script>")[0];
const cut = src.indexOf('bindFile("origFile"');
assert(cut > 0, "missing bindFile boundary");
vm.runInNewContext(src.slice(0, cut) + `
  const rFact = analyzeWeb(DEMO_FACT_REV, DEMO_FACT_ORIG, 0.85, ["陈屿","周伯","苏晴"], { task: "polish" });
  const kinds = rFact.factReviewPairs.map(p => p.kind);
  for (const k of ["number_change", "role_order_swap", "negation_flip", "entity_missing"]) {
    assert(kinds.includes(k), "missing " + k);
  }
  const rProof = analyzeWeb(DEMO_ORIG, DEMO_ORIG, 0.85, [], { task: "proofread" });
  assert(rProof.verdict.includes("高重合属正常"));
  const rSec = analyzeWeb("青龙山庄里独孤求败特制名签了88888两。", "青龙山庄里独孤求败特制名没签98765两。", 0.85, ["独孤求败特制名"], { task: "rewrite" });
  const fb = buildFeedbackSummaryWeb(rSec);
  for (const c of ["青龙山庄", "独孤求败特制名", "88888", "98765"]) {
    assert(!fb.includes(c), "leaked " + c);
  }
`, { assert });
"""
        proc = subprocess.run([node, "-e", js, str(html_path)], capture_output=True, text=True, check=False)
        self.assertEqual(proc.returncode, 0, proc.stderr)


if __name__ == "__main__":
    unittest.main()
