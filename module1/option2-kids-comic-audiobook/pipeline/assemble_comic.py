"""Assemble the comic PDF from panel PNGs + story.json (Pepper & Carrot style).

Layout (per page_plan.md):
  Page 1: 1,2,3    wide-top / two-small-bottom
  Page 2: 4,5,6    wide-top / two-small-bottom
  Page 3: 7,8,9,10 wide-top / two-mid / wide-bottom
  Page 4: 11,12,13,14  wide-top / two-mid / wide-bottom
  Page 5: 15,16    two large side-by-side
  Page 6: 17       FULL-PAGE SPLASH
  Page 7: 18,19,20,21  wide-top / two-mid / wide-bottom
  Page 8: 22,23,24 wide-top / two-small-bottom
  Page 9: 25       FULL-PAGE SPLASH

Per-panel text (no text rendered in the art):
  - caption box (top-left, cream): scene title + first narration line
  - speech bubble (top-right, white): first dialogue line + speaker name

Dynamic panels (3,5,7,12,15,20,22) overflow their frame ("break the frame").
Output: one 8.5x11in page per comic page, via Stirling-PDF (or CDP fallback —
the caller passes the converter function).
"""
from __future__ import annotations

import html
import re
from pathlib import Path

# page -> list of (panel_no, size) ; size: wide|small|mid|splash
PAGES = [
    [(1, "wide"), (2, "small"), (3, "small")],
    [(4, "wide"), (5, "small"), (6, "small")],
    [(7, "wide"), (8, "mid"), (9, "mid"), (10, "wide")],
    [(11, "wide"), (12, "mid"), (13, "mid"), (14, "wide")],
    [(15, "mid"), (16, "mid")],
    [(17, "splash")],
    [(18, "wide"), (19, "mid"), (20, "mid"), (21, "wide")],
    [(22, "wide"), (23, "small"), (24, "small")],
    [(25, "splash")],
]
DYNAMIC = {3, 5, 7, 12, 15, 20, 22}


def _clip(text: str, n: int) -> str:
    text = re.sub(r"\s+", " ", text).strip()
    return text if len(text) <= n else text[: n - 1].rstrip() + "…"


def _panel_content(scene: dict) -> tuple[str, str, str]:
    """Return (caption_html, bubble_text, speaker_name)."""
    narr = next((l["text"] for l in scene["lines"] if l["speaker"] == "narrator"), "")
    cap = f"{scene['title']}<br><span>{_clip(narr, 200)}</span>"
    dial = next((l for l in scene["lines"] if l["speaker"] != "narrator"), None)
    if dial:
        name = dial["speaker"].replace("_", " ").title()
        return cap, _clip(dial["text"], 120), name
    return cap, "", ""


def build_html(story: dict, panels_dir: Path, out_html: Path) -> Path:
    scenes = {s["panel"]: s for s in story["scenes"]}
    pages_html = []
    for pno, page in enumerate(PAGES, 1):
        cells = []
        for panel_no, size in page:
            scene = scenes[panel_no]
            cap, bubble, name = _panel_content(scene)
            img = (panels_dir / f"panel_{panel_no:02d}.png").name
            dyn = " dynamic" if panel_no in DYNAMIC else ""
            if size == "splash":
                cells.append(f"""
      <div class="cell splash">
        <img src="{img}" alt="{html.escape(scene['title'])}">
        <div class="cap splash-cap"><b>{html.escape(scene['title'])}</b><br>
        <span>{html.escape(_clip(next((l['text'] for l in scene['lines'] if l['speaker']=='narrator'), ''), 200))}</span></div>
      </div>""")
            else:
                bubble_html = ""
                if bubble:
                    bubble_html = (f'<div class="bubble"><i>{html.escape(name)}:</i> '
                                   f'{html.escape(bubble)}</div>')
                cells.append(f"""
      <div class="cell {size}{dyn}">
        <img src="{img}" alt="{html.escape(scene['title'])}">
        <div class="cap"><b>{html.escape(scene['title'])}</b><br><span>{html.escape(_clip(next((l['text'] for l in scene['lines'] if l['speaker']=='narrator'), ''), 200))}</span></div>
        {bubble_html}
      </div>""")
        pages_html.append(f"""
  <section class="page">
    <div class="page-title">{html.escape(story['title'])} &nbsp;·&nbsp; page {pno}</div>
    <div class="grid {page[0][1] if len(page) == 1 else 'g' + str(len(page))}">{''.join(cells)}
    </div>
  </section>""")

    doc = f"""<!DOCTYPE html>
<html><head><meta charset="utf-8"><title>{html.escape(story['title'])}</title>
<style>
@page {{ size: 8.5in 11in; margin: 0; }}
* {{ box-sizing: border-box; }}
body {{ margin: 0; font-family: Georgia, 'Times New Roman', serif; background: #fff; }}
.page {{ width: 8.5in; height: 11in; padding: 0.35in 0.4in; page-break-after: always;
        display: flex; flex-direction: column; position: relative; }}
.page:last-child {{ page-break-after: auto; }}
.page-title {{ font-size: 10pt; color: #8a7f6a; letter-spacing: 2px; text-transform: uppercase;
              text-align: center; margin-bottom: 8px; }}
.grid {{ flex: 1; display: grid; gap: 10px; min-height: 0; }}
.grid.g3 {{ grid-template-columns: 1fr 1fr; grid-template-rows: 1.4fr 1fr; }}
.grid.g3 .cell.wide {{ grid-column: 1 / -1; }}
.grid.g4 {{ grid-template-columns: 1fr 1fr; grid-template-rows: 1.2fr 1fr 1.2fr; }}
.grid.g4 .cell.wide {{ grid-column: 1 / -1; }}
.grid.g2 {{ grid-template-columns: 1fr 1fr; grid-template-rows: 1fr; }}
.grid.g1 {{ grid-template-columns: 1fr; grid-template-rows: 1fr; }}
.cell {{ position: relative; border: 4px solid #1a1a1a; background: #fff;
        overflow: hidden; border-radius: 3px; min-height: 0; }}
.cell.dynamic {{ overflow: visible; z-index: 2; }}
.cell img {{ width: 100%; height: 100%; object-fit: cover; display: block; }}
.cell.dynamic img {{ width: 106%; height: 106%; position: relative; left: -3%; top: -3%; }}
.cell.splash {{ border: none; }}
.cell.splash img {{ width: 100%; height: 100%; }}
.cap {{ position: absolute; top: 8px; left: 8px; right: 8px;
       background: #fff6dd; border: 2.5px solid #1a1a1a; padding: 6px 9px;
       font-size: 10.5pt; line-height: 1.25; border-radius: 2px; }}
.cap b {{ font-size: 11.5pt; }}
.cap span {{ color: #4a4a4a; font-size: 9.5pt; }}
.splash-cap {{ top: auto; bottom: 14px; left: 14px; right: auto; max-width: 70%;
              font-size: 13pt; padding: 10px 14px; }}
.splash-cap b {{ font-size: 16pt; }}
.splash-cap span {{ font-size: 11pt; }}
.bubble {{ position: absolute; bottom: 8px; right: 8px; max-width: 46%;
          background: #fff; border: 2.5px solid #1a1a1a; padding: 6px 9px;
          font-size: 10pt; line-height: 1.25; border-radius: 14px; }}
.bubble i {{ font-style: italic; color: #6b5b3e; }}
</style></head><body>{''.join(pages_html)}
</body></html>"""
    out_html = Path(out_html)
    out_html.parent.mkdir(parents=True, exist_ok=True)
    out_html.write_text(doc)
    return out_html
