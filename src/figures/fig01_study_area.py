"""Fig. 1: study area (EPSG:5514).

(a) Common-population parcels (centroids) by class, and CHMI stations qualifying
    for daily TMI in 2024 (>= 90 % of the days 1 Apr-15 May; hollow triangles).
(b) District map (choropleth) of the share of claimed common orchards,
    n_claimed / n_orchards, in five classes of 20 % (0-20, 20-40, 40-60, 60-80,
    80-100 %; lower bound included, 100 % in the top class). The share and the
    claim counts are shown only for districts with >= 5 claimed AND >= 5
    unclaimed common orchards (data.district_published); every other district
    with orchards (including 0 claimed or 0 unclaimed) is drawn grey and
    hatched without a share; districts without common orchards are white. The
    19 eligible districts have a thick black outline (on a thin white casing)
    and no fill of their own. No parcel or orchard points: at the resolution of
    the PNG they could be matched to LPIS parcels, which would link the claims
    to individual land users; a district with 0-4 claimed or 0-4 unclaimed
    orchards would reveal the claim status of (almost) all its orchards.
Both panels: Czechia outline (RÚIAN STATY_P) and all okres boundaries (RÚIAN
OKRESY_P; Prague from the kraj layer VUSC_P, KOD 19), thin grey, simplified for
display (50 m, preserve_topology=True). Parcels are linked to districts only by
the attribute OKRES_KOD = KOD; no spatial join.
District and state boundaries: RÚIAN, © ČÚZK, CC BY 4.0, simplified for display.

Plotted values: figures/fig01a_parcels_data.csv (panel a: parcel centroids by class
and the stations; no claim information) and figures/fig01b_districts_data.csv
(panel b: OKRES_KOD, n_orchards, n_claimed, n_unclaimed, share, eligible;
n_claimed, n_unclaimed and share empty for districts with fewer than 5 claimed or
fewer than 5 unclaimed orchards).
"""
from __future__ import annotations

import sys

sys.dont_write_bytecode = True

import geopandas as gpd  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import pyogrio  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402
from matplotlib.patches import FancyArrowPatch, Patch  # noqa: E402
from pyproj import Transformer  # noqa: E402

import data as D  # noqa: E402
import style as S  # noqa: E402
from inputs import (BOUNDARIES, CLASSES, ORCHARD, P, PRAGUE_OKRES_KOD, PRAGUE_VUSC_KOD, RUIAN_ENCODING,  # noqa: E402
                    load_common, qualifying_tmi_stations, station_positions)

NAME = "fig01_study_area"
DATA_A, DATA_B = "fig01a_parcels", "fig01b_districts"   # -> figures/<name>_data.csv
CRS = "EPSG:5514"
SIMPLIFY_M = 50.0
GREY_OKRES, GREY_STATE = "#BDBDBD", "#808080"
DRAW_ORDER = ["vinice", "chmelnice", ORCHARD]          # orchards last (on top)

# Panel (b): one-hue sequential ramp (blue steps 100, 250, 400, 550, 700 of the dataviz reference
# palette; OKLab L 0.907, 0.771, 0.636, 0.511, 0.370, even steps), one colour per 20 % class.
SHARE_RAMP = ["#CCE3FD", "#84B9F3", "#338CED", "#1B64BE", "#0E3D7E"]
SHARE_LABELS = ["0–20 %", "20–40 %", "40–60 %", "60–80 %", "80–100 %"]
FILL_SUPP, HATCH_SUPP, HATCH = "#D9D9D9", "#808080", "//////"
FILL_NONE = "#FFFFFF"
EDGE_ELIG, LW_ELIG, LW_CASING = "#000000", 1.2, 2.4


def load_boundaries() -> tuple[gpd.GeoSeries, gpd.GeoDataFrame, gpd.GeoSeries]:
    """Simplified okres polygons (76 okresy + Prague from VUSC_P) and the state outline."""
    okr = gpd.GeoDataFrame(pyogrio.read_dataframe(BOUNDARIES["districts"], encoding=RUIAN_ENCODING))
    okr["KOD"] = okr["KOD"].astype(int)
    vusc = gpd.GeoDataFrame(pyogrio.read_dataframe(BOUNDARIES["regions"], encoding=RUIAN_ENCODING))
    prague = vusc[vusc["KOD"].astype(int) == PRAGUE_VUSC_KOD].copy()
    prague["KOD"] = PRAGUE_OKRES_KOD              # the Prague unit, drawn from the kraj layer
    units = pd.concat([okr[okr["KOD"] != PRAGUE_OKRES_KOD][["KOD", "NAZEV", "geometry"]],
                       prague[["KOD", "NAZEV", "geometry"]]], ignore_index=True)
    units = gpd.GeoDataFrame(units, geometry="geometry", crs=okr.crs)
    units["geometry"] = units.geometry.simplify(SIMPLIFY_M, preserve_topology=True)
    state = gpd.GeoDataFrame(pyogrio.read_dataframe(BOUNDARIES["country"], encoding=RUIAN_ENCODING))
    state_geom = state.geometry.simplify(SIMPLIFY_M, preserve_topology=True)
    for g in (units, state):
        if str(g.crs) != CRS and g.crs.to_epsg() != 5514:
            raise ValueError(f"boundary layer not in {CRS}: {g.crs}")
    return units.geometry, units, state_geom


def load_points() -> tuple[pd.DataFrame, pd.DataFrame]:
    """Parcel centroids of the common population and qualifying TMI stations, in EPSG:5514."""
    com = load_common()
    lp = pyogrio.read_dataframe(P["lpis_gpkg"], columns=["ID_DPB"])
    if str(lp.crs) != CRS:
        raise ValueError(f"LPIS gpkg not in {CRS}: {lp.crs}")
    lp = lp[lp["ID_DPB"].isin(com["ID_DPB"])]
    cen = lp.geometry.centroid
    pts = pd.DataFrame({"ID_DPB": lp["ID_DPB"].to_numpy(), "x": cen.x.to_numpy(), "y": cen.y.to_numpy()})
    pts = com[["ID_DPB", "KULTURANAZ", "OKRES_KOD"]].merge(pts, on="ID_DPB", how="left", validate="one_to_one")
    if pts[["x", "y"]].isna().any().any():
        raise ValueError("common-population parcels without geometry")
    q, _ = qualifying_tmi_stations()
    st = station_positions(q)
    tr = Transformer.from_crs("EPSG:4326", CRS, always_xy=True)
    st["x"], st["y"] = tr.transform(st["lon"].to_numpy(), st["lat"].to_numpy())
    return pts, st


def district_table(units: gpd.GeoDataFrame) -> pd.DataFrame:
    """Panel (b) values for every RÚIAN unit (76 okresy + Prague), with suppression applied.

    Columns: OKRES_KOD, n_orchards, n_claimed, n_unclaimed, share, eligible (written to the data
    file) and the plotting class `cls`: 0-4 = share class, -1 = suppressed (fewer than 5 claimed or
    fewer than 5 unclaimed orchards), -2 = no orchards. n_claimed, n_unclaimed and share are empty
    (NA) in suppressed districts and in districts without orchards; n_orchards is always given.
    """
    d = D.orchards_by_district()
    unmatched = sorted(set(d["OKRES_KOD"]) - set(units["KOD"]))
    if unmatched:
        raise ValueError(f"districts with orchards not in RÚIAN: {unmatched}")
    t = units[["KOD"]].rename(columns={"KOD": "OKRES_KOD"}).merge(d, on="OKRES_KOD", how="left",
                                                                     validate="one_to_one")
    t["n_orchards"] = t["n_orchards"].fillna(0).astype(int)
    n_cl = t["n_claimed"].fillna(0).astype(int)
    n_un = t["n_unclaimed"].fillna(0).astype(int)
    t["eligible"] = t["eligible"].fillna(False).astype(bool)
    has = t["n_orchards"] > 0
    pub = has & D.district_published(n_cl, n_un)
    # class by integer arithmetic (no float edge cases): floor(5 * n_claimed / n_orchards), 100 % -> top class
    cls = np.minimum(4, (5 * n_cl) // t["n_orchards"].where(has, 1))
    t["cls"] = np.where(~has, -2, np.where(~pub, -1, cls)).astype(int)
    t["share"] = (n_cl / t["n_orchards"]).where(pub)
    t["n_claimed"] = n_cl.astype("Int64").where(pub)
    t["n_unclaimed"] = n_un.astype("Int64").where(pub)
    shown = t["n_claimed"].notna()
    if (shown != pub).any() or (t["n_unclaimed"].notna() != pub).any() or (t["share"].notna() != pub).any() \
            or (t.loc[shown, "n_claimed"] < D.DISTRICT_MIN).any() or (t.loc[shown, "n_unclaimed"] < D.DISTRICT_MIN).any():
        raise ValueError("suppression failed: a published district has fewer than 5 claimed or unclaimed orchards")
    if (t["eligible"] & ~pub).any():
        raise ValueError("an eligible district would be suppressed")
    return t.sort_values("OKRES_KOD").reset_index(drop=True)


def draw_base(ax, units: gpd.GeoDataFrame, state) -> None:
    units.boundary.plot(ax=ax, color=GREY_OKRES, lw=0.3, zorder=2)
    state.boundary.plot(ax=ax, color=GREY_STATE, lw=0.6, zorder=2.5)


def draw_choropleth(ax, units: gpd.GeoDataFrame, tab: pd.DataFrame) -> None:
    """Fills of panel (b): share classes, hatched suppressed districts, white districts without orchards."""
    g = units.merge(tab[["OKRES_KOD", "cls"]], left_on="KOD", right_on="OKRES_KOD", validate="one_to_one")
    for k, col in enumerate(SHARE_RAMP):
        sub = g[g["cls"] == k]
        if len(sub):
            sub.plot(ax=ax, color=col, lw=0, zorder=1)
    sub = g[g["cls"] == -1]
    if len(sub):
        sub.plot(ax=ax, facecolor=FILL_SUPP, edgecolor="none", hatch=HATCH, hatchcolor=HATCH_SUPP,
                 hatch_linewidth=0.3, lw=0, zorder=1)
    sub = g[g["cls"] == -2]
    if len(sub):
        sub.plot(ax=ax, color=FILL_NONE, lw=0, zorder=1)


def true_north_deg(xmin: float, ymin: float, xmax: float, ymax: float) -> float:
    """Angle of true north at the map centre, degrees clockwise from grid north (EPSG:5514)."""
    to_ll = Transformer.from_crs(CRS, "EPSG:4326", always_xy=True)
    to_xy = Transformer.from_crs("EPSG:4326", CRS, always_xy=True)
    cx, cy = (xmin + xmax) / 2, (ymin + ymax) / 2
    lon, lat = to_ll.transform(cx, cy)
    nx, ny = to_xy.transform(lon, lat + 0.5)
    return float(np.degrees(np.arctan2(nx - cx, ny - cy)))


def map_extent(pad: float = 6_000.0) -> tuple[float, float, float, float]:
    """Map extent: bounds of the RÚIAN state outline plus a margin (m)."""
    x0, y0, x1, y1 = pyogrio.read_info(BOUNDARIES["country"], encoding=RUIAN_ENCODING)["total_bounds"]
    return x0 - pad, y0 - pad, x1 + pad, y1 + pad


def scale_bar_and_north(ax, xmin: float, ymin: float, xmax: float, ymax: float, km: int = 50) -> float:
    """50 km scale bar (lower left) and a north arrow pointing to true north (upper right).

    Returns the angle (degrees, clockwise from grid north) of true north at the map centre.
    """
    x0, y0 = xmin + 12_000, ymin + 12_000
    ax.plot([x0, x0 + km * 1000], [y0, y0], color="#000000", lw=1.0, solid_capstyle="butt", zorder=7)
    for xx in (x0, x0 + km * 1000):
        ax.plot([xx, xx], [y0, y0 + 2_500], color="#000000", lw=0.6, zorder=7)
    ax.text(x0 + km * 500, y0 + 4_000, f"{km} km", ha="center", va="bottom", fontsize=S.FONT_SIZE, zorder=7)
    ang = true_north_deg(xmin, ymin, xmax, ymax)
    L = 22_000
    ax_, ay_ = xmax - 18_000, ymax - 40_000
    dx, dy = L * np.sin(np.radians(ang)), L * np.cos(np.radians(ang))
    ax.add_patch(FancyArrowPatch((ax_, ay_), (ax_ + dx, ay_ + dy), arrowstyle="-|>", mutation_scale=7,
                                 lw=0.8, color="#000000", zorder=7))
    ax.text(ax_ + dx * 1.18, ay_ + dy * 1.18, "N", ha="center", va="bottom", fontsize=S.FONT_SIZE, zorder=7)
    return ang


def main() -> None:
    S.apply()
    units, units_df, state = load_boundaries()
    pts, st = load_points()
    tab = district_table(units_df)

    xmin, ymin, xmax, ymax = map_extent()
    map_w = 140.0
    map_h = map_w * (ymax - ymin) / (xmax - xmin)
    fig = S.fig_mm("double", 2 * map_h + 9.0)
    axes = [S.axes_mm(fig, 4.0, map_h + 6.0, map_w, map_h), S.axes_mm(fig, 4.0, 2.0, map_w, map_h)]
    for ax in axes:
        ax.set_xlim(xmin, xmax)
        ax.set_ylim(ymin, ymax)
        ax.set_aspect("equal")
        ax.set_axis_off()

    # (a) all classes + stations
    ax = axes[0]
    draw_base(ax, units_df, state)
    n_cls = {}
    for cls in DRAW_ORDER:
        d = pts[pts["KULTURANAZ"] == cls]
        n_cls[cls] = len(d)
        ax.scatter(d["x"], d["y"], s=0.6, c=S.C[cls], lw=0, rasterized=True, zorder=3)
    ax.scatter(st["x"], st["y"], s=9, marker="^", facecolors="none", edgecolors="#000000", linewidths=0.45,
               zorder=5)
    ang = scale_bar_and_north(ax, xmin, ymin, xmax, ymax)
    h_a = [Line2D([], [], ls="none", marker="o", ms=4, mfc=S.C[c], mec="none",
                  label=f"{CLASSES[c]} (n = {n_cls[c]:,})") for c in ["vinice", ORCHARD, "chmelnice"]]
    h_a.append(Line2D([], [], ls="none", marker="^", ms=4, mfc="none", mec="#000000", mew=0.6,
                      label=f"CHMI stations with daily\nTMI in 2024 (n = {len(st):,})"))
    ax.legend(handles=h_a, loc="upper left", bbox_to_anchor=(1.01, 0.98), borderaxespad=0, labelspacing=0.7)
    S.panel_label(ax, "(a)", dx_mm=-3, dy_mm=-3)

    # (b) share of claimed orchards by district; eligible districts outlined; no parcel points
    ax = axes[1]
    draw_choropleth(ax, units_df, tab)
    draw_base(ax, units_df, state)
    el = units_df[units_df["KOD"].isin(tab.loc[tab["eligible"], "OKRES_KOD"])]
    el.boundary.plot(ax=ax, color=FILL_NONE, lw=LW_CASING, zorder=5.9)
    el.boundary.plot(ax=ax, color=EDGE_ELIG, lw=LW_ELIG, zorder=6)
    scale_bar_and_north(ax, xmin, ymin, xmax, ymax)
    n_elig, n_elig_orch = int(tab["eligible"].sum()), int(tab.loc[tab["eligible"], "n_orchards"].sum())
    h_b = [Patch(fc=col, ec=GREY_OKRES, lw=0.3, label=lab) for col, lab in zip(SHARE_RAMP, SHARE_LABELS)]
    h_b += [Patch(fc=FILL_SUPP, ec=GREY_OKRES, lw=0.3, hatch=HATCH, hatchcolor=HATCH_SUPP, hatch_linewidth=0.3,
                  label=f"Fewer than {D.DISTRICT_MIN} claimed or\nunclaimed orchards"),
            Patch(fc=FILL_NONE, ec=GREY_OKRES, lw=0.3, label="No orchards"),
            Patch(fc="none", ec=EDGE_ELIG, lw=LW_ELIG,
                  label=f"Eligible districts (n = {n_elig};\n{n_elig_orch:,} orchards)")]
    ax.legend(handles=h_b, loc="upper left", bbox_to_anchor=(1.01, 0.98), borderaxespad=0, labelspacing=0.7,
              title="Share of claimed orchards", alignment="left")
    S.panel_label(ax, "(b)", dx_mm=-3, dy_mm=-3)

    # plotted values: (a) parcels and stations, no claim information; (b) districts, suppressed
    names = units_df.set_index("KOD")["NAZEV"]
    p_out = pts.assign(layer="parcel_centroid", panel="(a)", class_en=pts["KULTURANAZ"].map(CLASSES),
                       district_name=pts["OKRES_KOD"].map(names))
    p_out = p_out[["layer", "panel", "KULTURANAZ", "class_en", "OKRES_KOD", "district_name", "x", "y"]]
    p_out = p_out.astype({"OKRES_KOD": "Int64"}).sort_values(["KULTURANAZ", "OKRES_KOD", "x", "y"],
                                                             ignore_index=True)   # row order not by parcel ID
    s_out = pd.DataFrame({"layer": "chmi_station_tmi_2024", "panel": "(a)", "station_id": st["WSI"],
                          "x": st["x"], "y": st["y"], "lon": st["lon"], "lat": st["lat"]})
    out_a = pd.concat([p_out, s_out], ignore_index=True)
    out_a["crs"] = CRS
    out_b = tab[["OKRES_KOD", "n_orchards", "n_claimed", "n_unclaimed", "share", "eligible"]]
    files = S.save(fig, NAME) + [S.write_data(out_a, DATA_A), S.write_data(out_b, DATA_B)]
    in_cz = gpd.GeoSeries(gpd.points_from_xy(st["x"], st["y"]), crs=CRS).within(state.union_all().buffer(0))
    n_by = tab["cls"].value_counts()
    print(f"   stations: {len(st)} plotted ({int(in_cz.sum())} inside the simplified state outline); "
          f"true north at map centre {ang:+.2f} deg from grid north; eligible districts {n_elig} "
          f"({n_elig_orch} orchards); districts per share class "
          + ", ".join(f"{lab} {int(n_by.get(k, 0))}" for k, lab in enumerate(SHARE_LABELS))
          + f"; suppressed {int(n_by.get(-1, 0))}; no orchards {int(n_by.get(-2, 0))}")
    S.report(NAME.split("_")[0], files, len(pts) + len(st) + len(tab))


if __name__ == "__main__":
    main()
