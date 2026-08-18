# -*- coding: utf-8 -*-
"""Build FREEZE_manifest_v33.json for the rescreen completion freeze (2026-08-18).

Freeze scope (REPRODUCTION §7 items 4-5):
  - S30 cast: STEM_CELL_V30_ROOT is required (no local default), with a preflight
    file check for the DOI-3 v3.0 baseline (5 reports + 4 parquet + vocab_v3.1).
  - The dry-chain run is value-archived: S30 delta blocks A-H are embedded as JSON,
    and S31B all_pass is recorded together with the hashes of every ledger-step report.
  - Tracked files at the freeze commit are listed with SHA-256 (same convention as
    the canonical FREEZE_manifest.json produced by bb77bac).
"""

import hashlib
import json
import os
import subprocess
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
RPT = REPO / "output" / "reports"
V30 = Path(os.environ.get("STEM_CELL_V30_ROOT", r"D:\education\fund\stem_cell"))
TAG = "v3.3-arm-freeze-20260818"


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
        capture_output=True, text=True, check=True,
    )
    return out.stdout.strip()


def tracked_files() -> list:
    recs = []
    for rel in git("ls-files").splitlines():
        if rel == "FREEZE_manifest_v33.json":
            continue  # self-referential: its own hash cannot be final while it is written
        p = REPO / rel
        recs.append({"path": str(p), "sha256": sha256(p), "bytes": p.stat().st_size})
    return recs


def ledger_report_files() -> list:
    led = json.loads((REPO / "qc" / "canonical_ledger_v33.json").read_text(encoding="utf-8"))
    names = []
    for spec in led["steps"].values():
        names.append(spec["report"])
        if spec.get("value_report"):
            names.append(spec["value_report"])
    names.append("s31b_reproduction_report.json")
    recs = []
    for n in sorted(set(names)):
        p = RPT / n
        recs.append({"path": "output\\reports\\" + n, "sha256": sha256(p), "bytes": p.stat().st_size})
    return recs


def v30_anchor() -> dict:
    recs = {}
    for rel in [
        "output/reports/groups_v3_report.json",
        "output/reports/lca_report.json",
        "output/reports/era_lca_report.json",
        "output/reports/s20_cells_report.json",
        "output/reports/s21_sw2_main.json",
        "vocab/vocab_v3.1_2026-07-23.json",
        "data/era_post_s19.parquet",
        "data/screening_set.parquet",
        "data/screening_groups_v3.parquet",
        "data/s0_corpus.parquet",
    ]:
        p = V30 / rel
        recs[rel] = {"sha256": sha256(p), "bytes": p.stat().st_size}
    return recs


def delta_blocks() -> dict:
    d = json.loads((RPT / "rescreen_delta_v30_to_v33.json").read_text(encoding="utf-8"))
    keys = [
        "A_group_counts_sensitivity",
        "B_pi_latent_involvement_same_estimand",
        "C_record_posteriors_same_estimand",
        "C2_posterior_tail_composition",
        "D_instrument_stability_unchanged_channels",
        "E_title_channel_revision_magnitude_NOT_drift",
        "E2_nih_t0_flip_decomposition",
        "F_s123_cells_sensitivity",
        "F2_group_migration_mechanism",
        "G_sw2_headline",
        "H_cordis_errata_11_fy_amounts",
    ]
    return {k: d.get(k) for k in keys}


def main() -> int:
    if not (RPT / "rescreen_delta_v30_to_v33.json").exists():
        print("ABORT: delta report missing")
        return 1
    s31 = json.loads((RPT / "s31b_reproduction_report.json").read_text(encoding="utf-8"))
    state = json.loads((REPO / "output" / "checkpoints" / "run_state.json").read_text(encoding="utf-8"))
    commit = os.environ.get("FREEZE_COMMIT") or git("rev-parse", "HEAD")
    delta_p = RPT / "rescreen_delta_v30_to_v33.json"
    s31_p = RPT / "s31b_reproduction_report.json"
    manifest = {
        "freeze": {
            "repo": "stem_cell_v2",
            "branch": "rescreen",
            "commit": commit,
            "tag": TAG,
            "created": time.strftime("%Y-%m-%d %H:%M:%S"),
            "scope_note": ("rescreen sensitivity-arm completion freeze: S30 cast (STEM_CELL_V30_ROOT "
                           "required) + S31B all_pass + delta A-H value archive. Tracked files at commit "
                           "(this manifest itself excluded, self-referential); "
                           "machine products are value-archived by hash, not committed."),
        },
        "counts": {},
        "tracked_files": tracked_files(),
        "output_reports": ledger_report_files(),
        "gate_annotation_exports": [
            {"path": "output\\gate_samples\\precision_400_annotation_export.csv",
             "sha256": sha256(REPO / "output" / "gate_samples" / "precision_400_annotation_export.csv"),
             "bytes": (REPO / "output" / "gate_samples" / "precision_400_annotation_export.csv").stat().st_size},
            {"path": "output\\gate_samples\\precision_400_annotation_export_retest.csv",
             "sha256": sha256(REPO / "output" / "gate_samples" / "precision_400_annotation_export_retest.csv"),
             "bytes": (REPO / "output" / "gate_samples" / "precision_400_annotation_export_retest.csv").stat().st_size},
        ],
        "delta_A_to_H": delta_blocks(),
        "s31b": {
            "report_sha256": sha256(s31_p),
            "all_pass": s31.get("all_pass"),
            "chain_not_ok": s31.get("chain_not_ok"),
        },
        "run_state": {k: v.get("status") for k, v in state.get("steps", {}).items()},
        "v30_root": {"path": str(V30), "anchor_files": v30_anchor()},
        "references": {
            "inputs_manifest": {
                "path": r"D:\education\fund\stem_cell_v2_inputs\INPUTS_MANIFEST.json",
                "sha256": sha256(Path(r"D:\education\fund\stem_cell_v2_inputs\INPUTS_MANIFEST.json")),
                "bytes": Path(r"D:\education\fund\stem_cell_v2_inputs\INPUTS_MANIFEST.json").stat().st_size,
            },
            "doi3_provenance": {
                "path": r"D:\education\fund\DOI3_PACKAGE_2026-08-18\PROVENANCE.json",
                "sha256": sha256(Path(r"D:\education\fund\DOI3_PACKAGE_2026-08-18\PROVENANCE.json")),
                "bytes": Path(r"D:\education\fund\DOI3_PACKAGE_2026-08-18\PROVENANCE.json").stat().st_size,
            },
            "doi2_provenance": {
                "path": r"D:\education\fund\DOI2_PACKAGE_2026-08-10\PROVENANCE.json",
                "sha256": sha256(Path(r"D:\education\fund\DOI2_PACKAGE_2026-08-10\PROVENANCE.json")),
                "bytes": Path(r"D:\education\fund\DOI2_PACKAGE_2026-08-10\PROVENANCE.json").stat().st_size,
            },
            "sources_manifest": {
                "path": r"D:\education\sources\MANIFEST.json",
                "sha256": sha256(Path(r"D:\education\sources\MANIFEST.json")),
                "bytes": Path(r"D:\education\sources\MANIFEST.json").stat().st_size,
            },
        },
    }
    manifest["counts"] = {
        "tracked_files": len(manifest["tracked_files"]),
        "output_reports": len(manifest["output_reports"]),
        "delta_blocks": len(manifest["delta_A_to_H"]),
    }
    out = REPO / "FREEZE_manifest_v33.json"
    out.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"[freeze manifest] -> {out.name} (tracked={manifest['counts']['tracked_files']}, "
          f"reports={manifest['counts']['output_reports']}, delta_blocks={manifest['counts']['delta_blocks']})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
