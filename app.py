"""County Clash: a trading card game that ranks US counties for a finance graduate.

Run with:  streamlit run app.py
"""
import base64
import os
import random

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st
import streamlit.components.v1 as components

import scoring
from scoring import FACTORS
from pack_component import pack_html
from battle_fx import battle_html
from html import escape as html_escape

HERE = os.path.dirname(os.path.abspath(__file__))
st.set_page_config(page_title="County Clash", page_icon="🃏", layout="wide")

RARITY_COLORS = {"Legendary": "#F2B544", "Epic": "#B48CFF", "Rare": "#5AB0FF", "Common": "#9AA4B2"}
AREA_TYPES = ["Metropolitan", "Micropolitan", "Rural (outside any area)"]


# ---------- data ----------
@st.cache_data
def load_counties(version):
    """version is the file's modified time, so the cache refreshes when the data file is rebuilt."""
    df = pd.read_csv(os.path.join(HERE, "app_data", "counties.csv"), dtype={"GEOID": str})
    df["label"] = df["NAME"] + ", " + df["USPS"]
    return df


@st.cache_data
def load_rent_history():
    rh = pd.read_csv(os.path.join(HERE, "app_data", "rent_history.csv"), dtype={"GEOID": str})
    rh["month"] = pd.to_datetime(rh["month"])
    return rh


@st.cache_data
def sound_b64(name):
    with open(os.path.join(HERE, "assets", name), "rb") as f:
        return base64.b64encode(f.read()).decode()


COUNTIES = load_counties(os.path.getmtime(os.path.join(HERE, "app_data", "counties.csv")))


def available_factors():
    keys = []
    for k in FACTORS:
        if k == "weather" and "tavg_01" not in COUNTIES:
            continue
        if k in scoring.BASE_COLUMNS and scoring.BASE_COLUMNS[k] not in COUNTIES:
            continue
        keys.append(k)
    return keys


AVAILABLE = available_factors()

MIN_HAND, MAX_HAND = 3, 5
STAR_LABELS = {1: "★", 2: "★★", 3: "★★★"}


def hand():
    if "hand" not in st.session_state:
        st.session_state["hand"] = []
    return st.session_state["hand"]


def stars(k):
    return st.session_state.get(f"star_{k}", 1)


def toggle_card(k):
    h = hand()
    if k in h:
        h.remove(k)
    elif len(h) < MAX_HAND:
        h.append(k)
        st.session_state[f"star_{k}"] = 1
        st.session_state["just_played"] = True
    else:
        st.session_state["hand_full"] = True


def random_hand():
    picks = random.sample([k for k in AVAILABLE if k != "family"], 4)  # Family needs a county, so you add it yourself
    st.session_state["hand"] = picks
    for k in AVAILABLE:
        st.session_state[f"star_{k}"] = 1
    st.session_state["just_played"] = True


def clear_hand():
    st.session_state["hand"] = []


REGIONS = {
    "Northeast": "CT ME MA NH RI VT NJ NY PA",
    "Midwest": "IL IN MI OH WI IA KS MN MO NE ND SD",
    "South": "DE DC FL GA MD NC SC VA WV AL KY MS TN AR LA OK TX",
    "West": "AZ CO ID MT NV NM UT WY AK CA HI OR WA",
}
STATE_REGION = {s: r for r, states in REGIONS.items() for s in states.split()}
NO_LIMIT = "No limit"
RENT_STEPS = [800, 1000, 1200, 1400, 1600, 1800, 2000, 2500, 3000, NO_LIMIT]
POP_STEPS = [0, 10_000, 25_000, 50_000, 100_000, 250_000, 500_000, 1_000_000, 2_500_000, NO_LIMIT]
AIRPORT_STEPS = [10, 25, 50, 100, NO_LIMIT]
FAMILY_STEPS = [50, 100, 250, 500, 1000, NO_LIMIT]
MIN_DECK = 10
DISASTER_TYPES = {"Tornadoes": ("dis_tornado", "🌪️"), "Hurricanes": ("dis_hurricane", "🌀"),
                  "Floods": ("dis_flood", "🌊"), "Wildfires": ("dis_wildfire", "🔥"),
                  "Winter storms": ("dis_winter", "❄️")}

# ---------- state that must survive moving between pages ----------
DEFAULTS = {"temp_range": (55, 80), "rain_target": 40, "family_label": "None",
            "areas": AREA_TYPES[:2], "sound_on": True, "pack_sig": None,
            "regions": list(REGIONS), "max_rent": NO_LIMIT, "pop_range": (0, NO_LIMIT), "max_airport": NO_LIMIT,
            "max_family": NO_LIMIT, "min_comfy": 0, "avoid_types": []}
for key, val in DEFAULTS.items():
    if key not in st.session_state:
        st.session_state[key] = val
    else:
        st.session_state[key] = st.session_state[key]  # keeps widget values across pages
for key in [k for k in st.session_state.keys() if str(k).startswith("star_")]:
    st.session_state[key] = st.session_state[key]
_pr = st.session_state["pop_range"]
if not (isinstance(_pr, (tuple, list)) and len(_pr) == 2):
    st.session_state["pop_range"] = (0, NO_LIMIT)  # repair a value saved by an older version of the page


def points():
    """Weight of each factor in percent: its stars divided by all the stars in the hand."""
    h = hand()
    total = sum(stars(k) for k in h)
    w = {k: stars(k) / total * 100 for k in h} if len(h) >= MIN_HAND else {}
    return {k: w.get(k, 0.0) for k in AVAILABLE}


def prefs():
    fam = st.session_state["family_label"]
    latlon = None
    if fam != "None":
        row = COUNTIES.loc[COUNTIES["label"] == fam].iloc[0]
        latlon = (row["lat"], row["lon"])
    return {"temp_range": st.session_state["temp_range"], "rain_target": st.session_state["rain_target"],
            "family_latlon": latlon}


def deck_problems():
    probs = []
    if len(hand()) < MIN_HAND:
        probs.append(f"Pick at least {MIN_HAND} cards for your hand ({len(hand())} picked so far).")
    elif "family" in hand() and st.session_state["family_label"] == "None":
        probs.append("Your hand has the Family card. Pick the county where your family lives.")
    if not st.session_state["areas"]:
        probs.append("Pick at least one kind of county to play with.")
    if not st.session_state["regions"]:
        probs.append("Pick at least one region.")
    if not probs:
        n = len(screen()[0])
        if n < MIN_DECK:
            probs.append(f"Only {n} counties pass your deal-breakers. A pack needs at least {MIN_DECK}, so loosen one.")
    return probs


def fmt_pop(v):
    if v == NO_LIMIT:
        return "no limit"
    if v >= 1_000_000:
        return f"{v / 1_000_000:g} million"
    return f"{v:,}"


def screen():
    """Apply the deal-breakers in order. Returns the counties left and the count after each step."""
    ss = st.session_state
    h = hand()
    vals = scoring.factor_values(COUNTIES, prefs())
    keys = [k for k in FACTORS if k in vals]
    pool = COUNTIES[vals[keys].notna().all(axis=1)]
    steps = [("Counties with every stat", len(pool))]

    def cut(label, mask):
        nonlocal pool
        pool = pool[mask.loc[pool.index]]
        steps.append((label, len(pool)))

    cut("Kinds of county", COUNTIES["area_type"].isin(ss["areas"]))
    if len(ss["regions"]) < len(REGIONS):
        cut("Regions", COUNTIES["USPS"].map(STATE_REGION).isin(ss["regions"]))
    lo, hi = ss["pop_range"]
    if lo != 0 or hi != NO_LIMIT:
        pop = COUNTIES["POPESTIMATE2024"]
        mask = pop >= lo if hi == NO_LIMIT else (pop >= lo) & (pop <= hi)
        label = (f"Population {fmt_pop(lo)} or more" if hi == NO_LIMIT else
                 f"Population up to {fmt_pop(hi)}" if lo == 0 else f"Population {fmt_pop(lo)} to {fmt_pop(hi)}")
        cut(label, mask)
    if ss["max_rent"] != NO_LIMIT:
        cut(f"Rent ${ss['max_rent']:,} or less", COUNTIES["rent_2026_09"] <= ss["max_rent"])
    for name in ss["avoid_types"]:
        col, icon = DISASTER_TYPES[name]
        cut(f"No {name.lower()} since 2015", COUNTIES[col] == 0)
    if ss["max_airport"] != NO_LIMIT:
        cut(f"Airport within {ss['max_airport']} miles", vals["airport"] <= ss["max_airport"])
    if "family" in h and "family" in vals and ss["max_family"] != NO_LIMIT:
        cut(f"Family within {ss['max_family']:,} miles", vals["family"] <= ss["max_family"])
    if "weather" in h and "weather" in vals and ss["min_comfy"] > 0:
        cut(f"At least {ss['min_comfy']} comfortable months", vals["weather"] >= ss["min_comfy"])
    return pool, steps


def current_deck():
    pool, _ = screen()
    return scoring.score(pool, points(), prefs())


def active_keys():
    return [k for k, v in sorted(points().items(), key=lambda kv: -kv[1]) if v > 0]


# ---------- look and sound ----------
CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Bungee&family=Nunito:wght@400;700;800&display=swap');
html, body, .stApp, .stMarkdown, p, li, label, input, button { font-family: 'Nunito', sans-serif; }
[data-testid="stIconMaterial"], .material-symbols-rounded, .material-icons {
  font-family: 'Material Symbols Rounded' !important; }
h1, h2, h3, .cc-title { font-family: 'Bungee', cursive !important; letter-spacing: 0.5px; }
.stApp { background: radial-gradient(1200px 600px at 20% -10%, #24304d 0%, #101624 55%) fixed; }
[data-testid="stAudio"] { display: none; }
.cc-row { display: flex; flex-wrap: wrap; gap: 18px; justify-content: center; margin: 8px 0 18px; }
.cc-card { position: relative; width: 240px; border-radius: 16px; padding: 12px 14px 14px;
  background: linear-gradient(160deg, #1f2a42 0%, #151c2c 100%); border: 3px solid var(--rc);
  box-shadow: 0 8px 24px rgba(0,0,0,.45), 0 0 18px color-mix(in srgb, var(--rc) 35%, transparent);
  overflow: hidden; animation: cc-flip .75s cubic-bezier(.2,.8,.2,1) both; animation-delay: var(--d); }
.cc-card.big { width: 300px; }
@keyframes cc-flip { from { transform: perspective(900px) rotateY(95deg) scale(.9); opacity: 0; }
  to { transform: perspective(900px) rotateY(0) scale(1); opacity: 1; } }
.cc-card.Legendary::after, .cc-card.Epic::after { content: ""; position: absolute; inset: -40%;
  background: linear-gradient(115deg, transparent 40%, rgba(255,255,255,.22) 48%, rgba(255,230,160,.18) 52%, transparent 60%);
  animation: cc-shine 3.2s ease-in-out infinite; pointer-events: none; }
.cc-card.Epic::after { animation-duration: 4.5s; }
@keyframes cc-shine { 0% { transform: translateX(-60%); } 60%, 100% { transform: translateX(60%); } }
.cc-top { display: flex; justify-content: space-between; align-items: center; font-size: 12px; }
.cc-badge { background: var(--rc); color: #101624; font-weight: 800; padding: 1px 8px; border-radius: 99px; }
.cc-rank { color: #c9c3b6; font-weight: 700; }
.cc-name { font-family: 'Bungee', cursive; font-size: 17px; line-height: 1.15; margin: 10px 0 0; color: #fff; }
.cc-sub { font-size: 12px; color: #b9b3a6; margin-bottom: 6px; }
.cc-power { display: flex; align-items: baseline; gap: 6px; margin: 4px 0 8px; }
.cc-power b { font-family: 'Bungee', cursive; font-size: 34px; color: var(--rc); }
.cc-power span { font-size: 12px; color: #b9b3a6; }
.cc-type { font-size: 12px; font-weight: 800; color: #101624; background: #F3EFE6; padding: 1px 8px; border-radius: 6px; }
.cc-stat { display: grid; grid-template-columns: 22px 1fr auto; align-items: center; column-gap: 4px; font-size: 12px; margin: 4px 0; }
.cc-stat .cc-bar { grid-column: 2 / 4; margin-top: 2px; }
.cc-num { color: #fff; font-size: 12px; }
.cc-bar { height: 7px; background: #2b3550; border-radius: 4px; overflow: hidden; }
.cc-bar i { display: block; height: 7px; background: linear-gradient(90deg, #36c28e, #9be15d); border-radius: 4px; }
.cc-val { grid-column: 2 / 5; font-size: 11px; color: #9c9688; margin: -2px 0 2px; }
.cc-flavor { font-size: 11px; color: #9c9688; margin-top: 8px; border-top: 1px dashed #39435e; padding-top: 6px; }
.cc-vs { font-family: 'Bungee', cursive; font-size: 54px; color: #F2B544; text-align: center; padding-top: 140px;
  text-shadow: 0 0 18px rgba(242,181,68,.6); animation: cc-pulse 1.4s ease-in-out infinite; }
@keyframes cc-pulse { 50% { transform: scale(1.12); } }
.cc-pack { text-align: center; font-size: 90px; animation: cc-wiggle 1.6s ease-in-out infinite; }
@keyframes cc-wiggle { 0%, 100% { transform: rotate(-4deg); } 50% { transform: rotate(4deg) scale(1.05); } }
.cc-hero { text-align: center; padding: 6px 0 2px; }
.cc-hero h1 { font-size: 46px; margin: 0; background: linear-gradient(90deg, #F2B544, #ff8a5c, #B48CFF);
  -webkit-background-clip: text; background-clip: text; color: transparent; }
.cc-fcard { border-radius: 16px; padding: 16px 14px; min-height: 190px; text-align: center;
  background: linear-gradient(160deg, #233150 0%, #161d2e 100%); border: 3px solid #5AB0FF;
  box-shadow: 0 8px 24px rgba(0,0,0,.45), 0 0 16px rgba(90,176,255,.3); margin-bottom: 10px;
  animation: cc-flip .6s cubic-bezier(.2,.8,.2,1) both; animation-delay: var(--d); }
.cc-ficon { font-size: 46px; }
.cc-fname { font-family: 'Bungee', cursive; font-size: 20px; color: #fff; margin: 4px 0 6px; }
.cc-fwhat { font-size: 13px; color: #c9c3b6; }
.cc-fdir { font-size: 12px; color: #F2B544; margin-top: 6px; font-weight: 700; }
.cc-fcard { position: relative; min-height: 0 !important; }
.cc-fcard.picked { border-color: #F2B544; box-shadow: 0 0 22px rgba(242,181,68,.55); }
.cc-slot { position: absolute; top: 8px; right: 10px; background: #F2B544; color: #101624; font-weight: 800;
  padding: 1px 9px; border-radius: 99px; font-size: 13px; }
</style>
"""
st.markdown(CSS, unsafe_allow_html=True)


def play(name):
    if st.session_state["sound_on"]:
        st.html(f'<audio autoplay><source src="data:audio/wav;base64,{sound_b64(name)}" type="audio/wav"></audio>')


def fmt_value(k, v):
    return FACTORS[k]["fmt"].format(v) if pd.notna(v) else "n/a"


def card_html(row, keys, n, delay=0.0, big=False):
    rc = RARITY_COLORS[row["rarity"]]
    stats = ""
    for k in keys:
        p = row[f"pct_{k}"]
        stats += (f'<div class="cc-stat" title="Better than {p:.0f} percent of the counties in your deck">'
                  f'<span>{FACTORS[k]["icon"]}</span><span>{FACTORS[k]["name"]}</span>'
                  f'<b class="cc-num">{fmt_value(k, row[f"val_{k}"])}</b>'
                  f'<div class="cc-bar"><i style="width:{p:.0f}%"></i></div></div>')
    area = row["metro_area"] if isinstance(row["metro_area"], str) else "Rural county"
    pop = f"{row['POPESTIMATE2024']:,.0f} people"
    return (f'<div class="cc-card {row["rarity"]}{" big" if big else ""}" style="--rc:{rc};--d:{delay}s">'
            f'<div class="cc-top"><span class="cc-badge">{row["rarity"]}</span>'
            f'<span class="cc-rank">#{int(row["rank"])} of {n:,}</span></div>'
            f'<div class="cc-name">{row["NAME"]}</div><div class="cc-sub">{row["state_name"]}</div>'
            f'<div class="cc-power"><b>{row["fit"]:.0f}</b><span>fit power</span>'
            f'<span class="cc-type">{row["card_type"]}</span></div>'
            f'{stats}<div class="cc-flavor">{area} · {pop}</div></div>')


def show_cards(rows, keys, n, big=False, stagger=0.35):
    html = "".join(card_html(r, keys, n, i * stagger, big) for i, (_, r) in enumerate(rows.iterrows()))
    st.markdown(f'<div class="cc-row">{html}</div>', unsafe_allow_html=True)


def dark(fig, height=420):
    fig.update_layout(template="plotly_dark", paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                      height=height, margin=dict(l=10, r=10, t=50, b=10),
                      font=dict(family="Nunito, sans-serif", size=13))
    return fig


def need_valid_deck():
    probs = deck_problems()
    if probs:
        for p in probs:
            st.warning(p)
        st.page_link(PAGES["deck"], label="Go back to Draft your hand", icon="🃏")
        st.stop()


# ---------- page 1: draft your hand ----------
def factor_card_html(k, delay, slot=None):
    f = FACTORS[k]
    better = {"lower": "Lower is better", "higher": "Higher is better",
              "closer": "Closer to your ideal is better"}[f["direction"]]
    badge = f'<div class="cc-slot">{slot}</div>' if slot else ""
    cls = "cc-fcard picked" if slot else "cc-fcard"
    return (f'<div class="{cls}" style="--d:{delay}s">{badge}<div class="cc-ficon">{f["icon"]}</div>'
            f'<div class="cc-fname">{f["name"]}</div><div class="cc-fwhat">{f["what"]}.</div>'
            f'<div class="cc-fdir">{better}</div></div>')


def page_deck():
    st.markdown('<div class="cc-hero"><h1>County Clash</h1></div>', unsafe_allow_html=True)
    st.markdown("<p style='text-align:center;font-size:18px'>Where should a finance graduate live? "
                f"Draft a hand of the {MIN_HAND} to {MAX_HAND} cards you care about most, rip open a pack of US counties, "
                "and battle them head to head.</p>", unsafe_allow_html=True)
    if st.session_state.pop("just_played", False):
        play("flip.wav")
    if st.session_state.pop("hand_full", False):
        st.toast(f"Your hand is full at {MAX_HAND} cards. Remove one to add another.")

    h = hand()
    st.subheader("1. Draft your hand")
    st.caption("Tap a card to add it and tap it again to put it back. The order does not matter.")
    st.button("🎲 Deal me a random hand", on_click=random_hand)

    grid = st.columns(3)
    for i, k in enumerate(AVAILABLE):
        with grid[i % 3]:
            slot = "✓ In hand" if k in h else None
            st.markdown(factor_card_html(k, (i % 3) * 0.12, slot), unsafe_allow_html=True)
            label = "✓ In your hand, tap to remove" if slot else f"Add {FACTORS[k]['name']}"
            st.button(label, key=f"pick_{k}", on_click=toggle_card, args=(k,), width="stretch",
                      type="secondary" if slot else "primary")

    st.subheader("2. Star the cards that matter more")
    if not h:
        st.info(f"Your hand is empty. Pick {MIN_HAND} to {MAX_HAND} cards above, or deal a random hand.")
    else:
        st.caption("Every card starts at one star, so they all count the same. Give a card two or three stars "
                   "to make it count more.")
        pts = points()
        for k in h:
            st.session_state.setdefault(f"star_{k}", 1)
            c1, c2, c3 = st.columns([4, 4, 2])
            c1.markdown(f"{FACTORS[k]['icon']} **{FACTORS[k]['name']}**")
            c2.radio(f"Stars for {FACTORS[k]['name']}", [1, 2, 3], key=f"star_{k}", horizontal=True,
                     format_func=STAR_LABELS.get, label_visibility="collapsed")
            c3.markdown(f"weight **{pts[k]:.0f}%**" if len(h) >= MIN_HAND else "pick 3 to see weights")
        st.button("Clear hand", on_click=clear_hand)

    if len(h) >= MIN_HAND:
        pts = points()
        wt = pd.DataFrame({"Card": [f"{FACTORS[k]['icon']} {FACTORS[k]['name']}" for k in h],
                           "Stars": [stars(k) for k in h],
                           "Weight (percent of the fit score)": [pts[k] for k in h]})
        wt = wt.sort_values("Weight (percent of the fit score)", ascending=False)
        fig = px.bar(wt, x="Weight (percent of the fit score)", y="Card", orientation="h", text_auto=".0f",
                     title="How much each card counts in your fit score", color_discrete_sequence=["#F2B544"])
        fig.update_xaxes(range=[0, 100], title="Weight (percent)")
        fig.update_yaxes(title=None, autorange="reversed")
        st.plotly_chart(dark(fig, 260), width="stretch")
        total = sum(stars(k) for k in h)
        st.caption(f"Weight = a card's stars ÷ all the stars in your hand ({total}). Cards left out of your hand "
                   "count 0 percent.")

    st.subheader("3. Set your deal-breakers")
    st.caption("A deal-breaker takes a county out of your deck completely, before any ranking happens.")
    fmt_money = lambda v: v if v == NO_LIMIT else f"${v:,}"
    fmt_miles = lambda v: v if v == NO_LIMIT else f"{v:,} miles"
    c1, c2 = st.columns(2)
    with c1:
        st.multiselect("🗺️ Regions", list(REGIONS), key="regions", help="Census Bureau regions")
        st.multiselect("🏙️ Kinds of county", AREA_TYPES, key="areas",
                       help="Metropolitan areas have a city of 50,000 or more. Micropolitan areas have a town of 10,000 to 50,000.")
        def save_pop():
            st.session_state["pop_range"] = tuple(st.session_state["pop_w"])
        # a range slider must be given its two-ended starting value, or Streamlit reads it as one handle
        st.select_slider("👥 County population (drag both ends)", POP_STEPS, value=tuple(st.session_state["pop_range"]),
                         key="pop_w", on_change=save_pop,
                         format_func=lambda v: "No limit" if v == NO_LIMIT else ("0" if v == 0 else fmt_pop(v)),
                         help="Drag the right end down for small towns, or the left end up for big cities. For small towns, add Rural to Kinds of county too.")
    with c2:
        st.select_slider("🏠 Most rent you would pay (per month)", RENT_STEPS, key="max_rent", format_func=fmt_money)
        st.select_slider("✈️ Airline airport within", AIRPORT_STEPS, key="max_airport", format_func=fmt_miles)
        st.multiselect("🌪️ Avoid counties hit by (federal disasters since 2015)", list(DISASTER_TYPES), key="avoid_types",
                       format_func=lambda t: f"{DISASTER_TYPES[t][1]} {t}",
                       help="Removes every county that had at least one federally declared disaster of that kind since 2015.")
        if "family" in h:
            st.selectbox("👨‍👩‍👧 Where does your family live?", ["None"] + sorted(COUNTIES["label"]),
                         key="family_label", help="Type to search for a county.")
            st.select_slider("👨‍👩‍👧 Stay within this distance of family", FAMILY_STEPS, key="max_family",
                             format_func=fmt_miles)
    if "weather" in h or "rain" in h:
        c1, c2 = st.columns(2)
        if "weather" in h:
            c1.slider("☀️ Comfortable monthly average temperature (°F)", 20, 95, key="temp_range")
            c1.slider("☀️ Comfortable months needed (out of 12)", 0, 12, key="min_comfy")
        if "rain" in h:
            c2.slider("🌧️ Ideal rain and snow per year (inches)", 5, 70, key="rain_target")

    pool, steps = screen()
    left = len(pool)
    start = steps[0][1]
    st.markdown(f"<h3 style='text-align:center'>🃏 {left:,} counties left in your deck</h3>", unsafe_allow_html=True)
    st.progress(left / start if start else 0, text=f"{left:,} of {start:,} counties pass every deal-breaker")
    if len(steps) > 1:
        fs = pd.DataFrame(steps, columns=["Step", "Counties left"])
        fig = px.funnel(fs, x="Counties left", y="Step", title="How your deal-breakers narrow the deck",
                        color_discrete_sequence=["#5AB0FF"])
        fig.update_yaxes(title=None)
        fig.update_xaxes(title="Counties left")
        st.plotly_chart(dark(fig, 120 + 46 * len(steps)), width="stretch")
        st.caption("Each bar is the number of counties still in the deck after that deal-breaker.")

    with st.expander("Game settings"):
        st.toggle("Sound effects", key="sound_on")

    probs = deck_problems()
    for p in probs:
        st.warning(p)
    if not probs and st.button("🎁 Open your pack", type="primary", width="stretch"):
        st.switch_page(PAGES["pack"])


PACK_RECIPE = [("Common", 3), ("Rare", 2), ("Epic", 1), ("Legendary", 1)]
TIER_ORDER = ["Common", "Rare", "Epic", "Legendary"]


def make_pack(deck, first, seed):
    """Seven cards in reveal order. A tier that runs short is filled from the nearest other tier."""
    rng = random.Random(seed)
    used, out = set(), []
    for tier, count in PACK_RECIPE:
        for _ in range(count):
            if tier == "Legendary" and first:
                pick = deck.index[0]
            else:
                pick = None
                order = [tier] + sorted((t for t in TIER_ORDER if t != tier),
                                        key=lambda t: abs(TIER_ORDER.index(t) - TIER_ORDER.index(tier)))
                for t in order:
                    pool = [i for i in deck.index[deck["rarity"] == t]
                            if i not in used and not (first and i == deck.index[0])]
                    if pool:
                        pick = rng.choice(pool)
                        break
            if pick is not None:
                used.add(pick)
                out.append(pick)
    return deck.loc[out]


# ---------- page 2: open your pack (ranking) ----------
def page_pack():
    need_valid_deck()
    deck, info = current_deck()
    keys = active_keys()
    n = info["n"]
    st.title("Open your pack")
    ss = st.session_state
    sig = (tuple(sorted(points().items())), n, deck["GEOID"].iloc[0], ss["family_label"])
    if ss["pack_sig"] != sig:
        ss["pack_sig"] = sig
        ss["pack_no"] = 1
        ss["pack_seed"] = random.randrange(10**9)
    cards = make_pack(deck, ss["pack_no"] == 1, ss["pack_seed"])
    st.markdown(f"<p style='text-align:center'>Pack #{ss['pack_no']} · {n:,} counties in your deck · "
                "7 cards: 3 Common, 2 Rare, 1 Epic and 1 Legendary. "
                + ("Your first Legendary is always your #1 match." if ss["pack_no"] == 1 else
                   "This Legendary is a random pull from your Legendary tier.") + "</p>", unsafe_allow_html=True)
    pts = points()
    st.markdown("<p style='text-align:center'><b>Your weights:</b> " + " · ".join(
        f"{FACTORS[k]['icon']} {FACTORS[k]['name']} {pts[k]:.0f}%" for k in keys) + "</p>", unsafe_allow_html=True)
    html = [{"html": card_html(r, keys, n), "rarity": r["rarity"]} for _, r in cards.iterrows()]
    sounds = {s: sound_b64(f"{s}.wav") for s in ["flip", "rip", "win"]}
    components.html(pack_html(html, CSS, sounds, ss["sound_on"]), height=560)

    def another():
        ss["pack_no"] += 1
        ss["pack_seed"] = random.randrange(10**9)
    st.button("🎁 Rip another pack", on_click=another, width="stretch")

    st.subheader("⚔️ Take your pulls to battle")
    st.caption("Pick two cards from this pack and see how they stack up, city against city.")
    pulled = list(cards["label"])[::-1]  # Legendary first, then Epic, Rares and Commons
    c1, c2 = st.columns(2)
    pa = c1.selectbox("Your card", pulled, index=0, key=f"pull_a_{ss['pack_no']}")
    pb = c2.selectbox("Challenger", [p for p in pulled if p != pa], index=0, key=f"pull_b_{ss['pack_no']}")
    if st.button(f"⚔️ Battle: {pa.split(',')[0]} vs {pb.split(',')[0]}", type="primary", width="stretch"):
        ss["battle_a"], ss["battle_b"] = pa, pb
        st.switch_page(PAGES["battle"])

    st.caption("Want the full ranking? It is on the Leaderboard and map page.")
    st.page_link(PAGES["stats"], label="See the leaderboard", icon="🏆")


# ---------- page 3: battle (comparison) ----------
def page_battle():
    need_valid_deck()
    deck, info = current_deck()
    keys = active_keys()
    n = info["n"]
    st.title("Battle")
    labels = list(deck["label"])
    ss = st.session_state
    want_a = ss.get("battle_a") if ss.get("battle_a") in labels else labels[0]
    fallback_b = "Benton County, AR" if "Benton County, AR" in labels and want_a != "Benton County, AR" else labels[1]
    want_b = ss.get("battle_b") if ss.get("battle_b") in labels and ss.get("battle_b") != want_a else fallback_b
    c1, c2 = st.columns(2)
    a = c1.selectbox("Your card", labels, index=labels.index(want_a))
    b = c2.selectbox("Challenger", labels, index=labels.index(want_b))
    ss["battle_a"], ss["battle_b"] = a, b
    ra = deck[deck["label"] == a].iloc[0]
    rb = deck[deck["label"] == b].iloc[0]
    if a == b:
        st.info("Pick two different counties.")
        st.stop()

    pts = points()
    prf = prefs()
    short_a, short_b = a.split(",")[0], b.split(",")[0]
    rh = load_rent_history()

    def rent_change(geoid):
        s = rh[rh["GEOID"] == geoid].set_index("month")["rent"]
        try:
            return (s[pd.Timestamp("2026-09-30")] / s[pd.Timestamp("2025-09-30")] - 1) * 100
        except KeyError:
            return np.nan

    def months_in_range(row):
        lo, hi = prf["temp_range"]
        return int(sum(lo <= row[c] <= hi for c in scoring.MONTH_COLS))

    def fam_miles(row):
        if prf["family_latlon"] is None:
            return "pick a family county to see"
        return f"{scoring.haversine_miles(row['lat'], row['lon'], *prf['family_latlon']):,.0f} miles"

    # one round per factor in the hand, the losing card takes weight x score gap in damage
    rounds, wins = [], {"a": 0, "b": 0}
    target = prf["rain_target"]
    for k in keys:
        va, vb = ra[f"val_{k}"], rb[f"val_{k}"]
        sa, sb = ra[f"pct_{k}"], rb[f"pct_{k}"]
        f = FACTORS[k]
        if abs(sa - sb) < 1e-9:
            winner, verdict, dmg = "tie", "It's a tie, nobody takes damage.", 0.0
        else:
            winner = "a" if sa > sb else "b"
            wins[winner] += 1
            name_w = short_a if winner == "a" else short_b
            vw, vl = (va, vb) if winner == "a" else (vb, va)
            gap = abs(vw - vl)
            plural = "" if round(gap) == 1 else "s"
            phrases = {
                "rent": f"is ${gap:,.0f} a month cheaper",
                "afford": f"takes {gap:.1f} points less of a typical income for rent",
                "jobs": f"grew jobs {gap:.1f} points faster from 2018 to 2023",
                "safety": f"had {gap:.0f} fewer federal disaster{plural} since 2015",
                "momentum": f"pulls in {gap:.1f} more net movers per 1,000 residents",
                "weather": f"has {gap:.0f} more comfortable month{plural} a year",
                "rain": f"is {abs(abs(vl - target) - abs(vw - target)):.0f} inches closer to your ideal of {target} inches",
                "airport": f"is {gap:.0f} mile{plural} closer to an airline airport",
                "family": f"is {gap:,.0f} mile{plural} closer to family",
            }
            verdict = f"<b>{html_escape(name_w)}</b> {phrases[k]}."
            if fmt_value(k, va) == fmt_value(k, vb):
                verdict = f"Basically a tie. <b>{html_escape(name_w)}</b> edges it by a hair."
            dmg = pts[k] / 100 * abs(sa - sb)
        rounds.append({"icon": f["icon"], "name": f["name"], "weight": round(pts[k]),
                       "va": fmt_value(k, va), "vb": fmt_value(k, vb), "winner": winner,
                       "verdict": verdict, "dmg": dmg})

    def fun_facts(row):
        rc = rent_change(row["GEOID"])
        fam = "set a family county" if prf["family_latlon"] is None else \
            f"{scoring.haversine_miles(row['lat'], row['lon'], *prf['family_latlon']):,.0f} mi"
        return [
            ("Population, 2024", f"{row['POPESTIMATE2024']:,.0f}"),
            ("Typical rent, Sept 2026", f"${row['rent_2026_09']:,.0f}/mo"),
            ("Rent change, last 12 months", "n/a" if pd.isna(rc) else f"{rc:+.1f}%"),
            ("Median household income, 2022", f"${row['income_2022']:,.0f}"),
            ("Rent as a share of income", f"{row['rent_share_pct']:.1f}%"),
            ("Unemployment rate, 2023", f"{row['unemp_rate_2023']:.1f}%"),
            ("Job growth, 2018 to 2023", f"{row['job_growth_2018_2023']:+.1f}%"),
            ("Net movers per 1,000, 2024", f"{row['migration_per_1000']:+.1f}"),
            ("Federal disasters since 2015", f"{row['distinct_disasters_non_covid']:.0f} (" + " ".join(
                f"{icon}{row[col]}" for col, icon in DISASTER_TYPES.values()) + ")"),
            (f"Months between {prf['temp_range'][0]} and {prf['temp_range'][1]} °F", f"{months_in_range(row)} of 12"),
            ("Average July / January temperature", f"{row['tavg_07']:.0f} / {row['tavg_01']:.0f} °F"),
            ("Rain and snow per year", f"{row['precip_in_year']:.0f} in"),
            ("Nearest airline airport", f"{row['airport_code']}, {row['airport_miles']:.0f} mi"),
            ("Distance to family", fam),
        ]

    def better_side(i):
        """Which county wins each bonus fact: 'a', 'b' or None for facts with no better direction."""
        rca, rcb = rent_change(ra["GEOID"]), rent_change(rb["GEOID"])
        rules = [None, ("rent_2026_09", -1), "rentchg", ("income_2022", 1), ("rent_share_pct", -1),
                 ("unemp_rate_2023", -1), ("job_growth_2018_2023", 1), ("migration_per_1000", 1),
                 ("distinct_disasters_non_covid", -1), "comfy", None, "rain", ("airport_miles", -1), "family"]
        rule = rules[i]
        if rule is None:
            return None
        if rule == "rentchg":
            if pd.isna(rca) or pd.isna(rcb):
                return None
            x, y, sign = rca, rcb, -1
        elif rule == "comfy":
            x, y, sign = months_in_range(ra), months_in_range(rb), 1
        elif rule == "rain":
            x, y, sign = abs(ra["precip_in_year"] - target), abs(rb["precip_in_year"] - target), -1
        elif rule == "family":
            if prf["family_latlon"] is None:
                return None
            x = scoring.haversine_miles(ra["lat"], ra["lon"], *prf["family_latlon"])
            y = scoring.haversine_miles(rb["lat"], rb["lon"], *prf["family_latlon"])
            sign = -1
        else:
            col, sign = rule
            x, y = ra[col], rb[col]
        if abs(x - y) < 1e-9:
            return None
        return "a" if (x - y) * sign > 0 else "b"

    fa, fb = fun_facts(ra), fun_facts(rb)
    data = {
        "a": {"html": card_html(ra, keys, n), "short": html_escape(short_a), "fit": f"{ra['fit']:.1f}"},
        "b": {"html": card_html(rb, keys, n), "short": html_escape(short_b), "fit": f"{rb['fit']:.1f}"},
        "rounds": rounds,
        "facts": [{"label": la, "a": html_escape(x), "b": html_escape(y), "better": better_side(i)}
                  for i, ((la, x), (_, y)) in enumerate(zip(fa, fb))],
        "champ": "a" if ra["fit"] > rb["fit"] else "b",
    }
    sounds = {s: sound_b64(f"{s}.wav") for s in ["flip", "rip", "win"]}
    components.html(battle_html(data, CSS, sounds, st.session_state["sound_on"], height=720), height=720)

    champ = a if ra["fit"] > rb["fit"] else b
    st.subheader(f"🏆 {champ} wins, {max(ra['fit'], rb['fit']):.1f} to {min(ra['fit'], rb['fit']):.1f} in fit power")
    st.caption(f"{a} took {wins['a']} rounds and {b} took {wins['b']}. In each round the losing card loses health "
               "equal to the round's weight times the gap in percentile scores, so the card with more health left "
               "is always the county with the higher fit power.")

    def fact_rows(row):
        rc = rent_change(row["GEOID"])
        area = row["metro_area"] if isinstance(row["metro_area"], str) else "Rural county, outside any metro area"
        return [
            ("👥 Population, 2024", f"{row['POPESTIMATE2024']:,.0f} people"),
            ("🏙️ Area", area),
            ("🏠 Typical rent, September 2026", f"${row['rent_2026_09']:,.0f} per month"),
            ("🏠 Rent change over the last 12 months", "not published" if pd.isna(rc) else f"{rc:+.1f}%"),
            ("💵 Median household income, 2022", f"${row['income_2022']:,.0f} per year"),
            ("💰 A year of rent as a share of income", f"{row['rent_share_pct']:.1f}%"),
            ("📊 Unemployment rate, 2023", f"{row['unemp_rate_2023']:.1f}%"),
            ("📈 Change in employed residents, 2018 to 2023", f"{row['job_growth_2018_2023']:+.1f}%"),
            ("🚀 Net movers from other counties, 2024",
             f"{row['DOMESTICMIG2024']:+,.0f} people ({row['migration_per_1000']:+.1f} per 1,000)"),
            ("🛡️ Federal disasters since 2015, not counting COVID-19", f"{row['distinct_disasters_non_covid']:.0f}"),
        ] + [(f"{icon} {name} disasters since 2015", f"{row[col]}") for name, (col, icon) in DISASTER_TYPES.items()] + [
            ("☀️ Average July temperature, 2015 to 2024", f"{row['tavg_07']:.0f} °F"),
            ("❄️ Average January temperature, 2015 to 2024", f"{row['tavg_01']:.0f} °F"),
            (f"☀️ Months between {prf['temp_range'][0]} and {prf['temp_range'][1]} °F", f"{months_in_range(row)} of 12"),
            ("🌧️ Rain and snow per year, 2015 to 2024", f"{row['precip_in_year']:.0f} inches"),
            ("✈️ Nearest airline airport",
             f"{row['airport_name']} ({row['airport_code']}), {row['airport_miles']:.0f} miles"),
            ("👨‍👩‍👧 Distance to family", fam_miles(row)),
        ]
    with st.expander("📋 See every fact side by side"):
        ta, tb = fact_rows(ra), fact_rows(rb)
        tape = pd.DataFrame({"Fact": [x[0] for x in ta], a: [x[1] for x in ta], b: [x[1] for x in tb]})
        st.dataframe(tape, hide_index=True, width="stretch", height=600)
        st.caption("Sources: Census Bureau (population 2024, metro areas 2023), Zillow (rent), USDA ERS (income 2022, "
                   "jobs 2018 to 2023), FEMA (disasters), NOAA nClimDiv (weather 2015 to 2024), OurAirports (airports). "
                   "Distances are straight lines between county centers.")

    month_names = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
    temps = pd.DataFrame([{"Month": m, "County": lab, "Average temperature (°F)": row[f"tavg_{i:02d}"]}
                          for lab, row in [(a, ra), (b, rb)] for i, m in enumerate(month_names, start=1)])
    fig = px.line(temps, x="Month", y="Average temperature (°F)", color="County", markers=True,
                  title="A year of weather: average temperature by month, 2015 to 2024",
                  color_discrete_sequence=["#F2B544", "#5AB0FF"])
    lo, hi = prf["temp_range"]
    fig.add_hrect(y0=lo, y1=hi, fillcolor="#36c28e", opacity=0.12, line_width=0,
                  annotation_text="your comfortable range", annotation_position="top left")
    fig.update_yaxes(title="Average temperature (°F)")
    fig.update_xaxes(title="Month")
    st.plotly_chart(dark(fig), width="stretch")
    st.caption("Source: NOAA nClimDiv county average temperature, monthly averages over 2015 to 2024.")

    sub = rh[rh["GEOID"].isin([ra["GEOID"], rb["GEOID"]])].merge(deck[["GEOID", "label"]], on="GEOID")
    fig = px.line(sub, x="month", y="rent", color="label", title="Typical monthly rent, January 2015 to September 2026",
                  color_discrete_sequence=["#F2B544", "#5AB0FF"])
    fig.update_yaxes(title="Rent (dollars per month)", tickprefix="$", rangemode="tozero")
    fig.update_xaxes(title="Month")
    fig.update_layout(legend_title_text="County")
    st.plotly_chart(dark(fig), width="stretch")
    st.caption("Source: Zillow Observed Rent Index by county. A gap in a line is a month with no published rent.")

    with st.expander("See the math behind the rounds"):
        rows = [{"Round": f"{FACTORS[k]['icon']} {FACTORS[k]['name']}", "Weight": pts[k] / 100,
                 f"{a} score": round(ra[f"pct_{k}"], 1), f"{b} score": round(rb[f"pct_{k}"], 1)} for k in keys]
        st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch",
                     column_config={"Weight": st.column_config.NumberColumn(format="percent")})
        st.caption("Scores are percentile scores from 0 to 100 among the counties in your deck (100 is the best). "
                   "Fit power = the sum of weight × score.")
        long = pd.DataFrame([{"Factor": FACTORS[k]["name"], "County": lab, "Percentile score": row[f"pct_{k}"]}
                             for k in keys for lab, row in [(a, ra), (b, rb)]])
        fig = px.bar(long, x="Percentile score", y="Factor", color="County", barmode="group", orientation="h",
                     title="Percentile score on each factor", color_discrete_sequence=["#F2B544", "#5AB0FF"])
        fig.update_xaxes(range=[0, 100], title="Percentile score (0 to 100, higher is better)")
        fig.update_yaxes(title=None, autorange="reversed")
        st.plotly_chart(dark(fig), width="stretch")


# ---------- page 4: stats and map ----------
def page_stats():
    need_valid_deck()
    deck, info = current_deck()
    keys = active_keys()
    n = info["n"]
    st.title("Leaderboard and map")
    st.subheader("🏆 Leaderboard")
    show = deck.head(50).copy()
    table = pd.DataFrame({
        "Rank": show["rank"], "County": show["NAME"], "State": show["USPS"],
        "Fit power (0 to 100)": show["fit"].round(1), "Rarity": show["rarity"], "Type": show["card_type"]})
    for k in keys:
        table[f"{FACTORS[k]['name']} ({FACTORS[k]['unit']})"] = show[f"val_{k}"].round(1)
    st.dataframe(table, hide_index=True, width="stretch", height=420,
                 column_config={"Fit power (0 to 100)": st.column_config.ProgressColumn(
                     min_value=0, max_value=100, format="%.1f")})
    st.caption(f"The top 50 of the {n:,} counties in your deck, sorted by fit power. Fit power is the weighted average "
               "of each county's percentile scores, using your weights. Values are the raw factor values with their units.")
    full = deck[["rank", "NAME", "state_name", "fit", "rarity", "card_type"] + [f"val_{k}" for k in keys]]
    st.download_button("Download the full ranking (CSV)", full.to_csv(index=False), "county_clash_ranking.csv")

    top = deck.head(10).iloc[::-1]
    fig = px.bar(top, x="fit", y="label", orientation="h", color="rarity", color_discrete_map=RARITY_COLORS,
                 text=top["fit"].round(1), title="Top 10 counties by fit power",
                 labels={"rarity": "Rarity", "label": "County"})
    fig.update_xaxes(range=[0, 100], title="Fit power (0 to 100)")
    fig.update_yaxes(title=None)
    st.plotly_chart(dark(fig), width="stretch")

    fig = px.scatter_geo(deck, lat="lat", lon="lon", color="fit", scope="usa", hover_name="label",
                         hover_data={"fit": ":.1f", "rank": True, "rarity": True, "lat": False, "lon": False},
                         color_continuous_scale="Viridis", range_color=[0, 100],
                         title=f"Fit power across your deck ({n:,} counties, one dot per county)")
    fig.update_traces(marker=dict(size=6, line=dict(width=0)))
    fig.update_geos(bgcolor="rgba(0,0,0,0)", landcolor="#1B2335", subunitcolor="#39435e", showlakes=False)
    fig.update_layout(coloraxis_colorbar=dict(title="Fit power"))
    st.plotly_chart(dark(fig, 560), width="stretch")
    st.caption("Each dot sits at a county's center (Census gazetteer). Counties not in your deck are not drawn.")

    c1, c2 = st.columns(2)
    fig = px.histogram(deck, x="fit", nbins=20, range_x=[0, 100], title="How fit power is spread",
                       color_discrete_sequence=["#B48CFF"])
    fig.update_xaxes(title="Fit power (0 to 100), bins of 5")
    fig.update_yaxes(title="Number of counties", rangemode="tozero")
    c1.plotly_chart(dark(fig), width="stretch")

    pts = points()
    top = deck.head(10)
    contrib = pd.DataFrame([{"County": r["label"], "Factor": FACTORS[k]["name"],
                             "Points of fit power": r[f"pct_{k}"] * pts[k] / 100}
                            for _, r in top.iterrows() for k in keys])
    fig = px.bar(contrib, x="Points of fit power", y="County", color="Factor", orientation="h",
                 title="Where the top 10 get their fit power")
    fig.update_yaxes(title=None, autorange="reversed")
    fig.update_xaxes(title="Fit power (0 to 100), stacked by factor", range=[0, 100])
    c2.plotly_chart(dark(fig), width="stretch")
    st.caption("Each piece is a factor's percentile score times its weight. The pieces add up to the county's fit power.")

    rarity = deck["rarity"].value_counts().reindex(list(RARITY_COLORS)).fillna(0).reset_index()
    rarity.columns = ["Rarity", "Counties"]
    fig = px.bar(rarity, x="Rarity", y="Counties", color="Rarity", color_discrete_map=RARITY_COLORS,
                 text_auto=True, title="How many cards of each rarity are in your deck")
    fig.update_yaxes(title="Number of counties", rangemode="tozero")
    fig.update_layout(showlegend=False)
    st.plotly_chart(dark(fig, 360), width="stretch")


# ---------- page 5: rulebook (how this works) ----------
def page_rules():
    st.title("How this works")
    st.markdown("##### The County Clash rulebook")
    st.markdown("""
County Clash ranks US counties by how well each one fits what a visitor cares about. Every county is a card.
Every factor is a stat on the card. Your power points decide how much each stat counts.
""")
    st.subheader("The data")
    st.markdown("The site is built on one county table with one row per county, joined by the five-character "
                "county code (FIPS), kept as text so codes such as 05007 keep their leading zero. The spine is the "
                "Census Bureau's 2025 county gazetteer, 3,222 counties and county equivalents. Every join is a left "
                "join onto that spine, and the row count was checked to stay at 3,222 after each one.")
    rows = []
    for k in AVAILABLE:
        f = FACTORS[k]
        rows.append({"Factor": f"{f['icon']} {f['name']}", "What it measures": f["what"],
                     "Unit": f["unit"], "Better when": {"lower": "lower", "higher": "higher",
                                                        "closer": "closer to your ideal"}[f["direction"]],
                     "Source and date": f["source"]})
    st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")

    st.markdown("**Every file behind the site**")
    files = pd.DataFrame([
        ("County gazetteer, 2025", "Census Bureau", "The list of 3,222 counties, their centers and land area", "course snapshot of October 26, 2026"),
        ("County population estimates, vintage 2024", "Census Bureau", "Population and net movers from other counties, 2024", "downloaded November 3, 2026"),
        ("Unemployment and median household income", "USDA Economic Research Service", "Employed residents 2018 and 2023, median household income 2022", "downloaded November 3, 2026"),
        ("Zillow Observed Rent Index by county", "Zillow", "Typical monthly rent, January 2015 to September 2026", "course snapshot of October 26, 2026"),
        ("Disaster declarations", "FEMA", "Federal disaster declarations by county, 2015 to October 2026", "course snapshot of October 26, 2026"),
        ("Core based statistical areas, 2023", "Census Bureau", "Metropolitan and micropolitan areas (the Kinds of county deal-breaker)", "downloaded November 3, 2026"),
        ("Census regions", "Census Bureau", "Northeast, Midwest, South and West (the Regions deal-breaker)", "standard Census definition"),
        ("nClimDiv county temperature and precipitation", "NOAA National Centers for Environmental Information", "Monthly averages 2015 to 2024 (file version of November 5, 2026)", "downloaded December 8, 2026"),
        ("Airports", "OurAirports (public domain)", "Airports with scheduled airline service and their locations", "downloaded December 8, 2026"),
    ], columns=["File", "Publisher", "What it adds", "Date"])
    st.dataframe(files, hide_index=True, width="stretch")
    st.caption("Join checks: after every join the table still had 3,222 rows. Benton County, Arkansas was checked "
               "after each one, for example a rent of $1,607, a median household income of $86,374, a July average of "
               "79.4 °F, and Northwest Arkansas National Airport (XNA) 4.8 miles from the county center.")

    st.subheader("How your hand becomes weights")
    st.markdown("You draft a hand of 3 to 5 factor cards, in any order. Every card starts with one star, and you can "
                "give a card two or three stars to make it count more. A card's **weight** is its stars divided by all "
                "the stars in your hand. With four cards at one star each, every card counts 25 percent. Give one of "
                "them three stars and it counts 50 percent while the other three count about 17 percent each. Cards "
                "left out of your hand count 0 percent. The Draft your hand page shows the weight each card received.")

    st.subheader("Deal-breakers")
    st.markdown("Deal-breakers are a screen applied before any ranking. A county that fails one (outside your "
                "regions, outside your population range, above your rent limit, too far from an airline airport, too far "
                "from family, hit by a kind of disaster you want to avoid, or with too few comfortable months) leaves the deck completely. The percentile scores "
                "and the fit power are then computed among the counties that are left, so a county's scores can "
                "change when you change a deal-breaker. The funnel chart on the first page shows how many counties "
                "each deal-breaker removed.")

    st.subheader("How the fit score is computed")
    st.markdown("""
1. **Percentile score.** For each factor, every county in your deck gets a score from 0 to 100 that says where it
   stands among those counties. The best county on that factor scores 100 and the worst scores 0. In formula form,
   score = (rank − 1) ÷ (number of counties − 1) × 100, where rank 1 is the worst county. Tied counties share the
   average rank. For a "closer to your ideal" factor the county is ranked by how far it is from your ideal.
2. **Fit power.** A county's fit power is the weighted average of its percentile scores:
   fit power = Σ (weight × percentile score). Because the weights add to 1, fit power also runs from 0 to 100.
3. **Ranking.** Counties are sorted by fit power, highest first. A tie is broken by population, larger first.
4. **Rarity.** The top 1 percent of your deck is Legendary, the next 4 percent Epic, the next 15 percent Rare,
   and the rest Common, with at least one card in each of the top three tiers. Your #1 county is always Legendary.
5. **Packs.** A pack holds 7 cards from your deck: 3 Common, 2 Rare, 1 Epic and 1 Legendary, revealed in that order.
   The Legendary in your first pack is always your #1 county. In every later pack each card is a random pull
   from its tier. The full standings under the pack are the actual ranking.
6. **Card type.** A card's type comes from its best stat among the factors you gave points to,
   such as Thrifty for rent or Booming for job growth. The bar under each stat shows where the county stands among the counties in your deck.
7. **Battle.** Each round compares the two counties on one factor in plain terms, such as dollars of rent or miles
   to an airport. Both cards start with 100 health, and the loser of a round loses health equal to the round's
   weight times the gap in percentile scores. The card with more health at the end is always the county with
   the higher fit power.
""")
    probs = deck_problems()
    if not probs:
        deck, info = current_deck()
        keys = active_keys()
        pts = points()
        top = deck.iloc[0]
        ex = pd.DataFrame([{"Factor": FACTORS[k]["name"], "Raw value": fmt_value(k, top[f"val_{k}"]),
                            "Percentile score": round(top[f"pct_{k}"], 1), "Weight": pts[k] / 100,
                            "Weight × score": round(top[f"pct_{k}"] * pts[k] / 100, 2)} for k in keys])
        st.markdown(f"**Worked example with your current deck:** {top['label']}, rank 1 of {info['n']:,}.")
        st.dataframe(ex, hide_index=True, width="stretch",
                     column_config={"Weight": st.column_config.NumberColumn(format="percent")})
        st.markdown(f"Adding the last column gives **{ex['Weight × score'].sum():.2f}**, the fit power shown on its "
                    f"card ({top['fit']:.2f}).")

    st.subheader("Caveats")
    total = len(COUNTIES)
    need = [scoring.BASE_COLUMNS[k] for k in AVAILABLE if k in scoring.BASE_COLUMNS]
    if "weather" in AVAILABLE:
        need += scoring.MONTH_COLS
    complete = COUNTIES[need].notna().all(axis=1).sum()
    no_rent = COUNTIES["rent_2026_09"].isna().sum()
    st.markdown(f"""
- **Counties left out.** Of the {total:,} counties, {complete:,} have a value for every factor and can be in the game.
  Your own deck is smaller after your deal-breakers.
  {no_rent:,} have no Zillow rent, because Zillow publishes a rent only for counties with enough listings. Those
  are mostly small rural counties, so the game leans toward larger places. The other counties left out are missing a
  value from another source, such as the 78 municipios of Puerto Rico, which the population estimates do not cover.
- **Washington, DC** has no county weather in NOAA's files, so it is not in the game. Hawaii is in, because NOAA numbers it as state 49, which the site translates to its Census code, 15.
- **Connecticut** switched from eight counties to nine planning regions in 2022. Zillow and the labor statistics still
  use the old counties, so Connecticut has no rent or job numbers here and is not in the game.
- **Different years.** The factors come from different years: rent September 2026, income 2022, jobs 2018 to 2023,
  movers 2024, disasters 2015 to October 2026, and weather 2015 to 2024. A county may have changed since its oldest number.
- **Affordability** divides a typical rent by the median household income. In resort counties the rent describes
  vacation rentals and the income describes year-round residents, so the share can look extreme.
- **Disaster risk** counts distinct federal disaster declarations since 2015. The COVID-19 declarations of 2020 named
  every county, so they are left out. A count of declarations is not the same as damage.
- **Disaster types** come from FEMA's incident type and the declaration title, because FEMA files most tornadoes
  as "Severe Storm" with "tornadoes" in the title. Tornadoes are any declaration typed Tornado or titled with
  tornadoes. Hurricanes include tropical storms and typhoons. Floods include dam and levee breaks. Wildfires are
  fires. Winter storms include snowstorms, ice storms and blizzards. One declaration can count in more than one
  type, such as "severe storms, tornadoes, and flooding", so the types can add up to more than the total.
- **Distances** to airports and family are straight lines between county centers, not driving distances.
- **Percentiles show rank, not size.** A county one dollar cheaper than another can score a little higher. Look at the
  raw values on the card to see how big a difference really is.
- **Counties, not people.** Every county counts once, whatever its population.
""")
    st.subheader("Behind the scenes")
    st.markdown("Raw files are saved unchanged with the date of the download, and scripts rebuild every cleaned and "
                "joined file from them, so every number on this site can be reproduced. Built for FINN 43203, "
                "Financial Data Analytics I, Sam M. Walton College of Business, University of Arkansas.")


PAGES = {
    "deck": st.Page(page_deck, title="Draft your hand", icon="🃏", url_path="deck", default=True),
    "pack": st.Page(page_pack, title="Open your pack", icon="🎁", url_path="pack"),
    "battle": st.Page(page_battle, title="Battle", icon="⚔️", url_path="battle"),
    "stats": st.Page(page_stats, title="Leaderboard and map", icon="🗺️", url_path="leaderboard"),
    "rules": st.Page(page_rules, title="How this works", icon="📖", url_path="how-this-works"),
}
nav = st.navigation(list(PAGES.values()), position="top")
nav.run()
