"""Read-only SHA-256 architecture & logic freeze integrity verification utility.

Standard-library only. Never modifies application files, restores files, rewrites manifests,
contacts external providers, calls Gemini, or accesses PostgreSQL.
"""

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Dict, List, Set, Tuple

EXCLUDED_DIR_NAMES = {"__pycache__", ".pytest_cache", ".venv", "node_modules", "dist"}
EXCLUDED_FILE_NAMES = {".env"}


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _should_ignore(rel_path_posix: str, parts: Tuple[str, ...]) -> bool:
    if any(p in EXCLUDED_DIR_NAMES for p in parts):
        return True
    if parts and parts[-1] in EXCLUDED_FILE_NAMES:
        return True
    if parts and parts[-1].endswith((".pyc", ".pyo")):
        return True
    return False


def verify_freeze(root_dir: Path, manifest_path: Path, strict_category_b: bool = False) -> Tuple[int, Dict[str, object]]:
    if not manifest_path.is_file():
        return 2, {"error": f"Baseline manifest not found: {manifest_path}"}

    with manifest_path.open("r", encoding="utf-8") as f:
        manifest = json.load(f)

    cat_a_entries: List[Dict[str, object]] = (manifest.get("category_a_manifest") or {}).get("files") or []
    cat_b_entries: List[Dict[str, object]] = (manifest.get("category_b_manifest") or {}).get("files") or []
    frozen_dirs: List[str] = manifest.get("strictly_frozen_directories") or []

    missing_a: List[str] = []
    modified_a: List[Dict[str, str]] = []
    unexpected_a: List[str] = []
    missing_b: List[str] = []
    modified_b: List[Dict[str, object]] = []

    expected_a_paths: Set[str] = set()
    for item in cat_a_entries:
        rel = str(item["path"]).replace("\\", "/")
        expected_a_paths.add(rel)
        target = root_dir / rel
        if not target.is_file():
            missing_a.append(rel)
            continue
        actual_hash = sha256_file(target)
        if actual_hash != item["sha256"]:
            modified_a.append({
                "path": rel,
                "expected_sha256": str(item["sha256"]),
                "actual_sha256": actual_hash,
            })

    # Detect unexpected file additions inside strictly frozen backend directories
    for fdir in frozen_dirs:
        dir_path = root_dir / fdir
        if not dir_path.is_dir():
            continue
        for candidate in sorted(dir_path.rglob("*")):
            if not candidate.is_file():
                continue
            rel = candidate.relative_to(root_dir).as_posix()
            if _should_ignore(rel, candidate.relative_to(root_dir).parts):
                continue
            if rel not in expected_a_paths:
                unexpected_a.append(rel)

    for item in cat_b_entries:
        rel = str(item["path"]).replace("\\", "/")
        target = root_dir / rel
        if not target.is_file():
            missing_b.append(rel)
            continue
        actual_hash = sha256_file(target)
        if actual_hash != item["sha256"]:
            modified_b.append({
                "path": rel,
                "expected_sha256": str(item["sha256"]),
                "actual_sha256": actual_hash,
                "protected_symbols": item.get("protected_symbols") or [],
            })

    has_cat_a_violation = bool(missing_a or modified_a or unexpected_a)
    has_cat_b_violation = bool(missing_b) or (strict_category_b and bool(modified_b))
    exit_code = 1 if (has_cat_a_violation or has_cat_b_violation) else 0

    summary = {
        "baseline_id": manifest.get("baseline_id"),
        "baseline_timestamp": manifest.get("generated_at"),
        "category_a_checked": len(cat_a_entries),
        "category_b_checked": len(cat_b_entries),
        "missing_category_a": missing_a,
        "modified_category_a": modified_a,
        "unexpected_in_frozen_dirs": unexpected_a,
        "missing_category_b": missing_b,
        "modified_category_b_semantic_review": modified_b,
        "status": "PASS" if exit_code == 0 else "VIOLATION_DETECTED",
    }
    return exit_code, summary


def main() -> int:
    parser = argparse.ArgumentParser(description="Verify EquityLens protected architecture & logic freeze baseline.")
    parser.add_argument("--root", default=str(Path(__file__).resolve().parent.parent), help="Repository root path")
    parser.add_argument("--manifest", default=None, help="Path to architecture_freeze_manifest.json")
    parser.add_argument("--strict-b", action="store_true", help="Fail with non-zero exit if Category B files changed")
    parser.add_argument("--json", action="store_true", help="Print machine-readable JSON output")
    args = parser.parse_args()

    root_dir = Path(args.root).resolve()
    manifest_path = Path(args.manifest).resolve() if args.manifest else (root_dir / "architecture_freeze_manifest.json")

    code, summary = verify_freeze(root_dir, manifest_path, strict_category_b=args.strict_b)

    if args.json:
        print(json.dumps(summary, indent=2))
        return code

    print("=" * 72)
    print(f"EquityLens Architecture Freeze Verification — {summary.get('status')}")
    print(f"Baseline ID   : {summary.get('baseline_id')}")
    print(f"Timestamp     : {summary.get('baseline_timestamp')}")
    print(f"Category A    : {summary.get('category_a_checked')} strictly frozen files checked")
    print(f"Category B    : {summary.get('category_b_checked')} logic-protected UI files checked")
    if "error" in summary:
        print(f"ERROR         : {summary['error']}")
        return code

    if summary["missing_category_a"]:
        print("\n[FAIL] Missing Category A files:")
        for p in summary["missing_category_a"]:
            print(f"  - {p}")
    if summary["modified_category_a"]:
        print("\n[FAIL] Unauthorized modifications to Category A files:")
        for m in summary["modified_category_a"]:
            print(f"  - {m['path']} (expected {m['expected_sha256'][:12]}..., actual {m['actual_sha256'][:12]}...)")
    if summary["unexpected_in_frozen_dirs"]:
        print("\n[FAIL] Unexpected files in strictly frozen directories:")
        for p in summary["unexpected_in_frozen_dirs"]:
            print(f"  - {p}")
    if summary["missing_category_b"]:
        print("\n[FAIL] Missing Category B files:")
        for p in summary["missing_category_b"]:
            print(f"  - {p}")
    if summary["modified_category_b_semantic_review"]:
        print("\n[REVIEW REQUIRED] Modified Category B files (verify protected logic unchanged):")
        for m in summary["modified_category_b_semantic_review"]:
            print(f"  - {m['path']} | protected: {', '.join(m['protected_symbols'])}")

    if code == 0 and not summary["modified_category_b_semantic_review"]:
        print("\nResult: All Category A and Category B files match the protected baseline checksums cleanly.")
    elif code == 0:
        print("\nResult: Category A intact; Category B changes flagged for manual semantic review.")
    else:
        print("\nResult: Architecture freeze integrity violation detected.")
    print("=" * 72)
    return code


if __name__ == "__main__":
    sys.exit(main())
