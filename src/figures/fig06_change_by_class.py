"""Fig. 6: change score by land-use class and year, (a) AEF, (b) TESSERA.

Median cosine distance over common-population parcels per class and year
(p_Y in 2019-2023, m-bar in 2024); bars = IQR (P25-P75). 2024 filled markers,
baseline years open. Descriptive medians of the archived parcel scores
(04 parcel_scores.csv, t02 tessera_parcel_scores.csv); p_Y gated against the
medians already written by 04 / t02 in phase0_check.py.
"""
from __future__ import annotations

import sys

sys.dont_write_bytecode = True

from matplotlib.lines import Line2D  # noqa: E402

import data as D  # noqa: E402
import style as S  # noqa: E402
from inputs import CLASSES, YEAR_EVENT, YEARS  # noqa: E402

NAME = "fig06_change_by_class"
OFFSET = {"vinice": -0.2, "ovocný sad": 0.0, "chmelnice": 0.2}


def main() -> None:
    S.apply()
    t = D.class_medians()
    t["x"] = t["year"] + t["class"].map(OFFSET)
    t["class_label"] = t["class"].map(CLASSES)
    fig = S.fig_mm("double", 66)
    axes = [S.axes_mm(fig, 15, 9, 79, 47), S.axes_mm(fig, 110, 9, 78, 47)]
    for ax, prod, lab in zip(axes, D.PRODUCTS, ("(a)", "(b)")):
        ax.axvspan(YEAR_EVENT - 0.5, YEAR_EVENT + 0.5, color=S.C["band"], lw=0, zorder=0)
        for cls in CLASSES:
            d = t[(t["product"] == prod) & (t["class"] == cls)]
            col = S.C[cls]
            for _, r in d.iterrows():
                ev = r["year"] == YEAR_EVENT
                ax.errorbar(r["x"], r["median"], yerr=[[r["median"] - r["q25"]], [r["q75"] - r["median"]]],
                            fmt="o", ms=4.0, mfc=col if ev else "white", mec=col, mew=0.9, ecolor=col,
                            elinewidth=0.8, zorder=3)
        ax.set_xticks(YEARS)
        ax.set_xlim(YEARS[0] - 0.5, YEARS[-1] + 0.5)
        ax.tick_params(axis="x", length=0)
        ax.set_ylim(bottom=0)
        ax.set_ylabel("Cosine distance")
        ax.text(0.015, 0.98, prod, transform=ax.transAxes, ha="left", va="top", fontsize=S.FONT_SIZE)
        S.panel_label(ax, lab, dx_mm=-13)
    handles = [Line2D([], [], ls="none", marker="o", ms=4.0, mfc=S.C[c], mec=S.C[c], mew=0.9, label=lbl)
               for c, lbl in CLASSES.items()]
    handles += [Line2D([], [], ls="none", marker="o", ms=4.0, mfc="white", mec="#333333", mew=0.9,
                       label=r"$p_Y$, 2019–2023 (open)"),
                Line2D([], [], ls="none", marker="o", ms=4.0, mfc="#333333", mec="#333333", mew=0.9,
                       label=r"$\bar{m}$, 2024 (filled)")]
    fig.legend(handles=handles, loc="upper center", bbox_to_anchor=(0.5, 1.0), ncol=5, columnspacing=1.6)
    out = t.drop(columns=["class_label"]).assign(class_label=t["class_label"])
    files = S.save(fig, NAME) + [S.write_data(out, NAME)]
    S.report(NAME.split("_")[0], files, len(t))


if __name__ == "__main__":
    main()
