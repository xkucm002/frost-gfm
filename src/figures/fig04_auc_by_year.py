"""Fig. 4: within-district AUC (claimed vs unclaimed orchards) by year, (a) AEF, (b) TESSERA.

Parcel mean (filled circle): p_Y in 2019-2023, m-bar in 2024 (13 / t05 MAIN_auc_two_stage.csv).
V0 pixel mean (open circle): p_Y in 2019-2023, five-year centroid in 2024 (12 / t04 AGG_auc.csv).
Bars: 95 % two-stage bootstrap intervals (B = 2,000, seed 42), as archived.
"""
from __future__ import annotations

import sys

sys.dont_write_bytecode = True

from matplotlib.lines import Line2D  # noqa: E402

import data as D  # noqa: E402
import style as S  # noqa: E402
from inputs import P, YEAR_EVENT, YEARS, rel  # noqa: E402

NAME = "fig04_auc_by_year"
OFFSET = {"parcel mean": -0.12, "V0 pixel mean": +0.12}


def main() -> None:
    S.apply()
    t = D.auc_by_year()
    t["x"] = t["year"] + t["series"].map(OFFSET)
    fig = S.fig_mm("double", 66)
    axes = [S.axes_mm(fig, 14, 9, 84, 47)]
    axes.append(S.axes_mm(fig, 104, 9, 84, 47, sharey=axes[0]))
    for ax, prod, lab in zip(axes, D.PRODUCTS, ("(a)", "(b)")):
        ax.axvspan(YEAR_EVENT - 0.5, YEAR_EVENT + 0.5, color=S.C["band"], lw=0, zorder=0)
        S.auc_axes(ax)
        col = S.C[prod]
        for series, filled in (("parcel mean", True), ("V0 pixel mean", False)):
            d = t[(t["product"] == prod) & (t["series"] == series)]
            ax.errorbar(d["x"], d["auc"], yerr=[d["auc"] - d["ci_low"], d["ci_high"] - d["auc"]], fmt="o",
                        ms=4.2, mfc=col if filled else "white", mec=col, mew=0.9, ecolor=col, elinewidth=0.8,
                        zorder=3)
        ax.set_xticks(YEARS)
        ax.set_xticklabels([str(y) for y in YEARS])
        ax.set_xlim(YEARS[0] - 0.5, YEARS[-1] + 0.5)
        ax.tick_params(axis="x", length=0)
        ax.text(0.015, 0.98, prod, transform=ax.transAxes, ha="left", va="top", fontsize=S.FONT_SIZE)
        S.panel_label(ax, lab, dx_mm=-12)
    axes[0].set_ylabel("Within-district AUC")
    axes[0].set_ylim(0.40, 0.68)
    axes[1].tick_params(labelleft=False)
    handles = [Line2D([], [], ls="none", marker="o", ms=4.2, mfc="#333333", mec="#333333", mew=0.9,
                      label=r"Parcel mean: $p_Y$ (2019–2023), $\bar{m}$ (2024)"),
               Line2D([], [], ls="none", marker="o", ms=4.2, mfc="white", mec="#333333", mew=0.9,
                      label=r"V0 pixel mean: $p_Y$ (2019–2023), five-year centroid (2024)")]
    fig.legend(handles=handles, loc="upper center", bbox_to_anchor=(0.5, 1.0), ncol=2, frameon=False)
    out = t.drop(columns=["source"]).assign(source_file=t["source"].map(lambda k: rel(P[k])))
    files = S.save(fig, NAME) + [S.write_data(out, NAME)]
    S.report(NAME.split("_")[0], files, len(t))


if __name__ == "__main__":
    main()
