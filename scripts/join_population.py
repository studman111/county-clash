"""Join 1: county population onto the gazetteer spine.

Usage: python -I join_population.py <project folder>

Spine: 2025 county gazetteer (data_raw zip), key GEOID.
Other side: county rows (SUMLEV 050) of co-est2024-alldata, key STATE + COUNTY.
Left join onto the spine; writes data_clean/county_table.csv.
"""
import io
import os
import sys
import zipfile

import pandas as pd

proj = sys.argv[1]
raw = os.path.join(proj, "data_raw")
KEEP = ["POPESTIMATE2024", "NPOPCHG2024", "BIRTHS2024", "DEATHS2024",
        "DOMESTICMIG2024", "INTERNATIONALMIG2024"]

pop = pd.read_csv(os.path.join(raw, "co-est2024-alldata_2026-11-03.csv"),
                  dtype=str, keep_default_na=False, encoding="latin-1")
counties = pop[pop["SUMLEV"] == "050"].copy()
print(f"population rows before filter: {len(pop)}, after (SUMLEV 050): {len(counties)}")
counties["fips"] = counties["STATE"] + counties["COUNTY"]
counties = counties[["fips", "STATE"] + KEEP]
for c in KEEP:
    counties[c] = counties[c].astype("int64")

with zipfile.ZipFile(os.path.join(raw, "census_gazetteer_counties_2025_2026-11-03.zip")) as z:
    gaz = pd.read_csv(io.StringIO(z.read(z.namelist()[0]).decode("utf-8")),
                      sep="|", dtype=str, keep_default_na=False)
gaz.columns = [c.strip() for c in gaz.columns]
gaz = gaz[["GEOID", "USPS", "NAME"]]

merged = gaz.merge(counties.drop(columns="STATE"), how="left", left_on="GEOID",
                   right_on="fips", indicator=True)
matched = int((merged["_merge"] == "both").sum())
spine_only = merged[merged["_merge"] == "left_only"]
pop_only = set(counties["fips"]) - set(gaz["GEOID"])
print(f"rows in: spine {len(gaz)}, population {len(counties)}; rows out: {len(merged)}; matched: {matched}")
print(f"unmatched spine rows: {len(spine_only)} (USPS values: {spine_only['USPS'].value_counts().to_dict()}); "
      f"examples: {spine_only['NAME'].head(3).tolist()}")
print(f"unmatched population rows: {len(pop_only)}")

out = merged.drop(columns=["fips", "_merge"])
out[KEEP] = out[KEEP].astype("Int64")  # whole numbers, blank for the unmatched rows
os.makedirs(os.path.join(proj, "data_clean"), exist_ok=True)
out.to_csv(os.path.join(proj, "data_clean", "county_table.csv"), index=False)

print("sum POPESTIMATE2024, county rows:", int(counties["POPESTIMATE2024"].sum()))
states = pop[pop["SUMLEV"] == "040"]
print("sum POPESTIMATE2024, state rows:", int(states["POPESTIMATE2024"].astype("int64").sum()), f"({len(states)} rows)")
print("sum POPESTIMATE2024, joined table:", int(out["POPESTIMATE2024"].sum()))
print("joined table shape:", out.shape)

named = out.merge(pop[pop["SUMLEV"] == "050"][["STATE", "COUNTY", "STNAME", "CTYNAME"]]
                  .assign(GEOID=lambda d: d["STATE"] + d["COUNTY"])[["GEOID", "STNAME"]],
                  on="GEOID", how="left")
d = named.dropna(subset=["DOMESTICMIG2024"])
cols = ["NAME", "STNAME", "DOMESTICMIG2024"]
print("largest DOMESTICMIG2024:")
print(d.nlargest(5, "DOMESTICMIG2024")[cols].to_string(index=False))
print("smallest DOMESTICMIG2024:")
print(d.nsmallest(5, "DOMESTICMIG2024")[cols].to_string(index=False))
