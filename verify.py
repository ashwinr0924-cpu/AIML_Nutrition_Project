"""Run unit tests, exercise the CLI, and save local evidence. No network needed."""
from datetime import datetime, timezone
from pathlib import Path
import io
import json
import os
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parent
MARK = "<!-- latest local verification -->"


def main():
    log = io.StringIO()
    suite = unittest.defaultTestLoader.discover(str(ROOT / "tests"), top_level_dir=str(ROOT))
    result = unittest.TextTestRunner(stream=log, verbosity=2).run(suite)
    good = result.testsRun > 0 and result.wasSuccessful() and not result.skipped
    cli_ok = False
    try:
        run = subprocess.run([sys.executable, str(ROOT / "demo.py"), "all", "--json"],
                             cwd=ROOT, capture_output=True, text=True, check=True, timeout=60)
        outputs = json.loads(run.stdout)
        cli_ok = len(outputs) == 6
        for name, value in outputs.items():
            expected = json.loads((ROOT / "examples" / (name + ".expected.json")).read_text())
            cli_ok = cli_ok and all(value.get(k) == v for k, v in expected.items())
        (ROOT / "demo_results.json").write_text(run.stdout, encoding="utf-8")
        print("CLI fixture comparison:", "PASS" if cli_ok else "FAIL", file=log)
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        print("CLI check failed:", exc, getattr(exc, "stderr", ""), file=log)
    success = good and cli_ok
    summary = ("PASS" if success else "CHECK FAILURES") + (
        f" | {result.testsRun} tests, {len(result.failures)} failures, "
        f"{len(result.errors)} errors, {len(result.skipped)} skipped. "
        f"CLI: {'PASS' if cli_ok else 'FAIL'}. Python {sys.version.split()[0]}. "
        f"{datetime.now(timezone.utc).isoformat()}")
    print(log.getvalue())
    print(summary)
    (ROOT / "test_report.txt").write_text(log.getvalue() + "\n" + summary + "\n", encoding="utf-8")
    status = ROOT / "AIML_STATUS.md"
    before, mark, _ = status.read_text(encoding="utf-8").partition(MARK)
    if mark:
        temp = ROOT / "AIML_STATUS.md.tmp"
        temp.write_text(before + MARK + "\n\n" + summary + "\n", encoding="utf-8")
        os.replace(temp, status)
    return 0 if success else 1


if __name__ == "__main__":
    raise SystemExit(main())
