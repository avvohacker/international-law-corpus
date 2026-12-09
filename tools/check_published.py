#!/usr/bin/env python3
"""Check that the published site data files match the regenerated corpus.

Regenerates every file under site/data/ from units.jsonl + manifest and compares
it field by field with the committed (published) copy.

Verdicts:
  coincide  - the unit/field matches;
  manca     - an expected unit or field is absent from the published file;
  diverso   - the published value differs from the regenerated one;
  in-piu    - the published file contains a unit the source does not have.

Usage: python tools/check_published.py [--check] [repo_root]
"""
import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parent
sys.path.insert(0, str(HERE))

from build_site import _build_data_files, _load_crossrefs  # noqa: E402

MANIFEST_PATH = REPO_ROOT / "corpus" / "manifest.json"


def _load_manifest(root: Path) -> dict:
    return json.loads((root / "corpus" / "manifest.json").read_text(encoding="utf-8"))


def _first_diff(expected, actual, path: str = "") -> tuple[str, object, object] | None:
    if type(expected) is not type(actual):
        return path or "<root>", expected, actual
    if isinstance(expected, dict):
        for key in expected:
            if key not in actual:
                return (path + "." + key) if path else key, expected[key], None
            diff = _first_diff(expected[key], actual[key], (path + "." + key) if path else key)
            if diff:
                return diff
        for key in actual:
            if key not in expected:
                return (path + "." + key) if path else key, None, actual[key]
        return None
    if isinstance(expected, list):
        if len(expected) != len(actual):
            return (path or "<list>"), f"len={len(expected)}", f"len={len(actual)}"
        for i, (e, a) in enumerate(zip(expected, actual)):
            diff = _first_diff(e, a, f"{path}[{i}]")
            if diff:
                return diff
        return None
    if expected != actual:
        return path or "<value>", expected, actual
    return None


def _unit_key(unit: dict) -> str:
    return str(unit.get("article", unit.get("title", "")))


def _compare_unit_lists(expected_units: list, actual_units: list, file_rel: str, instrument: str) -> list[dict]:
    results = []
    expected_by_key = {_unit_key(u): u for u in expected_units}
    actual_by_key = {_unit_key(u): u for u in actual_units}

    for key in expected_by_key:
        if key not in actual_by_key:
            results.append(
                {
                    "file": file_rel,
                    "instrument": instrument,
                    "article": key,
                    "verdict": "manca",
                    "field": "<unit>",
                    "expected": expected_by_key[key],
                    "actual": None,
                }
            )
            continue
        diff = _first_diff(expected_by_key[key], actual_by_key[key])
        if diff:
            field, exp, act = diff
            results.append(
                {
                    "file": file_rel,
                    "instrument": instrument,
                    "article": key,
                    "verdict": "diverso",
                    "field": field,
                    "expected": exp,
                    "actual": act,
                }
            )
        else:
            results.append(
                {
                    "file": file_rel,
                    "instrument": instrument,
                    "article": key,
                    "verdict": "coincide",
                    "field": "",
                    "expected": None,
                    "actual": None,
                }
            )

    for key in actual_by_key:
        if key not in expected_by_key:
            results.append(
                {
                    "file": file_rel,
                    "instrument": instrument,
                    "article": key,
                    "verdict": "in-piu",
                    "field": "<unit>",
                    "expected": None,
                    "actual": actual_by_key[key],
                }
            )
    return results


def check(root: Path) -> list[dict]:
    root = Path(root)
    manifest = _load_manifest(root)
    crossrefs = {}
    crossrefs_path = root / "corpus" / "crossrefs.json"
    if crossrefs_path.is_file():
        crossrefs = json.loads(crossrefs_path.read_text(encoding="utf-8"))
    expected_files = _build_data_files(manifest, crossrefs)

    results: list[dict] = []
    for rel, expected_str in expected_files.items():
        actual_path = root / "site" / rel
        if not actual_path.is_file():
            results.append(
                {
                    "file": rel,
                    "instrument": "",
                    "article": "",
                    "verdict": "manca",
                    "field": "<file>",
                    "expected": expected_str,
                    "actual": None,
                }
            )
            continue

        actual_str = actual_path.read_text(encoding="utf-8")
        if expected_str == actual_str:
            # Count units as coincide for files that contain a "units" list.
            try:
                expected_json = json.loads(expected_str)
            except json.JSONDecodeError:
                expected_json = None
            units_count = 0
            if isinstance(expected_json, dict):
                if isinstance(expected_json.get("units"), list) and expected_json.get("units"):
                    units_count = len(expected_json["units"])
                elif "instruments" in expected_json:
                    for inst in expected_json["instruments"]:
                        if isinstance(inst.get("units"), list):
                            units_count += len(inst["units"])
                elif isinstance(expected_json.get("units"), list):
                    units_count = len(expected_json["units"])
            if units_count == 0:
                results.append(
                    {
                        "file": rel,
                        "instrument": "",
                        "article": "",
                        "verdict": "coincide",
                        "field": "",
                        "expected": None,
                        "actual": None,
                    }
                )
            else:
                for _ in range(units_count):
                    results.append(
                        {
                            "file": rel,
                            "instrument": "",
                            "article": "",
                            "verdict": "coincide",
                            "field": "",
                            "expected": None,
                            "actual": None,
                        }
                    )
            continue

        # Different content: try JSON-level comparison.
        try:
            expected_json = json.loads(expected_str)
            actual_json = json.loads(actual_str)
        except json.JSONDecodeError:
            results.append(
                {
                    "file": rel,
                    "instrument": "",
                    "article": "",
                    "verdict": "diverso",
                    "field": "<file>",
                    "expected": expected_str[:80],
                    "actual": actual_str[:80],
                }
            )
            continue

        # Per-instrument corpus/index files have a top-level "units" list.
        if isinstance(expected_json, dict) and isinstance(expected_json.get("units"), list) and isinstance(actual_json, dict) and isinstance(actual_json.get("units"), list):
            instrument = expected_json.get("instrument", "")
            results.extend(
                _compare_unit_lists(expected_json["units"], actual_json["units"], rel, instrument)
            )
            # Also compare the source descriptor and counts.
            for key in ("source", "counts", "schema", "instrument", "label", "citation_title"):
                if key in expected_json or key in actual_json:
                    if expected_json.get(key) != actual_json.get(key):
                        diff = _first_diff(expected_json.get(key), actual_json.get(key))
                        field = diff[0] if diff else key
                        results.append(
                            {
                                "file": rel,
                                "instrument": instrument,
                                "article": "<file>",
                                "verdict": "diverso",
                                "field": f"{key}.{field}" if field and field != "<value>" else key,
                                "expected": expected_json.get(key),
                                "actual": actual_json.get(key),
                            }
                        )
            continue

        # Combined index has units nested under instruments.
        if isinstance(expected_json, dict) and "instruments" in expected_json and isinstance(expected_json["instruments"], list):
            # Compare instrument-level unit lists.
            exp_insts = {i.get("instrument", ""): i for i in expected_json["instruments"]}
            act_insts = {i.get("instrument", ""): i for i in (actual_json.get("instruments", []) if isinstance(actual_json, dict) else [])}
            for inst_name, inst in exp_insts.items():
                if inst_name not in act_insts:
                    results.append(
                        {
                            "file": rel,
                            "instrument": inst_name,
                            "article": "<instrument>",
                            "verdict": "manca",
                            "field": "<instrument>",
                            "expected": inst,
                            "actual": None,
                        }
                    )
                    continue
                if isinstance(inst.get("units"), list) and isinstance(act_insts[inst_name].get("units"), list):
                    results.extend(
                        _compare_unit_lists(inst["units"], act_insts[inst_name]["units"], rel, inst_name)
                    )
            for inst_name in act_insts:
                if inst_name not in exp_insts:
                    results.append(
                        {
                            "file": rel,
                            "instrument": inst_name,
                            "article": "<instrument>",
                            "verdict": "in-piu",
                            "field": "<instrument>",
                            "expected": None,
                            "actual": act_insts[inst_name],
                        }
                    )
            # Compare top-level counts.
            if expected_json.get("counts") != (actual_json.get("counts") if isinstance(actual_json, dict) else None):
                results.append(
                    {
                        "file": rel,
                        "instrument": "",
                        "article": "<file>",
                        "verdict": "diverso",
                        "field": "counts",
                        "expected": expected_json.get("counts"),
                        "actual": actual_json.get("counts") if isinstance(actual_json, dict) else None,
                    }
                )
            continue

        # Fallback: whole-file diff.
        diff = _first_diff(expected_json, actual_json)
        if diff:
            field, exp, act = diff
            results.append(
                {
                    "file": rel,
                    "instrument": "",
                    "article": "",
                    "verdict": "diverso",
                    "field": field,
                    "expected": exp,
                    "actual": act,
                }
            )
        else:
            results.append(
                {
                    "file": rel,
                    "instrument": "",
                    "article": "",
                    "verdict": "coincide",
                    "field": "",
                    "expected": None,
                    "actual": None,
                }
            )

    if not results:
        results.append(
            {
                "file": "",
                "instrument": "",
                "article": "",
                "verdict": "coincide",
                "field": "",
                "expected": None,
                "actual": None,
            }
        )
    return results


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description="Check published site data files.")
    parser.add_argument("root", nargs="?", help="repository root")
    parser.add_argument("--check", action="store_true", help="exit 1 on problems")
    args = parser.parse_args(argv)
    root = Path(args.root).resolve() if args.root else REPO_ROOT
    results = check(root)

    counts = {"coincide": 0, "manca": 0, "diverso": 0, "in-piu": 0}
    for r in results:
        counts[r["verdict"]] = counts.get(r["verdict"], 0) + 1

    for r in results:
        if r["verdict"] != "coincide":
            loc = r["file"]
            if r.get("instrument"):
                loc += f" ({r['instrument']})"
            if r.get("article") and r["article"] not in ("", "<file>", "<unit>", "<instrument>"):
                loc += f" article {r['article']}"
            field = r.get("field", "")
            if field and field not in ("", "<unit>", "<file>", "<instrument>"):
                print(f"{r['verdict']}: {loc} field {field}")
            else:
                print(f"{r['verdict']}: {loc}")

    print(
        f"published: coincide={counts['coincide']}, manca={counts['manca']}, "
        f"diverso={counts['diverso']}, in-piu={counts['in-piu']}"
    )

    if args.check and (counts["manca"] or counts["diverso"] or counts["in-piu"]):
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
