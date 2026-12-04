<context>
Phases 0–3c are done. The manuscript numbers come from runs/R2b_20261027 (code at HEAD, last
commit 3cd40c4 or later). Read CLAUDE.md, docs/audit/STATUS.md, docs/audit/10_methods_facts_v2.md
(especially its list of UNVERIFIED items) and docs/audit/09_primary_results.md first.
The Methods section is now being written from 10_methods_facts_v2.md. This session closes the
factual gaps that file lists and produces the descriptive tables that Methods and Fig. 1–2 need.
It is DESCRIPTIVE ONLY: no new AUC, contrast, bootstrap, model fit or p-value, and no change to any
existing output. Then stop.
</context>

<decisions approved_by="user">
D23 New script src/17_methods_facts.py, run with FROST_OUT=runs/R2b_20261027; outputs in
    results/17_methods_facts/. Every output carries the note "descriptive (Methods), not part of
    the analysis plan" (a column or a header comment line).
D24 Read-only Earth Engine: at most 2 getInfo calls (task 4), logged to
    runs/R2b_20261027/ee_calls_17.log. No export, no asset, no Drive write.
D25 Population and labels exactly as in R2b: data/processed/common_population.csv and
    szif_ground_truth_by_dpb.csv from runs/R2b_20261027; class names as in KULTURANAZ.
</decisions>

<task>
1. Inventory (read-only). Report, and skip any later step whose output already exists:
   a) docs/audit/09_evidence/aef_versions_cz.csv;
   b) any district (okres) boundary layer under data/raw: path, CRS, the attribute holding the
      district code, and whether its codes match OKRES_KOD (count matched / unmatched);
   c) any CHMI documentation under data/raw/chmi (readme or metadata) that defines TIMEFUNC
      (in particular the TMI reading time 20:00) and the QUALITY codes 2 and 4; quote it with path.

2. Local descriptives in src/17_methods_facts.py, one CSV each:
   a) lpis_class_totals.csv: from the national 2024-12-31 shapefile, for vinice, ovocný sad and
      chmelnice: parcel count and total area in ha (geometric area in EPSG:5514, and the sum of
      VYMERA with its unit stated) for all parcels and for parcels ≥ 1,000 m²; share retained by
      count and by area.
   b) district_table.csv: per OKRES_KOD: common orchards, claimed, unclaimed, eligible (bool),
      E1 weight share (from results/15_district_influence/district_weights.csv, marked post hoc),
      all-class common parcels; district name if the layer from 1b has one.
   c) station_network.csv: per element (TMI, TPM, T) and year, and for the 2024 event window:
      number of qualifying stations and the median, P10 and P90 of the nearest-neighbour distance
      between qualifying stations (km, EPSG:5514); plus parcel-centroid-to-nearest-station
      distance (median, P10, P90) by class for the common population.
   d) event_by_class_claim.csv: 2024, common population, by class and, for orchards, by claim
      status: event-window TMI and TPM minima (median, P10, P90), share of parcels with TMI
      minimum < −2 °C and < −3 °C, and event-window air and ground dose medians.
   e) season_by_year_class.csv: 2019–2024, by class (common population) and for all classes
      together: GDD, air-frost dose and ground dose, each as median, P25 and P75 (Fig. 2 data).
   f) embedding_norms.csv: per year, common population: AEF and TESSERA parcel-mean L2 norms
      (min, P1, median, P99, max). For the AEF pixel norms, cite the existing log line; do not
      recompute.
   Unit check tools/verify/test_17.py on a small synthetic table (medians, shares, nearest-
   neighbour distances against hand-computed values). Commit.

3. Code facts (read-only; quote path:line for every answer):
   a) d_mahal: from which centroid the 2024 change vector is taken, which change vectors enter
      the Ledoit–Wolf fit, and whether 2024 enters that fit;
   b) the stated reason (code comment, docstring or Cursor transcript in
      _frozen/2026-10-23_evidence/) for leaving VYSKA out of the dose–response models;
   c) SVAZITOST: dtype, min / median / max in the common population, and any unit hint in data
      or code;
   d) Sentinel-2 in 09: how the 20 m bands B5 and B8A are combined with 10 m bands (per-image
      index computation, any resampling setting).

4. Read-only Earth Engine (D24):
   a) unless 1a exists: DATASET_VERSION and MODEL_VERSION of every
      GOOGLE/SATELLITE_EMBEDDING/V1/ANNUAL image intersecting the Czechia bbox used in 11, per
      year → docs/audit/09_evidence/aef_versions_cz.csv; report whether all are 1.0 / 2.1;
   b) projection (crs, nominalScale) of one 2024 Sentinel-2 image's CIre band as built in 09, of
      the 2024 PRE-window median composite as built in 09, and the grid that reduceRegions at
      scale 10 without crs uses for it → docs/audit/09_evidence/s2_grid_probe.json.

5. Write docs/audit/11_methods_facts_addendum.md: one table "item | manuscript section | value |
   source (file:row or path:line)" covering tasks 1–4, then the updated list of items that remain
   UNVERIFIED. Update STATUS.md, and add to "Current mission" in CLAUDE.md:
   "4a Methods facts → docs/audit/11_methods_facts_addendum.md". Commit.
</task>

<constraints>
- Do not modify or rerun steps 01–16. Under runs/ add only results/17_methods_facts/ and the EE
  log; change nothing else there.
- No AUC, contrast, bootstrap, model fit or p-value. Descriptive statistics only.
- No network or EE calls other than D24. No pip install.
- If an input for a table is missing, write the table without it, mark the gap in the addendum,
  and continue; stop and ask only if a whole task cannot be done.
</constraints>

<done_when>
Commits exist; docs/audit/11_methods_facts_addendum.md and results/17_methods_facts/*.csv exist.
Final reply to me in Czech, at most 25 lines, numbers only:
(1) commit hashes; (2) national class totals, all vs ≥ 1,000 m² (count, ha); (3) median
inter-station distance for TMI in 2024 and in the event window; (4) orchard event-window TMI
minima by claim status (common population); (5) AEF versions of the Czech tiles; (6) S2 grid
result; (7) d_mahal answer; (8) VYSKA reason; (9) district boundary layer: path or "none";
CHMI TIMEFUNC / QUALITY documentation: path or "none"; (10) remaining UNVERIFIED items.
</done_when>
