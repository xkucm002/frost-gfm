"""Shared style for the manuscript figures (Elsevier widths, Okabe-Ito colours).

- Widths are parameters; defaults: single 90 mm, 1.5-column 140 mm, double 190 mm.
- Sans-serif (Arial -> Helvetica -> DejaVu Sans), 7 pt text, panel labels 8 pt bold.
- PDF (vector, TrueType fonts embedded: pdf.fonttype = 42) and PNG at 600 dpi;
  only dense point layers are rasterized (set by the figure script).
- No figure titles: captions live in the manuscript.

Arial is not installed in WSL; if the Windows copy exists it is registered for
this process only (no installation, nothing copied). The font folder is taken from
the environment variable FROST_FONT_DIR (default: the Windows font folder as seen
from WSL).
"""
from __future__ import annotations

import os
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib import font_manager  # noqa: E402

from inputs import FIG_DIR, rel  # noqa: E402

MM = 1 / 25.4
WIDTH_MM = {"single": 90.0, "onehalf": 140.0, "double": 190.0}

# Okabe-Ito, identical in every figure.
C = {
    "AEF": "#0072B2", "TESSERA": "#D55E00", "S2": "#4D4D4D",
    "vinice": "#CC79A7", "ovocný sad": "#009E73", "chmelnice": "#E69F00",
    "ref": "#999999",          # reference lines (0.5 / 0)
    "band": "#EBEBEB",         # band behind the event year
    "muted": "#808080",        # grey text / baseline-year points
}
REF_LW = 0.6
FONT_SIZE = 7.0
LABEL_SIZE = 8.0
WINDOWS_FONT_DIR = Path(os.environ.get("FROST_FONT_DIR", "/mnt/c/Windows/Fonts"))


def _register_arial() -> bool:
    found = False
    for f in ("arial.ttf", "arialbd.ttf", "ariali.ttf", "arialbi.ttf"):
        p = WINDOWS_FONT_DIR / f
        if p.exists():
            font_manager.fontManager.addfont(str(p))
            found = True
    return found


def apply() -> str:
    """Set rcParams for all figures; return the font family actually used."""
    has_arial = _register_arial() or any(f.name == "Arial" for f in font_manager.fontManager.ttflist)
    has_helv = any(f.name == "Helvetica" for f in font_manager.fontManager.ttflist)
    family = "Arial" if has_arial else ("Helvetica" if has_helv else "DejaVu Sans")
    plt.rcParams.update({
        "font.family": "sans-serif",
        "font.sans-serif": ["Arial", "Helvetica", "DejaVu Sans"],
        "font.size": FONT_SIZE, "axes.labelsize": FONT_SIZE, "axes.titlesize": FONT_SIZE,
        "xtick.labelsize": FONT_SIZE, "ytick.labelsize": FONT_SIZE, "legend.fontsize": FONT_SIZE,
        "mathtext.fontset": "custom" if family != "DejaVu Sans" else "dejavusans",
        "mathtext.rm": family, "mathtext.it": f"{family}:italic", "mathtext.bf": f"{family}:bold",
        "mathtext.sf": family, "mathtext.cal": family, "mathtext.tt": family,
        "axes.linewidth": 0.6, "axes.spines.top": False, "axes.spines.right": False,
        "axes.edgecolor": "#333333", "axes.labelcolor": "#000000", "axes.labelpad": 2.5,
        "xtick.major.width": 0.6, "ytick.major.width": 0.6, "xtick.major.size": 2.5, "ytick.major.size": 2.5,
        "xtick.major.pad": 2.0, "ytick.major.pad": 2.0, "xtick.color": "#333333", "ytick.color": "#333333",
        "xtick.labelcolor": "#000000", "ytick.labelcolor": "#000000",
        "lines.linewidth": 0.8, "lines.markersize": 4.0, "errorbar.capsize": 0.0,
        "legend.frameon": False, "legend.handlelength": 1.2, "legend.handletextpad": 0.4,
        "legend.borderaxespad": 0.3, "legend.labelspacing": 0.35, "legend.columnspacing": 1.2,
        "pdf.fonttype": 42, "ps.fonttype": 42, "svg.fonttype": "none",
        "svg.hashsalt": "frost-gfm",   # fixed salt: SVG element ids are identical between builds
        "savefig.dpi": 600, "figure.dpi": 150, "savefig.transparent": False,
        "axes.unicode_minus": True,
    })
    return family


def fig_mm(width: float | str = "double", height_mm: float = 80.0) -> plt.Figure:
    """New figure of the given width (mm or a WIDTH_MM key) and height in mm."""
    w = WIDTH_MM[width] if isinstance(width, str) else float(width)
    return plt.figure(figsize=(w * MM, height_mm * MM))


def axes_mm(fig: plt.Figure, left: float, bottom: float, width: float, height: float, **kw) -> plt.Axes:
    """Axes placed in millimetres from the figure's lower-left corner."""
    W, H = fig.get_size_inches() / MM
    return fig.add_axes((left / W, bottom / H, width / W, height / H), **kw)


def panel_label(ax: plt.Axes, label: str, dx_mm: float = -9.0, dy_mm: float = 1.5) -> None:
    """Panel label '(a)' at the top-left of ``ax``, offset in mm from the axes corner."""
    fig = ax.figure
    W, H = fig.get_size_inches() / MM
    pos = ax.get_position()
    fig.text(pos.x0 + dx_mm / W, pos.y1 + dy_mm / H, label, fontsize=LABEL_SIZE, fontweight="bold",
             ha="left", va="bottom")


def auc_axes(ax: plt.Axes, ref: float = 0.5, orient: str = "h") -> None:
    """Left/bottom spines only, dashed reference line (0.5 for AUCs, 0 for differences)."""
    ax.spines[["top", "right"]].set_visible(False)
    if orient == "h":
        ax.axhline(ref, color=C["ref"], lw=REF_LW, ls=(0, (4, 2.5)), zorder=0.5)
    else:
        ax.axvline(ref, color=C["ref"], lw=REF_LW, ls=(0, (4, 2.5)), zorder=0.5)


def save(fig: plt.Figure, name: str, svg: bool = False) -> list[str]:
    """Write figures/<name>.pdf and .png (600 dpi), optionally .svg; return repo-relative paths."""
    FIG_DIR.mkdir(exist_ok=True)
    out = []
    for ext in ("pdf", "png") + (("svg",) if svg else ()):
        p = FIG_DIR / f"{name}.{ext}"
        meta = {"pdf": {"Creator": "src/figures", "CreationDate": None},
                "svg": {"Creator": "src/figures", "Date": None}}.get(ext)
        fig.savefig(p, dpi=600, metadata=meta)
        out.append(rel(p))
    plt.close(fig)
    return out


def write_data(df, name: str) -> str:
    """Write the exact plotted values to figures/<name>_data.csv (full precision)."""
    FIG_DIR.mkdir(exist_ok=True)
    p = FIG_DIR / f"{name}_data.csv"
    df.to_csv(p, index=False, float_format=None)
    return rel(p)


def report(name: str, files: list[str], n_points: int) -> None:
    print(f"✅ {name} — {', '.join(files)} — {n_points} points plotted")
