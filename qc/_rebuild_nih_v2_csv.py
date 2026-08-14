# -*- coding: utf-8 -*-
"""重建 nih_all_2017-2026_v2.csv(2026-08-13 用户裁定:旧件与宇宙对不上[-1,522],从源重建)
唯一数据输入源 = D:\\education\\sources(用户钉死):
  - nih\\reporter_universe_2017_2026\\*.jsonl(418 件,2026-07-20 拉取)
  - nih\\backfill_applid_24fields\\abstracts_2017_2026\\batch_*.jsonl(1,466 件)
粒度:appl_id 首见去重(排序文件序)→ 预期 732,707 行。
列:appl_id(新增首列,用户裁定)|项目名称|关键词(摘要左连,无则空)|项目类型|层级|财年|机构|金额(美元)|IC
  层级规则=TIER1_ACT(stem_cell vocab 单源;已对旧列 731,185/731,185 逐位复现验证)
输出:先写 .new,QC 过后再换名入位(不直接覆写)。
"""
import csv, glob, json, os, sys, time

SRC = r'D:\education\sources'
VOCAB_P = os.environ.get('STEM_CELL_VOCAB',
                         r'D:\education\phase_c\stem-cell-funding\vocab\vocab_v3.2_2026-07-24.json')
# 注:本脚本系 2026-08-13 实际重建时所用;OUT/VOCAB_P 默认值为当时路径留证,
# 复跑请用环境变量改指(本仓 vocab/ 与 stem_cell_v2_inputs/formal/data/)。
OUT = os.environ.get('NIH_V2_OUT',
                     r'F:\education\fund\formal\data\nih_all_2017-2026_v2.csv.new')

def log(m): print(f'[{time.strftime("%H:%M:%S")}] {m}', flush=True)

def main():
    t0 = time.time()
    T1 = set(json.load(open(VOCAB_P, encoding='utf-8'))['tier1_activity_codes_nih'])

    # ---- 1. 摘要映射(首个非空摘要胜) ----
    amap = {}
    files = sorted(glob.glob(os.path.join(SRC, r'nih\backfill_applid_24fields\abstracts_2017_2026', 'batch_*.jsonl')))
    for i, fp in enumerate(files):
        with open(fp, encoding='utf-8') as fh:
            for line in fh:
                r = json.loads(line)
                a = str(r.get('appl_id'))
                tx = r.get('abstract_text') or ''
                if tx and a not in amap:
                    amap[a] = tx
        if (i + 1) % 300 == 0:
            log(f'摘要 {i+1}/{len(files)} 映射 {len(amap):,}')
    log(f'摘要映射成 {len(amap):,} 键 ({time.time()-t0:.0f}s)')

    # ---- 2. 宇宙首见去重 + 流式写出 ----
    seen = set()
    n_in = n_dup = n_out = n_abs = 0
    ufs = sorted(glob.glob(os.path.join(SRC, r'nih\reporter_universe_2017_2026', '*.jsonl')))
    with open(OUT, 'w', encoding='utf-8-sig', newline='') as fo:
        w = csv.writer(fo, lineterminator='\n')
        w.writerow(['appl_id', '项目名称', '关键词', '项目类型', '层级', '财年', '机构', '金额(美元)', 'IC'])
        for i, fp in enumerate(ufs):
            with open(fp, encoding='utf-8') as fh:
                for line in fh:
                    r = json.loads(line)
                    n_in += 1
                    a = str(r['appl_id'])
                    if a in seen:
                        n_dup += 1
                        continue
                    seen.add(a)
                    code = r.get('activity_code') or ''
                    amt = r.get('award_amount')
                    if amt is None:
                        amt_s = '0'
                    elif float(amt) == int(float(amt)):
                        amt_s = str(int(float(amt)))
                    else:
                        amt_s = str(round(float(amt), 2))
                    abst = amap.get(a, '')
                    n_abs += bool(abst)
                    w.writerow([
                        a,
                        (r.get('project_title') or '').strip(),
                        abst,
                        code,
                        '基础研究' if code in T1 else '战略性资助',
                        int(r['fiscal_year']),
                        (r.get('organization') or {}).get('org_name', ''),
                        amt_s,
                        (r.get('agency_ic_admin') or {}).get('abbreviation', ''),
                    ])
                    n_out += 1
            log(f'宇宙 {i+1}/{len(ufs)} 出 {n_out:,} ({time.time()-t0:.0f}s)')
    log(f'完成:入 {n_in:,} 去重丢 {n_dup:,} 出 {n_out:,} 有摘要 {n_abs:,} 无摘要 {n_out-n_abs:,} 耗时 {time.time()-t0:.0f}s → {OUT}')

if __name__ == '__main__':
    main()
