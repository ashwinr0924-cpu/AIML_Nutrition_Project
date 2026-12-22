"""Build a verified, portable Member 2 package. USDA nutrients and local test cases."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile

from aiml import load_catalogue, recheck_day
from aiml.catalogue import prepare
from aiml.json_io import read_json
from qa.report import render
from qa.safety_matrix import check, evaluate

ROOT = Path(__file__).resolve().parent
CASES = ("baseline", "returning", "replacement", "allergy", "impossible", "invalid")
FILES = """
import_usda.py aiml/data/usda_sr_legacy.csv README.md AIML_STATUS.md requirements.txt verify.py demo.py build_member2.py
aiml/__init__.py aiml/adapter.py aiml/catalogue.py aiml/data/catalogue.json aiml/json_io.py
aiml/nutrition.py aiml/ranking.py aiml/schedule.py aiml/schema.py aiml/screen.py aiml/service.py
tests/__init__.py tests/test_engine.py tests/test_top_k.py tests/test_member2.py tests/test_evaluation.py tests/test_usda.py
examples/catalogue_source.json examples/edited_day.json
qa/__init__.py qa/reference.js qa/report.html qa/report.py qa/safety_matrix.py
qa/lab.html qa/preference.js qa/test_lab.js
docs/DATA.md docs/EVALUATION.md docs/CONTRACT.md test_report.txt demo_results.json
""".split() + [f"examples/{case}{suffix}.json" for case in CASES for suffix in ("", ".expected")]


def run(root, *args):
    process = subprocess.run([sys.executable, *args], cwd=root, capture_output=True,
                             text=True, encoding="utf-8", timeout=120)
    if process.returncode:
        raise RuntimeError(process.stdout + process.stderr)
    return process.stdout


def verify(root):
    summary = run(root, "verify.py").strip().splitlines()[-1]
    check(summary.startswith("PASS |") and "CLI: PASS" in summary, "Verification failed")
    print(summary, flush=True)
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", default="Member_2_USDA", help="New subfolder name")
    args = parser.parse_args()
    if Path(args.out).name != args.out or args.out in ("", ".", ".."):
        parser.error("Choose a new directory name inside the project.")
    output = ROOT / args.out
    if output.exists():
        parser.error("Existing build preserved. Choose a new name with --out.")
    summary = verify(ROOT)
    results = read_json(ROOT / "demo_results.json")
    check(set(results) == set(CASES), "Missing CLI case")
    catalogue, quality = prepare(read_json(ROOT / "examples/catalogue_source.json"))
    check(catalogue == load_catalogue(), "Catalogue preparation mismatch")
    check(not any(quality[k] for k in ("rejected", "excluded_meals", "orphan_evidence")),
          "Check catalogue rejections")
    edit = recheck_day(read_json(ROOT / "examples/allergy.json"),
                       read_json(ROOT / "examples/edited_day.json"), catalogue=catalogue)
    check(edit["status"] == "NO_ELIGIBLE_OPTION" and not edit["plans"], "Unexpected edit result")
    matrix = evaluate(catalogue)
    print(matrix, flush=True)
    report = render(results, matrix, quality, edit, summary)
    lab = (ROOT / "qa/lab.html").read_text(encoding="utf-8")
    lab = lab.replace("/*MODEL*/", (ROOT / "qa/preference.js").read_text(encoding="utf-8"))
    lab = lab.replace("/*DATA*/", json.dumps(results).replace("<", "\\u003c"))
    evidence = {"Preference_Lab.html": lab, "Member_2_Report.html": report, "safety_matrix.json": json.dumps(matrix, indent=2),
                "quality.json": json.dumps(quality, indent=2), "edited_day_result.json": json.dumps(edit, indent=2)}
    with TemporaryDirectory(dir=ROOT) as tmp:
        stage = Path(tmp) / "release"
        stage.mkdir()
        for name, content in evidence.items():
            (stage / name).write_text(content, encoding="utf-8")
        archive = stage / "Member_2_AIML.zip"
        folder = "AIML_Nutrition_Project"
        with ZipFile(archive, "x", compression=ZIP_DEFLATED) as z:
            for name in FILES:
                source = ROOT / name
                check(source.resolve().is_relative_to(ROOT), "File outside project")
                z.write(source, folder + "/" + name)
            for name in evidence:
                z.write(stage / name, folder + "/" + name)
        with ZipFile(archive) as z:
            check(z.testzip() is None, "ZIP integrity failure")
            z.extractall(tmp)
        copy = Path(tmp) / folder
        print("Verifying clean extraction", flush=True)
        verify(copy)
        check(read_json(copy / "demo_results.json") == results, "Extracted demo differs")
        check(json.loads(run(copy, "demo.py", "allergy", "--check-day", "examples/edited_day.json",
                             "--json")) == edit, "Extracted edit differs")
        check("Draft candidates only" in run(copy, "demo.py", "baseline"), "Baseline demo failed")
        stage.rename(output)
    print("Verified package:", output / archive.name)


if __name__ == "__main__":
    main()
