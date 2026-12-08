"""Joins 2 to 6: attach income, jobs, rent, disasters, metro area and location
to the county table from join 1 (data_clean/county_table.csv).

Usage: python -I scripts/join_all.py <project folder>

Spine: the 3,222 counties of data_clean/county_table.csv (gazetteer GEOID).
Every join is a left join onto the spine, keyed on the five-character text GEOID.
Writes data_clean/county_table_full.csv and data_clean/rent_history_long.csv.
"""
import io
import os
import sys
import zipfile

import pandas as pd

proj = sys.argv[1]
raw = os.path.join(proj, "data_raw")
clean = os.path.join(proj, "data_clean")

spine = pd.read_csv(os.path.join(clean, "county_table.csv"), dtype={"GEOID": str})
N = len(spine)
print(f"spine rows: {N}, GEOID unique: {spine['GEOID'].is_unique}")


def report(name, table, other, key="GEOID"):
    m = spine[[key]].merge(other[[key]], on=key, how="outer", indicator=True)
    both = int((m["_merge"] == "both").sum())
    left = m[m["_merge"] == "left_only"][key].tolist()
    right = m[m["_merge"] == "right_only"][key].tolist()
    print(f"[{name}] expected rows {N}, rows out {len(table)}, matched {both}, "
          f"spine only {len(left)} e.g. {left[:3]}, other only {len(right)} e.g. {right[:3]}")
    assert len(table) == N, "row count changed: a key is duplicated"


# Join 2: gazetteer location (latitude, longitude, land area)
with zipfile.ZipFile(os.path.join(raw, "census_gazetteer_counties_2025_2026-11-03.zip")) as z:
    gaz = pd.read_csv(io.StringIO(z.read(z.namelist()[0]).decode("utf-8")),
                      sep="|", dtype=str, keep_default_na=False)
gaz.columns = [c.strip() for c in gaz.columns]
gaz = gaz[["GEOID", "INTPTLAT", "INTPTLONG", "ALAND_SQMI"]].copy()
gaz["lat"] = gaz["INTPTLAT"].astype(float)
gaz["lon"] = gaz["INTPTLONG"].astype(float)
gaz["land_sqmi"] = gaz["ALAND_SQMI"].astype(float)
t = spine.merge(gaz[["GEOID", "lat", "lon", "land_sqmi"]], on="GEOID", how="left")
report("gazetteer location", t, gaz)
spine = t

# State names from the population file (state rows, SUMLEV 040)
pop = pd.read_csv(os.path.join(raw, "co-est2024-alldata_2026-11-03.csv"), dtype=str,
                  keep_default_na=False, encoding="latin-1")
st = pop[pop["SUMLEV"] == "040"][["STATE", "STNAME"]].rename(columns={"STNAME": "state_name"})
spine["STATE"] = spine["GEOID"].str[:2]
spine = spine.merge(st, on="STATE", how="left")
spine.loc[spine["STATE"] == "72", "state_name"] = "Puerto Rico"
print("state names attached:", spine["state_name"].notna().sum())

# Join 3: USDA unemployment, employment and income (county rows only)
u = pd.read_excel(os.path.join(raw, "Unemployment2023_2026-11-03.xlsx"),
                  sheet_name="Unemployment Med HH Income", header=4, dtype=str)
u["FIPS_Code"] = u["FIPS_Code"].str.zfill(5)
before = len(u)
u = u[(u["FIPS_Code"].str[2:] != "000")].copy()
print(f"USDA rows before filter {before}, after county-level filter {len(u)}")
cols = {"Unemployment_rate_2023": "unemp_rate_2023", "Civilian_labor_force_2023": "labor_force_2023",
        "Employed_2018": "employed_2018", "Employed_2023": "employed_2023",
        "Median_Household_Income_2022": "income_2022", "Metro_2023": "metro_2023"}
u = u.rename(columns={"FIPS_Code": "GEOID", **cols})[["GEOID", *cols.values()]]
for c in cols.values():
    u[c] = pd.to_numeric(u[c], errors="coerce")
u["job_growth_2018_2023"] = (u["employed_2023"] / u["employed_2018"] - 1) * 100
print("USDA GEOID unique:", u["GEOID"].is_unique)
t = spine.merge(u, on="GEOID", how="left")
report("USDA jobs and income", t, u)
spine = t

# Join 4: Zillow rent (wide file, one row per county); build the key from two numbers
zr = pd.read_csv(os.path.join(raw, "zillow_zori_county_2026-11-03.csv"), dtype=str)
zr["GEOID"] = zr["StateCodeFIPS"].str.zfill(2) + zr["MunicipalCodeFIPS"].str.zfill(3)
months = [c for c in zr.columns if c[:2] == "20"]
print("Zillow rows", len(zr), "GEOID unique:", zr["GEOID"].is_unique, "months", months[0], "to", months[-1])
for c in months:
    zr[c] = pd.to_numeric(zr[c], errors="coerce")
zr["rent_2026_09"] = zr["2026-09-30"]
zr["rent_2025_09"] = zr["2025-09-30"]
zr["rent_change_1yr"] = (zr["rent_2026_09"] / zr["rent_2025_09"] - 1) * 100
t = spine.merge(zr[["GEOID", "rent_2026_09", "rent_2025_09", "rent_change_1yr"]], on="GEOID", how="left")
report("Zillow rent", t, zr)
spine = t
longr = zr[zr["GEOID"].isin(spine["GEOID"])].melt(id_vars="GEOID", value_vars=months,
                                                   var_name="month", value_name="rent").dropna()
longr.to_csv(os.path.join(clean, "rent_history_long.csv"), index=False)
print("rent history rows:", len(longr), "counties:", longr["GEOID"].nunique())

# Join 5: FEMA, aggregated to one row per county first (state-wide rows 000 dropped)
fe = pd.read_csv(os.path.join(raw, "fema_disaster_declarations_2026-11-03.csv"), dtype=str)
fe["GEOID"] = fe["fipsStateCode"].str.zfill(2) + fe["fipsCountyCode"].str.zfill(3)
print("FEMA rows", len(fe), "state-wide rows (000):", int((fe["fipsCountyCode"].astype(int) == 0).sum()))
fe = fe[fe["fipsCountyCode"].astype(int) != 0]
agg = fe.groupby("GEOID").agg(declaration_rows=("disasterNumber", "size"),
                              distinct_disasters=("disasterNumber", "nunique"),
                              distinct_disasters_non_covid=("incidentType",
                                                            lambda s: 0)).reset_index()
nc = fe[fe["incidentType"] != "Biological"].groupby("GEOID")["disasterNumber"].nunique()
agg["distinct_disasters_non_covid"] = agg["GEOID"].map(nc).fillna(0).astype(int)
print("FEMA aggregated rows:", len(agg))
t = spine.merge(agg, on="GEOID", how="left")
report("FEMA disasters", t, agg)
for c in ["declaration_rows", "distinct_disasters", "distinct_disasters_non_covid"]:
    t[c] = t[c].fillna(0).astype(int)  # searched and found nothing = 0
spine = t

# Join 6: metro and micro areas (crosswalk), notes rows at the bottom filtered out
cb = pd.read_excel(os.path.join(raw, "list1_2023_2026-11-03.xlsx"), header=2, dtype=str)
b = len(cb)
cb = cb[cb["FIPS State Code"].fillna("").str.len() == 2].copy()
print(f"CBSA rows before filter {b}, after dropping note rows {len(cb)}")
cb["GEOID"] = cb["FIPS State Code"] + cb["FIPS County Code"]
cb["area_type"] = cb["Metropolitan/Micropolitan Statistical Area"].str.replace(" Statistical Area", "")
cb = cb.rename(columns={"CBSA Title": "metro_area"})[["GEOID", "metro_area", "area_type"]]
t = spine.merge(cb, on="GEOID", how="left")
report("metro areas", t, cb)
t["area_type"] = t["area_type"].fillna("Rural (outside any area)")
spine = t

# Derived columns
spine["rent_share_pct"] = spine["rent_2026_09"] * 12 / spine["income_2022"] * 100
spine["migration_per_1000"] = spine["DOMESTICMIG2024"] / spine["POPESTIMATE2024"] * 1000

spine.drop(columns=["STATE"]).to_csv(os.path.join(clean, "county_table_full.csv"), index=False)
print("final shape:", spine.shape)
print("values per column:")
print(spine.notna().sum().to_string())
print("population sum:", int(spine["POPESTIMATE2024"].sum()))
ar = spine[spine["USPS"] == "AR"]
print("Arkansas rows:", len(ar), "population sum:", int(ar["POPESTIMATE2024"].sum()))
print(spine[spine["GEOID"].isin(["05007", "05143"])].T.to_string())
