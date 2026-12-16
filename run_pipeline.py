"""Run the evidence pipeline.

    python run_pipeline.py --discover   model proposes themes -> themes.json, then stop (review/edit it by hand)
    python run_pipeline.py              sort extracts into the themes in themes.json, verify them, write outputs/
    python run_pipeline.py --reuse-raw  skip the model; re-verify the last saved model response
    python run_pipeline.py --outputs-only  rebuild the report and matrix from outputs/extracts.json

Every normal run ends by writing outputs/verification_report.md (+ .json) and outputs/matrix.html.
"""

import argparse
import json
import sys
import time

from evidence.extract import (
    count_summary, discover_themes, headline, load_themes, propose_extracts,
    verify_proposals, write_extracts, write_themes,
)
from evidence.loader import PROJECT_ROOT, load_interviews
from evidence.matrix import build_matrix, write_matrix
from evidence.report import build_report, recheck, write_report
from evidence.must_find import check_must_find, load_phrases

THEMES_FILE = PROJECT_ROOT / "themes.json"
OUTPUTS = PROJECT_ROOT / "outputs"
RAW_DISCOVER = OUTPUTS / "raw_discover_response.json"
RAW_RESPONSE = OUTPUTS / "raw_model_response.json"
EXTRACTS = OUTPUTS / "extracts.json"
REPORT_MD = OUTPUTS / "verification_report.md"
REPORT_JSON = OUTPUTS / "verification_report.json"
MATRIX = OUTPUTS / "matrix.html"


def save_json(path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


def run_discover(interviews, force: bool) -> int:
    if THEMES_FILE.exists() and not force:
        print(f"{THEMES_FILE.name} already exists and may hold your edits. Use --discover --force to replace it.")
        return 1
    print("Asking the model to propose themes...")
    started = time.time()
    raw = discover_themes(interviews)
    print(f"Model ({raw['model']}) answered in {time.time() - started:.0f}s")
    save_json(RAW_DISCOVER, raw)
    themes = raw["output"]["themes"]
    write_themes(THEMES_FILE, themes)
    print(f"\nWrote {len(themes)} proposed themes to {THEMES_FILE.name}. Review and edit it, then run without --discover.\n")
    for t in themes:
        print(f"- {t['id']}: {t['statement']}")
    return 0


def print_summary(themes, records, speaker_total: int) -> None:
    print("\n" + headline(count_summary(records)) + "\n")
    verified = [r for r in records if r["verified"]]
    for theme in themes:
        mine = [r for r in verified if r["theme_id"] == theme["id"]]
        speakers = {r["speaker"] for r in mine}
        flags = "  [single source]" if len(speakers) == 1 else ""
        flags += "  [no evidence]" if not mine else ""
        short = sum(r["short"] for r in mine)
        print(f"- {theme['id']}: {len(mine)} extracts ({short} short), {len(speakers)} of {speaker_total} speakers{flags}")
    shared = {(r["file"], r["start"], r["end"]) for r in verified if r["also_in"]}
    print(f"\nPassages under more than one theme: {len(shared)}")
    failures = [r for r in records if not r["verified"]]
    if failures:
        print("\nFailures:")
        for r in failures:
            print(f"- [{r['theme_id']}] {r['file']}: {r['text']!r}\n    {r['failure_reason']}")


def run_extract(interviews, reuse_raw: bool) -> int:
    themes = load_themes(THEMES_FILE)
    print(f"Using {len(themes)} fixed themes from {THEMES_FILE.name}")
    if reuse_raw:
        raw = json.loads(RAW_RESPONSE.read_text(encoding="utf-8"))
        print(f"Reusing saved model response from {RAW_RESPONSE.relative_to(PROJECT_ROOT)}")
    else:
        print("Asking the model to sort extracts into the themes...")
        started = time.time()
        raw = propose_extracts(interviews, themes)
        print(f"Model ({raw['model']}) answered in {time.time() - started:.0f}s")
        save_json(RAW_RESPONSE, raw)

    records = verify_proposals(raw["output"], interviews, themes)
    phrases = load_phrases()
    must_find = check_must_find(phrases, records, interviews) if phrases is not None else None
    write_extracts(EXTRACTS, raw, themes, records, must_find)
    print_summary(themes, records, len(interviews))
    print_must_find(must_find)
    print(f"\nWrote {EXTRACTS.relative_to(PROJECT_ROOT)}")
    return build_outputs(interviews)


def build_outputs(interviews) -> int:
    """Stage 3: re-check every stored extract against the files, then write the report and the matrix."""
    payload = json.loads(EXTRACTS.read_text(encoding="utf-8"))
    records = recheck(payload["extracts"], interviews)
    report = build_report(payload, records, interviews)
    write_report(REPORT_MD, REPORT_JSON, report)
    write_matrix(MATRIX, build_matrix(payload["themes"], records, interviews, report))
    c = report["counts"]
    print(f"\nRe-checked {c['rechecked']} stored extracts against the source files: "
          f"{c['rechecked'] - c['recheck_failures']} still match.")
    print(f"Verification report: {report['headline']}")
    for path in (REPORT_MD, REPORT_JSON, MATRIX):
        print(f"Wrote {path.relative_to(PROJECT_ROOT)}")
    return 0


def print_must_find(results) -> None:
    if results is None:
        print("\nMust-find check: skipped (no tests/must_find.json)")
        return
    found = sum(r["found"] for r in results)
    print(f"\nMust-find check: {found} of {len(results)} found")
    for r in results:
        if r["found"]:
            status = "FOUND    under " + ", ".join(r["themes"])
        else:
            status = "MISSING" if r["in_files"] else "MISSING  (phrase is not in any interview file: check must_find.json)"
        print(f"- {status}: {r['phrase']!r}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--discover", action="store_true", help="propose themes into themes.json, then stop")
    parser.add_argument("--force", action="store_true", help="with --discover: replace an existing themes.json")
    parser.add_argument("--reuse-raw", action="store_true", help="re-verify the saved model response")
    parser.add_argument("--outputs-only", action="store_true", help="rebuild report and matrix from extracts.json")
    args = parser.parse_args()

    interviews = load_interviews()
    print(f"Loaded {len(interviews)} interviews: {', '.join(i.speaker for i in interviews)}")
    if args.discover:
        return run_discover(interviews, args.force)
    if args.outputs_only:
        return build_outputs(interviews)
    return run_extract(interviews, args.reuse_raw)


if __name__ == "__main__":
    sys.exit(main())
