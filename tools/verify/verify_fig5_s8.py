#!/usr/bin/env python3
"""Check Fig. 5 and Supplementary Fig. S8 against the R2b source CSVs (read-only).

Fig. 5 (figures/fig5_s2_auc_2024.*) plots the within-district AUC 2024 of 12 Sentinel-2
scores and of AEF / TESSERA m-bar; Fig. S8 (figures/figS8_s2_paired_differences.*) plots
the paired differences S2 - AEF and S2 - TESSERA. Both are drawn by
src/figures/fig05_sentinel2_vs_embeddings.py.

The figure code is run in memory with style.save / write_data / report replaced, so
nothing is written to figures/. From each figure the plotted values are read back from
the matplotlib artists (errorbar containers, y tick labels, district / orchard
annotations) and compared with MAIN_s2_paired.csv of 13 (S2 vs AEF) and t05
(S2 vs TESSERA), read here directly (not via src/figures/data.py), row order rebuilt
independently (window -> index -> anomaly).

Checks per figure:
- rows, scores, products, districts, orchards and estimates bit-equal to the source;
  interval ends equal within 1e-12 (matplotlib draws x -/+ (x - bound), which can move
  the last bit; the count of bit-equal ends is printed);
- marker / bar colours equal style.C; every interval inside the x limits; no text
  artist outside the canvas;
- figures/<name>_data.csv on disk: values bit-equal to the source, file bytes equal to
  what the code writes now, and its columns equal to the former two-panel
  figures/fig05_sentinel2_vs_embeddings_data.csv;
- figures/<name>.png on disk: pixel-identical to the in-memory render at 600 dpi.
No randomness. NaN counts of the source columns are logged; any NaN fails the check.

Usage (repo root): PYTHONPYCACHEPREFIX=/tmp/frost-gfm-pycache .venv/bin/python -B tools/verify/verify_fig5_s8.py
Exit code 0 = all checks passed; a failed check raises RuntimeError.
"""
from __future__ import annotations

import io
import sys
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from PIL import Image

REPO = Path(__file__).resolve().parents[2]
FIG_DIR = REPO / "figures"
RUN = REPO / "runs/R2b_20261027/results"
SRC_AEF = RUN / "13_controls_ci/MAIN_s2_paired.csv"
SRC_TES = RUN / "tessera/t05_controls_ci/MAIN_s2_paired.csv"
OLD_DATA = FIG_DIR / "fig05_sentinel2_vs_embeddings_data.csv"

sys.dont_write_bytecode = True
sys.path.insert(0, str(REPO / "src/figures"))
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.colors import to_hex  # noqa: E402

import style  # noqa: E402  (src/figures; no import-time side effects beyond rcParams/fonts)
import fig05_sentinel2_vs_embeddings as F  # noqa: E402

WINDOWS = ("POST1", "POST2", "SUMMER")
ORDER = [f"{an}_{ix}_{w}_eventm" for w in WINDOWS for ix in ("NDVI", "CIre") for an in ("lvl", "did")]
ANOMALY = {"level": "lvl", "DiD": "did"}
SPECS: dict[str, dict[str, Any]] = {
    "fig5_s2_auc_2024": {
        "products": {"Sentinel-2": ("aef", "s2_auc", "s2_ci_low_two_stage", "s2_ci_high_two_stage", "S2", -0.25),
                     "AEF": ("aef", "aef_auc", "aef_ci_low_two_stage", "aef_ci_high_two_stage", "AEF", 0.0),
                     "TESSERA": ("tes", "tessera_auc", "tessera_ci_low_two_stage", "tessera_ci_high_two_stage",
                                 "TESSERA", 0.25)},
        "data_cols": {"Sentinel-2": ("s2_auc", "s2_ci_low", "s2_ci_high"),
                      "AEF": ("aef_auc", "aef_ci_low", "aef_ci_high"),
                      "TESSERA": ("tes_auc", "tes_ci_low", "tes_ci_high")}},
    "figS8_s2_paired_differences": {
        "products": {"S2 − AEF": ("aef", "diff_s2_minus_aef", "diff_ci_low_two_stage", "diff_ci_high_two_stage",
                                  "AEF", -0.13),
                     "S2 − TESSERA": ("tes", "diff_s2_minus_tessera", "diff_ci_low_two_stage",
                                      "diff_ci_high_two_stage", "TESSERA", 0.13)},
        "data_cols": {"S2 − AEF": ("diff_s2_aef", "diff_s2_aef_low", "diff_s2_aef_high"),
                      "S2 − TESSERA": ("diff_s2_tes", "diff_s2_tes_low", "diff_s2_tes_high")}},
}

captured: dict[str, dict[str, Any]] = {}
written: dict[str, pd.DataFrame] = {}


def check(cond: bool, msg: str) -> None:
    """Raise RuntimeError(msg) unless ``cond`` (not ``assert``: survives python -O)."""
    if not cond:
        raise RuntimeError(msg)


def read_csv(path: Path) -> pd.DataFrame:
    """pd.read_csv with round-trip float parsing (values equal the archived digits)."""
    return pd.read_csv(path, float_precision="round_trip")


def _extract(fig: plt.Figure) -> dict[str, Any]:
    """Read plotted values and layout facts from a drawn figure."""
    fig.canvas.draw()
    r = fig.canvas.get_renderer()
    ax = fig.axes[0]
    W, H = fig.bbox.width, fig.bbox.height
    out_of_canvas = []
    for t in fig.findobj(lambda a: hasattr(a, "get_text") and hasattr(a, "get_window_extent")):
        if not t.get_visible() or not t.get_text():
            continue
        bb = t.get_window_extent(r)
        if bb.x0 < -0.5 or bb.y0 < -0.5 or bb.x1 > W + 0.5 or bb.y1 > H + 0.5:
            out_of_canvas.append((t.get_text(), tuple(round(v, 1) for v in bb.extents)))
    ticks = {round(y): lab.get_text() for y, lab in zip(ax.get_yticks(), ax.get_yticklabels())}
    counts: dict[int, dict[int, int]] = {30: {}, 62: {}}
    for t in ax.texts:
        if getattr(t, "xycoords", None) == ("axes fraction", "data") and t.get_text()[0].isdigit():
            counts[int(t.xyann[0])][round(t.xy[1])] = int(t.get_text().replace(",", ""))
    series = []
    for c in ax.containers:
        line, _caps, (bars,) = c.lines
        seg = np.array(bars.get_segments())          # (n, 2, 2): [[lo, y], [hi, y]]
        face, edge = to_hex(line.get_markerfacecolor()), to_hex(line.get_markeredgecolor())
        bar_cols = {to_hex(col) for col in bars.get_colors()}
        check(bar_cols == {face} and edge == face, f"marker / bar colours differ: {face}, {edge}, {bar_cols}")
        series.append({"color": face, "marker": line.get_marker(), "x": np.asarray(line.get_xdata(), float),
                       "y": np.asarray(line.get_ydata(), float), "lo": seg[:, 0, 0], "hi": seg[:, 1, 0]})
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=600)
    buf.seek(0)
    with Image.open(buf) as im:
        png = np.asarray(im.convert("RGBA"))
    return {"series": series, "ticks": ticks, "counts": counts, "xlim": ax.get_xlim(),
            "out_of_canvas": out_of_canvas, "windows": [t.get_text() for t in ax.texts if t.get_text() in WINDOWS],
            "legend": [t.get_text() for t in fig.legends[0].get_texts()],
            "size_mm": tuple(fig.get_size_inches() * 25.4), "png": png}


def _fake_save(fig: plt.Figure, name: str, svg: bool = False) -> list[str]:
    """Replacement for style.save: capture the figure, write nothing."""
    captured[name] = _extract(fig)
    plt.close(fig)
    return [f"(in memory) {name}"]


def _fake_write_data(df: pd.DataFrame, name: str) -> str:
    """Replacement for style.write_data: keep the table, write nothing."""
    written[name] = df.copy()
    return f"(in memory) {name}_data.csv"


def render_in_memory() -> None:
    """Run the figure code with saving disabled."""
    orig = style.save, style.write_data, style.report
    style.save, style.write_data, style.report = _fake_save, _fake_write_data, lambda *a, **k: None
    try:
        F.main()
    finally:
        style.save, style.write_data, style.report = orig


def source_table(name: str, src: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """Expected plotted rows of figure ``name`` taken directly from the source CSVs."""
    rows = []
    for k, sc in enumerate(ORDER, start=1):
        for prod, (f, e, lo, hi, _c, _o) in SPECS[name]["products"].items():
            r = src[f].loc[sc]
            rows.append({"row": k, "score": sc, "product": prod, "estimate": r[e], "lower": r[lo], "upper": r[hi],
                         "districts": int(r["n_eligible"]), "orchards": int(r["n"])})
    return pd.DataFrame(rows)


def plotted_table(name: str, cap: dict[str, Any]) -> pd.DataFrame:
    """Plotted rows read back from the artists, in the same order as source_table()."""
    prods = SPECS[name]["products"]
    check(len(cap["series"]) == len(prods), f"{name}: {len(cap['series'])} errorbar series, expected {len(prods)}")
    rows = []
    for (prod, spec), s in zip(prods.items(), cap["series"]):
        off = spec[5]
        for x, y, lo, hi in zip(s["x"], s["y"], s["lo"], s["hi"]):
            row = int(round(y - off))
            check(abs((y - off) - row) < 1e-12, f"{name} {prod}: y = {y} is not row + {off}")
            ix, an = cap["ticks"][row].split(", ")
            score = f"{ANOMALY[an]}_{ix}_{WINDOWS[(row - 1) // 4]}_eventm"
            rows.append({"row": row, "score": score, "product": prod, "estimate": x, "lower": lo, "upper": hi,
                         "districts": cap["counts"][30][row], "orchards": cap["counts"][62][row],
                         "color": s["color"], "marker": s["marker"]})
    rank = {p: i for i, p in enumerate(prods)}
    df = pd.DataFrame(rows)
    df["_p"] = df["product"].map(rank)
    return df.sort_values(["row", "_p"]).drop(columns="_p").reset_index(drop=True)


def compare(name: str, got: pd.DataFrame, exp: pd.DataFrame) -> None:
    """Plotted vs source: keys and estimates bit-equal, interval ends within 1e-12."""
    key = ["row", "score", "product", "districts", "orchards"]
    check(len(got) == len(exp), f"{name}: {len(got)} plotted points, {len(exp)} source values")
    check(bool((got[key].to_numpy() == exp[key].to_numpy()).all()), f"{name}: row/score/product/count mismatch")
    check(bool((got["estimate"].to_numpy() == exp["estimate"].to_numpy()).all()), f"{name}: estimate not bit-equal")
    d = max(float(np.abs(got[c].to_numpy() - exp[c].to_numpy()).max()) for c in ("lower", "upper"))
    n_exact = int(sum((got[c].to_numpy() == exp[c].to_numpy()).sum() for c in ("lower", "upper")))
    check(d <= 1e-12, f"{name}: interval end differs by {d}")
    print(f"   plotted vs source: {len(got)} points; rows, scores, products, districts, orchards and estimates "
          f"bit-equal; interval ends {n_exact}/{2 * len(got)} bit-equal, max |diff| = {d!r} "
          "(matplotlib draws x -/+ (x - bound))")


def check_files(name: str, cap: dict[str, Any], src_tab: pd.DataFrame) -> None:
    """figures/<name>_data.csv and figures/<name>.png on disk vs source and vs the in-memory render."""
    path = FIG_DIR / f"{name}_data.csv"
    dc = read_csv(path)
    check(list(dc["s2_score"]) == ORDER and list(dc["row"]) == list(range(1, 13)), f"{path.name}: row order")
    for prod, (e, lo, hi) in SPECS[name]["data_cols"].items():
        s = src_tab[src_tab["product"] == prod]
        for col, sc in ((e, "estimate"), (lo, "lower"), (hi, "upper")):
            check(bool((dc[col].to_numpy() == s[sc].to_numpy()).all()), f"{path.name}: {col} != source")
    one = src_tab.drop_duplicates("row")
    check(bool((dc["n_districts"].to_numpy() == one["districts"].to_numpy()).all()), f"{path.name}: districts")
    check(bool((dc["n_orchards"].to_numpy() == one["orchards"].to_numpy()).all()), f"{path.name}: orchards")
    now = written[name].to_csv(index=False, float_format=None).encode()
    check(path.read_bytes() == now, f"{path.name}: file bytes differ from what the code writes now")
    old = read_csv(OLD_DATA)
    same = [c for c in dc.columns if c in old.columns]
    check(same == list(dc.columns) and all(bool((dc[c].to_numpy() == old[c].to_numpy()).all()) for c in same),
          f"{path.name}: differs from {OLD_DATA.name}")
    print(f"   {path.relative_to(REPO)}: values bit-equal to source; bytes equal to a fresh write; "
          f"{len(same)}/{len(dc.columns)} columns identical to {OLD_DATA.name}")
    png_path = FIG_DIR / f"{name}.png"
    with Image.open(png_path) as im:
        dpi = im.info.get("dpi")
        disk = np.asarray(im.convert("RGBA"))
    check(disk.shape == cap["png"].shape, f"{png_path.name}: size {disk.shape} vs render {cap['png'].shape}")
    n_px = int((disk != cap["png"]).any(axis=-1).sum())
    check(n_px == 0, f"{png_path.name}: {n_px} pixels differ from the in-memory render")
    check(dpi is not None and round(dpi[0]) == 600, f"{png_path.name}: dpi {dpi}")
    print(f"   {png_path.relative_to(REPO)}: {disk.shape[1]} x {disk.shape[0]} px, {round(dpi[0])} dpi, "
          "pixel-identical to the in-memory render")


def main() -> int:
    """Run all checks; print one table of plotted values per figure."""
    pd.set_option("display.width", 250, "display.max_rows", 100,
                  "display.float_format", lambda v: repr(float(v)))
    src = {"aef": read_csv(SRC_AEF).set_index("s2_score"), "tes": read_csv(SRC_TES).set_index("s2_score")}
    for f, p in (("aef", SRC_AEF), ("tes", SRC_TES)):
        check(sorted(src[f].index) == sorted(ORDER), f"{p}: unexpected s2_score set")
        used = sorted({c for spec in SPECS.values() for (ff, *cols, _c, _o) in spec["products"].values()
                       if ff == f for c in cols} | {"n", "n_eligible"})
        n_nan = int(src[f][used].isna().sum().sum())
        print(f"source {p.relative_to(REPO)}: {len(src[f])} rows; NaN in used columns: {n_nan}")
        check(n_nan == 0, f"{p}: {n_nan} NaN in plotted columns")
    for c in ("s2_auc", "s2_ci_low_two_stage", "s2_ci_high_two_stage", "n", "n_eligible", "eligible_districts"):
        check(bool((src["aef"].loc[ORDER, c].to_numpy() == src["tes"].loc[ORDER, c].to_numpy()).all()),
              f"S2 side differs between the AEF and TESSERA files: {c}")
    print("S2 side (AUC, CI, n, districts) identical in both source files")

    render_in_memory()
    for name in SPECS:
        cap = captured[name]
        got, exp = plotted_table(name, cap), source_table(name, src)
        print(f"\n=== {name} ({cap['size_mm'][0]:.1f} x {cap['size_mm'][1]:.1f} mm; legend: {cap['legend']})")
        print(got[["row", "score", "product", "estimate", "lower", "upper", "districts", "orchards"]]
              .to_string(index=False))
        compare(name, got, exp)
        for r in got.itertuples():
            want = style.C[SPECS[name]["products"][r.product][4]].lower()
            check(r.color == want, f"{name} {r.product}: colour {r.color}, expected {want}")
        print(f"   colours/markers = style.C: {sorted({(r.product, r.color, r.marker) for r in got.itertuples()})}")
        lo_x, hi_x = cap["xlim"]
        check(bool((exp["lower"] > lo_x).all() and (exp["upper"] < hi_x).all()),
              f"{name}: an interval is cut by xlim {cap['xlim']}")
        check(not cap["out_of_canvas"], f"{name}: text outside canvas {cap['out_of_canvas']}")
        print(f"   all intervals inside xlim ({lo_x}, {hi_x}); window labels {cap['windows']}; "
              "text outside canvas: none")
        check_files(name, cap, exp)
    print("\nALL CHECKS PASSED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
