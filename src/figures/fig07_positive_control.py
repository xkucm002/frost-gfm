"""Fig. 7: positive control on recorded land-use change, event-time profile.

x = years from the recorded land-use change (k = -2..2); y = stratified AUC,
changed vs stable parcels, all classes; AEF and TESSERA offset +-0.08;
95 % two-stage cluster-bootstrap intervals as archived in
13 / t05 A1_event_time_profile.csv (change years 2020-2024, primary).
"""
from __future__ import annotations

import sys

sys.dont_write_bytecode = True

from matplotlib.lines import Line2D  # noqa: E402
from matplotlib.ticker import FormatStrFormatter  # noqa: E402

import data as D  # noqa: E402
import style as S  # noqa: E402

NAME = "fig07_positive_control"
OFFSET = {"AEF": -0.08, "TESSERA": 0.08}


def main() -> None:
    S.apply()
    t = D.a1_profile()
    t["x"] = t["k"] + t["product"].map(OFFSET)
    fig = S.fig_mm("single", 62)
    ax = S.axes_mm(fig, 13, 10, 74, 44)
    S.auc_axes(ax)
    for prod in D.PRODUCTS:
        d = t[t["product"] == prod]
        col = S.C[prod]
        ax.errorbar(d["x"], d["auc"], yerr=[d["auc"] - d["ci_low"], d["ci_high"] - d["auc"]], fmt="o", ms=4.0,
                    mfc=col, mec=col, mew=0.9, ecolor=col, elinewidth=0.8, zorder=3)
    ks = sorted(t["k"].unique())
    ax.set_xticks(ks)
    ax.set_xticklabels([f"{k:+d}".replace("-", "\u2212") if k else "0" for k in ks])
    ax.yaxis.set_major_formatter(FormatStrFormatter("%.2f"))
    ax.set_xlim(min(ks) - 0.5, max(ks) + 0.5)
    ax.tick_params(axis="x", length=0)
    ax.set_ylim(0.45, 0.90)
    ax.set_xlabel("Years from recorded land-use change, $k$")
    ax.set_ylabel("Stratified AUC")
    handles = [Line2D([], [], ls="none", marker="o", ms=4.0, color=S.C[p], label=p) for p in D.PRODUCTS]
    fig.legend(handles=handles, loc="upper center", bbox_to_anchor=(0.55, 1.0), ncol=2)
    files = S.save(fig, NAME) + [S.write_data(t, NAME)]
    S.report(NAME.split("_")[0], files, len(t))


if __name__ == "__main__":
    main()
