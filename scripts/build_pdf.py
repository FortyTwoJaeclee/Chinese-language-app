#!/usr/bin/env python3
'''
Stage 4-A: Playwright-based HSK 3.0 (2025) Level PDF Workbook Builder
---------------------------------------------------------------------
Consumes the pre-normalized master_hsk30_2025.json (0..1024 top-left coords)
and builds print-ready, level-split PDF workbooks with:
  - Step-by-step stroke order diagrams (current stroke highlighted + median direction arrow)
  - 10-box Tianzige (田字格) writing grid: 1 reference + 3 light trace + 6 blank
  - 1:N traditional variants with Unihan kHangul & Korean hun-eum
  - Polyphone readings & ko-zh meaning divergence warning badges

Usage:
  python3 scripts/build_pdf.py --input master_hsk30_2025.json --out-dir dist/pdf
  python3 scripts/build_pdf.py --catalog pwa/data/catalog.json --category hsk --level 1 --handwritten-only
  python3 scripts/build_pdf.py --input master_hsk30_2025.json --html-only
'''

from __future__ import annotations

import argparse
import html
import json
import math
import shutil
import subprocess
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, List, Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))

from lib.geometry import is_safe_path_d  # noqa: E402


def _band(c: Dict[str, Any]) -> str:
    return c.get("hsk_band") or str(c["hsk_level"])


def _check_paths(c: Dict[str, Any]) -> None:
    for d in c["geometry"]["strokes"]:
        if not is_safe_path_d(d):
            raise ValueError(f"unsafe SVG path data for {c.get('char')!r}")


def _esc(text: Any) -> str:
    return html.escape("" if text is None else str(text))


def _render_median_arrow(median_pts: List[List[float]], color: str = "#DC2626") -> str:
    '''Render directional dashed centerline and arrowhead from normalized medians.'''
    if len(median_pts) < 2:
        return ""
    pts_str = " ".join(f"{x:.1f},{y:.1f}" for x, y in median_pts)
    x1, y1 = median_pts[-2]
    x2, y2 = median_pts[-1]
    angle = math.atan2(y2 - y1, x2 - x1)
    head_len = 68.0
    spread = math.radians(28.0)
    ax1 = x2 - head_len * math.cos(angle - spread)
    ay1 = y2 - head_len * math.sin(angle - spread)
    ax2 = x2 - head_len * math.cos(angle + spread)
    ay2 = y2 - head_len * math.sin(angle + spread)
    sx, sy = median_pts[0]
    return (
        f'<polyline points="{pts_str}" fill="none" stroke="{color}" stroke-width="26" '
        f'stroke-dasharray="42 28" stroke-linecap="round" stroke-linejoin="round" opacity="0.9"/>'
        f'<circle cx="{sx:.1f}" cy="{sy:.1f}" r="34" fill="{color}"/>'
        f'<polygon points="{x2:.1f},{y2:.1f} {ax1:.1f},{ay1:.1f} {ax2:.1f},{ay2:.1f}" fill="{color}"/>'
    )


def render_stroke_steps_html(char_obj: Dict[str, Any]) -> str:
    '''Generate step-by-step progressive stroke order SVGs (no runtime Y-flip needed).'''
    geom = char_obj["geometry"]
    strokes = geom["strokes"]
    medians = geom["medians"]
    if not strokes:
        return '<div class="svg-missing-badge">SVG 획순 데이터 미수록 (수동 검수 대상)</div>'

    items: List[str] = []
    for step_idx in range(len(strokes)):
        prev_paths = "".join(
            f'<path d="{strokes[k]}" fill="#1E293B"/>' for k in range(step_idx)
        )
        curr_path = f'<path d="{strokes[step_idx]}" fill="#DC2626"/>'
        arrow = _render_median_arrow(medians[step_idx], color="#991B1B") if step_idx < len(medians) else ""
        items.append(
            f'''<div class="step-box">
  <span class="step-num">{step_idx + 1}</span>
  <svg viewBox="0 0 1024 1024" class="step-svg" aria-hidden="true">
    <line x1="512" y1="0" x2="512" y2="1024" stroke="#E2E8F0" stroke-width="14" stroke-dasharray="28 24"/>
    <line x1="0" y1="512" x2="1024" y2="512" stroke="#E2E8F0" stroke-width="14" stroke-dasharray="28 24"/>
    {prev_paths}
    {curr_path}
    {arrow}
  </svg>
</div>'''
        )
    return '<div class="stroke-steps">' + "".join(items) + "</div>"


def render_tianzige_cell(strokes: List[str], medians: List[List[float]], mode: str) -> str:
    '''Render one Tianzige (田字格) cell: ref | trace | blank.'''
    content = ""
    if mode == "ref" and strokes:
        paths = "".join(f'<path d="{d}" fill="#0F172A"/>' for d in strokes)
        starts = "".join(
            f'<circle cx="{m[0][0]:.1f}" cy="{m[0][1]:.1f}" r="22" fill="#EF4444" opacity="0.75"/>'
            for m in medians if m
        )
        content = paths + starts
    elif mode == "trace" and strokes:
        content = "".join(f'<path d="{d}" fill="#CBD5E1"/>' for d in strokes)

    cell_cls = f"tzg-cell tzg-{mode}"
    return f'''<div class="{cell_cls}">
  <svg viewBox="0 0 1024 1024" class="tzg-svg" aria-hidden="true">
    <line x1="512" y1="0" x2="512" y2="1024" stroke="#F1A7A7" stroke-width="12" stroke-dasharray="26 22"/>
    <line x1="0" y1="512" x2="1024" y2="512" stroke="#F1A7A7" stroke-width="12" stroke-dasharray="26 22"/>
    <line x1="0" y1="0" x2="1024" y2="1024" stroke="#F8D7DA" stroke-width="8" stroke-dasharray="20 26"/>
    <line x1="1024" y1="0" x2="0" y2="1024" stroke="#F8D7DA" stroke-width="8" stroke-dasharray="20 26"/>
    {content}
  </svg>
</div>'''


def render_character_card(c: Dict[str, Any]) -> str:
    strokes = c["geometry"]["strokes"]
    medians = c["geometry"]["medians"]

    badges: List[str] = [f'<span class="badge badge-lvl">HSK {_esc(_band(c))}급</span>']
    if c.get("is_handwritten"):
        badges.append('<span class="badge badge-hw">필기 지정</span>')
    if c.get("is_polyphone"):
        badges.append('<span class="badge badge-poly">다음자(多音字)</span>')
    if c["qa_flags"].get("has_1_to_n_traditional"):
        badges.append('<span class="badge badge-1n">1:N 번체 주의</span>')
    if c["qa_flags"].get("has_meaning_divergence_ko_zh"):
        badges.append('<span class="badge badge-div">한·중 의미 차이</span>')

    readings_html = []
    for r in c["readings"]:
        meanings = ", ".join(r["modern_meanings_ko"])
        pos = "/".join(r.get("pos") or [])
        pos_tag = f'<span class="pos-tag">{_esc(pos)}</span>' if pos else ""
        note = f'<div class="usage-note">※ {_esc(r["usage_note_ko"])}</div>' if r.get("usage_note_ko") else ""
        readings_html.append(
            f'<div class="reading-row"><span class="pinyin">{_esc(r["pinyin"])}</span> {pos_tag} '
            f'<span class="meaning">{_esc(meanings)}</span>{note}</div>'
        )

    trad_rows = []
    for tv in c["traditional_variants"]:
        kh = "/".join(tv.get("unihan_khangul") or [])
        same_label = "간·번 동일" if tv["is_same_as_simplified"] else "번체"
        dist = f' — {_esc(tv["distinction_note_ko"])}' if tv.get("distinction_note_ko") else ""
        trad_rows.append(
            f'<span class="trad-chip"><strong>{_esc(tv["trad"])}</strong> '
            f'<small>({same_label} · Unihan:{_esc(kh)})</small> {_esc(tv["hun_eum_ko"])}{dist}</span>'
        )

    ex_rows = []
    for ex in c.get("examples", [])[:3]:
        trad_diff = f' <span class="ex-trad">({_esc(ex["trad_word"])})</span>' if ex["trad_word"] != ex["word"] else ""
        ex_rows.append(
            f'<div class="ex-item"><span class="ex-word">{_esc(ex["word"])}</span>{trad_diff} '
            f'<span class="ex-py">{_esc(ex["pinyin"])}</span> '
            f'<span class="ex-ko">{_esc(ex["meaning_ko"])}</span></div>'
        )

    grid_cells = (
        [render_tianzige_cell(strokes, medians, "ref")]
        + [render_tianzige_cell(strokes, medians, "trace") for _ in range(3)]
        + [render_tianzige_cell(strokes, medians, "blank") for _ in range(6)]
    )

    freq_str = f'빈도 #{c["frequency_rank"]}' if c.get("frequency_rank") else "빈도 미상"

    return f'''<section class="char-card">
  <div class="card-top">
    <div class="char-hero">
      <div class="char-index">#{c["id"]:04d}</div>
      <div class="char-glyph">{_esc(c["char"])}</div>
      <div class="char-sub">부수 {_esc(c["radical"])} · {c["stroke_count"]}획</div>
    </div>
    <div class="char-info">
      <div class="badge-row">{"".join(badges)} <span class="meta-right">{_esc(c["codepoint"])} · {freq_str}</span></div>
      <div class="readings-block">{"".join(readings_html)}</div>
      <div class="trad-block">{"".join(trad_rows)}</div>
      <div class="examples-block">{"".join(ex_rows)}</div>
    </div>
  </div>
  <div class="steps-wrap">
    <div class="steps-label">필순 ({c["stroke_count"]}획)</div>
    {render_stroke_steps_html(c)}
  </div>
  <div class="tzg-row">
    {"".join(grid_cells)}
  </div>
</section>'''


def build_level_html(level: str, chars: List[Dict[str, Any]], meta: Dict[str, Any]) -> str:
    hw_cnt = sum(1 for c in chars if c.get("is_handwritten"))
    poly_cnt = sum(1 for c in chars if c.get("is_polyphone"))
    trad_1n_cnt = sum(1 for c in chars if c["qa_flags"].get("has_1_to_n_traditional"))
    div_cnt = sum(1 for c in chars if c["qa_flags"].get("has_meaning_divergence_ko_zh"))
    cards_html = "\n".join(render_character_card(c) for c in chars)

    return f'''<!DOCTYPE html>
<html lang="ko">
<head>
<meta charset="UTF-8"/>
<title>HSK 3.0 (2025) {level}급 간체자 바로 쓰기 노트</title>
<style>
  @page {{
    size: A4 portrait;
    margin: 12mm 11mm 14mm 11mm;
    @bottom-center {{
      content: "HSK 3.0 (2025) {level}급 간체자 쓰기 노트  ·  " counter(page) " / " counter(pages);
      font-size: 8.5pt;
      color: #64748B;
      font-family: "Noto Sans KR", sans-serif;
    }}
  }}
  @page :first {{
    @bottom-center {{ content: none; }}
  }}
  * {{ box-sizing: border-box; }}
  body {{
    margin: 0;
    color: #0F172A;
    font-family: "Noto Sans KR", "Noto Sans CJK KR", "Malgun Gothic", sans-serif;
    -webkit-print-color-adjust: exact;
    print-color-adjust: exact;
  }}
  .cover {{
    page-break-after: always;
    height: 268mm;
    border: 2px solid #1E293B;
    border-radius: 10px;
    padding: 26mm 18mm;
    display: flex;
    flex-direction: column;
    justify-content: space-between;
    background: linear-gradient(180deg, #FFFDF5 0%, #FEF9E7 100%);
  }}
  .cover-tag {{
    display: inline-block;
    background: #DC2626;
    color: #FFF;
    font-weight: 700;
    font-size: 11pt;
    padding: 5px 14px;
    border-radius: 999px;
  }}
  .cover-title {{ margin: 16px 0 8px; font-size: 32pt; line-height: 1.2; font-weight: 800; color: #0F172A; }}
  .cover-sub {{ font-size: 13pt; color: #475569; }}
  .cover-stats {{ display: grid; grid-template-columns: repeat(4, 1fr); gap: 10px; margin-top: 24px; }}
  .stat-box {{ background: #FFF; border: 1px solid #CBD5E1; border-radius: 8px; padding: 12px; text-align: center; }}
  .stat-val {{ font-size: 20pt; font-weight: 800; color: #1E3A8A; }}
  .stat-lbl {{ font-size: 8.5pt; color: #64748B; margin-top: 4px; }}
  .cover-foot {{ font-size: 8.5pt; color: #475569; border-top: 1px solid #CBD5E1; padding-top: 10px; line-height: 1.6; }}
  .char-card {{
    border: 1px solid #CBD5E1;
    border-radius: 8px;
    padding: 8px 10px 9px;
    margin-bottom: 8px;
    background: #FFF;
    break-inside: avoid;
    page-break-inside: avoid;
  }}
  .card-top {{ display: flex; gap: 10px; align-items: stretch; }}
  .char-hero {{
    width: 78px;
    flex-shrink: 0;
    border: 1.5px solid #1E293B;
    border-radius: 6px;
    background: #F8FAFC;
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    padding: 4px;
  }}
  .char-index {{ font-size: 7pt; color: #64748B; font-family: monospace; }}
  .char-glyph {{ font-size: 36pt; line-height: 1.05; font-family: "Noto Sans SC", "Noto Sans CJK SC", serif; color: #0F172A; }}
  .char-sub {{ font-size: 7.5pt; color: #334155; margin-top: 2px; }}
  .char-info {{ flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 4px; }}
  .badge-row {{ display: flex; flex-wrap: wrap; align-items: center; gap: 4px; }}
  .meta-right {{ margin-left: auto; font-size: 7.5pt; color: #64748B; font-family: monospace; }}
  .badge {{ font-size: 7pt; font-weight: 700; padding: 1.5px 6px; border-radius: 4px; }}
  .badge-lvl {{ background: #1E3A8A; color: #FFF; }}
  .badge-hw {{ background: #DCFCE7; color: #166534; }}
  .badge-poly {{ background: #FEF3C7; color: #92400E; }}
  .badge-1n {{ background: #FEE2E2; color: #991B1B; }}
  .badge-div {{ background: #EDE9FE; color: #5B21B6; }}
  .reading-row {{ font-size: 9pt; line-height: 1.35; }}
  .pinyin {{ font-weight: 800; color: #1D4ED8; font-size: 10pt; }}
  .pos-tag {{ font-size: 7pt; background: #F1F5F9; color: #475569; padding: 0 4px; border-radius: 3px; }}
  .meaning {{ color: #0F172A; font-weight: 600; }}
  .usage-note {{ font-size: 7.5pt; color: #64748B; margin-left: 6px; }}
  .trad-block {{ display: flex; flex-wrap: wrap; gap: 6px; font-size: 8pt; }}
  .trad-chip {{ background: #F8FAFC; border: 1px solid #E2E8F0; border-radius: 4px; padding: 2px 6px; }}
  .examples-block {{ display: flex; flex-wrap: wrap; gap: 10px; font-size: 8pt; border-top: 1px dashed #E2E8F0; padding-top: 3px; }}
  .ex-word {{ font-weight: 700; font-family: "Noto Sans SC", "Noto Sans CJK SC", sans-serif; }}
  .ex-trad {{ color: #64748B; font-size: 7.5pt; }}
  .ex-py {{ color: #2563EB; }}
  .ex-ko {{ color: #334155; }}
  .steps-wrap {{ display: flex; align-items: center; gap: 6px; margin-top: 6px; padding-top: 5px; border-top: 1px solid #F1F5F9; }}
  .steps-label {{ font-size: 7.5pt; font-weight: 700; color: #475569; white-space: nowrap; }}
  .stroke-steps {{ display: flex; flex-wrap: wrap; gap: 4px; }}
  .step-box {{ position: relative; width: 30px; height: 30px; border: 1px solid #CBD5E1; border-radius: 3px; background: #FFF; }}
  .step-num {{ position: absolute; top: 1px; left: 2px; font-size: 6pt; font-weight: 700; color: #64748B; line-height: 1; }}
  .step-svg {{ width: 100%; height: 100%; display: block; }}
  .tzg-row {{ display: grid; grid-template-columns: repeat(10, 1fr); gap: 3px; margin-top: 6px; }}
  .tzg-cell {{ aspect-ratio: 1 / 1; border: 1.2px solid #D97777; background: #FFF; }}
  .tzg-ref {{ background: #FFFDF7; border-color: #B91C1C; }}
  .tzg-svg {{ width: 100%; height: 100%; display: block; }}
  .svg-missing-badge {{ font-size: 7.5pt; color: #B91C1C; }}
</style>
</head>
<body>
  <section class="cover">
    <div>
      <span class="cover-tag">{_esc(meta.get("hsk_standard", "HSK 3.0 (2025)"))} 공식 기준</span>
      <h1 class="cover-title">손으로 익히는 중국어<br/>간체자 바로 쓰기 · {level}급</h1>
      <p class="cover-sub">전자가(田字格) 필순 연습 · 1:N 번체자 한국 훈음 · 다음자 및 한·중 의미 분화 수록</p>
      <div class="cover-stats">
        <div class="stat-box"><div class="stat-val">{len(chars)}</div><div class="stat-lbl">수록 한자</div></div>
        <div class="stat-box"><div class="stat-val">{hw_cnt}</div><div class="stat-lbl">필기 지정 한자</div></div>
        <div class="stat-box"><div class="stat-val">{poly_cnt}</div><div class="stat-lbl">다음자(多音字)</div></div>
        <div class="stat-box"><div class="stat-val">{trad_1n_cnt} / {div_cnt}</div><div class="stat-lbl">1:N 번체 / 의미 분화</div></div>
      </div>
    </div>
    <div class="cover-foot">
      <div><strong>SSOT:</strong> {_esc(meta.get("ssot_source"))} | <strong>Schema:</strong> v{_esc(meta.get("schema_version"))}</div>
      <div><strong>좌표 정규화:</strong> top-left 0..1024 ({_esc(meta.get("coordinate_system", {}).get("raw_transform_formula"))})</div>
      <div><strong>오픈소스 출처:</strong> krmanik/HSK-3.0, drkameleon/complete-hsk-vocabulary, Make Me a Hanzi, Unicode Unihan</div>
    </div>
  </section>
  {cards_html}
</body>
</html>'''


def load_records(master_path: Optional[Path] = None, catalog_path: Optional[Path] = None,
                 category: str = "hsk") -> tuple[Dict[str, Any], List[Dict[str, Any]]]:
    if catalog_path is not None:
        catalog = json.loads(catalog_path.read_text(encoding="utf-8"))
        pwa = catalog_path.parent.parent
        recs: List[Dict[str, Any]] = []
        meta: Dict[str, Any] = {}
        for ch in catalog["chunks"]:
            if ch["category"] != category:
                continue
            d = json.loads((pwa / ch["file"]).read_text(encoding="utf-8"))
            meta = meta or d["meta"]
            recs += d["characters"]
        return meta, recs
    data = json.loads(master_path.read_text(encoding="utf-8"))
    return data["meta"], data["characters"]


def build_pdfs(
    master_path: Optional[Path],
    out_dir: Path,
    target_levels: List[int] | None = None,
    handwritten_only: bool = False,
    html_only: bool = False,
    catalog_path: Optional[Path] = None,
    category: str = "hsk",
) -> List[Path]:
    meta, records = load_records(master_path, catalog_path, category)
    by_level: Dict[str, List[Dict[str, Any]]] = defaultdict(list)

    for c in records:
        if c.get("hsk_level") is None:
            continue  # ext_simp / traditional_only records have no HSK level
        if handwritten_only and not c.get("is_handwritten"):
            continue
        lvl = int(c["hsk_level"])
        if target_levels and lvl not in target_levels:
            continue
        _check_paths(c)
        by_level[_band(c)].append(c)

    out_dir.mkdir(parents=True, exist_ok=True)
    outputs: List[Path] = []
    html_files: List[tuple[str, Path]] = []

    for lvl in sorted(by_level.keys(), key=lambda b: int(b.split("-")[0])):
        chars = by_level[lvl]
        suffix = "_handwritten" if handwritten_only else ""
        html_path = out_dir / f"HSK30_2025_Level{lvl}{suffix}.html"
        html_path.write_text(build_level_html(lvl, chars, meta), encoding="utf-8")
        html_files.append((lvl, html_path))
        if html_only:
            outputs.append(html_path)

    if html_only:
        return outputs

    try:
        from playwright.sync_api import sync_playwright
        has_playwright = True
    except ImportError:
        has_playwright = False

    if has_playwright:
        with sync_playwright() as p:
            browser = p.chromium.launch()
            page = browser.new_page()
            for lvl, html_path in html_files:
                pdf_path = html_path.with_suffix(".pdf")
                page.goto(html_path.resolve().as_uri(), wait_until="networkidle")
                page.pdf(
                    path=str(pdf_path),
                    format="A4",
                    print_background=True,
                    prefer_css_page_size=True,
                )
                outputs.append(pdf_path)
                print(f"[PDF] Generated {pdf_path} (via Playwright)")
            browser.close()
    else:
        chromium_bin = (
            shutil.which("chromium-browser")
            or shutil.which("chromium")
            or shutil.which("google-chrome")
        )
        if not chromium_bin:
            raise RuntimeError(
                "Neither Python 'playwright' nor system Chromium ('chromium-browser'/'chromium'/'google-chrome') is available."
            )
        for lvl, html_path in html_files:
            pdf_path = html_path.with_suffix(".pdf")
            subprocess.run(
                [
                    chromium_bin,
                    "--headless",
                    "--disable-gpu",
                    "--no-sandbox",
                    "--print-to-pdf-no-header",
                    f"--print-to-pdf={pdf_path.resolve()}",
                    html_path.resolve().as_uri(),
                ],
                check=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            outputs.append(pdf_path)
            print(f"[PDF] Generated {pdf_path} (via {Path(chromium_bin).name})")

    return outputs


def main() -> None:
    parser = argparse.ArgumentParser(description="Playwright HSK 3.0 Level PDF Builder")
    src = parser.add_mutually_exclusive_group(required=True)
    src.add_argument("--input", type=Path, help="Path to a master JSON (e.g. dist/master_all.json)")
    src.add_argument("--catalog", type=Path, help="Path to pwa/data/catalog.json")
    parser.add_argument("--category", default="hsk", choices=["hsk"], help="Catalog category to render")
    parser.add_argument("--out-dir", type=Path, default=Path("dist/pdf"))
    parser.add_argument("--level", type=int, nargs="*", help="Filter HSK levels (e.g. --level 1 2; 7 = band 7-9)")
    parser.add_argument("--handwritten-only", action="store_true")
    parser.add_argument("--html-only", action="store_true", help="Export print HTML without invoking Playwright")
    args = parser.parse_args()

    out = build_pdfs(
        master_path=args.input,
        out_dir=args.out_dir,
        target_levels=args.level,
        handwritten_only=args.handwritten_only,
        html_only=args.html_only,
        catalog_path=args.catalog,
        category=args.category,
    )
    print(f"Done. Generated {len(out)} artifact(s) in {args.out_dir}")


if __name__ == "__main__":
    main()
