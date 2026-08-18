# -*- coding: utf-8 -*-
"""Build the master (canon) FREEZE_manifest.json at the DOI-1-v2.0.0 canon commit.

Freeze scope (2026-08-18 cast):
  - infra-parity backports only (prepare E13 resolution, sc_config E16 fallback,
    run_all --list fix) plus DOI metadata; no pipeline semantics changed, so the
    canonical output value archive is inherited unchanged from the 08-15 acceptance
    manifest (the manifest this script reads before overwriting it).
  - tracked files at the freeze commit are re-hashed; the manifest itself is excluded
    (self-referential). References to the frozen inputs/sources manifests are re-hashed.
"""

import hashlib
import json
import os
import subprocess
import time
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
TAG = "v2.0-p1-canon-20260818"
INPUTS_MANIFEST = Path(r"D:\education\fund\stem_cell_v2_inputs\INPUTS_MANIFEST.json")
SOURCES_MANIFEST = Path(r"D:\education\sources\MANIFEST.json")


def sha256(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        while True:
            b = f.read(1 << 20)
            if not b:
                return h.hexdigest().upper()
            h.update(b)


def git(*args: str) -> str:
    out = subprocess.run(
        ["git", "-c", f"safe.directory={REPO}", "-C", str(REPO), *args],
        capture_output=True, text=True, encoding="utf-8", check=True,
    )
    return out.stdout.strip()


def tracked_files() -> list:
    recs = []
    for rel in git("ls-files").splitlines():
        if rel == "FREEZE_manifest.json":
            continue  # self-referential: its own hash cannot be final while it is written
        p = REPO / rel
        recs.append({"path": str(p), "sha256": sha256(p), "bytes": p.stat().st_size})
    return recs


def main() -> int:
    old = json.loads((REPO / "FREEZE_manifest.json").read_text(encoding="utf-8"))
    commit = os.environ.get("FREEZE_COMMIT") or git("rev-parse", "HEAD")
    manifest = {
        "freeze": {
            "repo": "stem_cell_v2",
            "branch": "master",
            "commit": commit,
            "tag": TAG,
            "created": time.strftime("%Y-%m-%d %H:%M:%S"),
            "scope_note": ("canon freeze at the DOI-1-v2.0.0 cast: infra-parity backports "
                           "(prepare E13, sc_config E16, run_all --list fix) and DOI metadata "
                           "only; pipeline semantics unchanged, so the output value archive is "
                           "inherited from the 08-15 acceptance manifest (this manifest itself "
                           "excluded from tracked_files, self-referential)."),
        },
        "counts": {},
        "tracked_files": tracked_files(),
        "output_reports": old.get("output_reports", []),
        "qc_frozen_reports": old.get("qc_frozen_reports", []),
        "gate_annotation_exports": old.get("gate_annotation_exports", []),
        "references": {
            "inputs_manifest": {
                "path": str(INPUTS_MANIFEST),
                "sha256": sha256(INPUTS_MANIFEST),
                "bytes": INPUTS_MANIFEST.stat().st_size,
            },
            "sources_manifest": {
                "path": str(SOURCES_MANIFEST),
                "sha256": sha256(SOURCES_MANIFEST),
                "bytes": SOURCES_MANIFEST.stat().st_size,
            },
        },
    }
    manifest["counts"] = {
        "tracked_files": len(manifest["tracked_files"]),
        "output_reports": len(manifest["output_reports"]),
        "qc_frozen_reports": len(manifest["qc_frozen_reports"]),
        "gate_annotation_exports": len(manifest["gate_annotation_exports"]),
    }
    out = REPO / "FREEZE_manifest.json"
    out.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"[freeze manifest] -> {out.name} (tracked={manifest['counts']['tracked_files']}, "
          f"reports={manifest['counts']['output_reports']})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
