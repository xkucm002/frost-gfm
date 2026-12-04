"""Fig. 5 and Supplementary Fig. S8: Sentinel-2 anomaly scores vs AEF / TESSERA m-bar, 2024, orchards.

Fig. 5  (fig5_s2_auc_2024): within-district AUC 2024 of each Sentinel-2 score and of AEF and
        TESSERA m-bar, all on that row's parcels, districts and bootstrap replicates.
Fig. S8 (figS8_s2_paired_differences): paired differences Sentinel-2 - AEF and
        Sentinel-2 - TESSERA (formerly panel (b) of Fig. 5).
Both figures share the frame: same axes size and position, row order, row height, row labels and
right-hand columns with the numbers of eligible districts and orchards per row.
Rows: window (POST1, POST2, SUMMER) -> index (NDVI, CIre) -> anomaly (level, DiD).
Source: 13 / t05 MAIN_s2_paired.csv (two-stage 95 % intervals, B = 2,000, seed 42).
The former two-panel files fig05_sentinel2_vs_embeddings.* are no longer written (kept on disk).
"""
from __future__ import annotations

import sys

sys.dont_write_bytecode = True

from matplotlib.lines import Line2D  # noqa: E402

import data as D  # noqa: E402
import style as S  # noqa: E402

NAME_FIG5 = "fig5_s2_auc_2024"
NAME_S8 = "figS8_s2_paired_differences"
OFF_A = {"S2": -0.25, "AEF": 0.0, "TESSERA": 0.25}
OFF_B = {"AEF": -0.13, "TESSERA": 0.13}
MARKER = {"S2": "s", "AEF": "o", "TESSERA": "o"}
SEP = "#D9D9D9"
# Frame (mm). Axes size, bottom/top and the 2 mm window-label margin are those of former panel (a);
# DX shifts the block right so it is centred in the 1.5-column width
# (content spans 2 mm .. axes right + 62 pt of count columns).
WIDTH, HEIGHT = "onehalf", 88
DX = 8.0
LEFT, AX_W, BOTTOM, TOP = 36.0 + DX, 64.0, 10.0, 76.0

FIG5_COLS = ["row", "s2_score", "window", "index", "anomaly", "n_orchards", "n_claimed", "n_districts",
             "s2_auc", "s2_ci_low", "s2_ci_high", "aef_auc", "aef_ci_low", "aef_ci_high",
             "tes_auc", "tes_ci_low", "tes_ci_high"]
S8_COLS = ["row", "s2_score", "window", "index", "anomaly", "n_orchards", "n_claimed", "n_districts",
           "diff_s2_aef", "diff_s2_aef_low", "diff_s2_aef_high", "diff_s2_tes", "diff_s2_tes_low", "diff_s2_tes_high"]


def _interval(ax, x, lo, hi, y, color, marker, ms=3.4) -> None:
    ax.errorbar(x, y, xerr=[x - lo, hi - x], fmt=marker, ms=ms, mfc=color, mec=color, mew=0.6,
                ecolor=color, elinewidth=0.75, zorder=3)


def _frame(t, ref: float):
    """Figure + axes with row separators, row labels, window names and district / orchard counts."""
    n = len(t)
    fig = S.fig_mm(WIDTH, HEIGHT)
    ax = S.axes_mm(fig, LEFT, BOTTOM, AX_W, TOP - BOTTOM)
    y = t["row"].to_numpy(float)
    for b in (4.5, 8.5):
        ax.axhline(b, color=SEP, lw=0.5, zorder=0)
    ax.set_ylim(n + 0.6, 0.4)
    ax.tick_params(axis="y", length=0)
    S.auc_axes(ax, ref, orient="v")
    ax.set_yticks(y)
    ax.set_yticklabels([f"{i}, {a}" for i, a in zip(t["index"], t["anomaly"])])
    # window names at the left, centred on their four rows
    W_mm = fig.get_size_inches()[0] / S.MM
    for g, w in enumerate(D.WINDOWS):
        ax.annotate(w, xy=((2.0 + DX) / W_mm, 4 * g + 2.5), xycoords=(fig.transFigure, ax.transData),
                    ha="left", va="center", fontsize=S.FONT_SIZE)
    # right margin: n districts and n orchards per row
    for x_pt, col, head in ((30, "n_districts", "Districts"), (62, "n_orchards", "Orchards")):
        for yy, v in zip(y, t[col]):
            ax.annotate(f"{int(v):,}", xy=(1, yy), xycoords=("axes fraction", "data"), xytext=(x_pt, 0),
                        textcoords="offset points", ha="right", va="center", fontsize=S.FONT_SIZE)
        ax.annotate(head, xy=(1, 0.4), xycoords=("axes fraction", "data"), xytext=(x_pt, 2),
                    textcoords="offset points", ha="right", va="bottom", fontsize=S.FONT_SIZE, color="#333333")
    return fig, ax, y


def fig5(t) -> None:
    """Fig. 5: within-district AUC 2024 of the 12 Sentinel-2 scores and of AEF / TESSERA m-bar."""
    fig, ax, y = _frame(t, 0.5)
    for key, pre in (("S2", "s2"), ("AEF", "aef"), ("TESSERA", "tes")):
        _interval(ax, t[f"{pre}_auc"].to_numpy(), t[f"{pre}_ci_low"].to_numpy(), t[f"{pre}_ci_high"].to_numpy(),
                  y + OFF_A[key], S.C[key], MARKER[key])
    ax.set_xlim(0.38, 0.66)
    ax.set_xlabel("Within-district AUC, 2024")
    leg = [Line2D([], [], ls="none", marker="s", ms=3.4, color=S.C["S2"], label="Sentinel-2 score"),
           Line2D([], [], ls="none", marker="o", ms=3.4, color=S.C["AEF"], label=r"AEF $\bar{m}$"),
           Line2D([], [], ls="none", marker="o", ms=3.4, color=S.C["TESSERA"], label=r"TESSERA $\bar{m}$")]
    fig.legend(handles=leg, loc="upper center", bbox_to_anchor=(0.5, 1.0), ncol=len(leg), columnspacing=1.6)
    files = S.save(fig, NAME_FIG5) + [S.write_data(t[FIG5_COLS], NAME_FIG5)]
    S.report(NAME_FIG5.split("_")[0], files, 3 * len(t))


def figS8(t) -> None:
    """Supplementary Fig. S8: paired differences Sentinel-2 - AEF and Sentinel-2 - TESSERA."""
    fig, ax, y = _frame(t, 0.0)
    for key, pre in (("AEF", "diff_s2_aef"), ("TESSERA", "diff_s2_tes")):
        _interval(ax, t[pre].to_numpy(), t[f"{pre}_low"].to_numpy(), t[f"{pre}_high"].to_numpy(),
                  y + OFF_B[key], S.C[key], "D", ms=3.0)
    ax.set_xlim(-0.20, 0.08)
    ax.set_xlabel("Paired difference in AUC")
    leg = [Line2D([], [], ls="none", marker="D", ms=3.0, color=S.C["AEF"], label="Sentinel-2 − AEF"),
           Line2D([], [], ls="none", marker="D", ms=3.0, color=S.C["TESSERA"], label="Sentinel-2 − TESSERA")]
    fig.legend(handles=leg, loc="upper center", bbox_to_anchor=(0.5, 1.0), ncol=len(leg), columnspacing=1.6)
    files = S.save(fig, NAME_S8) + [S.write_data(t[S8_COLS], NAME_S8)]
    S.report(NAME_S8.split("_")[0], files, 2 * len(t))


def main() -> None:
    S.apply()
    t = D.s2_rows()
    t = t[[c for c in t.columns if not c.startswith("_")]]
    fig5(t)
    figS8(t)


if __name__ == "__main__":
    main()
