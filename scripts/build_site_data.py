"""Build the small data files the website reads (app_data/).

Usage: python -I scripts/build_site_data.py <project folder>

Spine: data_clean/county_table_full.csv (3,222 counties, from join_all.py).
Join 7: NOAA nClimDiv county temperature and precipitation, 2015 to 2024.
  NOAA numbers the states in its own order (Arkansas is 03), so the state
  code is translated to the Census FIPS code before the join.
Join 8: OurAirports, nearest airport with scheduled airline service
  (a distance computed from each county center, so every county gets a value).
Writes app_data/counties.csv and app_data/rent_history.csv.
"""
import glob
import os
import sys

import numpy as np
import pandas as pd

proj = sys.argv[1]
raw = os.path.join(proj, "data_raw")
out_dir = os.path.join(proj, "app_data")
os.makedirs(out_dir, exist_ok=True)

df = pd.read_csv(os.path.join(proj, "data_clean", "county_table_full.csv"), dtype={"GEOID": str})
N = len(df)
print("spine rows:", N)

# NOAA state code (01 to 48, 50 Alaska) to Census state FIPS
NOAA_TO_FIPS = {
    "01": "01", "02": "04", "03": "05", "04": "06", "05": "08", "06": "09", "07": "10", "08": "12",
    "09": "13", "10": "16", "11": "17", "12": "18", "13": "19", "14": "20", "15": "21", "16": "22",
    "17": "23", "18": "24", "19": "25", "20": "26", "21": "27", "22": "28", "23": "29", "24": "30",
    "25": "31", "26": "32", "27": "33", "28": "34", "29": "35", "30": "36", "31": "37", "32": "38",
    "33": "39", "34": "40", "35": "41", "36": "42", "37": "44", "38": "45", "39": "46", "40": "47",
    "41": "48", "42": "49", "43": "50", "44": "51", "45": "53", "46": "54", "47": "55", "48": "56",
    "49": "15", "50": "02",
}


def read_climdiv(pattern):
    files = sorted(glob.glob(os.path.join(raw, pattern)))
    if not files:
        return None, None
    path = files[-1]
    widths = [2, 3, 2, 4] + [7] * 12
    names = ["noaa_state", "county", "element", "year"] + [f"m{m:02d}" for m in range(1, 13)]
    t = pd.read_fwf(path, widths=widths, names=names, dtype=str)
    for c in names[4:]:
        t[c] = pd.to_numeric(t[c], errors="coerce")
        t.loc[t[c] <= -9.99, c] = np.nan  # NOAA missing-value codes (-99.99, -9.99)
    t["year"] = t["year"].astype(int)
    print(f"{os.path.basename(path)}: {len(t)} rows, years {t.year.min()} to {t.year.max()}, "
          f"NOAA state codes {t.noaa_state.nunique()}")
    t["GEOID"] = t["noaa_state"].map(NOAA_TO_FIPS) + t["county"]
    unknown = t["GEOID"].isna().sum()
    print("  rows with a NOAA state code not in the table:", unknown)
    t = t[(t.year >= 2015) & (t.year <= 2024)].dropna(subset=["GEOID"])
    return t, os.path.basename(path)


weather_note = []
temp, f1 = read_climdiv("climdiv-tmpccy*")
if temp is not None:
    months = [f"m{m:02d}" for m in range(1, 13)]
    tavg = temp.groupby("GEOID")[months].mean()
    tavg.columns = [f"tavg_{c[1:]}" for c in tavg.columns]
    print("  counties with 2015 to 2024 temperatures:", len(tavg))
    t = df.merge(tavg, left_on="GEOID", right_index=True, how="left", indicator=True)
    assert len(t) == N
    print(f"  [join NOAA temperature] rows out {len(t)}, matched {(t._merge == 'both').sum()}, "
          f"spine only {(t._merge == 'left_only').sum()}, NOAA only {len(set(tavg.index) - set(df.GEOID))} "
          f"e.g. {sorted(set(tavg.index) - set(df.GEOID))[:3]}")
    df = t.drop(columns="_merge")
    weather_note.append(f1)
    b = df.loc[df.GEOID == "05007", [f"tavg_{m:02d}" for m in range(1, 13)]].round(1)
    print("  Benton County AR monthly average temperature, F:", b.values.tolist())

prcp, f2 = read_climdiv("climdiv-pcpncy*")
if prcp is not None:
    months = [f"m{m:02d}" for m in range(1, 13)]
    prcp["year_total"] = prcp[months].sum(axis=1, min_count=12)
    yearly = prcp.groupby("GEOID")["year_total"].mean().rename("precip_in_year")
    t = df.merge(yearly, left_on="GEOID", right_index=True, how="left")
    assert len(t) == N
    print(f"  [join NOAA precipitation] matched {t.precip_in_year.notna().sum()}")
    df = t
    weather_note.append(f2)
    print("  Benton County AR yearly precipitation, inches:",
          round(float(df.loc[df.GEOID == "05007", "precip_in_year"].iloc[0]), 1))

ap_files = sorted(glob.glob(os.path.join(raw, "*airports*.csv")))
if ap_files:
    ap = pd.read_csv(ap_files[-1], dtype=str, keep_default_na=False)
    print(f"{os.path.basename(ap_files[-1])}: {len(ap)} rows")
    keep = ap[(ap.iso_country == "US") & (ap.scheduled_service == "yes")
              & ap.type.isin(["large_airport", "medium_airport"])].copy()
    print("  US airports with scheduled service, large or medium:", len(keep),
          "of which large:", (keep.type == "large_airport").sum())
    keep["lat"] = keep.latitude_deg.astype(float)
    keep["lon"] = keep.longitude_deg.astype(float)
    la, lo = np.radians(df.lat.values)[:, None], np.radians(df.lon.values)[:, None]
    pa, po = np.radians(keep.lat.values)[None, :], np.radians(keep.lon.values)[None, :]
    a = np.sin((pa - la) / 2) ** 2 + np.cos(la) * np.cos(pa) * np.sin((po - lo) / 2) ** 2
    d = 2 * 3958.8 * np.arcsin(np.sqrt(a))
    idx = d.argmin(axis=1)
    df["airport_miles"] = d.min(axis=1)
    df["airport_name"] = keep.name.values[idx]
    df["airport_code"] = keep.iata_code.values[idx]
    b = df[df.GEOID == "05007"].iloc[0]
    print(f"  Benton County AR nearest airline airport: {b.airport_name} ({b.airport_code}), "
          f"{b.airport_miles:.1f} miles")

# Disaster types: distinct FEMA disasters since 2015 by kind, one row per county (COVID-19 left out).
# FEMA files most tornadoes as "Severe Storm" with TORNADOES in the title, so the title is checked too.
fe = pd.read_csv(os.path.join(raw, "fema_disaster_declarations_2026-11-03.csv"), dtype=str)
fe = fe[(fe["fipsCountyCode"].astype(int) != 0) & (fe["incidentType"] != "Biological")].copy()
fe["GEOID"] = fe["fipsStateCode"].str.zfill(2) + fe["fipsCountyCode"].str.zfill(3)
title = fe["declarationTitle"].fillna("").str.upper()
kind = fe["incidentType"]
TYPES = {
    "dis_tornado": (kind == "Tornado") | title.str.contains("TORNADO"),
    "dis_hurricane": kind.isin(["Hurricane", "Tropical Storm", "Typhoon", "Tropical Depression"])
                     | title.str.contains("HURRICANE|TROPICAL STORM|TYPHOON"),
    "dis_flood": kind.isin(["Flood", "Dam/Levee Break"]) | title.str.contains("FLOOD"),
    "dis_wildfire": (kind == "Fire") | title.str.contains("FIRE"),
    "dis_winter": kind.isin(["Winter Storm", "Severe Ice Storm", "Snowstorm"])
                  | title.str.contains("WINTER|SNOW|ICE STORM|BLIZZARD"),
}
for col, mask in TYPES.items():
    counts = fe[mask].groupby("GEOID")["disasterNumber"].nunique()
    df[col] = df["GEOID"].map(counts).fillna(0).astype(int)  # 0 = searched FEMA and found none
    print(f"  {col}: counties with at least one = {(df[col] > 0).sum()}")
print("  Benton County AR disaster types:", df.loc[df.GEOID == "05007", list(TYPES)].iloc[0].to_dict())

cols = ["GEOID", "USPS", "NAME", "state_name", "lat", "lon", "POPESTIMATE2024", "area_type", "metro_area",
        "rent_2026_09", "income_2022", "rent_share_pct", "unemp_rate_2023", "job_growth_2018_2023",
        "distinct_disasters_non_covid", "migration_per_1000", "DOMESTICMIG2024"]
cols += [c for c in df.columns if c.startswith("tavg_")]
cols += [c for c in ["precip_in_year", "airport_miles", "airport_name", "airport_code"] if c in df]
cols += list(TYPES)
site = df[cols]
site.to_csv(os.path.join(out_dir, "counties.csv"), index=False)
print("app_data/counties.csv:", site.shape)

rh = pd.read_csv(os.path.join(proj, "data_clean", "rent_history_long.csv"), dtype={"GEOID": str})
rh["rent"] = rh["rent"].round(0).astype(int)
rh.to_csv(os.path.join(out_dir, "rent_history.csv"), index=False)
print("app_data/rent_history.csv:", rh.shape, "size MB",
      round(os.path.getsize(os.path.join(out_dir, "rent_history.csv")) / 1e6, 1))
