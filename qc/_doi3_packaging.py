# -*- coding: utf-8 -*-
"""DOI-3 packaging generator (2026-08-18, revision 2)

DOI-3 is the missing-input addendum to DOI-2 (Zenodo 10.5281/zenodo.21875871).
It packages the master-line and rescreen-line inputs that DOI-2 does not contain.
Files already in DOI-2 are intentionally excluded (hash-verified, not re-packed).

Revision 2 changes (publication-grade audit 2026-08-18):
  - every tar member arcname now carries its target root, so no bare `output/` or
    `vocab/` prefix can be extracted into the wrong tree or overwrite a same-named
    authoritative report;
  - a fifth volume archives the v3.0-inherited report set that S31B reads (these
    files are not present in any git history and therefore must travel with the
    data package);
  - PROVENANCE records a per-file role/target_root and an explicit reconstruction
    map; README contains the same map.

Layout:
  doi3_vol01_master_formal_csv_a.tar    first 1,900,000,000 bytes of the CSV tar stream
  doi3_vol02_master_formal_csv_b.tar    remaining bytes of the same CSV tar stream
  doi3_vol03_master_incremental_5.tar   five master incremental files
  doi3_vol04_rescreen_addendum.tar      v3.0 baseline, frozen vocabularies, legacy evidence
  doi3_vol05_rescreen_inherited_v30.tar the ten v3.0-inherited reports read by S31B
  README.md / PROVENANCE.json           uploaded alongside the volumes (not inside tars)

The formal CSV is split at the byte level of one enclosing tar stream, never at a row
boundary: vol01 + vol02 concatenated in order reconstruct the exact tar stream.
PROVENANCE.json records per-volume SHA-256, the full-stream SHA-256, the raw CSV
SHA-256, and a CSV record-count check (732,707 rows x 9 columns) from the readback.

Metadata hygiene: every tar member uses a package-relative arcname only, uid/gid=0,
empty owner/group, and a fixed mtime (0). No absolute paths, host/user names, or local
timestamps enter the tar headers. PROVENANCE.json contains relative paths only.
"""

import csv
import hashlib
import io
import json
import os
import sys
import tarfile
import tempfile
import time

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")

OUT = r"D:\education\fund\DOI3_PACKAGE_2026-08-18"
VOL_LIMIT = 1_900_000_000
CREATED = "2026-08-18"
DOI2_DOI = "10.5281/zenodo.21875871"

ROOTS = {
    "inputs": r"D:\education\fund\stem_cell_v2_inputs",
    "master": r"D:\education\fund\stem_cell",
    "v2": r"D:\education\fund\stem_cell_v2",
    "legacy": r"D:\education\fund\stem_cell_rescreen",
}

# Frozen whitelist: (component, root, source_relative, expected_sha256, role, arcname).
# Nothing else may enter the package.
INV = [
    # A. master incremental -- formal CSV (split stream)
    ("master_formal_csv", "inputs", "formal/data/nih_all_2017-2026_v2.csv",
     "7a0e0b60b04406f89fec57cc0e9966ce1a0151d44dba828c3fbf236236d7cc36",
     "master_incremental", "stem_cell_v2_inputs/formal/data/nih_all_2017-2026_v2.csv"),
    # B. master incremental -- remaining five files (vol03)
    ("master_incremental_5", "inputs", "cache_seeds/reporter_universe_2014_2016.parquet",
     "1f2d6dc2d2585c43b43e417179406cdccd4650a2a2bd30da5a66ac9d89acad04",
     "master_incremental", "stem_cell_v2_inputs/cache_seeds/reporter_universe_2014_2016.parquet"),
    ("master_incremental_5", "inputs", "cache_seeds/lca_abs_hits.json",
     "8af3f4b1981922fd0ebd685037cfd5ec917335262e10209600ae1dcf36aeef51",
     "master_incremental", "stem_cell_v2_inputs/cache_seeds/lca_abs_hits.json"),
    ("master_incremental_5", "inputs", "cache_seeds/s4b_umls_dict.json",
     "69bcae5e70b25a482e4d09e7dfcba10a81cb09e8dd9c06750e3eeb4ce90ca199",
     "master_incremental", "stem_cell_v2_inputs/cache_seeds/s4b_umls_dict.json"),
    ("master_incremental_5", "inputs", "gate_samples_seeds/precision_400_annotation_export.csv",
     "65997651922c746a48de68155717c687d8c9e8baa49e36c77c447d820e1fc935",
     "master_incremental", "stem_cell_v2_inputs/gate_samples_seeds/precision_400_annotation_export.csv"),
    ("master_incremental_5", "inputs", "gate_samples_seeds/precision_400_annotation_export_retest.csv",
     "c3f6f80bc07aec4a15a06fd52c17ecb2ba61f71a10846eeb1d9ebc136b39d7a2",
     "master_incremental", "stem_cell_v2_inputs/gate_samples_seeds/precision_400_annotation_export_retest.csv"),
    # C. rescreen baseline -- five V30-side reports + master vocab v3.1 (vol04)
    ("rescreen_addendum", "master", "output/reports/groups_v3_report.json",
     "9c37f8ee6ca243776848a8034b2e5a64e91280f3718f3316d7c09f20815f81a9",
     "v30_baseline", "stem_cell_v30_root/output/reports/groups_v3_report.json"),
    ("rescreen_addendum", "master", "output/reports/lca_report.json",
     "c3334d36e9a0356d87e33eeaeab4a7255297748f40141a0d7091ba6614f0c8a6",
     "v30_baseline", "stem_cell_v30_root/output/reports/lca_report.json"),
    ("rescreen_addendum", "master", "output/reports/era_lca_report.json",
     "93c6bf1ddcbdb95589a4d8e3e23ede60e8faea6c066e9ee7ed6fb797cd22c271",
     "v30_baseline", "stem_cell_v30_root/output/reports/era_lca_report.json"),
    ("rescreen_addendum", "master", "output/reports/s20_cells_report.json",
     "0f0891487beb6a9e0b12922e94f459f471a2e643d9010f76c3598e2abbb8bb39",
     "v30_baseline", "stem_cell_v30_root/output/reports/s20_cells_report.json"),
    ("rescreen_addendum", "master", "output/reports/s21_sw2_main.json",
     "4ee8eefd7325b342cec271babd007ab20f3dda3f28e84363604844426c4a6121",
     "v30_baseline", "stem_cell_v30_root/output/reports/s21_sw2_main.json"),
    ("rescreen_addendum", "master", "vocab/vocab_v3.1_2026-07-23.json",
     "6442830163e80c078178e4ca17da8897942f5cdf98b786836f5e45cae3cf2571",
     "v30_baseline", "stem_cell_v30_root/vocab/vocab_v3.1_2026-07-23.json"),
    # D. rescreen frozen vocabularies -- rescreen-repo authoritative copies (vol04)
    ("rescreen_addendum", "v2", "vocab/vocab_v3.2_2026-07-24.json",
     "89221bc854942f2be358d7ae76a758925d24b0227e7fcef6bfa52400dd6268b3",
     "frozen_vocab", "stem_cell_v2_rescreen/vocab/vocab_v3.2_2026-07-24.json"),
    ("rescreen_addendum", "v2", "vocab/vocab_v3.3_2026-08-10.json",
     "f77caa56bda34cd32ac75d625bb712dc7656915a89c89134ad5a2f781e170e87",
     "frozen_vocab", "stem_cell_v2_rescreen/vocab/vocab_v3.3_2026-08-10.json"),
    # E. legacy sensitivity-arm evidence (vol04, superseded marker in README)
    ("rescreen_addendum", "legacy", "output/gate_samples/precision_400_annotation_export_v33.csv",
     "cb02cc2335c6be99593b281d01c9a740565e5dbcb18a75a08578c64ddf0b2138",
     "legacy_superseded", "legacy_campaign_v33/output/gate_samples/precision_400_annotation_export_v33.csv"),
    ("rescreen_addendum", "legacy", "output/reports/l1_precision_report_v33.json",
     "4d9b8a86f71218a3181691863f0c8beae22fc55037ed922d793ca0371eb0e4a5",
     "legacy_superseded", "legacy_campaign_v33/output/reports/l1_precision_report_v33.json"),
    # F. v3.0-inherited reports read by S31B (vol05; not in any git history)
    ("inherited_v30", "v2", "output/reports/v31_probes_report.json",
     "2a7eb78119a0f3334b405eccaab9bdf9ec641d916338ebd135fc2e1dae7e43cc",
     "inherited_v30", "stem_cell_v2_inherited/output/reports/v31_probes_report.json"),
    ("inherited_v30", "v2", "output/reports/s24_unified_numbers.json",
     "8c8c8f760e3906f13f46eb91abc3ecdc1ec29f5334573838e65768cde2a2205f",
     "inherited_v30", "stem_cell_v2_inherited/output/reports/s24_unified_numbers.json"),
    ("inherited_v30", "v2", "output/reports/s25_report.json",
     "1f17ddb525b737cf1cc5e4ffe7856a66a1c92b243d8e2ae67ba8b8c2c8bfbaec",
     "inherited_v30", "stem_cell_v2_inherited/output/reports/s25_report.json"),
    ("inherited_v30", "v2", "output/reports/s26_flags_report.json",
     "adc0f5e4c305111f91ba626bd3295cf075513210e9be0ae4a151b32557ce9fbd",
     "inherited_v30", "stem_cell_v2_inherited/output/reports/s26_flags_report.json"),
    ("inherited_v30", "v2", "output/reports/s26_cluster_audit.json",
     "7d29e3773030a4278b0c887deb6c269a2d72218a51e48a8467b2e1f5db2f9fb1",
     "inherited_v30", "stem_cell_v2_inherited/output/reports/s26_cluster_audit.json"),
    ("inherited_v30", "v2", "output/reports/s26_sw2_dual.json",
     "c8998e236a4828aa0fd09427bad1a324a7db74fb5149b3027f270c254c04e3c3",
     "inherited_v30", "stem_cell_v2_inherited/output/reports/s26_sw2_dual.json"),
    ("inherited_v30", "v2", "output/reports/s26_sw2_dual_report.json",
     "2589404ca32681b762158430dcf21e3f0fd9153fcd99fa0d76384b69653194d5",
     "inherited_v30", "stem_cell_v2_inherited/output/reports/s26_sw2_dual_report.json"),
    ("inherited_v30", "v2", "output/reports/s27_robustness_pack.json",
     "95bcf522577b55d02a68db26eeae2f4af0f0ce00857c9ded95d1321203c9ffc3",
     "inherited_v30", "stem_cell_v2_inherited/output/reports/s27_robustness_pack.json"),
    ("inherited_v30", "v2", "output/reports/s28_abstract_arm.json",
     "0ec9521119d6294977eaabad065714731744df08f89ddfb1fe3757871b48ed68",
     "inherited_v30", "stem_cell_v2_inherited/output/reports/s28_abstract_arm.json"),
    ("inherited_v30", "v2", "output/reports/s29_report.json",
     "c3138e61814a5ea80336272746f87ca18b1bf08465ae5b61b4066ed3e67fbf10",
     "inherited_v30", "stem_cell_v2_inherited/output/reports/s29_report.json"),
]

CSV_ARC = "stem_cell_v2_inputs/formal/data/nih_all_2017-2026_v2.csv"
CSV_SHA = INV[0][3]

RECONSTRUCTION = {
    "stem_cell_v2_inputs": {
        "from": ["doi3_vol01+doi3_vol02 (formal CSV)", "doi3_vol03"],
        "note": ("merge into the STEM_CELL_INPUTS root; the title_pipeline/ and sources/ "
                 "trees complete it from DOI-2"),
    },
    "stem_cell_v30_root": {
        "from": ["doi3_vol04 (reports + vocab_v3.1)", "DOI-2 stem_cell/data/*.parquet (4 files)"],
        "note": ("point STEM_CELL_V30_ROOT at this directory; copy the four parquet files "
                 "from DOI-2's stem_cell/data/ into data/"),
    },
    "stem_cell_v2_rescreen": {
        "from": ["doi3_vol04 (vocab_v3.2/vocab_v3.3)"],
        "note": ("frozen vocabulary copies for the rescreen checkout; also tracked in the "
                 "code repository, provided here for self-containment"),
    },
    "legacy_campaign_v33": {
        "from": ["doi3_vol04 (legacy evidence)"],
        "note": "archive-only; do not extract into the repository or the v3.0 root",
    },
    "stem_cell_v2_inherited": {
        "from": ["doi3_vol05"],
        "note": ("extract output/reports/* into the rescreen checkout before running S31B; "
                 "these v3.0-inherited reports are not present in any git history"),
    },
}


def sha256_file_stream(fp):
    h = hashlib.sha256()
    while True:
        b = fp.read(1 << 20)
        if not b:
            return h.hexdigest()
        h.update(b)


def neutral_tarinfo(arc, size):
    ti = tarfile.TarInfo(arc)
    ti.size = size
    ti.mode = 0o644
    ti.uid = 0
    ti.gid = 0
    ti.uname = ""
    ti.gname = ""
    ti.mtime = 0
    return ti


def assert_safe_arcname(arc):
    norm = arc.replace("\\", "/")
    assert not norm.startswith("/"), f"absolute arcname: {arc}"
    assert ":" not in norm, f"drive/colon in arcname: {arc}"
    assert ".." not in norm.split("/"), f"dotdot in arcname: {arc}"


class SplitSink:
    """Routes one byte stream into fixed-size segments (exact byte boundary)."""

    def __init__(self, out_dir, name_a, name_b, limit):
        self.paths = [os.path.join(out_dir, name_a), os.path.join(out_dir, name_b)]
        self.fp = open(self.paths[0], "wb")
        self.idx = 0
        self.limit = limit
        self.sizes = [0, 0]

    def write(self, b):
        view = memoryview(b)
        while len(view):
            if self.idx == 0 and self.sizes[0] >= self.limit:
                self.fp.close()
                self.idx = 1
                self.fp = open(self.paths[1], "wb")
            room = self.limit - self.sizes[self.idx]
            n = min(len(view), room)
            self.fp.write(view[:n])
            self.sizes[self.idx] += n
            view = view[n:]

    def flush(self):
        self.fp.flush()

    def close(self):
        self.fp.close()
        return self.sizes


def verify_baselines():
    bad = []
    for comp, root, rel, want, role, arc in INV:
        p = os.path.join(ROOTS[root], rel)
        if not os.path.isfile(p):
            bad.append((rel, "missing"))
            continue
        got_size = os.path.getsize(p)
        with open(p, "rb") as f:
            got_sha = sha256_file_stream(f)
        if got_sha != want:
            bad.append((rel, f"SHA mismatch {got_sha[:16]}..."))
        print(f"  [ok] {got_size:>14}  {got_sha[:16]}...  {arc}")
    print(f"[baseline verify] {len(INV)} files; failures={len(bad)}")
    for rel, why in bad:
        print(f"  FAIL {rel}: {why}")
    return not bad


def pack_csv_split():
    os.makedirs(OUT, exist_ok=True)
    name_a = "doi3_vol01_master_formal_csv_a.tar"
    name_b = "doi3_vol02_master_formal_csv_b.tar"
    sink = SplitSink(OUT, name_a, name_b, VOL_LIMIT)
    src = os.path.join(ROOTS["inputs"], "formal/data/nih_all_2017-2026_v2.csv")
    size = os.path.getsize(src)
    with tarfile.open(fileobj=sink, mode="w|", format=tarfile.PAX_FORMAT) as tar:
        with open(src, "rb") as f:
            tar.addfile(neutral_tarinfo(CSV_ARC, size), f)
    seg_sizes = sink.close()
    print(f"[pack csv] stream segments: {seg_sizes[0]:,} + {seg_sizes[1]:,} bytes")
    return [name_a, name_b]


def pack_group(component, members):
    os.makedirs(OUT, exist_ok=True)
    name = {
        "master_incremental_5": "doi3_vol03_master_incremental_5.tar",
        "rescreen_addendum": "doi3_vol04_rescreen_addendum.tar",
        "inherited_v30": "doi3_vol05_rescreen_inherited_v30.tar",
    }[component]
    recs = []
    with tarfile.open(os.path.join(OUT, name), "w|", format=tarfile.PAX_FORMAT) as tar:
        for m in members:
            assert_safe_arcname(m["arc"])
            with open(m["abs"], "rb") as f:
                tar.addfile(neutral_tarinfo(m["arc"], m["size"]), f)
            recs.append({"volume": name, "path": m["arc"], "bytes": m["size"],
                         "sha256": m["sha"], "role": m["role"],
                         "target_root": m["target"]})
    print(f"[pack group] {name}: {len(recs)} members")
    return name, recs


def readback_csv(name_a, name_b):
    tmp = tempfile.mkdtemp(prefix="doi3_readback_")
    try:
        combined = os.path.join(tmp, "combined.tar")
        with open(combined, "wb") as out:
            for p in (os.path.join(OUT, name_a), os.path.join(OUT, name_b)):
                with open(p, "rb") as f:
                    while True:
                        b = f.read(1 << 20)
                        if not b:
                            break
                        out.write(b)
        with tarfile.open(combined, "r|") as tar:
            members = [m for m in tar]
        assert len(members) == 1 and members[0].name == CSV_ARC, \
            f"unexpected members: {[m.name for m in members]}"
        m = members[0]
        extracted = os.path.join(tmp, "csv_out")
        with tarfile.open(combined, "r|") as tar:
            src = tar.extractfile(tar.next())
            with open(extracted, "wb") as out:
                while True:
                    b = src.read(1 << 20)
                    if not b:
                        break
                    out.write(b)
        with open(extracted, "rb") as f:
            got = sha256_file_stream(f)
        assert got == CSV_SHA, f"CSV readback SHA mismatch: {got[:16]}..."
        rows = 0
        bad_cols = 0
        with open(extracted, "r", encoding="utf-8-sig", newline="") as f:
            r = csv.reader(f)
            header = next(r)
            assert len(header) == 9 and header[0] == "appl_id", f"bad header {header}"
            for row in r:
                rows += 1
                if len(row) != 9:
                    bad_cols += 1
        assert rows == 732707, f"CSV row count {rows} != 732707"
        assert bad_cols == 0, f"CSV rows with bad column count: {bad_cols}"
        assert m.size == os.path.getsize(extracted) == 2055338499, "CSV size mismatch"
        return {"rows": rows, "columns": len(header), "sha256": got}
    finally:
        for p in os.listdir(tmp):
            os.remove(os.path.join(tmp, p))
        os.rmdir(tmp)


def readback_group(name, recs):
    seen = {}
    with tarfile.open(os.path.join(OUT, name), "r|") as tar:
        for m in tar:
            assert m.isfile(), f"non-file member {m.name}"
            h = hashlib.sha256()
            f = tar.extractfile(m)
            while True:
                b = f.read(1 << 20)
                if not b:
                    break
                h.update(b)
            seen[m.name] = (h.hexdigest(), m.size)
    expect = {r["path"]: (r["sha256"], r["bytes"]) for r in recs}
    assert seen == expect, \
        f"readback mismatch for {name}: seen={sorted(seen)} expected={sorted(expect)}"
    print(f"[readback] {name}: {len(seen)} members, all SHA-256 equal")
    return True


def volume_hashes(vol_names):
    recs = []
    for name in vol_names:
        p = os.path.join(OUT, name)
        with open(p, "rb") as f:
            h = sha256_file_stream(f)
        recs.append({"name": name, "bytes_on_disk": os.path.getsize(p), "sha256": h})
    return recs


def stream_hash(name_a, name_b):
    h = hashlib.sha256()
    n = 0
    for name in (name_a, name_b):
        with open(os.path.join(OUT, name), "rb") as f:
            while True:
                b = f.read(1 << 20)
                if not b:
                    break
                h.update(b)
                n += len(b)
    return h.hexdigest(), n


def build_readme(vol_info, n_files, total_bytes):
    lines = [
        "# DOI-3: missing-input addendum for the stem cell funding reproducibility chain",
        "",
        f"This record adds the inputs missing from DOI-2 ({DOI2_DOI}). It does not duplicate",
        "files already present in DOI-2; files verified as already archived there are excluded.",
        "The companion code, scripts, and their documentation are distributed through the code",
        "repository and are not part of this data package.",
        "",
        "## Contents",
        "",
        "| Volume | Content |",
        "|---|---|",
    ]
    for v in vol_info:
        lines.append(f"| {v['name']} | {v['note']} |")
    lines += [
        "",
        "`doi3_vol01_*_a.tar` and `doi3_vol02_*_b.tar` are two byte-segments of one tar stream",
        "(the formal CSV is one whole tar member inside it). They are not individually",
        "extractable. Reassemble in order first, then extract:",
        "",
        "Windows:",
        "```",
        "copy /b doi3_vol01_master_formal_csv_a.tar + doi3_vol02_master_formal_csv_b.tar master_formal_csv.tar",
        "tar -xf master_formal_csv.tar",
        "```",
        "macOS / Linux:",
        "```",
        "cat doi3_vol01_master_formal_csv_a.tar doi3_vol02_master_formal_csv_b.tar > master_formal_csv.tar",
        "tar -xf master_formal_csv.tar",
        "```",
        "The CSV was split at a byte boundary of the enclosing tar stream, never at a row",
        "boundary; concatenation reproduces the stream byte-for-byte. `PROVENANCE.json` records",
        "the per-volume SHA-256, the full-stream SHA-256, and a readback check of the reassembled",
        "CSV (732,707 rows x 9 columns). Volumes 03-05 are standalone tars.",
        "",
        "## Where each volume belongs (reconstruction map)",
        "",
        "| Target root | Sources | Action |",
        "|---|---|---|",
        "| `stem_cell_v2_inputs` | reassembled CSV + vol03 | merge into the `STEM_CELL_INPUTS` root; the `title_pipeline/` tree completes it from DOI-2 (`sources/` belongs to the separate `STEM_CELL_SOURCES` root, also from DOI-2) |",
        "| `stem_cell_v30_root` | vol04 (`output/reports/*`, `vocab/vocab_v3.1*`) + DOI-2 `stem_cell/data/*.parquet` | point `STEM_CELL_V30_ROOT` here; copy the four parquet files from DOI-2's `stem_cell/data/` into `data/` |",
        "| `stem_cell_v2_rescreen` | vol04 (`vocab/vocab_v3.2*`, `vocab_v3.3*`) | frozen vocabulary copies for the rescreen checkout (also tracked in the code repository; provided for self-containment) |",
        "| `legacy_campaign_v33` | vol04 (legacy evidence) | archive only; do not extract into the repository or the v3.0 root |",
        "| `stem_cell_v2_inherited` | vol05 | extract `output/reports/*` into the rescreen checkout before running S31B; these v3.0-inherited reports are not present in any git history |",
        "",
        "Note: `title_corpus_v4.parquet` is already in DOI-2 under `stem_cell/data/`; for the",
        "rescreen input chain it must be placed at `title_pipeline/data/title_corpus_v4.parquet`",
        "(or taken from the inputs package).",
        "",
        "## File notes",
        "",
        "`formal/data/nih_all_2017-2026_v2.csv` - the frozen S26-gate baseline: the NIH RePORTER",
        "2017-2026 universe, deduplicated by first-seen appl_id (732,707 rows; appl_id is the",
        "first column), built 2026-08-13 from the 2026-07-20 universe pull under `sources/`,",
        "with 2017-2026 abstracts left-joined. SHA-256 `7a0e0b60...`.",
        "",
        "legacy sensitivity-arm evidence (superseded): fresh 400-title round-1 human annotation,",
        "400/400 TRUE -> precision 1.0000, Wilson 95% [0.9905, 1.0000]. This is a different",
        "precision measure from the dry-chain S18D result - the frozen v3.0 400-record human",
        "anchor, reused without re-labelling and cross-validated against the v3.3 L3 G1 posterior",
        "(0.9533), gives human precision 0.9825 [0.9643, 0.9915] - and the two must not be",
        "conflated. Retained solely to document the manuscript sentence \"the arm's own fresh",
        "400-title round-1 read 400/400 TRUE\"; the frozen-anchor S18D result is the operative",
        "precision standard (ruling dated 2026-08-17).",
        "",
        "Rescreen-arm reporting discipline (registered 2026-08-11): the arm's own fresh-sample",
        "round-1 read is reported at the sensitivity layer and must not be treated as the same",
        "quantity as the Leg-1 human anchor.",
        "",
        "## Integrity",
        "",
        f"This record contains {n_files} data files ({total_bytes:,} bytes) in {len(vol_info)} volumes.",
        "`files[].sha256` in `PROVENANCE.json` is the SHA-256 of each raw file.",
        "`volumes[].sha256` is the SHA-256 of each uploaded tar stream. Tar headers are",
        "metadata-neutral: package-relative paths only, uid/gid 0, empty owner/group, fixed",
        "mtime; no absolute paths, host names, or local timestamps are embedded.",
        "",
    ]
    with open(os.path.join(OUT, "README.md"), "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines))


def main():
    t0 = time.time()
    print("[1/4] baseline verify (26-file frozen whitelist)")
    if not verify_baselines():
        print("ABORT: baseline verification failed")
        return 1
    print("[2/4] pack")
    a, b = pack_csv_split()
    groups = {"master_incremental_5": [], "rescreen_addendum": [], "inherited_v30": []}
    for comp, root, rel, sha, role, arc in INV:
        if rel == "formal/data/nih_all_2017-2026_v2.csv":
            continue
        target = arc.split("/", 1)[0]
        groups[comp].append({
            "rel": rel, "sha": sha, "size": os.path.getsize(os.path.join(ROOTS[root], rel)),
            "abs": os.path.join(ROOTS[root], rel), "arc": arc, "role": role,
            "target": target,
        })
    packed = []
    n3, recs3 = pack_group("master_incremental_5", groups["master_incremental_5"])
    packed.append(n3)
    n4, recs4 = pack_group("rescreen_addendum", groups["rescreen_addendum"])
    packed.append(n4)
    n5, recs5 = pack_group("inherited_v30", groups["inherited_v30"])
    packed.append(n5)
    print("[3/4] volume hashes")
    vol_hashes = volume_hashes([a, b, n3, n4, n5])
    stream_sha, stream_bytes = stream_hash(a, b)
    print(f"  csv stream: {stream_bytes:,} bytes, sha256 {stream_sha}")
    for v in vol_hashes:
        print(f"  {v['name']}: {v['bytes_on_disk']:,} bytes, sha256 {v['sha256']}")
    print("[4/4] readback verification")
    csv_check = readback_csv(a, b)
    readback_group(n3, recs3)
    readback_group(n4, recs4)
    readback_group(n5, recs5)
    csv_rec = {"volume": f"{a}+{b}", "path": CSV_ARC, "bytes": 2055338499,
               "sha256": CSV_SHA, "role": "master_incremental",
               "target_root": "stem_cell_v2_inputs"}
    files_rec = [csv_rec] + recs3 + recs4 + recs5
    prov = {
        "created": CREATED,
        "generator": "stem_cell_v2/qc/_doi3_packaging.py",
        "record": f"DOI-3 addendum to DOI-2 ({DOI2_DOI})",
        "n_files": len(files_rec),
        "n_volumes": len(vol_hashes),
        "total_bytes": sum(r["bytes"] for r in files_rec),
        "split_streams": [
            {
                "component": "master_formal_csv",
                "volumes": [a, b],
                "stream_bytes": stream_bytes,
                "stream_sha256": stream_sha,
                "member_sha256": CSV_SHA,
                "reassembly": "concatenate the volumes in listed order, then extract",
            }
        ],
        "reconstruction": RECONSTRUCTION,
        "volumes": [
            {"name": a, "component": "master_formal_csv", "segment": {"index": 1, "of": 2},
             "bytes_on_disk": vol_hashes[0]["bytes_on_disk"], "sha256": vol_hashes[0]["sha256"]},
            {"name": b, "component": "master_formal_csv", "segment": {"index": 2, "of": 2},
             "bytes_on_disk": vol_hashes[1]["bytes_on_disk"], "sha256": vol_hashes[1]["sha256"]},
            {"name": n3, "component": "master_incremental_5", "segment": None,
             "bytes_on_disk": vol_hashes[2]["bytes_on_disk"], "sha256": vol_hashes[2]["sha256"]},
            {"name": n4, "component": "rescreen_addendum", "segment": None,
             "bytes_on_disk": vol_hashes[3]["bytes_on_disk"], "sha256": vol_hashes[3]["sha256"]},
            {"name": n5, "component": "inherited_v30", "segment": None,
             "bytes_on_disk": vol_hashes[4]["bytes_on_disk"], "sha256": vol_hashes[4]["sha256"]},
        ],
        "files": files_rec,
        "verify_readback_pass": True,
        "verify_csv_readback": csv_check,
    }
    with open(os.path.join(OUT, "PROVENANCE.json"), "w", encoding="utf-8", newline="\n") as f:
        json.dump(prov, f, ensure_ascii=False, indent=1)
    build_readme(
        [
            {"name": a, "note": "segment 1/2 of the formal-CSV tar stream"},
            {"name": b, "note": "segment 2/2 of the formal-CSV tar stream"},
            {"name": n3, "note": "five master incremental files"},
            {"name": n4, "note": "v3.0 baseline reports/vocab, frozen vocabularies, legacy evidence"},
            {"name": n5, "note": "ten v3.0-inherited reports read by S31B"},
        ],
        len(files_rec), prov["total_bytes"],
    )
    print(f"[done] {time.time() - t0:.0f}s; README.md + PROVENANCE.json written; readback PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
