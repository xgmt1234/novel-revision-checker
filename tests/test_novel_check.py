import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
from novel_check import analyze, longest_common_span, sentences


def test_verbatim_rate():
    orig = "他推开门走了进去。屋里很安静。她抬起头看着他。"
    rev = "他推开门走了进去。屋里静得能听见呼吸。她抬眼，望向他。"
    r = analyze(rev, orig)
    assert r["verbatim_sentences"] == 1
    assert r["sentences"] == 3


def test_near_copy_verdict():
    text = "第一句话在这里。第二句话也在这里。第三句话还是在这里。"
    assert analyze(text, text)["verdict"].startswith("near-copy")


def test_duplicates():
    r = analyze("他笑了笑没有说话。他笑了笑没有说话。她转身离开了。")
    assert len(r["duplicate_sentences"]) == 1


def test_longest_span():
    assert longest_common_span("abcde", "xbcdf") == 3
    assert longest_common_span("中文测试文本", "这是中文测试啊") == 4


def test_sentences_skip_short():
    assert sentences("好。走吧，我们去吃饭。") == ["走吧，我们去吃饭。"]
