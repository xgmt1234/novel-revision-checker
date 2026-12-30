#!/usr/bin/env python3
"""novel-revision-checker 的独立验收样例。只对可信的本地项目副本运行。
从仓库根目录运行 python verify_revision_gate.py
也可在任意目录运行 python verify_revision_gate.py --repo /path/to/repo --wheel /path/to/package.whl
基础检查用 Python 3.9+ 标准库。可选网页算法检查用本机 Node.js。
提供 --wheel 才用 pip 离线安装该文件到临时目录。脚本不构建、不发布、不改仓库。
退出码 0 表示所执行检查均通过，1 表示存在未达标项，2 表示环境或适配器异常。
验收目标由评审者提出，未通过不等于违反项目原有承诺。
"""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


def launch(cmd, work, stdin=None):
    return subprocess.run([str(v) for v in cmd], cwd=work, input=stdin,
                          encoding="utf-8", errors="replace", capture_output=True,
                          timeout=35, check=False)


def run_suite(repo, wheel, work):
    counts = {"PASS": 0, "FAIL": 0, "SKIP": 0}

    def record(ok, name, info=""):
        status = "SKIP" if ok is None else ("PASS" if ok else "FAIL")
        counts[status] += 1
        print(f"[{status}] {name}  {info}")

    def draft(rel, text):
        path = work / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    py = [sys.executable, "-I", "-B", "-X", "utf8"]
    # 显式指定模块目录，避免误读当前目录或用户环境中的同名模块。
    adapter = ("import sys; sys.path.insert(0,sys.argv.pop(1)); "
               "import novel_check; sys.exit(novel_check.main())")

    def check(*args, root=repo, as_json=True):
        cmd = py + ["-c", adapter, root, *args, "--no-config"]
        p = launch(cmd + (["--json"] if as_json else []), work)
        if p.returncode not in (0, 1, 2):
            raise RuntimeError(p.stderr[-500:] or f"unexpected exit {p.returncode}")
        if "Traceback (most recent call last)" in p.stderr:
            return p.returncode, {}, "Traceback " + p.stderr.strip().splitlines()[-1]
        return p.returncode, (json.loads(p.stdout) if as_json and p.stdout.strip() else {}), p.stderr.strip()

    def report(*args):
        code, data, msg = check(*args)
        if code or not data:
            raise RuntimeError(msg or "预期正常返回单稿 JSON，请检查接口。")
        return data

    def hints(data):
        return any(h.get("term") == "扫码关注" and h.get("line") == 1
                   for h in data.get("review_hints", []))

    original = "外婆从床底下摸出一本旧存折，叫我赶紧藏好。"
    o = draft("old/第01章.txt", original)
    r = draft("new/第02章.txt", original)
    e = draft("empty.txt", "")
    strict = ["--max-verbatim-rate", "0.2", "--fail-on-blocking"]
    code, data, msg = check(r, "--original", o, *strict)
    record(code == 1 and data.get("effective_copy_rate") == 1, "A1 同文对照应拦截", f"exit={code}")
    code, data, msg = check(r.parent, "--original-dir", o.parent, *strict)
    passed = data.get("summary", {}).get("passed")
    record(code != 0 and passed in (0, None) and "Traceback" not in msg,
           "A2 要求比对时，缺配章节不能算通过", f"exit={code}, passed={passed}")
    code, data, msg = check(e, "--original", o, *strict)
    record(code != 0 and "Traceback" not in msg and "rewrite" not in str(data.get("verdict", "")),
           "A3 空改稿不能被评为改写成功", f"exit={code}, verdict={data.get('verdict')}")
    code, data, msg = check(r, "--original", e, *strict, as_json=False)
    record(code != 0 and "Traceback" not in msg, "A4 空原稿应友好报错，文本模式不能崩溃",
           f"exit={code}, {msg[:95]}")
    code, data, msg = check(draft("talk.txt", "“好的，妈，我明天就回家。”我挂断了电话。"),
                            "--fail-on-blocking")
    record(code == 0 and not data.get("blocking_issues"), "B1 日常对白不应被硬拦截", f"exit={code}")
    code, data, msg = check(draft("leak.txt", "好的，以下是改写后的正文：\n外婆回来了。"),
                            "--fail-on-blocking")
    record(code == 1 and any(b.get("code") == "chat_residue" for b in data.get("blocking_issues", [])),
           "B2 真正的交付说明仍应被拦截", f"exit={code}")
    for label, before, after, lost in [
        ("C1 年份等值", "一九九八年", "1998年", False),
        ("C2 年份改变", "一九九八年", "二零零八年", True),
        ("C3 金额等值", "三万两", "3万两", False),
        ("C4 年份含〇", "二〇〇八年", "2008年", False),
    ]:
        src = draft("a.txt", before + "。")
        dst = draft("b.txt", after + "。")
        missing = report(dst, "--original", src)["lost_numbers"]
        record(bool(missing) == lost, label, f"{before} → {after}, lost_numbers={missing}")

    lead = draft("lead.txt", "导语\n我把离婚协议递给了他。\n正文\n我把离婚协议递给了他。")
    pairs = [(it["intro_line"], it["body_line"]) for it in report(lead)["intro_body_duplicates"]]
    record((2, 4) in pairs, "D1 导语重复应显示行号", str(pairs))
    ad = draft("ad.txt", "扫码关注。")
    record(hints(report(ad, "--builtin-wordlist")), "D2 源码内置词表命中")
    if wheel:
        site = work / "installed"
        p = launch(py + ["-m", "pip", "--disable-pip-version-check", "install", "--no-index",
                         "--no-deps", "--target", site, wheel], work)
        if p.returncode:
            raise RuntimeError("wheel 离线安装异常 " + p.stderr[-350:])
        code, data, msg = check(ad, "--builtin-wordlist", root=site)
        record(code == 0 and hints(data), "D3 wheel 离线安装后仍须命中", f"exit={code}, hits={data.get('review_hints')}")
    else:
        record(None, "D3 未指定 --wheel，未核验打包产物")

    node = shutil.which("node")
    if node:
        # 只取 v0.5.0 单页的算法段。若网页重构，应同步更新测试适配器。
        js = r"""
const vm = require('node:vm');
const [html, cases] = JSON.parse(require('node:fs').readFileSync(0, 'utf8'));
const src = html.split('<script>')[1].split('</script>')[0];
const cut = src.indexOf('bindFile("origFile"');
if (cut < 0) throw Error('找不到 v0.5.0 的脚本边界');
const out = vm.runInNewContext(src.slice(0,cut) +
  '\ncases.map(([o,r]) => {const t=analyzeWeb(r,o,0.85,[]); return [t.effRate, t.ngramRate];})',
  {cases}, {timeout:10000});
console.log(JSON.stringify(out));"""
        def sample(name):
            return (repo / "examples" / ("ch01_" + name + ".txt")).read_text(encoding="utf-8")
        tests = [
            ("E1 合句", "“我去接她。”\n“你别等我。”", "“我去接她，你别等我。”"),
            ("E2 仓库反例", sample("original"), sample("fake_revision")),
            ("E3 仓库正例", sample("original"), sample("good_revision")),
        ]
        web = (repo / "docs/index.html").read_text(encoding="utf-8")
        p = launch([node, "-e", js], work, json.dumps([web, [v[1:] for v in tests]]))
        if p.returncode:
            raise RuntimeError("网页算法适配器异常 " + p.stderr[-400:])
        scores = json.loads(p.stdout)
        if len(scores) != len(tests):
            raise ValueError("网页返回的样例数不符")
        for (label, before, after), web_pair in zip(tests, scores):
            data = report(draft("r.txt", after), "--original", draft("o.txt", before))
            cli_pair = [data["effective_copy_rate"], data["ngram_copy_rate"]]
            same = web_pair == cli_pair and (not label.startswith("E1") or cli_pair == [1, 1])
            record(same, label + " 两端应一致", f"[综合,6-gram] CLI={cli_pair} Web={web_pair}")
    else:
        for i in (1, 2, 3):
            record(None, f"E{i} 未找到本机 Node.js，跳过网页算法检查")
    print("  ".join(f"{key}={value}" for key, value in counts.items()))
    return 1 if counts["FAIL"] else 0


def main():
    for stream in (sys.stdout, sys.stderr):
        reconf = getattr(stream, "reconfigure", None)
        if reconf:
            try:
                reconf(encoding="utf-8", errors="replace")
            except Exception:
                pass
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--repo", type=Path, default=Path.cwd(), help="可信的项目源码目录")
    cli.add_argument("--wheel", type=Path, help="可选，本地构建的 .whl 文件")
    opts = cli.parse_args()
    if not (opts.repo / "novel_check.py").is_file():
        cli.error("请通过 --repo 指向包含 novel_check.py 的仓库目录")
    if opts.wheel and (not opts.wheel.is_file() or opts.wheel.suffix != ".whl"):
        cli.error("--wheel 需要一个存在的 .whl 文件")
    try:
        with tempfile.TemporaryDirectory(prefix="revision-qa-") as tmp:
            return run_suite(opts.repo.resolve(), opts.wheel.resolve() if opts.wheel else None, Path(tmp))
    except (OSError, RuntimeError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as exc:
        print(f"检查未完成，请核对运行环境与接口。{exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
