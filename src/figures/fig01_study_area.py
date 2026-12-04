"""Fig. 1: study area (EPSG:5514).

(a) Common-population parcels (centroids) by class, and CHMI stations qualifying
    for daily TMI in 2024 (>= 90 % of the days 1 Apr-15 May; hollow triangles).
(b) Orchards only: unclaimed and claimed (claimed drawn on top); the 19 eligible
    districts filled #E6E6E6 with a 0.8 pt dark outline.
Both panels: Czechia outline (RÚIAN STATY_P) and all okres boundaries (RÚIAN
OKRESY_P; Prague from the kraj layer VUSC_P, KOD 19), thin grey, simplified for
display (50 m, preserve_topology=True). Parcels are linked to districts only by
the attribute OKRES_KOD = KOD; no spatial join.
District and state boundaries: RÚIAN, © ČÚZK, CC BY 4.0, simplified for display.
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

import style as S  # noqa: E402
from inputs import (BOUNDARIES, CLASSES, ORCHARD, P, PRAGUE_OKRES_KOD, PRAGUE_VUSC_KOD, RUIAN_ENCODING,  # noqa: E402
                    load_common, load_eligible, qualifying_tmi_stations, station_positions)

NAME = "fig01_study_area"
CRS = "EPSG:5514"
SIMPLIFY_M = 50.0
GREY_OKRES, GREY_STATE = "#BDBDBD", "#808080"
FILL_ELIG, EDGE_ELIG = "#E6E6E6", "#333333"
DRAW_ORDER = ["vinice", "chmelnice", ORCHARD]          # orchards last (on top)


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
    pts = com[["ID_DPB", "KULTURANAZ", "OKRES_KOD", "label"]].merge(pts, on="ID_DPB", how="left",
                                                                    validate="one_to_one")
    if pts[["x", "y"]].isna().any().any():
        raise ValueError("common-population parcels without geometry")
    q, _ = qualifying_tmi_stations()
    st = station_positions(q)
    tr = Transformer.from_crs("EPSG:4326", CRS, always_xy=True)
    st["x"], st["y"] = tr.transform(st["lon"].to_numpy(), st["lat"].to_numpy())
    return pts, st


def draw_base(ax, units: gpd.GeoDataFrame, state, elig: list[int] | None = None) -> None:
    if elig is not None:
        units[units["KOD"].isin(elig)].plot(ax=ax, color=FILL_ELIG, lw=0, zorder=1)
    units.boundary.plot(ax=ax, color=GREY_OKRES, lw=0.3, zorder=2)
    state.boundary.plot(ax=ax, color=GREY_STATE, lw=0.6, zorder=2.5)
    if elig is not None:
        units[units["KOD"].isin(elig)].boundary.plot(ax=ax, color=EDGE_ELIG, lw=0.8, zorder=6)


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
    elig = load_eligible()
    pts, st = load_points()
    pts["eligible_district"] = pts["OKRES_KOD"].isin(elig)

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

    # (b) orchards, claimed on top; eligible districts
    ax = axes[1]
    draw_base(ax, units_df, state, elig=elig)
    orch = pts[pts["KULTURANAZ"] == ORCHARD]
    unc, cla = orch[orch["label"] == 0], orch[orch["label"] == 1]
    ax.scatter(unc["x"], unc["y"], s=1.4, c=S.C[ORCHARD], lw=0, rasterized=True, zorder=3)
    ax.scatter(cla["x"], cla["y"], s=1.4, c="#000000", lw=0, rasterized=True, zorder=4)
    scale_bar_and_north(ax, xmin, ymin, xmax, ymax)
    n_elig_orch = int(orch["eligible_district"].sum())
    h_b = [Line2D([], [], ls="none", marker="o", ms=4, mfc=S.C[ORCHARD], mec="none",
                  label=f"Unclaimed orchards (n = {len(unc):,})"),
           Line2D([], [], ls="none", marker="o", ms=4, mfc="#000000", mec="none",
                  label=f"Claimed orchards (n = {len(cla):,})"),
           Patch(fc=FILL_ELIG, ec=EDGE_ELIG, lw=0.8,
                 label=f"Eligible districts (n = {len(elig)};\n{n_elig_orch:,} orchards)")]
    ax.legend(handles=h_b, loc="upper left", bbox_to_anchor=(1.01, 0.98), borderaxespad=0, labelspacing=0.7)
    S.panel_label(ax, "(b)", dx_mm=-3, dy_mm=-3)

    # plotted values
    names = units_df.set_index("KOD")["NAZEV"]
    p_out = pts.assign(layer="parcel_centroid", class_label=pts["KULTURANAZ"].map(CLASSES),
                       claimed=pts["label"].astype(int), district_name=pts["OKRES_KOD"].map(names),
                       panel=np.where(pts["KULTURANAZ"] == ORCHARD, "(a),(b)", "(a)"))
    p_out = p_out[["layer", "panel", "ID_DPB", "KULTURANAZ", "class_label", "claimed", "OKRES_KOD",
                   "district_name", "eligible_district", "x", "y"]].rename(columns={"ID_DPB": "id"})
    s_out = pd.DataFrame({"layer": "chmi_station_tmi_2024", "panel": "(a)", "id": st["WSI"], "x": st["x"],
                          "y": st["y"], "lon": st["lon"], "lat": st["lat"]})
    out = pd.concat([p_out, s_out], ignore_index=True)
    out["crs"] = CRS
    files = S.save(fig, NAME) + [S.write_data(out, NAME)]
    in_cz = gpd.GeoSeries(gpd.points_from_xy(st["x"], st["y"]), crs=CRS).within(state.union_all().buffer(0))
    print(f"   stations: {len(st)} plotted ({int(in_cz.sum())} inside the simplified state outline); "
          f"true north at map centre {ang:+.2f} deg from grid north; eligible-district orchards {n_elig_orch}")
    S.report(NAME.split("_")[0], files, len(pts) + len(st) + len(orch))


if __name__ == "__main__":
    main()
