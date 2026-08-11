# stem_cell — Reproducibility Pipeline (NIH vs CORDIS, 2014–2026)

Analysis pipeline for the stem cell funding comparison paper (P1): screening
of stem cell funding records (v3.0 three-group structure), L3 latent-class
machine validity, era-stratified prevalence, and cross-system semantic
comparison (sliced Wasserstein SW2) with genre dual-arm decomposition and
robustness package.

All numbers in the paper are computed at runtime from the registered JSON
reports under `output/reports/` — nothing is hard-coded.

## Two reproduction paths

### Path 1 — Paper artifacts (minimal, self-contained, ~1 min)

Reproduces **all 6 figures (EPS + 600 dpi TIFF), 7 tables (docx + CSV) and
captions** exactly as archived, using only this repository:

```bash
git clone <repo-url> && cd stem_cell
python -m venv .venv && .venv/Scripts/activate   # Python 3.12
pip install -r requirements.txt                  # first 9 packages suffice
python scripts/s29_figures_tables.py
```

Outputs land in `output/figures/` and `output/tables/`. The script reads only
`output/reports/*.json` (tracked in this repo) plus the vendored utility
modules — it does **not** touch the 22 large read-only inputs and does not run
`verify_inputs`. Internal gates: G-S29-1 (data anchors must match the unified
number table digit-for-digit), G-S29-2 (journal artwork spec), G-S29-3
(closure). Exit code 0 = all gates pass.

### Path 2 — Full chain (requires the companion data record)

Requires the Zenodo data record **DOI-2 ([10.5281/zenodo.21875871](https://doi.org/10.5281/zenodo.21875871); ~29 GB, 21 tar volumes + PROVENANCE manifest)** containing the frozen
inputs: title_pipeline intermediate products, embedding tensors (6 × 1.14 GB +
6 extension tensors), the `sources/` canonical data library (the sole source
of all raw NIH/CORDIS data), and key `stem_cell/data` intermediates.

Layout: unpack DOI-2 so that `title_pipeline/` sits as a **sibling directory
of this clone** and the `stem_cell/` payload lands in the clone's `data/` and
`cache/`; point the sources root at the unpacked `sources/` tree. All raw
source data lives under `sources/` only (2026-08-10 ruling: no NIH/CORDIS raw
data is shipped from outside `sources/`; the s26 gate's full-corpus baseline
now recomputes from the sources universe):

```bash
# bash
export STEM_CELL_SOURCES=/path/to/unpacked/sources
# Windows (cmd):  set STEM_CELL_SOURCES=C:\path\to\unpacked\sources
python sc_config.py            # verifies all 22 read-only inputs against the
                               # SHA256 baseline (output/input_manifest.json)
```

Execution order (the orchestrator `run_all.py` covers 21 registered steps but
is **not** the whole chain — the screening/entity stages run first):

```bash
python scripts/s0_screening.py        # S0-S3 corpus assembly & screening
python scripts/s4_entity.py           # entity leg (see offline note below)
python scripts/s4b_entity_dict.py
python scripts/s4b2_entity_dict_fix.py
python scripts/s5_gates_prep.py
python run_all.py                     # P0E → P1E → P2E → S13 … S27 → S28 → S29
```

Every step writes JSON reports with internal gates; exit code conventions are
documented in `run_all.py`.

**Network dependencies (four steps):** P0E pulls from the NIH RePORTER API;
P2E downloads embedding models (torch/transformers); S4 queries the UMLS UTS
API; S28 embeds abstracts. For a **frozen offline rerun**, DOI-2 ships the
seeds that make these skippable: pre-pulled RePORTER snapshots (P0E cache),
all embedding tensors (P2E skip), and the S4 search+CUI caches — with the
caches seeded, S4 issues zero UTS requests and never loads SapBERT (verified:
5,427-entity rerun set ⊂ 6,990-entry cache superset). `UMLS_API_KEY` must
still be present in the environment (any placeholder value works offline;
the check precedes cache lookup).

## Repository layout

```
sc_config.py            single configuration source (paths, gates, SHA baseline)
run_all.py              orchestrator, 21 registered steps (P0E…S29)
scripts/                all pipeline scripts (incl. report producers moved
                        from cache/: _l1_precision, _calib_preflight,
                        _s26_flag_audit, _s26_flag_mining)
vocab/                  screening vocabularies v3.1/v3.2 + unit tests
qc/                     browser/node QC regression tools for the annotation
                        HTML (manual QC evidence; no runtime dependency)
external/title_pipeline/  vendored byte-identical upstream modules (3 files,
                        see PROVENANCE.md for SHA256 + consumption surface)
output/reports/         all 36 registered JSON/CSV reports (numeric evidence chain)
output/gate_samples/    annotation tools, blind samples, exports, gate samples
output/input_manifest.json  SHA256 baseline of the 22 read-only inputs
```

Not tracked (regenerable): `data/`, `cache/`, `output/figures/`,
`output/tables/` (rebuilt by s29), logs and checkpoints.

## Data availability

- Code (this repository): archived at Zenodo, **DOI-1: [10.5281/zenodo.21873625](https://doi.org/10.5281/zenodo.21873625)** (all versions: [10.5281/zenodo.21873624](https://doi.org/10.5281/zenodo.21873624)).
- Frozen inputs (28.58 GB, 21 tar volumes + PROVENANCE manifest): companion Zenodo record, **DOI-2: [10.5281/zenodo.21875871](https://doi.org/10.5281/zenodo.21875871)**.
- Source data are public: NIH RePORTER/ExPORTER (U.S. federal public domain,
  17 U.S.C. §105; pulled 2026-07-18/2026-07-20) and CORDIS official dumps
  (© European Union, CC BY 4.0; dump vintage 2026-06-12). Per-file SHA256 and
  provenance are registered in the data record's PROVENANCE manifest.

## License

Code: MIT (see `LICENSE`). Reports and gate-sample artifacts: CC BY 4.0.
Upstream data remain under their original terms (public domain / CC BY 4.0).
