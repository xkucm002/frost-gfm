"""Fig. 5: Sentinel-2 anomaly scores vs AEF / TESSERA m-bar, 2024, orchards.

(a) Within-district AUC 2024 of each Sentinel-2 score and of AEF and TESSERA m-bar,
    all on that row's parcels, districts and bootstrap replicates.
(b) Paired differences Sentinel-2 - AEF and Sentinel-2 - TESSERA.
Rows: window (POST1, POST2, SUMMER) -> index (NDVI, CIre) -> anomaly (level, DiD).
Source: 13 / t05 MAIN_s2_paired.csv (two-stage 95 % intervals, B = 2,000, seed 42).
"""
from __future__ import annotations

import sys

sys.dont_write_bytecode = True

from matplotlib.lines import Line2D  # noqa: E402

import data as D  # noqa: E402
import style as S  # noqa: E402

NAME = "fig05_sentinel2_vs_embeddings"
OFF_A = {"S2": -0.25, "AEF": 0.0, "TESSERA": 0.25}
OFF_B = {"AEF": -0.13, "TESSERA": 0.13}
MARKER = {"S2": "s", "AEF": "o", "TESSERA": "o"}
SEP = "#D9D9D9"


def _interval(ax, x, lo, hi, y, color, marker, ms=3.4) -> None:
    ax.errorbar(x, y, xerr=[x - lo, hi - x], fmt=marker, ms=ms, mfc=color, mec=color, mew=0.6,
                ecolor=color, elinewidth=0.75, zorder=3)


def main() -> None:
    S.apply()
    t = D.s2_rows()
    t = t[[c for c in t.columns if not c.startswith("_")]]
    n = len(t)
    fig = S.fig_mm("double", 88)
    top, bottom = 76.0, 10.0
    ax_a = S.axes_mm(fig, 36, bottom, 64, top - bottom)
    ax_b = S.axes_mm(fig, 129, bottom, 58, top - bottom, sharey=ax_a)
    y = t["row"].to_numpy(float)

    for ax in (ax_a, ax_b):
        for b in (4.5, 8.5):
            ax.axhline(b, color=SEP, lw=0.5, zorder=0)
        ax.set_ylim(n + 0.6, 0.4)
        ax.tick_params(axis="y", length=0)
    S.auc_axes(ax_a, 0.5, orient="v")
    S.auc_axes(ax_b, 0.0, orient="v")

    for key, pre in (("S2", "s2"), ("AEF", "aef"), ("TESSERA", "tes")):
        _interval(ax_a, t[f"{pre}_auc"].to_numpy(), t[f"{pre}_ci_low"].to_numpy(), t[f"{pre}_ci_high"].to_numpy(),
                  y + OFF_A[key], S.C[key], MARKER[key])
    for key, pre in (("AEF", "diff_s2_aef"), ("TESSERA", "diff_s2_tes")):
        _interval(ax_b, t[pre].to_numpy(), t[f"{pre}_low"].to_numpy(), t[f"{pre}_high"].to_numpy(),
                  y + OFF_B[key], S.C[key], "D", ms=3.0)

    ax_a.set_yticks(y)
    ax_a.set_yticklabels([f"{i}, {a}" for i, a in zip(t["index"], t["anomaly"])])
    ax_b.tick_params(labelleft=False)
    # window names at the far left, centred on their four rows
    W_mm = fig.get_size_inches()[0] / S.MM
    for g, w in enumerate(D.WINDOWS):
        ax_a.annotate(w, xy=(2.0 / W_mm, 4 * g + 2.5), xycoords=(fig.transFigure, ax_a.transData),
                      ha="left", va="center", fontsize=S.FONT_SIZE)
    ax_a.set_xlim(0.38, 0.66)
    ax_a.set_xlabel("Within-district AUC, 2024")
    ax_b.set_xlim(-0.20, 0.08)
    ax_b.set_xlabel("Paired difference in AUC")

    # right margin of (a): n districts and n orchards per row
    for x_pt, col, head in ((30, "n_districts", "Districts"), (62, "n_orchards", "Orchards")):
        for yy, v in zip(y, t[col]):
            ax_a.annotate(f"{int(v):,}", xy=(1, yy), xycoords=("axes fraction", "data"), xytext=(x_pt, 0),
                          textcoords="offset points", ha="right", va="center", fontsize=S.FONT_SIZE)
        ax_a.annotate(head, xy=(1, 0.4), xycoords=("axes fraction", "data"), xytext=(x_pt, 2),
                      textcoords="offset points", ha="right", va="bottom", fontsize=S.FONT_SIZE, color="#333333")

    leg_a = [Line2D([], [], ls="none", marker="s", ms=3.4, color=S.C["S2"], label="Sentinel-2 score"),
             Line2D([], [], ls="none", marker="o", ms=3.4, color=S.C["AEF"], label=r"AEF $\bar{m}$"),
             Line2D([], [], ls="none", marker="o", ms=3.4, color=S.C["TESSERA"], label=r"TESSERA $\bar{m}$")]
    leg_b = [Line2D([], [], ls="none", marker="D", ms=3.0, color=S.C["AEF"], label="Sentinel-2 − AEF"),
             Line2D([], [], ls="none", marker="D", ms=3.0, color=S.C["TESSERA"], label="Sentinel-2 − TESSERA")]
    fig.legend(handles=leg_a + leg_b, loc="upper center", bbox_to_anchor=(0.5, 1.0), ncol=5,
               columnspacing=1.6)
    S.panel_label(ax_a, "(a)", dx_mm=-34, dy_mm=2.0)
    S.panel_label(ax_b, "(b)", dx_mm=-4, dy_mm=2.0)

    files = S.save(fig, NAME) + [S.write_data(t, NAME)]
    S.report(NAME.split("_")[0], files, 5 * n)


if __name__ == "__main__":
    main()
