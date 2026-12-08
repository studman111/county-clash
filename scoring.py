"""Scoring for County Clash: factor percentiles and the fit score.

Every factor is turned into a percentile score from 0 to 100 across the
counties in the deck (the analysis population), where the best county
scores 100 and the worst scores 0. The fit score ("fit power") is the
weighted average of those percentile scores, using the visitor's weights.
"""
import numpy as np
import pandas as pd

# key: (card name, column or computed, direction, unit, source label, icon)
# direction: "lower" = lower is better, "higher" = higher is better,
# "closer" = closer to the visitor's preference is better
FACTORS = {
    "rent": dict(name="Rent", direction="lower", unit="dollars per month",
                 fmt="${:,.0f}", source="Zillow Observed Rent Index, September 2026",
                 type_name="Thrifty", icon="🏠",
                 what="Typical monthly rent in September 2026"),
    "afford": dict(name="Affordability", direction="lower", unit="percent of income",
                   fmt="{:.1f}% of income", source="Zillow rent (Sept 2026) and USDA ERS median household income (2022)",
                   type_name="Budget", icon="💰",
                   what="Twelve months of rent as a share of the county's median household income"),
    "jobs": dict(name="Job growth", direction="higher", unit="percent change",
                 fmt="{:+.1f}% jobs", source="USDA ERS, employed residents 2018 and 2023",
                 type_name="Booming", icon="📈",
                 what="Change in the number of employed residents from 2018 to 2023"),
    "safety": dict(name="Disaster risk", direction="lower", unit="disasters since 2015",
                   fmt="{:.0f} disasters", source="FEMA disaster declarations, 2015 to October 2026",
                   type_name="Safe haven", icon="🛡️",
                   what="Distinct federally declared disasters since 2015, not counting COVID-19"),
    "momentum": dict(name="Momentum", direction="higher", unit="net movers per 1,000 residents",
                     fmt="{:+.1f} per 1,000", source="Census Bureau population estimates, vintage 2024",
                     type_name="Rising", icon="🚀",
                     what="People who moved in from other US counties minus people who moved out, 2024, per 1,000 residents"),
    "weather": dict(name="Weather", direction="higher", unit="comfortable months out of 12",
                    fmt="{:.0f} mo", source="NOAA nClimDiv county average temperature, 2015 to 2024",
                    type_name="Sunny", icon="☀️",
                    what="Months whose 2015 to 2024 average temperature falls inside your comfortable range"),
    "rain": dict(name="Rainfall", direction="closer", unit="inches per year",
                 fmt="{:.0f} in", source="NOAA nClimDiv county precipitation, 2015 to 2024",
                 type_name="Breezy", icon="🌧️",
                 what="Average yearly precipitation from 2015 to 2024, scored by closeness to your ideal"),
    "airport": dict(name="Airport", direction="lower", unit="miles",
                    fmt="{:.0f} mi", source="OurAirports airport list, downloaded December 8, 2026 (public domain)",
                    type_name="Jet-setter", icon="✈️",
                    what="Straight-line miles from the county's center to the nearest airport with scheduled airline service"),
    "family": dict(name="Family", direction="lower", unit="miles",
                   fmt="{:,.0f} mi", source="Census Bureau county gazetteer, 2025 (county centers)",
                   type_name="Hometown", icon="👨‍👩‍👧",
                   what="Straight-line miles from the county's center to the center of your family's county"),
}

BASE_COLUMNS = {"rent": "rent_2026_09", "afford": "rent_share_pct", "jobs": "job_growth_2018_2023",
                "safety": "distinct_disasters_non_covid", "momentum": "migration_per_1000",
                "rain": "precip_in_year", "airport": "airport_miles"}
MONTH_COLS = [f"tavg_{m:02d}" for m in range(1, 13)]


def haversine_miles(lat1, lon1, lat2, lon2):
    r = 3958.8
    p1, p2 = np.radians(lat1), np.radians(lat2)
    dphi = p2 - p1
    dl = np.radians(lon2) - np.radians(lon1)
    a = np.sin(dphi / 2) ** 2 + np.cos(p1) * np.cos(p2) * np.sin(dl / 2) ** 2
    return 2 * r * np.arcsin(np.sqrt(a))


def factor_values(df, prefs):
    """Return a DataFrame of raw factor values, one column per factor key."""
    out = pd.DataFrame(index=df.index)
    for k, col in BASE_COLUMNS.items():
        if col in df:
            out[k] = df[col]
    if all(c in df for c in MONTH_COLS):
        lo, hi = prefs["temp_range"]
        temps = df[MONTH_COLS]
        out["weather"] = ((temps >= lo) & (temps <= hi)).sum(axis=1).where(temps.notna().all(axis=1))
    fam = prefs.get("family_geoid")
    if fam and fam in set(df["GEOID"]):
        row = df.loc[df["GEOID"] == fam].iloc[0]
        out["family"] = haversine_miles(df["lat"], df["lon"], row["lat"], row["lon"])
    return out


def percentile_scores(values, direction, target=None):
    """0 to 100, best county 100, worst 0, ties share the average rank."""
    v = values.astype(float)
    if direction == "closer":
        v = (v - target).abs()
        direction = "lower"
    asc = direction == "higher"  # rank 1 = worst
    r = v.rank(method="average", ascending=asc)
    n = v.notna().sum()
    if n <= 1:
        return pd.Series(100.0, index=v.index)
    return (r - 1) / (n - 1) * 100


def rarity_counts(n):
    """Legendary is the top 1 percent, Epic the next 4, Rare the next 15, each at least one card."""
    return max(1, round(0.01 * n)), max(1, round(0.04 * n)), max(1, round(0.15 * n))


def score(df, weights, prefs):
    """weights: {factor key: points}. Returns (deck DataFrame sorted by fit, stats)."""
    active = {k: w for k, w in weights.items() if w > 0}
    vals = factor_values(df, prefs)
    active = {k: w for k, w in active.items() if k in vals}
    used = list(active)
    # analysis population: counties with a value for every factor on the site
    all_keys = [k for k in FACTORS if k in vals]
    deck = df[vals[all_keys].notna().all(axis=1)].copy()
    v = vals.loc[deck.index]
    total = sum(active.values())
    for k in all_keys:
        deck[f"val_{k}"] = v[k]
        deck[f"pct_{k}"] = percentile_scores(v[k], FACTORS[k]["direction"], prefs.get("rain_target"))
    if total == 0:
        deck["fit"] = np.nan
        return deck, dict(n=len(deck), used=used)
    deck["fit"] = sum(deck[f"pct_{k}"] * w for k, w in active.items()) / total
    deck = deck.sort_values(["fit", "POPESTIMATE2024"], ascending=[False, False])
    deck["rank"] = np.arange(1, len(deck) + 1)
    n_leg, n_epic, n_rare = rarity_counts(len(deck))
    deck["rarity"] = np.select([deck["rank"] <= n_leg, deck["rank"] <= n_leg + n_epic,
                                deck["rank"] <= n_leg + n_epic + n_rare], ["Legendary", "Epic", "Rare"], "Common")
    pcts = deck[[f"pct_{k}" for k in used]]
    deck["card_type"] = pcts.idxmax(axis=1).str[4:].map(lambda k: FACTORS[k]["type_name"])
    return deck, dict(n=len(deck), used=used)
