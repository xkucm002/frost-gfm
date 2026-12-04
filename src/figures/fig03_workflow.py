"""Fig. 2 (manuscript v8; file name kept): workflow schematic (no data). (a) inputs -> change scores -> evaluation;
(b) matched design: per baseline year Y, the reference set (four other baseline
years, centroid c_-Y), the pseudo-event score p_Y and the matched event score m_Y.

Text is set in runs on a shared baseline: plain and italic runs at 7 pt, mathtext
runs at 9.5 pt, so that mathtext subscripts (matplotlib: 70 % of the base size)
are 6.65 pt >= 6.5 pt. Single italic letters (Y) are plain italic text, not
mathtext. After drawing, every text box is checked for overlap, containment in
its box and the figure bounds; after saving, the font sizes used in the PDF are
read back. Neutral greys only (blue / orange are reserved for AEF / TESSERA).
Exports PDF, PNG and SVG; the drawn elements are written to figures/fig03_workflow_data.csv.
"""
from __future__ import annotations

import re
import sys
import zlib
from dataclasses import dataclass, field

sys.dont_write_bytecode = True

import pandas as pd  # noqa: E402
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch, Rectangle  # noqa: E402
from matplotlib.text import Text  # noqa: E402

import style as S  # noqa: E402
from inputs import FIG_DIR, YEAR_EVENT, YEARS, YEARS_BASE  # noqa: E402

NAME = "fig03_workflow"
W, H = 190.0, 136.0
EDGE, COLBG = "#595959", "#F2F2F2"
LIGHT, DARK = "#D9D9D9", "#3F3F3F"
PLAIN_PT, MATH_PT = 7.0, 9.5
SUB_SHRINK = 0.7                    # matplotlib mathtext subscript scale
PT = 25.4 / 72                      # mm per point
GAP = 2.2
BOX_PAD = 1.4                       # vertical padding inside a box (mm)

Run = tuple[str, str]               # (text, kind): kind in {"p" plain, "i" italic, "m" mathtext}
Line = list[Run]


def P(t: str) -> Run:
    return (t, "p")


def I(t: str) -> Run:
    return (t, "i")


def M(t: str) -> Run:
    return (t, "m")


COLUMNS: list[tuple[str, float, float, list[list[Line]]]] = [
    ("Inputs", 4.0, 55.0, [
        [[P("LPIS 2024 parcels (2.2)")]],
        [[P("SZIF claims (2.3)")]],
        [[P("AEF and TESSERA 2019–2024 (2.4)")]],
        [[P("Sentinel-2 NDVI and CIre (2.5)")]],
        [[P("CHMI stations → GDD and")], [P("frost doses (2.6)")]],
    ]),
    ("Change scores", 69.5, 54.0, [
        [[P("Parcel embeddings and change scores")],
         [M(r"$p_Y$"), P(", "), M(r"$m_Y$"), P(", "), M(r"$\bar{m}$"), P(", "), M(r"$d_\mathrm{raw}$"), P(", "),
          M(r"$f_Y$"), P(", "), M(r"$d_\mathrm{mahal}$"), P(" (3.2)")]],
        [[P("Per-pixel distances (3.6)")]],
    ]),
    ("Evaluation", 134.0, 54.0, [
        [[P("E1, within-district AUC (3.3)")]],
        [[P("E2 and temporal controls:")],
         [P("Contrast"), M(r"${}_\mathrm{fd}$"), P(", placebo, baseline")],
         [P("without 2021 (3.4)")]],
        [[P("Sentinel-2 comparison and")], [P("dose–response models (3.5)")]],
        [[P("Per-pixel aggregation (3.6)")]],
        [[P("Positive control (3.7)")]],
    ]),
]


@dataclass
class Layout:
    """Collects drawn texts and rectangles for the overlap check."""
    texts: list[tuple[Text, str, str | None]] = field(default_factory=list)   # (artist, line id, container id)
    rects: dict[str, tuple[float, float, float, float]] = field(default_factory=dict)  # id -> x0, y0, x1, y1
    rows: list[dict] = field(default_factory=list)


def run_size(kind: str) -> float:
    return MATH_PT if kind == "m" else PLAIN_PT


def line_height(line: Line) -> float:
    return 1.22 * max(run_size(k) for _, k in line) * PT


def plain_string(line: Line) -> str:
    return "".join(t for t, _ in line)


class Typesetter:
    """Places runs of mixed size / style on one baseline, measured with the Agg renderer."""

    def __init__(self, fig, ax, lay: Layout):
        self.fig, self.ax, self.lay = fig, ax, lay
        self.renderer = fig.canvas.get_renderer()
        probe = ax.text(0, 0, "x x", fontsize=PLAIN_PT)
        probe2 = ax.text(0, 0, "xx", fontsize=PLAIN_PT)
        self.space = self._width(probe) - self._width(probe2)
        probe.remove()
        probe2.remove()

    def _width(self, t: Text) -> float:
        return t.get_window_extent(self.renderer).width * 25.4 / self.fig.dpi

    def line(self, x: float, y_base: float, runs: Line, ha: str = "center", color: str = "#000000",
             line_id: str = "", container: str | None = None) -> float:
        """Draw runs with their baseline at y_base; returns the line width (mm)."""
        items, total = [], 0.0
        for text, kind in runs:
            lead = len(text) - len(text.lstrip(" "))
            trail = len(text) - len(text.rstrip(" "))
            core = text.strip(" ")
            t = self.ax.text(0, y_base, core, fontsize=run_size(kind), color=color, va="baseline", ha="left",
                             fontstyle="italic" if kind == "i" else "normal")
            w = self._width(t)
            items.append((t, lead * self.space, w, trail * self.space))
            total += lead * self.space + w + trail * self.space
        x0 = {"center": x - total / 2, "left": x, "right": x - total}[ha]
        for t, lead, w, trail in items:
            x0 += lead
            t.set_x(x0)
            x0 += w + trail
            self.lay.texts.append((t, line_id, container))
        return total

    def block(self, x_c: float, y_c: float, lines: list[Line], line_id: str, container: str | None,
              color: str = "#000000") -> None:
        """Centred block of lines around (x_c, y_c)."""
        hs = [line_height(ln) for ln in lines]
        y = y_c + sum(hs) / 2
        for k, (ln, h) in enumerate(zip(lines, hs)):
            plain = any(kd != "m" for _, kd in ln)
            ref = PLAIN_PT if plain else MATH_PT
            y_base = y - h / 2 - 0.36 * ref * PT          # visual centre of the line at y - h/2
            self.line(x_c, y_base, ln, "center", color, f"{line_id}:{k}", container)
            y -= h


def box_height(lines: list[Line]) -> float:
    return max(7.0, sum(line_height(ln) for ln in lines) + 2 * BOX_PAD)


def arrow(ax, p0, p1) -> None:
    ax.add_patch(FancyArrowPatch(p0, p1, arrowstyle="-|>", mutation_scale=6, lw=0.7, color=EDGE,
                                 shrinkA=0, shrinkB=0))


def panel_a(ax, ts: Typesetter, lay: Layout, top: float) -> float:
    """Three columns of boxes; returns the y of the panel's lower edge."""
    stacks = [sum(box_height(b) for b in boxes) + GAP * (len(boxes) - 1) for _, _, _, boxes in COLUMNS]
    bg_h = max(stacks) + 5.0
    head = 6.0
    centre = top - head - bg_h / 2
    col_boxes = []
    for (title, x, w, boxes), stack in zip(COLUMNS, stacks):
        ax.add_patch(FancyBboxPatch((x - 2, centre - bg_h / 2), w + 4, bg_h + head,
                                    boxstyle="round,pad=0,rounding_size=2", fc=COLBG, ec="none"))
        t = ax.text(x + w / 2, centre + bg_h / 2 + head / 2, title, ha="center", va="center",
                    fontsize=PLAIN_PT, fontweight="bold")
        lay.texts.append((t, f"title:{title}", None))
        y = centre + stack / 2
        centres = []
        for k, lines in enumerate(boxes):
            h = box_height(lines)
            ax.add_patch(FancyBboxPatch((x, y - h), w, h, boxstyle="round,pad=0,rounding_size=1.2",
                                        fc="white", ec=EDGE, lw=0.6))
            bid = f"a:{title}:{k + 1}"
            lay.rects[bid] = (x, y - h, x + w, y)
            ts.block(x + w / 2, y - h / 2, lines, bid, bid)
            centres.append(y - h / 2)
            lay.rows.append({"panel": "(a)", "element": "box", "column": title, "row": k + 1,
                             "text": " / ".join(plain_string(ln) for ln in lines)})
            y -= h + GAP
        col_boxes.append((x, w, centres))
    (x0, w0, c0), (x1, w1, c1), (x2, w2, c2) = col_boxes
    for (xa, wa, ca), (xb, _, cb) in (((x0, w0, c0), (x1, w1, c1)), ((x1, w1, c1), (x2, w2, c2))):
        xbus = xa + wa + (xb - xa - wa) / 2
        for c in ca:
            ax.plot([xa + wa, xbus], [c, c], color=EDGE, lw=0.7, solid_capstyle="butt")
        ax.plot([xbus, xbus], [min(ca + cb), max(ca + cb)], color=EDGE, lw=0.7, solid_capstyle="butt")
        for c in cb:
            arrow(ax, (xbus, c), (xb, c))
    return centre - bg_h / 2


def panel_b(ax, ts: Typesetter, lay: Layout, top: float) -> None:
    cw, ch, g = 15.0, 7.0, 1.0
    gx0 = 22.0                                   # left edge of the 2019 column
    gy_top = top - 13.0                          # top edge of the Y = 2019 row
    xs = {yr: gx0 + i * (cw + g) for i, yr in enumerate(YEARS)}
    for yr, x in xs.items():
        t = ax.text(x + cw / 2, gy_top + 2.4, str(yr), ha="center", va="center", fontsize=PLAIN_PT)
        lay.texts.append((t, f"head:{yr}", None))
    for label, a, b in (("Baseline years", YEARS_BASE[0], YEARS_BASE[-1]), ("Event year", YEAR_EVENT, YEAR_EVENT)):
        x_a, x_b = xs[a] + 0.6, xs[b] + cw - 0.6
        yb = gy_top + 5.6
        ax.plot([x_a, x_a, x_b, x_b], [yb - 1.0, yb, yb, yb - 1.0], color=EDGE, lw=0.6)
        t = ax.text((x_a + x_b) / 2, yb + 1.9, label, ha="center", va="center", fontsize=PLAIN_PT)
        lay.texts.append((t, f"bracket:{label}", None))
    for i, Y in enumerate(YEARS_BASE):
        y0 = gy_top - (i + 1) * ch - i * g
        ts.line(gx0 - 2.5, y0 + ch / 2 - 0.36 * PLAIN_PT * PT, [I("Y"), P(f" = {Y}")], "right",
                line_id=f"rowlab:{Y}")
        for yr, x in xs.items():
            if yr == YEAR_EVENT:
                role, fc, ec, lw, txt, tc = "m_Y", "white", "#000000", 1.6, rf"$m_{{{Y}}}$", "#000000"
            elif yr == Y:
                role, fc, ec, lw, txt, tc = "p_Y", DARK, DARK, 0.6, rf"$p_{{{Y}}}$", "white"
            else:
                role, fc, ec, lw, txt, tc = "reference set, centroid c_-Y", LIGHT, LIGHT, 0.6, "", "#000000"
            inset = lw / 2 * PT if role == "m_Y" else 0.0
            ax.add_patch(Rectangle((x + inset, y0 + inset), cw - 2 * inset, ch - 2 * inset, fc=fc, ec=ec, lw=lw))
            cid = f"cell:{Y}:{yr}"
            lay.rects[cid] = (x, y0, x + cw, y0 + ch)
            if txt:
                ts.block(x + cw / 2, y0 + ch / 2, [[M(txt)]], cid, cid, color=tc)
            lay.rows.append({"panel": "(b)", "element": "cell", "column": yr, "row": Y, "text": role})
    grid_bottom = gy_top - 5 * ch - 4 * g
    lx, ly = xs[YEAR_EVENT] + cw + 8.0, gy_top - 3.0
    legend = [(LIGHT, LIGHT, 0.6, [P("reference set, centroid "), M(r"$c_{-Y}$")]),
              (DARK, DARK, 0.6, [M(r"$p_Y$"), P(": pseudo-event score of year "), I("Y")]),
              ("white", "#000000", 1.6, [M(r"$m_Y$"), P(": matched 2024 event score")])]
    sw_h = 6.2
    for k, (fc, ec, lw, runs) in enumerate(legend):
        yy = ly - k * (sw_h + 2.4)
        inset = lw / 2 * PT if lw > 1 else 0.0
        ax.add_patch(Rectangle((lx + inset, yy - sw_h + inset), 9.0 - 2 * inset, sw_h - 2 * inset,
                               fc=fc, ec=ec, lw=lw))
        lay.rects[f"swatch:{k}"] = (lx, yy - sw_h, lx + 9.0, yy)
        ts.line(lx + 12.0, yy - sw_h / 2 - 0.36 * PLAIN_PT * PT, runs, "left", line_id=f"legend:{k}")
        lay.rows.append({"panel": "(b)", "element": "legend", "column": "", "row": k + 1,
                         "text": plain_string(runs)})
    f1 = [M(r"$\bar{m}$"), P(" = mean over "), I("Y"), P(" of "), M(r"$m_Y$")]
    f2 = [P("E2 = district-weighted mean over "), I("Y"), P(" of [AUC("), M(r"$m_Y$"), P(") − AUC("),
          M(r"$p_Y$"), P(")]")]
    for k, f in enumerate((f1, f2)):
        ts.line(gx0, grid_bottom - 5.5 - 5.5 * k, f, "left", line_id=f"formula:{k}")
        lay.rows.append({"panel": "(b)", "element": "formula", "column": "", "row": k + 1, "text": plain_string(f)})


def layout_check(fig, ax, lay: Layout, tol: float = 0.05) -> list[str]:
    """Texts: inside their container (>= 0.3 mm margin), not overlapping each other across lines,
    not overlapping other boxes / cells / swatches, inside the figure. Returns problem strings."""
    r = fig.canvas.get_renderer()
    inv = ax.transData.inverted()
    boxes = []
    for t, lid, cont in lay.texts:
        (x0, y0), (x1, y1) = inv.transform(t.get_window_extent(r).get_points())
        boxes.append((x0, y0, x1, y1, t.get_text(), lid, cont))
    probs = []
    for x0, y0, x1, y1, s, lid, cont in boxes:
        if x0 < 0 or y0 < 0 or x1 > W or y1 > H:
            probs.append(f"outside figure: {s!r} ({x0:.1f},{y0:.1f},{x1:.1f},{y1:.1f})")
        if cont is not None:
            cx0, cy0, cx1, cy1 = lay.rects[cont]
            if x0 < cx0 + 0.3 or x1 > cx1 - 0.3 or y0 < cy0 + 0.3 or y1 > cy1 - 0.3:
                probs.append(f"not inside {cont}: {s!r}")
        for rid, (rx0, ry0, rx1, ry1) in lay.rects.items():
            if rid != cont and min(x1, rx1) - max(x0, rx0) > tol and min(y1, ry1) - max(y0, ry0) > tol:
                probs.append(f"{s!r} overlaps {rid}")
    for i in range(len(boxes)):
        for j in range(i + 1, len(boxes)):
            a, b = boxes[i], boxes[j]
            if a[5] == b[5]:
                continue                                    # runs of the same line abut by design
            if min(a[2], b[2]) - max(a[0], b[0]) > tol and min(a[3], b[3]) - max(a[1], b[1]) > tol:
                probs.append(f"text overlap: {a[4]!r} / {b[4]!r}")
    return probs


def pdf_font_sizes(path) -> list[float]:
    """Distinct font sizes (Tf operands) in the PDF content streams."""
    raw = path.read_bytes()
    sizes = set()
    for m in re.finditer(rb"stream\r?\n(.*?)\r?\nendstream", raw, re.S):
        try:
            data = zlib.decompress(m.group(1))
        except zlib.error:
            data = m.group(1)
        sizes.update(float(v) for v in re.findall(rb"/F\d+ ([\d.]+) Tf", data))
    return sorted(sizes)


def main() -> None:
    S.apply()
    fig = S.fig_mm("double", H)
    fig.set_dpi(600)                       # measure text at the export resolution
    ax = fig.add_axes((0, 0, 1, 1))
    ax.set_xlim(0, W)
    ax.set_ylim(0, H)
    ax.axis("off")
    lay = Layout()
    ts = Typesetter(fig, ax, lay)
    ax.text(1.0, H - 1.0, "(a)", ha="left", va="top", fontsize=S.LABEL_SIZE, fontweight="bold")
    bottom_a = panel_a(ax, ts, lay, H - 4.0)
    top_b = bottom_a - 3.0
    ax.text(1.0, top_b, "(b)", ha="left", va="top", fontsize=S.LABEL_SIZE, fontweight="bold")
    panel_b(ax, ts, lay, top_b)
    fig.canvas.draw()
    probs = layout_check(fig, ax, lay)
    if probs:
        raise RuntimeError("Fig. 2 layout check failed:\n  " + "\n  ".join(probs))
    files = S.save(fig, NAME, svg=True) + [S.write_data(pd.DataFrame(lay.rows), NAME)]
    sizes = pdf_font_sizes(FIG_DIR / f"{NAME}.pdf")
    if min(sizes) < 6.5 - 1e-9:
        raise RuntimeError(f"Fig. 2: font size below 6.5 pt in the PDF: {sizes}")
    S.report(NAME.split("_")[0], files, 0)
    print(f"   (schematic: {sum(len(c[3]) for c in COLUMNS)} workflow boxes, {len(YEARS_BASE) * len(YEARS)} grid "
          f"cells; layout check: {len(lay.texts)} text runs, 0 overlaps / 0 outside; "
          f"PDF font sizes (pt): {', '.join(f'{s:g}' for s in sizes)}; subscripts {MATH_PT * SUB_SHRINK:g} pt)")


if __name__ == "__main__":
    main()
