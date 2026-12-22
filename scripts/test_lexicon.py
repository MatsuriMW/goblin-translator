#!/usr/bin/env python3
"""Unit tests for lexicon.py (stdlib unittest, isolated temp directories)."""

from __future__ import annotations

import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import lexicon  # noqa: E402


def run_cli(*args: str) -> tuple[int, str, str]:
    stdout = io.StringIO()
    stderr = io.StringIO()
    with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
        code = lexicon.main(list(args))
    return code, stdout.getvalue(), stderr.getvalue()


def write_domain_file(path: Path, row_count: int = 10, term_override: str = "术语A") -> None:
    lines = [
        "# 测试领域 逆向体感词典",
        "",
        "| 哥布林语 / 模糊体感 | 背后可能的精准维度与术语 | 区分锚点 | 落地说法 |",
        "| --- | --- | --- | --- |",
    ]
    for i in range(row_count):
        lines.append(f"| 原话{i} | {term_override} | 区分{i} | 给人：说法{i}。 |")
    with path.open("w", encoding="utf-8", newline="\n") as fh:
        fh.write("\n".join(lines) + "\n")


def write_personal_file(path: Path) -> None:
    content = (
        "# 个人表达盲区词典\n\n"
        "| 日期 | 领域 | 我的哥布林语 / 原话 | 精准术语 | 区分锚点 / 适用场景 |\n"
        "| --- | --- | --- | --- | --- |\n"
    )
    with path.open("w", encoding="utf-8", newline="\n") as fh:
        fh.write(content)


class TestLexicon(unittest.TestCase):
    def test_real_references_check_passes(self) -> None:
        code, out, err = run_cli("check")
        self.assertEqual(code, 0, msg=f"stdout={out}\nstderr={err}")
        self.assertIn("OK", out)

    def test_check_fails_on_missing_or_short_domain_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            refs = Path(tmp)
            write_personal_file(refs / lexicon.PERSONAL_LEXICON)
            # Only populate 7 files and make one have < 10 rows.
            for idx, filename in enumerate(lexicon.EXPECTED_DOMAINS[:-1]):
                write_domain_file(refs / filename, row_count=5 if idx == 0 else 10)
            code, _out, err = run_cli("--refs-dir", str(refs), "check")
            self.assertEqual(code, 1)
            self.assertIn(f"MISSING {lexicon.EXPECTED_DOMAINS[-1]}", err)
            self.assertIn("only 5 table row(s)", err)

    def test_check_fails_on_banned_buzzword_in_term_column(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            refs = Path(tmp)
            write_personal_file(refs / lexicon.PERSONAL_LEXICON)
            for idx, filename in enumerate(lexicon.EXPECTED_DOMAINS):
                term = "业务赋能" if idx == 0 else "清晰术语"
                write_domain_file(refs / filename, row_count=10, term_override=term)
            code, _out, err = run_cli("--refs-dir", str(refs), "check")
            self.assertEqual(code, 1)
            self.assertIn("banned buzzword '赋能'", err)

    def test_search_cross_domain_and_domain_filter(self) -> None:
        code, out, err = run_cli("search", "发闷")
        self.assertEqual(code, 0, msg=err)
        self.assertIn("ui-visual-design.md", out)
        self.assertIn("audio-sound-mix.md", out)

        code2, out2, err2 = run_cli("search", "发闷", "--domain", "audio-sound-mix")
        self.assertEqual(code2, 0, msg=err2)
        self.assertIn("audio-sound-mix.md", out2)
        self.assertNotIn("ui-visual-design.md", out2)

    def test_append_escapes_pipes_deduplicates_and_blocks_buzzwords(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            refs = Path(tmp)
            personal = refs / lexicon.PERSONAL_LEXICON
            write_personal_file(personal)

            code, out, err = run_cli(
                "--refs-dir",
                str(refs),
                "append",
                "--goblin",
                "这东西 | 太晃眼",
                "--term",
                "过冲阻尼 (Overshoot)",
                "--domain",
                "ui-visual-design",
                "--note",
                "动效落位弹性过头",
                "--date",
                "2026-12-23",
            )
            self.assertEqual(code, 0, msg=err)
            self.assertIn("Appended", out)
            content = personal.read_text(encoding="utf-8")
            self.assertIn(r"这东西 \| 太晃眼", content)

            # Verify valid 5-column row after pipe escaping.
            rows = lexicon.iter_table_data_rows(personal)
            self.assertEqual(len(rows), 1)
            self.assertEqual(len(rows[0][2]), 5)

            # Duplicate entry must be rejected.
            dup_code, _dup_out, dup_err = run_cli(
                "--refs-dir",
                str(refs),
                "append",
                "--goblin",
                "这东西 | 太晃眼",
                "--term",
                "过冲阻尼 (Overshoot)",
                "--domain",
                "ui-visual-design",
                "--note",
                "重复",
            )
            self.assertEqual(dup_code, 1)
            self.assertIn("duplicate", dup_err)

            # Banned buzzword in --term must be rejected.
            bad_code, _bad_out, bad_err = run_cli(
                "--refs-dir",
                str(refs),
                "append",
                "--goblin",
                "要有个发力点",
                "--term",
                "核心抓手",
                "--domain",
                "product-workflow",
            )
            self.assertEqual(bad_code, 1)
            self.assertIn("抓手", bad_err)

    def test_colloquial_variant_retrieval(self) -> None:
        expectations = [
            ("太拖", "video-motion-editing.md"),
            ("心里虚", "software-architecture.md"),
            ("不高级", "ui-visual-design.md"),
            ("看着别扭", "ui-visual-design.md"),
            ("看着别扭", "photography-lighting-prompt.md"),
            ("看着别扭", "communication-cognition-decision.md"),
            ("老漏步骤", "product-workflow.md"),
            ("一眼AI假", "photography-lighting-prompt.md"),
            ("总感觉哪不对劲", "writing-narrative-logic.md"),
            ("听着扎耳", "audio-sound-mix.md"),
            ("聊长了变笨", "ai-agent-engineering.md"),
            ("越改越烂", "ai-agent-engineering.md"),
            ("顺手全改了", "ai-agent-engineering.md"),
            ("老顺着夸我", "ai-agent-engineering.md"),
        ]
        for query, expected_file in expectations:
            code, out, err = run_cli("search", query)
            self.assertEqual(code, 0, msg=f"query={query} err={err}")
            self.assertIn(expected_file, out, msg=f"query={query} missing {expected_file}: {out}")

    def test_cross_domain_and_negative_precision(self) -> None:
        code, out, err = run_cli("search", "太散")
        self.assertEqual(code, 0, msg=err)
        for domain_file in (
            "ui-visual-design.md",
            "writing-narrative-logic.md",
            "photography-lighting-prompt.md",
        ):
            self.assertIn(domain_file, out, msg=f"太散 missing {domain_file}: {out}")

        for neg in ("量子力学隧穿效应", "红烧肉太咸了", "房贷等额本息"):
            ncode, nout, nerr = run_cli("search", neg)
            self.assertEqual(ncode, 0, msg=nerr)
            self.assertEqual(nout.strip(), "No matches found.", msg=f"false positive for {neg}: {nout}")

    def test_search_limit_and_json(self) -> None:
        code, out, err = run_cli("search", "别扭", "--limit", "2", "--json")
        self.assertEqual(code, 0, msg=err)
        items = json.loads(out)
        self.assertEqual(len(items), 2)
        self.assertIn("tier", items[0])
        self.assertIn("score", items[0])
        self.assertIn("file", items[0])

    def test_personal_lexicon_stem_fuzzy_and_priority(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            refs = Path(tmp)
            personal = refs / lexicon.PERSONAL_LEXICON
            write_personal_file(personal)
            ui_file = refs / "ui-visual-design.md"
            lines = [
                "# UI 逆向词典",
                "",
                "| 哥布林语 / 模糊体感 | 背后可能的精准维度与术语 | 区分锚点 | 落地说法 |",
                "| --- | --- | --- | --- |",
                "| 动起来很僵 / 晃眼 | 缓动生硬（Linear Easing） | 匀速直线启停 | 改用 ease-out |",
            ]
            with ui_file.open("w", encoding="utf-8", newline="\n") as fh:
                fh.write("\n".join(lines) + "\n")

            app_code, _app_out, app_err = run_cli(
                "--refs-dir",
                str(refs),
                "append",
                "--goblin",
                "这东西太晃眼",
                "--term",
                "阻尼过冲 (Overshoot)",
                "--domain",
                "ui-visual-design",
                "--note",
                "个人常用表述",
                "--date",
                "2026-12-23",
            )
            self.assertEqual(app_code, 0, msg=app_err)

            for query in ("晃眼", "有点晃眼"):
                scode, sout, serr = run_cli("--refs-dir", str(refs), "search", query, "--json")
                self.assertEqual(scode, 0, msg=serr)
                hits = json.loads(sout)
                self.assertGreaterEqual(len(hits), 2, msg=f"query={query} hits={hits}")
                self.assertEqual(hits[0]["file"], lexicon.PERSONAL_LEXICON)
                self.assertGreater(hits[0]["score"], hits[1]["score"])

    def test_buzzword_granularity_blocked_but_film_grain_allowed(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            refs = Path(tmp)
            write_personal_file(refs / lexicon.PERSONAL_LEXICON)
            bad_code, _bad_out, bad_err = run_cli(
                "--refs-dir",
                str(refs),
                "append",
                "--goblin",
                "不够细",
                "--term",
                "颗粒度对齐",
                "--domain",
                "product-workflow",
            )
            self.assertEqual(bad_code, 1)
            self.assertIn("颗粒度", bad_err)

            ok_code, _ok_out, ok_err = run_cli(
                "--refs-dir",
                str(refs),
                "append",
                "--goblin",
                "想要电影质感",
                "--term",
                "胶片颗粒 (Film Grain)",
                "--domain",
                "photography-lighting-prompt",
            )
            self.assertEqual(ok_code, 0, msg=ok_err)


if __name__ == "__main__":
    unittest.main()
