# County Clash: where should a finance graduate live?

County Clash is a trading card game that ranks US counties by how well each one fits what you care about.
Draft a hand of 3 to 5 factor cards, star the ones that matter most, set your deal-breakers, rip open a pack of counties, and battle any two of them head to head.

Built with Streamlit for the capstone of FINN 43203, Financial Data Analytics I, at the Sam M. Walton College
of Business, University of Arkansas.

## What the site does

| Page | What happens there |
|---|---|
| Draft your hand | Pick 3 to 5 factor cards and give each 1 to 3 stars. Weight = a card's stars divided by all the stars. Then set deal-breakers (region, population range, rent limit, airport distance, family distance, comfortable months) and watch the deck narrow. |
| Open your pack | Drag across the pack to rip it, then flip and swipe through 7 cards: 3 Common, 2 Rare, 1 Epic and your Legendary #1 match. |
| Battle | Pick any two counties. Each round compares them in plain terms (dollars, miles, months), with a tale of the tape, a year of weather and rent history. Fit power decides the winner. |
| Leaderboard and map | The ranking table of the top 50, a CSV download, a US map of fit power, and what each factor adds to the top 10. |
| How this works | The rulebook: every source and its date, how points become weights, the fit score formula, and the caveats. |

## The factors

| Factor | Better when | Source |
|---|---|---|
| Rent | lower | Zillow Observed Rent Index, September 2026 |
| Affordability (a year of rent as a share of income) | lower | Zillow rent and USDA ERS median household income, 2022 |
| Job growth (employed residents, 2018 to 2023) | higher | USDA Economic Research Service |
| Disaster risk (distinct disasters since 2015, not counting COVID-19) | lower | FEMA disaster declarations |
| Momentum (net movers from other counties per 1,000 residents, 2024) | higher | Census Bureau population estimates, vintage 2024 |
| Weather (months in your comfortable temperature range) | more months | NOAA nClimDiv county temperatures, 2015 to 2024 |
| Rainfall (inches per year) | closer to your ideal | NOAA nClimDiv county precipitation, 2015 to 2024 |
| Airport (miles to the nearest airport with airline service) | closer | OurAirports (public domain) |
| Family (miles to your family's county) | closer | Census Bureau county gazetteer, 2025 |

## How the data was built

Every file is joined by the five-character county code (FIPS), kept as text so leading zeros survive.
The spine is the Census Bureau's 2025 county gazetteer of 3,222 counties, and every join is a left join that keeps all 3,222 rows.

1. `scripts/join_population.py` joins the 2024 population estimates onto the gazetteer.
2. `scripts/join_all.py` joins income and jobs (USDA), rent (Zillow), disasters (FEMA, aggregated to one row per county first), and metro areas (Census), and writes `data_clean/county_table_full.csv`.
3. `scripts/build_site_data.py` joins NOAA weather (translating NOAA's own state numbers to Census codes first) and computes the nearest airline airport for each county, then writes the small files the site reads in `app_data/`.
4. `scripts/make_sounds.py` generates the site's sound effects.

Raw downloads stay in `data_raw/` (not in this repository) and are listed with their URLs, dates, sizes and SHA-256 hashes in `data_raw/manifest.csv`.

## Run it yourself

```
pip install -r requirements.txt
streamlit run app.py
```
