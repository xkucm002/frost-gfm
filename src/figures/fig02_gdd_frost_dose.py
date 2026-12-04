"""Fig. 3 (manuscript v8; file name kept): spring warmth (GDD) against spring frost dose,
common-population orchards, 2019-2024.

One point per year at (median GDD 1 Jan-16 Apr, median dose 1 Apr-15 May);
bars = parcel IQR (P25-P75). (a) air-frost dose (TMI), (b) ground-level frost
dose (TPM). Values: descriptive medians / quartiles computed directly from the
parcel-level table data/processed/frost_dose_parcels.csv (common-population
orchards; data.season_orchards); step 17 season_by_year_class.csv is only a gate.
"""
from __future__ import annotations

import sys

sys.dont_write_bytecode = True

import pandas as pd  # noqa: E402

import data as D  # noqa: E402
import style as S  # noqa: E402
from inputs import YEAR_EVENT, YEARS  # noqa: E402

NAME = "fig02_gdd_frost_dose"
PANELS = [("(a)", "tmi_fdd", "Air-frost dose, TMI (°C·d)"),
          ("(b)", "tpm_fdd", "Ground-level frost dose, TPM (°C·d)")]
# Year-label placement, chosen so that no label touches another year's IQR bar:
# R / L / LB = right of the GDD P75 end / left of the P25 end / below-left of the P25 end;
# BR / TR = below-right / top-right of the median point.
LABEL_POS = {"tmi_fdd": {2019: "BR", 2020: "R", 2021: "L", 2022: "LB", 2023: "R", 2024: "TR"},
             "tpm_fdd": {2019: "R", 2020: "R", 2021: "L", 2022: "L", 2023: "R", 2024: "TR"}}


def label_anchor(r: pd.Series, rule: str) -> tuple[tuple[float, float], tuple[float, float], str, str]:
    """(xy in data units, offset in points, ha, va) for a year label."""
    x, y = r["gdd_median"], r["dose_median"]
    return {"R": ((r["gdd_p75"], y), (2, 0), "left", "center"),
            "L": ((r["gdd_p25"], y), (-2, 0), "right", "center"),
            "LB": ((r["gdd_p25"], y), (-1, -1.5), "right", "top"),
            "BR": ((x, y), (3, -3), "left", "top"),
            "TR": ((x, y), (3, 3), "left", "bottom")}[rule]


def build_table() -> pd.DataFrame:
    s = D.season_orchards()
    g = s[s["variable"] == "gdd"].set_index("year")
    rows = []
    for lab, var, _ in PANELS:
        d = s[s["variable"] == var].set_index("year")
        for y in YEARS:
            rows.append({"panel": lab, "year": y, "n_orchards": int(d.loc[y, "n"]),
                         "gdd_median": g.loc[y, "median"], "gdd_p25": g.loc[y, "p25"], "gdd_p75": g.loc[y, "p75"],
                         "dose": var, "dose_median": d.loc[y, "median"], "dose_p25": d.loc[y, "p25"],
                         "dose_p75": d.loc[y, "p75"], "unit": "degC*d"})
    return pd.DataFrame(rows)


def main() -> None:
    S.apply()
    t = build_table()
    fig = S.fig_mm("single", 104)
    axes = [S.axes_mm(fig, 14, 60, 72, 39), S.axes_mm(fig, 14, 11, 72, 39)]
    for ax, (lab, var, ylab) in zip(axes, PANELS):
        d = t[t["panel"] == lab]
        for _, r in d.iterrows():
            ev = r["year"] == YEAR_EVENT
            col = "#000000" if ev else S.C["muted"]
            ax.errorbar(r["gdd_median"], r["dose_median"],
                        xerr=[[r["gdd_median"] - r["gdd_p25"]], [r["gdd_p75"] - r["gdd_median"]]],
                        yerr=[[r["dose_median"] - r["dose_p25"]], [r["dose_p75"] - r["dose_median"]]],
                        fmt="o", ms=4.0, mfc=col, mec="white", mew=0.5, ecolor=col, elinewidth=0.6,
                        zorder=3 if ev else 2)
            xy, off, ha, va = label_anchor(r, LABEL_POS[var][int(r["year"])])
            ax.annotate(str(int(r["year"])), xy, xytext=off, textcoords="offset points", ha=ha, va=va,
                        color=col, fontweight="bold" if ev else "normal", fontsize=S.FONT_SIZE)
        ax.set_ylabel(ylab)
        ax.set_xlim(0, 380)
        ax.set_ylim(bottom=0)
        S.panel_label(ax, lab, dx_mm=-12)
    axes[0].tick_params(labelbottom=False)
    axes[1].set_xlabel("GDD, 1 Jan–16 Apr (°C·d)")
    files = S.save(fig, NAME) + [S.write_data(t, NAME)]
    S.report(NAME.split("_")[0], files, len(t))


if __name__ == "__main__":
    main()
