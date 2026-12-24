#!/usr/bin/env python3
"""Diff-routed verification runner for goblin-translator (Python stdlib only)."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time

DEFAULT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_BRANCHES = {"main", "master"}
CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0

ANSI_OSC_RE = re.compile(r"\x1b\]8;;.*?(?:\x1b\\|\x07)")
ANSI_CSI_RE = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]")
UNITTEST_SUMMARY_RE = re.compile(r"^(?:Ran \d+ tests? in |FAILED \((?:failures|errors)=|-{10,}|={10,})")
PASSED_CASES_RE = re.compile(r"Passed cases:\s*(\d+)\s*/\s*(\d+)")
RATE_LINE_RE = re.compile(
    r"^(positive_hit_rate|domain_recall_at_5|cross_domain_complete_rate|verb_hit_rate|negative_fp_rate):\s*([0-9.]+%)"
)


def strip_ansi(text: str) -> str:
    return ANSI_CSI_RE.sub("", ANSI_OSC_RE.sub("", text))


def extract_top_errors(text: str, limit: int = 5) -> list[str]:
    cleaned_lines = [strip_ansi(line).strip() for line in str(text or "").splitlines()]
    cleaned_lines = [line for line in cleaned_lines if line]

    high_signal: list[str] = []
    fallback: list[str] = []
    seen: set[str] = set()

    def push(bucket: list[str], line: str) -> None:
        snippet = line[:240]
        if snippet not in seen:
            seen.add(snippet)
            bucket.append(snippet)

    for line in cleaned_lines:
        if UNITTEST_SUMMARY_RE.match(line):
            continue
        low = line.lower()
        if (
            line.startswith(("FAIL:", "ERROR:", "AssertionError", "SyntaxError", "Traceback", "[FAIL"))
            or ("error:" in low and not line.startswith("Ran "))
        ):
            push(high_signal, line)
            continue
        if low.startswith(("fail", "error", "✖")) or "mismatch" in low:
            push(fallback, line)

    results = (high_signal + fallback)[:limit]
    if not results and cleaned_lines:
        return [cleaned_lines[-1][:240]]
    return results


def parse_retrieval_metrics(text: str) -> dict[str, object] | None:
    cleaned = strip_ansi(str(text or ""))
    passed_match = PASSED_CASES_RE.search(cleaned)
    metrics: dict[str, object] = {}
    if passed_match:
        metrics["passed"] = int(passed_match.group(1))
        metrics["total"] = int(passed_match.group(2))
    for raw_line in cleaned.splitlines():
        line = raw_line.strip()
        rate_match = RATE_LINE_RE.match(line)
        if rate_match:
            metrics[rate_match.group(1)] = rate_match.group(2)
    return metrics or None


def prune_old_verify_dirs(base_dir: Path, keep: int = 10) -> int:
    try:
        candidates = sorted(
            (p for p in base_dir.glob("goblin-translator-verify-*") if p.is_dir()),
            key=lambda p: p.stat().st_mtime_ns,
            reverse=True,
        )
    except OSError:
        return 0
    removed = 0
    for old_dir in candidates[max(keep, 0):]:
        try:
            shutil.rmtree(old_dir)
            removed += 1
        except OSError:
            continue
    return removed


def normalize_rel_path(file_path: str) -> str:
    text = str(file_path or "").replace("\\", "/").strip()
    while text.startswith("./"):
        text = text[2:]
    while "//" in text:
        text = text.replace("//", "/")
    return text


def parse_status_porcelain(stdout: str) -> dict[str, object]:
    changed: list[str] = []
    untracked: list[str] = []
    has_staged = False

    for raw_line in str(stdout or "").splitlines():
        if len(raw_line) < 4:
            continue
        x = raw_line[0]
        y = raw_line[1]
        file_part = raw_line[3:]
        if " -> " in file_part:
            file_part = file_part.split(" -> ", 1)[1]
        rel = normalize_rel_path(file_part)
        if not rel:
            continue
        changed.append(rel)
        if x not in {" ", "?"}:
            has_staged = True
        if x == "?" and y == "?":
            untracked.append(rel)

    return {
        "has_changes": bool(changed),
        "has_staged": has_staged,
        "changed": sorted(set(changed)),
        "untracked": sorted(set(untracked)),
    }


def _make_step(
    step_id: str,
    label: str,
    cmd: list[str],
    *,
    cwd_rel: str | None = None,
    skip_reason: str | None = None,
) -> dict[str, object]:
    return {
        "id": step_id,
        "label": label,
        "cmd": cmd,
        "cwdRel": cwd_rel,
        "skipReason": skip_reason,
    }


def plan_verification(
    *,
    changed_files: list[str],
    mode: str = "fast",
    has_staged: bool = False,
    branch: str | None = None,
    has_worktree_changes: bool = False,
    python_bin: str | None = None,
) -> dict[str, object]:
    py = python_bin or sys.executable or "python3"
    normalized = sorted({normalize_rel_path(f) for f in changed_files if normalize_rel_path(f)})
    npm_cmd = "npm.cmd" if os.name == "nt" else "npm"

    needs_lexicon = False
    needs_python_tests = False
    needs_retrieval = False
    needs_plugin_build = False
    needs_plugin_test = False
    fallback_used = False
    parity_required = False
    unmapped_files: list[str] = []

    if mode == "full":
        steps = [
            _make_step("lexicon-check", "lexicon.py check", [py, "scripts/lexicon.py", "check"]),
            _make_step(
                "python-tests",
                "unittest scripts/test_*.py",
                [py, "-m", "unittest", "discover", "-s", "scripts", "-p", "test_*.py", "-v"],
            ),
            _make_step("retrieval-benchmark", "benchmark.py retrieval", [py, "scripts/benchmark.py", "retrieval"]),
            _make_step("plugin-build", "plugin npm run build", [npm_cmd, "run", "build"], cwd_rel="plugin"),
            _make_step("plugin-test", "plugin npm test", [npm_cmd, "test"], cwd_rel="plugin"),
            _make_step(
                "git-diff-check",
                "git diff --check",
                ["git", "-c", "core.quotepath=false", "diff", "--no-ext-diff", "--check"],
            ),
        ]
        if has_staged:
            steps.append(
                _make_step(
                    "git-diff-cached-check",
                    "git diff --cached --check",
                    ["git", "-c", "core.quotepath=false", "diff", "--cached", "--no-ext-diff", "--check"],
                )
            )
    else:
        for rel in normalized:
            if rel in {"SKILL.md"} or rel.startswith(("references/", "evals/")) or (
                rel.startswith("scripts/") and rel.endswith(".py")
            ):
                needs_lexicon = True
                needs_python_tests = True
                needs_retrieval = True
                if rel in {"references/catalog.json", "scripts/lexicon.py"}:
                    needs_plugin_test = True
                    parity_required = True
            elif rel.startswith("plugin/"):
                needs_plugin_build = True
                needs_plugin_test = True
            elif rel.endswith(".md") or rel.startswith(".agents/"):
                continue
            else:
                unmapped_files.append(rel)

        if unmapped_files or not (
            needs_lexicon or needs_python_tests or needs_retrieval or needs_plugin_build or needs_plugin_test
        ):
            # Empty diff or docs-only stays lightweight; unmapped code triggers Layer C fallback.
            if unmapped_files or not normalized:
                fallback_used = bool(unmapped_files)
                needs_lexicon = True
                needs_python_tests = True
                needs_retrieval = True
                needs_plugin_test = True

        steps = []
        if needs_lexicon:
            steps.append(_make_step("lexicon-check", "lexicon.py check", [py, "scripts/lexicon.py", "check"]))
        if needs_python_tests:
            steps.append(
                _make_step(
                    "python-tests",
                    "unittest scripts/test_*.py",
                    [py, "-m", "unittest", "discover", "-s", "scripts", "-p", "test_*.py", "-v"],
                )
            )
        if needs_retrieval:
            steps.append(_make_step("retrieval-benchmark", "benchmark.py retrieval", [py, "scripts/benchmark.py", "retrieval"]))
        if needs_plugin_build:
            steps.append(_make_step("plugin-build", "plugin npm run build", [npm_cmd, "run", "build"], cwd_rel="plugin"))
        if needs_plugin_test:
            steps.append(_make_step("plugin-test", "plugin npm test", [npm_cmd, "test"], cwd_rel="plugin"))
        if not steps:
            steps.append(
                _make_step("docs-only", "docs/skill metadata only", [], skip_reason="no executable code or lexicon changes")
            )

    return {
        "mode": mode,
        "steps": steps,
        "flags": {
            "parity_required": parity_required,
            "fallback_used": fallback_used,
            "dirty_on_default_branch": bool(branch in DEFAULT_BRANCHES and has_worktree_changes),
        },
        "unmappedFiles": unmapped_files,
    }


def _run_git(root: Path, args: list[str], timeout: int = 30) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", "-c", "core.quotepath=false", *args],
        cwd=root,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
        check=False,
        creationflags=CREATE_NO_WINDOW,
    )


def collect_git_changes(
    root: Path,
    base_override: str | None,
    *,
    worktree_only: bool = False,
) -> dict[str, object]:
    branch_res = _run_git(root, ["rev-parse", "--abbrev-ref", "HEAD"])
    branch = branch_res.stdout.strip() if branch_res.returncode == 0 else "unknown"

    status_res = _run_git(root, ["status", "--porcelain=v1", "-uall"])
    if status_res.returncode != 0:
        raise RuntimeError(f"git status failed: {(status_res.stderr or status_res.stdout).strip()}")
    status = parse_status_porcelain(status_res.stdout)
    worktree_files: list[str] = []
    if status["has_changes"]:
        diff_res = _run_git(root, ["diff", "--no-ext-diff", "--name-only", "HEAD"])
        diff_files = (
            [normalize_rel_path(line) for line in diff_res.stdout.splitlines() if normalize_rel_path(line)]
            if diff_res.returncode == 0
            else []
        )
        raw_untracked = status["untracked"]
        raw_changed = status["changed"]
        if isinstance(raw_untracked, list) and isinstance(raw_changed, list):
            worktree_files = sorted(set(diff_files) | set(raw_untracked) | set(raw_changed))

    base = base_override or "main"
    include_branch_diff = not worktree_only and (bool(base_override) or branch not in DEFAULT_BRANCHES)
    branch_files: list[str] = []
    branch_diff_used = False
    if include_branch_diff:
        diff_res = _run_git(root, ["diff", "--no-ext-diff", "--name-only", f"{base}...HEAD"])
        if diff_res.returncode == 0:
            branch_files = sorted({normalize_rel_path(line) for line in diff_res.stdout.splitlines() if normalize_rel_path(line)})
            branch_diff_used = True
        elif not status["has_changes"]:
            raise RuntimeError(f"git diff {base}...HEAD failed: {(diff_res.stderr or diff_res.stdout).strip()}")

    changed = sorted(set(branch_files) | set(worktree_files))
    if branch_diff_used and status["has_changes"]:
        diff_base = f"{base}...HEAD+worktree"
    elif branch_diff_used:
        diff_base = f"{base}...HEAD"
    elif status["has_changes"]:
        diff_base = "HEAD+worktree"
    elif worktree_only:
        diff_base = "worktree-only"
    else:
        diff_base = f"{base}...HEAD"

    return {
        "branch": branch,
        "diffBase": diff_base,
        "hasWorktreeChanges": bool(status["has_changes"]),
        "hasStaged": bool(status["has_staged"]),
        "changedFiles": changed,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Diff-routed verification loop for goblin-translator.")
    parser.add_argument("--mode", choices=("fast", "full"), default="fast")
    parser.add_argument("--base", default=None)
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--worktree-only", action="store_true")
    opts = parser.parse_args(argv)

    git_info = collect_git_changes(DEFAULT_ROOT, opts.base, worktree_only=opts.worktree_only)
    raw_changed = git_info["changedFiles"]
    changed_files = raw_changed if isinstance(raw_changed, list) else []
    plan = plan_verification(
        changed_files=changed_files,
        mode=opts.mode,
        has_staged=bool(git_info["hasStaged"]),
        branch=str(git_info["branch"]),
        has_worktree_changes=bool(git_info["hasWorktreeChanges"]),
    )

    if opts.dry_run:
        payload = {
            "repo": "goblin-translator",
            "dryRun": True,
            "branch": git_info["branch"],
            "diffBase": git_info["diffBase"],
            "changedFiles": changed_files,
            **plan,
        }
        if opts.json:
            print(json.dumps(payload, ensure_ascii=False, indent=2))
        else:
            print(
                f"DRY-RUN goblin-translator ({opts.mode}) branch={git_info['branch']} "
                f"diffBase={git_info['diffBase']} files={len(changed_files)}"
            )
            flags = plan["flags"]
            if isinstance(flags, dict) and flags.get("dirty_on_default_branch"):
                print(f"WARN: working tree has uncommitted changes on '{git_info['branch']}' — switch to a feature branch.")
            if isinstance(flags, dict) and flags.get("fallback_used"):
                unmapped = plan["unmappedFiles"]
                if isinstance(unmapped, list):
                    print(f"FALLBACK: unmapped files: {', '.join(unmapped)}")
            steps = plan["steps"]
            if isinstance(steps, list):
                for step in steps:
                    tag = f"SKIP ({step['skipReason']})" if step["skipReason"] else "PLAN"
                    print(f"  [{tag}] {step['id']}: {step['label']}")
        return 0

    run_started = time.monotonic()
    tmp_root = Path(tempfile.gettempdir())
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H-%M-%SZ")
    log_dir = tmp_root / f"goblin-translator-verify-{stamp}-{os.getpid()}"
    log_dir.mkdir(parents=True, exist_ok=True)
    prune_old_verify_dirs(tmp_root, keep=10)

    step_results: list[dict[str, object]] = []
    failed = False
    retrieval_metrics: dict[str, object] | None = None
    planned_steps = plan["steps"] if isinstance(plan["steps"], list) else []

    for idx, step in enumerate(planned_steps, start=1):
        if step["skipReason"]:
            step_results.append({
                "id": step["id"],
                "label": step["label"],
                "status": "SKIP",
                "durationMs": 0,
                "exitCode": 0,
                "reason": step["skipReason"],
                "logPath": None,
                "topErrors": [],
                "firstError": None,
            })
            continue
        if failed:
            step_results.append({
                "id": step["id"],
                "label": step["label"],
                "status": "SKIP",
                "durationMs": 0,
                "exitCode": None,
                "reason": "previous step failed",
                "logPath": None,
                "topErrors": [],
                "firstError": None,
            })
            continue

        log_path = log_dir / f"{idx:02d}-{step['id']}.log"
        cwd = DEFAULT_ROOT / step["cwdRel"] if step["cwdRel"] else DEFAULT_ROOT
        started = time.monotonic()
        try:
            res = subprocess.run(
                step["cmd"],
                cwd=cwd,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=180,
                check=False,
                creationflags=CREATE_NO_WINDOW,
            )
            combined = res.stdout or ""
            exit_code = res.returncode
        except subprocess.TimeoutExpired as exc:
            combined = f"Timed out after {exc.timeout}s"
            exit_code = 124
        except OSError as exc:
            combined = str(exc)
            exit_code = 127
        duration_ms = int((time.monotonic() - started) * 1000)
        log_path.write_text(combined, encoding="utf-8")

        ok = exit_code == 0
        if ok and step["id"] == "retrieval-benchmark":
            retrieval_metrics = parse_retrieval_metrics(combined)
        top_errors = [] if ok else extract_top_errors(combined, limit=5)
        step_results.append({
            "id": step["id"],
            "label": step["label"],
            "status": "PASS" if ok else "FAIL",
            "durationMs": duration_ms,
            "exitCode": exit_code,
            "logPath": str(log_path),
            "topErrors": top_errors,
            "firstError": top_errors[0] if top_errors else None,
        })
        if not ok:
            failed = True

    total_duration_ms = int((time.monotonic() - run_started) * 1000)
    summary = {
        "repo": "goblin-translator",
        "ok": not failed,
        "mode": opts.mode,
        "platform": sys.platform,
        "branch": git_info["branch"],
        "diffBase": git_info["diffBase"],
        "changedFiles": changed_files,
        "flags": plan["flags"],
        "unmappedFiles": plan["unmappedFiles"],
        "metrics": {
            "totalDurationMs": total_duration_ms,
            "retrieval": retrieval_metrics,
        },
        "logDir": str(log_dir),
        "steps": step_results,
    }
    summary_path = log_dir / "summary.json"
    summary_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    if opts.json:
        print(json.dumps({**summary, "summaryPath": str(summary_path)}, ensure_ascii=False, indent=2))
    else:
        status_tag = "PASS" if summary["ok"] else "FAIL"
        print(f"\n=== goblin-translator verify ({opts.mode}) [{status_tag}] ===")
        print(f"Branch: {git_info['branch']} | Diff base: {git_info['diffBase']} ({len(changed_files)} file(s))")
        flags = plan["flags"]
        if isinstance(flags, dict) and flags.get("dirty_on_default_branch"):
            print(f"WARN: uncommitted changes on '{git_info['branch']}' — switch to a feature branch before committing.")
        if isinstance(flags, dict) and flags.get("fallback_used"):
            unmapped = plan["unmappedFiles"]
            if isinstance(unmapped, list):
                print(f"FALLBACK: unmapped files ({', '.join(unmapped)})")
        for item in step_results:
            if item["status"] == "SKIP":
                extra = f"({item['reason']})"
            else:
                duration_ms = item["durationMs"] if isinstance(item["durationMs"], int) else 0
                extra = f"{duration_ms / 1000:.2f}s -> {item['logPath']}"
            print(f"  [{item['status']}] {str(item['id']).ljust(22)} {item['label']}  {extra}")
            errs = item.get("topErrors")
            if isinstance(errs, list):
                for err in errs[:3]:
                    print(f"         error: {err}")
        if retrieval_metrics:
            print(
                f"Metrics: retrieval passed={retrieval_metrics.get('passed')}/{retrieval_metrics.get('total')}"
                f" pos={retrieval_metrics.get('positive_hit_rate')}"
                f" recall@5={retrieval_metrics.get('domain_recall_at_5')}"
                f" neg_fp={retrieval_metrics.get('negative_fp_rate')}"
            )
        print(f"Summary: {summary_path}")

    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
