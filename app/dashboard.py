"""Care pathway profiles for US adults (MEPS 2024): interactive dashboard.

Run from the project folder:   streamlit run app/dashboard.py
Reads only the CSV tables exported by notebooks/meps_pathways.py (folder: outputs/, one sub-folder per stage).
"""
import html
import re
import textwrap
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs"

st.set_page_config(page_title="Care pathway profiles: MEPS 2024", layout="wide")

PROFILES = ["Established routine users", "No contact, mostly low need", "High need, acute-heavy",
            "Social risk, higher ER use"]
# --- Palette: built around #32839f (teal) and #dbeff3 (light teal) on white -------------------------
TEAL, LIGHT, DARK, TEXT = "#32839f", "#dbeff3", "#1d4a5c", "#1d3b47"
BRICK, AMBER, GREY, PALE_GREY = "#c4573f", "#e3a63b", "#9aa9b0", "#c9d5da"
VIOLET = "#7b68a6"
SLATE, SLATE_LIGHT = "#4a5d68", "#7f9aa6"      # neutral shades for anything that is not a profile (gaps, validation lines, heat map)
GRID = "#e8f1f4"
SHORT = {"Established routine users": "Routine users", "No contact, mostly low need": "No contact",
         "High need, acute-heavy": "High need", "Social risk, higher ER use": "Social risk"}   # used where space is tight
# One colour per profile, used for that profile on every chart and table, and for nothing else:
#   Routine users = teal, No contact = violet, High need = brick red, Social risk = amber.
COLORS = {"Established routine users": TEAL, "No contact, mostly low need": VIOLET,
          "High need, acute-heavy": BRICK, "Social risk, higher ER use": AMBER, "All adults": DARK}


R_, NC_, HN_, SR_ = PROFILES
# The headline decisions. One label each, used on the page 1 tiles, the page 2 headings and the playbook rows, so the evidence,
# the action and the headline read as one thread. Colour = the profile the decision is about.
DECISIONS = {R_: ("A", "Watch the routine users"), NC_: ("B", "Reach the sick but disengaged"),
             HN_: ("C", "Care-manage the high-need group"), SR_: ("Pilot", "Pilot social-needs support"),
             "All profiles (equity safeguard)": ("Always", "Check equity every quarter")}


# --- Data ---------------------------------------------------------------------------------------
@st.cache_data
def load(name):
    """Read outputs/<stage folder>/<name>.csv. The stage folder is found by name, so a table can move between folders."""
    matches = sorted(OUT.glob(f"*/{name}.csv"))
    if not matches:
        raise FileNotFoundError(2, "No such file", f"{name}.csv")
    return pd.read_csv(matches[0])


try:
    desc, outc, spend = load("profiles_description"), load("outcomes_by_profile"), load("spend_concentration")
    q4, mix = load("q4_sick_disengaged"), load("fairness_profile_mix")
    within, unmet = load("fairness_within_profile"), load("fairness_unmet_need")
    pb = load("playbook")
    val, ksel, gate = load("cluster_validation"), load("cluster_k_selection"), load("readiness_gate")
    pstab = load("cluster_profile_stability")
    wf, imp = load("readiness_waterfall"), load("cluster_imputation_check")
    coords_raw, loadings, pvar = load("profiles_pca_coords"), load("profiles_pca_loadings"), load("profiles_pca_variance")
    ua = load("fairness_unmet_observed_vs_adjusted")
except FileNotFoundError as e:
    st.error(f"Missing output table: {Path(str(e.filename)).name}. Run notebooks/meps_pathways.py first.")
    st.stop()

for t in (mix, within, unmet):
    t["flag"] = t["flag"].fillna("")

n_adults = int(wf.people.iloc[-1])
millions = float(wf.us_adults_millions_weighted.iloc[-1])
p90 = re.search(r"\$([\d,]+)", gate[gate.check.str.contains("Spending concentration")].note.iloc[0])
top10 = gate[gate.check.str.contains("Spending concentration")].result.iloc[0]


@st.cache_data
def jittered_coords():
    """Add a tiny random shift so people with identical answers do not sit exactly on top of each other."""
    c = coords_raw.copy()
    r = np.random.RandomState(1)
    c["pc1"] += r.normal(0, 0.01, len(c))
    c["pc2"] += r.normal(0, 0.01, len(c))
    return c


def metric_row(profile, metric):
    r = outc[(outc.profile == profile) & (outc.metric == metric)].iloc[0]
    return r.estimate, r.ci_low, r.ci_high


# --- Look and feel ----------------------------------------------------------------------------------
NAV_HEIGHT = 76      # height of the top navigation bar, in pixels (Streamlit's default is 60)
NAV_TO_TITLE = 0    # extra space between the bar and the page title, in pixels (Streamlit's default is about 100)
BAR_TITLE = "Medical Expenditure Panel Survey 2024"   # text shown at the left of the top bar
CHART_H = 320        # standard chart height in pixels (was 400); the scatter and the heatmaps are set relative to it
st.markdown(f"""<style>
h1, h2, h3 {{ color: {DARK}; }}
h1 {{ border-bottom: 3px solid {TEAL}; padding-bottom: 0.3rem; }}
h3, [data-testid="stHeading"] h3 {{ font-size: 1.1rem !important; margin-top: 0.2rem; padding: 0.3rem 0 0.1rem !important; }}
h2, [data-testid="stHeading"] h2 {{ margin-top: 0.2rem; font-size: 1.4rem !important; padding: 0.4rem 0 0.1rem !important; }}
[data-testid="stMetric"] {{ background: white; border-radius: 10px; padding: 6px 16px; }}
[data-testid="stMetricValue"] {{ font-size: 1.55rem; }}
[data-testid="stMetricLabel"] p {{ color: {DARK}; font-weight: 600; }}
[data-testid="stSidebar"] {{ border-right: 1px solid {PALE_GREY}; }}
[data-testid="stExpander"] {{ border: 1px solid {PALE_GREY}; border-radius: 8px; }}
/* Top navigation bar: taller, with larger page links */
[data-testid="stHeader"] {{ height: {NAV_HEIGHT}px; border-bottom: 1px solid {PALE_GREY}; }}
[data-testid="stToolbar"] {{ height: {NAV_HEIGHT}px; }}
[data-testid="stTopNav"] {{ height: {NAV_HEIGHT}px; align-items: center; }}
[data-testid="stTopNavLink"] {{ height: {NAV_HEIGHT - 28}px !important; padding: 0 20px !important; font-size: 1.05rem; font-weight: 600;
                                 border-radius: 8px; display: inline-flex; align-items: center; }}
/* Title at the left of the bar (written into the empty left section of Streamlit's bar), page links pushed right */
[data-testid="stToolbar"] > div > div:first-child {{ display: flex; align-items: center; flex-shrink: 0; padding: 0 28px 0 20px; }}
[data-testid="stToolbar"] > div > div:first-child::before {{
    content: "{BAR_TITLE}"; white-space: nowrap; color: {DARK}; font-weight: 700; font-size: 1.15rem; letter-spacing: 0.01em;
    border-left: 5px solid {TEAL}; padding-left: 14px; line-height: 1.25; }}
[data-testid="stTopNav"] {{ justify-content: flex-end; }}
[data-testid="stAppDeployButton"] {{ display: none; }}
@media (max-width: 1100px) {{ [data-testid="stToolbar"] > div > div:first-child::before {{ font-size: 0.95rem; }} }}
@media (max-width: 800px) {{ [data-testid="stToolbar"] > div > div:first-child::before {{ display: none; }} }}
/* Decision comparison table (page 2) */
.cmp {{ width: 100%; border-collapse: collapse; font-size: 0.86rem; table-layout: fixed; }}
.cmp th {{ background: {LIGHT}; color: {DARK}; text-align: left; padding: 7px 10px; font-weight: 700; }}
.cmp td {{ padding: 8px 10px; border-bottom: 1px solid {PALE_GREY}; vertical-align: top; }}
.cmp .n {{ font-size: 1.3rem; font-weight: 700; color: {DARK}; line-height: 1.2; }}
.cmp .s {{ font-size: 0.76rem; color: {SLATE}; margin-top: 2px; line-height: 1.3; }}
/* Plan cards (page 2) */
.pcard {{ background: #f4fafb; border-radius: 8px; padding: 10px 14px; min-height: 100%; }}
.pcard .lab {{ font-size: 0.72rem; font-weight: 700; letter-spacing: 0.04em; text-transform: uppercase; color: {SLATE}; margin-top: 8px; }}
.pcard .txt {{ font-size: 0.87rem; line-height: 1.35; color: {TEXT}; }}
.pcard .caut {{ font-size: 0.78rem; line-height: 1.3; color: {SLATE}; font-style: italic; margin-top: 8px; }}
/* Focus drop-down (page 1): lifted into the top bar, left of the page links. On narrow windows it stays in the page flow. */
.st-key-focus {{ position: fixed; top: {(NAV_HEIGHT - 42) // 2}px; right: 690px; width: 215px; z-index: 1000002; }}
@media (max-width: 1250px) {{ .st-key-focus {{ position: static; width: 215px; }} }}
/* Decision cards, plan cards and tiles: cancel the -1rem bottom margin Streamlit puts on the last element of a markdown block */
.dcard, .pcard {{ margin-bottom: 1rem !important; }}
.dcard {{ background: #f4fafb; border-radius: 8px; padding: 6px 12px; min-height: 86px; }}
.dcard .big {{ font-size: 1.02rem; font-weight: 700; color: {DARK}; margin: 2px 0 1px; line-height: 1.25; }}
.dcard .small {{ font-size: 0.8rem; color: {TEXT}; line-height: 1.3; }}
/* Space between the bar and the page title; tighter vertical gaps and less empty space at the bottom */
[data-testid="stMainBlockContainer"] {{ padding-top: {NAV_HEIGHT + NAV_TO_TITLE}px; padding-bottom: 40px; }}
[data-testid="stVerticalBlock"] {{ gap: 0.7rem; }}
</style>""", unsafe_allow_html=True)


def show(fig):
    """Draw a chart in the shared style (white background, soft grid, bold dark-teal left-aligned titles)."""
    fig.update_layout(font=dict(color=TEXT, size=12), plot_bgcolor="white", paper_bgcolor="white",
                      title_x=0, title_xanchor="left", title_font=dict(size=14, color=DARK))
    if fig.layout.title.text and not fig.layout.title.text.startswith("<b>"):
        fig.update_layout(title_text=f"<b>{fig.layout.title.text}</b>")
    fig.update_xaxes(gridcolor=GRID, linecolor=PALE_GREY, zerolinecolor=PALE_GREY, automargin=True)
    fig.update_yaxes(gridcolor=GRID, linecolor=PALE_GREY, zerolinecolor=PALE_GREY, automargin=True)
    st.plotly_chart(fig, width="stretch", theme=None, config={"displayModeBar": False})


def faded(colour, amount=0.8):
    """Blend a hex colour towards white (amount = share of white). Used to dim the profiles that are not in focus."""
    c = colour.lstrip("#")
    r, g, b = (int(c[i:i + 2], 16) for i in (0, 2, 4))
    return "#%02x%02x%02x" % tuple(round(v + (255 - v) * amount) for v in (r, g, b))


def badge(profile):
    """A small pill with the decision label (A, B, C, Pilot, Always), in the colour of the profile it is about."""
    colr = COLORS.get(profile, DARK)
    ink = TEXT if profile == SR_ else "white"
    return (f'<span style="background:{colr};color:{ink};border-radius:12px;padding:1px 10px;font-weight:700;font-size:0.8rem;'
            f'margin-right:8px;white-space:nowrap">{DECISIONS[profile][0]}</span>')


# --- Information shown on hover (the "?" icon next to titles and headings) -----------------------------
ABOUT = (f"**Data:** MEPS 2024 Full-Year Consolidated file (AHRQ, public).  \n"
         f"**Who:** {n_adults:,} adults aged 18+, representing {millions:.1f} million US adults.  \n"
         f"**Estimates** are survey-weighted. Bars show 95% confidence intervals (99% for fairness comparisons).  \n"
         f"**Design:** one year of data. Profiles describe patterns; they do not predict or prove causes.  \n"
         f"**Note:** the No-contact profile has near-zero cost by definition (no contact with care), so its low cost is not a finding.")
FLAG_RULE = ("A group is flagged when the 99% interval excludes no difference AND the gap is at least 5 percentage points "
             "(20% of the profile average for spending). Groups with fewer than 100 people are marked too thin. "
             "A flag means look closer, not discrimination. Comparisons are unadjusted unless stated.")


Q5_HELP = ("**How to read the chart:** each dot is the share of high-need adults who had no contact with care all year. "
           "Left: as observed. Right: what we would expect if every high-need adult had the same mix of the other factors "
           "(age, insurance, income, sex, race), which shows whether a gap is explained by them. A dot to the right of the dashed line means more "
           "adults without care than average, to the left means fewer. Dark dot = clearly different from the average for all high-need adults "
           "(the interval excludes it and the gap is at least 5 points), medium dot = statistically different but by less than 5 points, "
           "light dot = no clear difference, hollow dot = fewer than 100 high-need people. Whiskers are 99% intervals. 'No contact' is a proxy for unmet need: some people with an old "
           "diagnosis may be stable and not need a visit. The adjustment omits language, immigration status, region and severity.  \n\n"
           "**Detail by profile (button):** profile mix, ER use and spending within each profile. Flag rule: " + FLAG_RULE)


def wrap(name, width=13):
    """Break a long label over several lines so it stays horizontal and readable."""
    return "<br>".join(textwrap.wrap(str(name), width))


def style_x(fig, names, short=False, wrap_width=13):
    labels = [SHORT.get(n, n) if short else n for n in names]
    fig.update_xaxes(tickmode="array", tickvals=list(names), ticktext=[wrap(l, wrap_width) for l in labels], tickangle=0, tickfont=dict(size=11))
    return fig


def bar_ci(df, x, y, lo, hi, color_map=None, title="", fmt=".1f", suffix="", ref=None, short=False, height=None, wrap_width=13):
    """Bar chart with confidence-interval whiskers. Value labels sit above the whisker so they never overlap it."""
    fig = go.Figure(go.Bar(
        x=df[x], y=df[y], marker_color=[color_map.get(v, TEAL) for v in df[x]] if color_map else TEAL,
        error_y=dict(type="data", symmetric=False, array=(df[hi] - df[y]).clip(lower=0), arrayminus=(df[y] - df[lo]).clip(lower=0)),
        hovertemplate="%{x}<br>%{y:" + fmt + "}" + suffix + "<extra></extra>"))
    fig.add_trace(go.Scatter(x=df[x], y=df[hi], mode="text", text=[f"{v:{fmt}}{suffix}" for v in df[y]],
                             textposition="top center", hoverinfo="skip"))
    if ref is not None:
        fig.add_hline(y=ref, line_dash="dash", line_color=DARK, annotation_text="All adults", annotation_position="right")
    fig.update_layout(title=title, height=height or CHART_H, margin=dict(t=46, b=10, l=10, r=64 if ref is not None else 10), showlegend=False,
                      yaxis_title=None, xaxis_title=None, yaxis_range=[0, float(df[hi].max()) * 1.18])
    return style_x(fig, df[x], short, wrap_width)


# ==================================================================================================
# PAGE 1
# ==================================================================================================
def page_patients():
    sp = spend.set_index("profile")
    tiles_box = st.container()      # filled in below, once the focus selector (which sits under the tiles) has been read
    feat_labels = {"mean_age": "Average age (years)", "n_chronic": "Chronic conditions (average count)",
                   "n_limit": "Functional limitations (average count)", "poor_phys": "Fair or poor physical health",
                   "poor_ment": "Fair or poor mental health", "delay_care_cost": "Delayed care because of cost",
                   "food_stamps": "Received food stamps", "low_educ": "Under 12 years of education",
                   "acute_share": "Acute share of contacts", "no_contact": "No contact with care all year",
                   "any_rx": "Any prescription fill (description only)"}
    ld = loadings.set_index("input")

    def drivers(col):
        strong = ld[col].abs().sort_values(ascending=False)
        top = strong[strong >= 0.3].head(4).index          # only inputs with a meaningful pull on this axis
        return ", ".join(feat_labels.get(t, t).split(" (")[0].lower() for t in top)
    scatter_note = (f"**Reading the scatter:** click a profile name in the legend to hide it. The nine inputs are squeezed into two axes, which "
                    f"capture {pvar.variance_explained.sum() * 100:.0f}% of the variation, so some separation is lost. The horizontal axis is driven by: "
                    f"{drivers('pc1')}. The vertical axis by: {drivers('pc2')}. Dots are people (not weighted), so a group's area does not show how "
                    f"many US adults it represents; the bars do.")
    pick = st.selectbox("Focus on a profile", ["All profiles"] + [SHORT[q] for q in PROFILES], key="focus", label_visibility="collapsed",
                        format_func=lambda x: f"Focus: {x}")       # CSS lifts this into the top bar (see .st-key-focus)
    focus = next((q for q in PROFILES if SHORT[q] == pick), None)        # None = all profiles
    with tiles_box:
        sd_row = q4[(q4.group == "Sick but disengaged") & (q4.measure == "pct_of_adults")].iloc[0]
        size_hn = outc[(outc.profile == HN_) & (outc.metric == "pct_of_adults")].estimate.iloc[0]
        cards = [(R_, f"{sp.loc[R_, 'share_of_high_cost_adults_pct']:.0f}% of the costliest adults are routine users",
                  f"Targeting only the high-need profile would reach {sp.loc[HN_, 'share_of_high_cost_adults_pct']:.0f}%. Build an early-warning list."),
                 (NC_, f"{sd_row.us_adults_millions:.1f} million sick adults had no care in 2024", "Reach out to them, uninsured adults first."),
                 (HN_, f"{size_hn:.1f}% of adults hold {sp.loc[HN_, 'share_of_total_spend_pct']:.0f}% of all spending",
                  "Assign care managers: hospital follow-up, medicine review, mental health screening.")]
        for col, (prof, big, small) in zip(st.columns(3), cards):
            dim = "opacity:0.35;" if focus not in (None, prof) else ""
            col.markdown(f'<div class="dcard" style="{dim}border-left:6px solid {COLORS[prof]}">{badge(prof)}<b>{DECISIONS[prof][1]}</b>'
                         f'<div class="big">{big}</div><div class="small">{small}</div></div>', unsafe_allow_html=True)
        st.caption(f"MEPS 2024: {n_adults:,} adults, representing {millions:.0f} million US adults. The top 10% of spenders (above ${p90.group(1)} a year) "
                   f"hold {top10} of all spending.")

    st.header("Four profiles: one clearly apart, three on a gradient of need",
              help="**Question 1. What profiles exist, and how many US adults are in each?**  \n**Focus:** the drop-down in the top bar dims every profile except the one you pick, in every chart on this page.  \nFour care-pathway profiles of US adults in 2024, built from need, social risk and how people use care "
                   "(acute vs routine), not from how much care they use.  \nAudience: clinical, operations. "
                   "Decision: which profiles deserve their own pathway.  \n\n" + scatter_note + "  \n\n" + ABOUT)
    cmap = {q: (COLORS[q] if focus in (None, q) else faded(COLORS[q])) for q in PROFILES}      # dimmed unless in focus
    sizes = outc[(outc.metric == "pct_of_adults") & (outc.profile.isin(PROFILES))].set_index("profile").loc[PROFILES].reset_index()
    for c in ("estimate", "ci_low", "ci_high"):
        sizes[c] = sizes[c] / 100 * millions        # share of adults x total US adults represented = millions of adults

    q1_h = CHART_H + 50                      # one shared height so the three views line up
    c_scatter, c_bar, c_heat = st.columns([4, 3, 5])
    with c_scatter:
        cj = jittered_coords()
        fig = go.Figure()
        for name in [q for q in PROFILES if q != focus] + ([focus] if focus else []):
            m = cj.profile == name
            op = 0.35 if focus is None else (0.75 if name == focus else 0.012)
            fig.add_trace(go.Scattergl(x=cj.pc1[m], y=cj.pc2[m], mode="markers", name=SHORT[name], legendrank=PROFILES.index(name),
                                       marker=dict(size=4, opacity=op, color=COLORS[name]),
                                       hovertemplate=name + "<extra></extra>"))
        fig.update_layout(title="How distinct are they? One dot = one adult", height=q1_h, margin=dict(t=46, b=10, l=10, r=10),
                          legend=dict(orientation="v", x=0.34, y=0.97, xanchor="left", yanchor="top", itemsizing="constant",
                                      bgcolor="rgba(255,255,255,0.85)", font=dict(size=11)),
                          xaxis_title="Contact with care", yaxis_title="Health and social need")
        fig.update_xaxes(showticklabels=False, title_font=dict(size=12))
        fig.update_yaxes(showticklabels=False, title_font=dict(size=12))
        end = dict(showarrow=False, font=dict(size=10, color=SLATE), xref="paper", yref="paper")
        fig.add_annotation(x=0, y=-0.015, xanchor="left", yanchor="top", text="more contact", **end)
        fig.add_annotation(x=1, y=-0.015, xanchor="right", yanchor="top", text="no contact", **end)
        fig.add_annotation(x=-0.015, y=0, xanchor="right", yanchor="bottom", text="lower need", textangle=-90, **end)
        fig.add_annotation(x=-0.015, y=1, xanchor="right", yanchor="top", text="higher need", textangle=-90, **end)
        show(fig)
    with c_bar:
        fig = bar_ci(sizes, "profile", "estimate", "ci_low", "ci_high", cmap, "How big is each profile?",
                     fmt=".0f", suffix="M", short=True, height=q1_h, wrap_width=8)
        fig.update_yaxes(title_text="US adults (millions)", title_font=dict(size=12))
        fig.update_xaxes(title_text="Patient profile", title_font=dict(size=12), title_standoff=6)
        show(fig)
    with c_heat:
        short_rows = {"mean_age": "Average age (years)", "n_chronic": "Chronic conditions (avg)", "n_limit": "Limitations (avg)",
                      "poor_phys": "Fair/poor physical health", "poor_ment": "Fair/poor mental health", "delay_care_cost": "Delayed care (cost)",
                      "food_stamps": "Food stamps", "low_educ": "Under 12 yrs education", "acute_share": "Acute share of contacts",
                      "no_contact": "No contact all year", "any_rx": "Any Rx fill (not an input)"}
        d = desc.set_index("profile").loc[PROFILES]
        mat = d[list(feat_labels)].T
        pct_keys = [k for k in feat_labels if k not in ("mean_age", "n_chronic", "n_limit")]
        text = mat.copy().astype(object)
        for k in mat.index:
            text.loc[k] = [f"{v * 100:.0f}%" if k in pct_keys else f"{v:.1f}" for v in mat.loc[k]]
        norm = mat.sub(mat.min(axis=1), axis=0).div((mat.max(axis=1) - mat.min(axis=1)).replace(0, 1), axis=0)
        # One trace per profile, so each column can use its own colour (white = lowest in the row, full colour = highest)
        rows_lbl = [short_rows[k] for k in mat.index]
        fig = go.Figure()
        for j, q in enumerate(PROFILES):
            fig.add_trace(go.Heatmap(z=norm[[q]].values, x0=j, dx=1, y=rows_lbl, text=text.values[:, [j]], texttemplate="%{text}",
                                     colorscale=[[0, "#ffffff"], [1, COLORS[q]]], zmin=0, zmax=1, showscale=False, hoverinfo="skip",
                                     xgap=1, ygap=3))
        fig.update_layout(title="What are they like? Read across: darker = higher in that row", height=q1_h,
                          margin=dict(t=46, b=10, l=10, r=10), yaxis=dict(autorange="reversed"))
        fig.update_xaxes(tickmode="array", tickvals=list(range(len(PROFILES))), ticktext=[wrap(SHORT[q], 13) for q in PROFILES],
                         tickangle=0, tickfont=dict(size=11), range=[-0.5, len(PROFILES) - 0.5])   # numeric axis: one heat-map trace per profile column
        n_rows = len(rows_lbl)
        for k in range(n_rows - 1):      # faint rule between rows, running through the row labels: the colour scale belongs to the row
            yp = 1 - (k + 1) / n_rows     # paper coordinates, so the rule is not clipped to the plot area
            fig.add_shape(type="line", xref="paper", yref="paper", x0=-0.6, x1=1, y0=yp, y1=yp, line=dict(color="#c9d8de", width=1), layer="above")
        for i, q in enumerate(PROFILES):
            if focus not in (None, q):
                fig.add_shape(type="rect", xref="x", yref="paper", x0=i - 0.5, x1=i + 0.5, y0=0, y1=1,
                              fillcolor="rgba(255,255,255,0.78)", line_width=0, layer="above")
        show(fig)

    hq, hs = st.columns(2)       # even split, so the selector sits exactly above the chart it controls (the right-hand one)
    hq.header(f"Ⓐ Ⓒ Where the costliest adults sit: {sp.loc[R_, 'share_of_high_cost_adults_pct']:.0f}% in the routine group", help="Questions 2 and 3. How do care use and cost differ? Audience: clinical, market access, commercial. Decision: where to focus first, and where to shift care from acute to routine.")
    metric_names = {"pct_any_er": "Any ER visit (%)", "pct_any_inpatient": "Any inpatient stay (%)",
                    "mean_office_visits": "Office visits per person", "mean_spend_usd": "Average annual spending ($)",
                    "pct_high_cost": "High-cost adults (% in profile)"}
    label_to_key = {v: k for k, v in metric_names.items()}
    choice = label_to_key[hs.selectbox("Measure", list(label_to_key), label_visibility="collapsed")]
    sel = outc[(outc.metric == choice) & (outc.profile.isin(PROFILES))].set_index("profile").loc[PROFILES].reset_index()
    sel["ci_low"], sel["ci_high"] = sel.ci_low.fillna(sel.estimate), sel.ci_high.fillna(sel.estimate)   # medians have no interval
    ref = metric_row("All adults", choice)[0]
    unit = outc[outc.metric == choice].unit.iloc[0]
    fmt = ",.0f" if unit == "$" else (".2f" if unit in ("visits", "fills") else ".1f")
    c_spend, c_measure = st.columns(2)
    with c_spend:
        sp = spend.set_index("profile").loc[PROFILES]
        views = [("pct_of_adults", "Share of<br>US adults"), ("share_of_total_spend_pct", "Share of all<br>spending"),
                 ("share_of_high_cost_adults_pct", "Share of the<br>high-cost adults")]
        fig = go.Figure()
        for prof in PROFILES:
            vals = [float(sp.loc[prof, col]) for col, _ in views]
            fig.add_trace(go.Bar(name=SHORT[prof], y=[lab for _, lab in views], x=vals, orientation="h", marker_color=cmap[prof],
                                 text=[f"{v:.0f}%" if v >= 4 else "" for v in vals], textposition="inside", insidetextanchor="middle",
                                 textfont=dict(color="white" if focus in (None, prof) else TEXT, size=12), constraintext="none",
                                 hovertemplate=prof + ": %{x:.1f}%<extra></extra>"))
        fig.update_layout(barmode="stack", title="Where adults, spending and high-cost adults sit (%)",
                          height=CHART_H, margin=dict(t=50, b=10, l=10, r=10), xaxis=dict(range=[0, 100], ticksuffix="%"),
                          yaxis=dict(autorange="reversed"), legend=dict(orientation="h", y=-0.12, traceorder="normal"), bargap=0.3)
        show(fig)
    with c_measure:
        show(bar_ci(sel, "profile", "estimate", "ci_low", "ci_high", cmap, metric_names[choice], fmt=fmt,
                    suffix="%" if unit == "%" else "", ref=ref))


P3 = [p for p in PROFILES if p != "No contact, mostly low need"]   # profiles where ER use and spending can be compared


def fairness_scorecard(dim):
    """One heatmap for Q5: rows are the groups of the chosen dimension, columns are every gap we test.
    Only gaps that pass the flag rule are coloured; the rest stay white. Hover a cell for numbers and the 99% interval."""
    groups = list(mix[mix.dimension == dim].group.unique())
    cols = [("mix", p) for p in PROFILES] + [("unmet", None)] + [("er", p) for p in P3] + [("spend", p) for p in P3]
    xl = [SHORT[p] for p in PROFILES] + ["High-need adults"] + [SHORT[p] for p in P3] + [SHORT[p] for p in P3]
    z = np.full((len(groups), len(cols)), np.nan)
    txt = np.full((len(groups), len(cols)), "", dtype=object)
    hov = np.full((len(groups), len(cols)), "", dtype=object)
    for i, g in enumerate(groups):
        for j, (kind, p) in enumerate(cols):
            if kind == "mix":
                r = mix[(mix.dimension == dim) & (mix.group == g) & (mix.profile == p)].iloc[0]
                val, flag, scale, label = r.gap_pp, r.flag, r.gap_pp / 20, f"{r.gap_pp:+.1f}"
                flagged = flag in ("over-represented", "under-represented")
                tip = (f"{g} in '{p}': {r.pct_of_group:.1f}% of the group vs {r.overall_pct:.1f}% overall "
                       f"(99% interval for the group share {r.ci_low:.1f} to {r.ci_high:.1f}; {int(r.people)} people in the group)")
            elif kind == "unmet":
                r = unmet[(unmet.dimension == dim) & (unmet.group == g)].iloc[0]
                val, flag, scale, label = r.difference_pp, r.flag, r.difference_pp / 20, f"{r.difference_pp:+.1f}"
                flagged = flag in ("higher", "lower")
                tip = (f"{g}: {r.pct_no_contact:.1f}% of high-need adults had no contact vs {r.rest_of_high_need_pct:.1f}% of other high-need adults "
                       f"(gap {r.difference_pp:+.1f} points, 99% interval {r.ci_low:.1f} to {r.ci_high:.1f}; {int(r.high_need_people)} high-need people)")
            else:
                outcome = "any_er" if kind == "er" else "mean_spend"
                r = within[(within.dimension == dim) & (within.group == g) & (within.profile == p) & (within.outcome == outcome)].iloc[0]
                flag = r.flag
                flagged = flag in ("higher", "lower")
                if kind == "er":
                    scale, label = r.difference / 20, f"{r.difference:+.1f}"
                    tip = (f"{g} in '{p}': ER visit {r.group_value:.1f}% vs {r.rest_of_profile:.1f}% for the rest of the profile "
                           f"(gap {r.difference:+.1f} points, 99% interval {r.ci_low:.1f} to {r.ci_high:.1f}; {int(r.people_in_cell)} people)")
                else:
                    scale, label = r.difference / max(r.rest_of_profile, 1) / 0.5, f"{r.difference / 1000:+.1f}k"
                    tip = (f"{g} in '{p}': average spending ${r.group_value:,.0f} vs ${r.rest_of_profile:,.0f} for the rest of the profile "
                           f"(gap ${r.difference:,.0f}, 99% interval ${r.ci_low:,.0f} to ${r.ci_high:,.0f}; {int(r.people_in_cell)} people)")
            if flag == "too thin":
                txt[i, j], hov[i, j] = "thin", tip + " . Too few people to judge."
            else:
                z[i, j] = abs(float(np.clip(scale, -1, 1))) if flagged else 0.0     # colour only flagged gaps; darker = bigger gap, the sign is in the text
                txt[i, j], hov[i, j] = label + ("*" if flagged else ""), tip
            hov[i, j] = "<br>".join(textwrap.wrap(hov[i, j], 58))
    fig = go.Figure(go.Heatmap(z=z, x=list(range(len(cols))), y=groups, text=txt, texttemplate="%{text}", hovertext=hov,
                               hovertemplate="%{hovertext}<extra></extra>", hoverlabel=dict(align="left", bgcolor="white", font=dict(color=TEXT, size=12)),
                               zmin=0, zmax=1, showscale=False,
                               colorscale=[[0, "#ffffff"], [1, SLATE]], xgap=2, ygap=2))
    for x0, x1, name in [(0, 3, "Share of group in profile<br>vs overall (points)"), (4, 4, "Unmet need<br>(points)"),
                         (5, 7, "ER visit gap within<br>profile (points)"), (8, 10, "Spending gap within<br>profile ($ thousand)")]:
        fig.add_annotation(x=(x0 + x1) / 2, y=1.0, yref="paper", yanchor="bottom", text=f"<b>{name}</b>", showarrow=False, font=dict(size=11, color=DARK))
    for xv in (3.5, 4.5, 7.5):
        fig.add_vline(x=xv, line_color=PALE_GREY, line_width=3)
    fig.update_layout(height=120 + 40 * len(groups), margin=dict(t=56, b=10, l=10, r=10), yaxis=dict(autorange="reversed"))
    fig.update_xaxes(tickmode="array", tickvals=list(range(len(cols))), ticktext=[wrap(l, 9) for l in xl], tickangle=0,
                     tickfont=dict(size=10), side="bottom", showgrid=False)
    fig.update_yaxes(showgrid=False)
    return fig


def unmet_observed_vs_adjusted():
    """Q5 main chart: high-need adults with no contact, for every group. Left = observed, right = adjusted for the other factors."""
    d = ua.copy()
    d[["obs_flag", "adj_flag"]] = d[["obs_flag", "adj_flag"]].fillna("")
    overall = d.overall_pct.iloc[0]
    y = [d.dimension.tolist(), d.group.tolist()]          # two-level axis: dimension, then group
    fig = make_subplots(rows=1, cols=2, shared_yaxes=True, horizontal_spacing=0.02,
                        subplot_titles=(f"What we see (dashed line: all high-need adults, {overall:.0f}%)",
                                        "If the other factors were equal (adjusted)"))
    for c, (est, lo, hi, flag, tag) in enumerate([("observed_pct", "obs_lo", "obs_hi", "obs_flag", "Observed"),
                                                  ("adjusted_pct", "adj_lo", "adj_hi", "adj_flag", "Adjusted")], start=1):
        # dark = interval excludes the average AND gap of 5+ points (the notebook's flag); medium = interval excludes the average but the gap
        # is smaller. Direction is shown by the position left or right of the dashed line, so no profile colour is used here.
        cats = ["thin" if f == "too thin" else "clear" if f in ("above", "below") else
                "slight" if (l > overall or h < overall) else "none"
                for f, l, h in zip(d[flag], d[lo], d[hi])]
        shade = {"clear": DARK, "slight": SLATE_LIGHT, "none": PALE_GREY, "thin": "white"}
        colors = [shade[c_] for c_ in cats]
        outline = [GREY if c_ == "thin" else shade[c_] for c_ in cats]
        hover = [f"{tag}: {g}: {e:.1f}% had no contact (99% interval {l:.1f} to {h:.1f}; {int(n)} high-need people)"
                 for g, e, l, h, n in zip(d.group, d[est], d[lo], d[hi], d.high_need_people)]
        fig.add_trace(go.Scatter(x=d[est], y=y, mode="markers", marker=dict(color=colors, size=9, line=dict(color=outline, width=1.5)), showlegend=False,
                                 error_x=dict(type="data", symmetric=False, array=d[hi] - d[est], arrayminus=d[est] - d[lo],
                                              color="#8a9aa0", thickness=1.3, width=3),
                                 hovertext=hover, hovertemplate="%{hovertext}<extra></extra>"), row=1, col=c)
        fig.add_trace(go.Scatter(x=[66] * len(d), y=y, mode="text", text=[f"{v:.0f}%" for v in d[est]], textposition="middle right",
                                 textfont=dict(color=DARK, size=11), hoverinfo="skip", showlegend=False), row=1, col=c)
        fig.add_vline(x=overall, line_dash="dash", line_color=DARK, row=1, col=c)
    for name, colr in [("clearly different from average (5+ points)", DARK), ("different, but by less than 5 points", SLATE_LIGHT),
                       ("no clear difference", PALE_GREY), ("fewer than 100 people", "white")]:
        fig.add_trace(go.Scatter(x=[None], y=[None], mode="markers", name=name,
                                 marker=dict(color=colr, size=9, line=dict(color=GREY if colr == "white" else colr, width=1.5))), row=1, col=1)
    fig.update_layout(height=96 + 22 * len(d), showlegend=True, margin=dict(t=40, b=10, l=10, r=10),
                      legend=dict(orientation="h", x=0.5, xanchor="center", y=-0.07, yanchor="top", font=dict(size=11)))
    fig.update_xaxes(range=[0, 74], tickvals=[0, 20, 40, 60], ticksuffix="%")
    fig.update_yaxes(autorange="reversed")
    fig.update_annotations(font_size=12, font_color=DARK)
    return fig


@st.dialog("Equity: who goes without care?", width="large")
def equity_dialog():
    t1, t2 = st.tabs(["High-need adults with no care, by group", "Detail by profile"])
    with t1:
        show(unmet_observed_vs_adjusted())
        st.caption("Each dot is the share of high-need adults in that group with no care contact all year. A dot to the right of the dashed line "
                   "means more adults without care than average; to the left, fewer.")
        with st.expander("How to read this chart"):
            st.markdown(Q5_HELP)
    with t2:
        dim = st.radio("Compare by", list(mix.dimension.unique()), horizontal=True)
        show(fairness_scorecard(dim))
        st.caption("Only flagged gaps are coloured (darker = bigger gap; the + or - in the cell gives the direction); * = flagged; thin = fewer than 100 people. Hover a cell for numbers and the 99% interval. " + FLAG_RULE)


@st.dialog("How do sick adults with no care differ from sick adults who had care?", width="large")
def traits_dialog():
    trait_names = {"uninsured": "Uninsured", "delayed care for cost": "Delayed care for cost", "fair/poor physical health": "Fair/poor physical health",
                   "2+ chronic conditions": "2+ chronic conditions", "any prescription fill": "Filled any prescription",
                   "income below low-income band": "Low income or poor"}
    no_care = q4[q4.group == "Sick but disengaged"].set_index("measure")
    had_care = q4[q4.group == "High need, with contact"].set_index("measure")
    traits = [k for k in trait_names if f"pct_{k}" in no_care.index]
    traits.sort(key=lambda k: abs(no_care.loc[f"pct_{k}", "estimate"] - had_care.loc[f"pct_{k}", "estimate"]), reverse=True)
    labels = [trait_names[k] for k in traits]
    fig = go.Figure()
    for nm, tbl, colr in [("Sick, had care", had_care, GREY), ("Sick, no care in 2024", no_care, COLORS[NC_])]:
        r = tbl.loc[[f"pct_{k}" for k in traits]]
        fig.add_trace(go.Scatter(
            y=labels, x=r.estimate, mode="markers", name=nm, marker=dict(color=colr, size=10),
            error_x=dict(type="data", symmetric=False, array=r.ci_high - r.estimate, arrayminus=r.estimate - r.ci_low, color=colr, thickness=1.2, width=3),
            hovertemplate="%{y}: %{x:.1f}% (95% interval %{customdata[0]:.1f} to %{customdata[1]:.1f})<extra>" + nm + "</extra>",
            customdata=np.c_[r.ci_low, r.ci_high]))
    fig.update_layout(title="Share of each group with each trait (%)", height=CHART_H + 20, margin=dict(t=46, b=10, l=10, r=10),
                      xaxis=dict(range=[0, 100], ticksuffix="%"), yaxis=dict(autorange="reversed"), legend=dict(orientation="h", y=-0.12))
    show(fig)
    rx_a, rx_b = no_care.loc["pct_any prescription fill", "estimate"], had_care.loc["pct_any prescription fill", "estimate"]
    un_a, un_b = no_care.loc["pct_uninsured", "estimate"], had_care.loc["pct_uninsured", "estimate"]
    st.caption(f"Sick = 2+ chronic conditions, a functional limitation, or fair/poor health. No care = no office, outpatient, ER or hospital visit in 2024. "
               f"They are far more often uninsured ({un_a:.0f}% vs {un_b:.0f}%), and only {rx_a:.0f}% fill any prescription ({rx_b:.0f}% of sick adults "
               f"with care). {no_care.loc['pct_in_no_contact_profile', 'estimate']:.1f}% of them sit in the No-contact profile (violet).")


@st.dialog("Can we trust the profiles? Validation and data readiness", width="large")
def validation_dialog():
    v1, v2 = st.columns(2)
    with v1:
        st.write("**Validation of the four profiles**")
        names = {"silhouette": "Silhouette (separation, 1 = best)", "davies_bouldin": "Davies-Bouldin (lower is better)",
                 "calinski_harabasz": "Calinski-Harabasz (higher is better)",
                 "agreement_with_ward_ari": "Agreement with a different method (Ward)",
                 "agreement_with_weighted_kmeans_ari": "Agreement with survey-weighted clustering",
                 "agreement_complete_cases_ari": "Agreement using only people with no filled-in values",
                 "n_complete_cases": "People with no filled-in values"}

        def metric_label(m):
            if m.startswith("stability_ari_mean"):
                return "Stability, average over resamples (1 = identical)"
            if m.startswith("stability_ari_worst"):
                return "Stability, worst resample"
            if m.startswith("share_of_"):
                return "Share of resamples that reproduce the profiles closely (agreement 0.9 or more)"
            return names.get(m, m)
        vv = val.copy()
        vv["metric"] = vv.metric.map(metric_label)
        vv["value"] = vv.value.map(lambda x: f"{x:,.0f}" if abs(x) >= 100 else f"{x:.3f}")
        st.table(vv.set_index("metric"))
        st.write("**Which profiles are stable?** (overlap of each profile across 50 resamples; above 0.85 highly stable, 0.75 to 0.85 stable, "
                 "0.6 to 0.75 only a loose pattern)")
        st.table(pstab.rename(columns={"mean_overlap_jaccard": "average overlap", "worst_overlap": "worst resample",
                                       "share_resamples_overlap_ge_0_75": "resamples with overlap 0.75+ (share)"}).set_index("profile").map(lambda x: f"{x:.2f}"))
        st.write("**Data readiness gate**")
        counts = gate.status.value_counts()
        st.write(f"{counts.get('PASS', 0)} pass, {counts.get('FLAG', 0)} flagged, {counts.get('FAIL', 0)} fail. Decision: GO with documented residual risks.")
        st.table(gate[gate.status != "PASS"][["area", "check", "result", "note"]].set_index("check"))
    with v2:
        fig = go.Figure()
        fig.add_trace(go.Scatter(x=ksel.k, y=ksel.stability_mean, name="Stability (average)", mode="lines+markers", line=dict(color=DARK)))
        fig.add_trace(go.Scatter(x=ksel.k, y=ksel.stability_worst, name="Stability (worst)", mode="lines+markers", line=dict(dash="dot", color=SLATE_LIGHT)))
        fig.add_trace(go.Scatter(x=ksel.k, y=ksel.silhouette, name="Silhouette", mode="lines+markers", line=dict(dash="dash", color=SLATE), marker=dict(symbol="diamond")))
        fig.add_vline(x=4, line_dash="dash", annotation_text="chosen k = 4")
        fig.update_layout(title="Choosing the number of profiles", height=CHART_H - 30, margin=dict(t=50, b=10, l=10, r=10),
                          xaxis_title="Number of profiles", legend=dict(orientation="h", y=-0.25))
        show(fig)
        st.caption("The screen (average stability at least 0.85, smallest profile at least 5% of adults) leaves 2 to 5 profiles. "
                   "Choosing 4 is a clinical judgment. Three profiles are solid; the fourth (social risk) is tentative: "
                   "3 profiles would be far more stable. Silhouette keeps rising only because small, flag-defined groups appear.")
        st.write("**People with filled-in values land in different profiles (% of each group)**")
        st.table(imp.round(1).rename(columns={"pct_of_people_with_no_imputation": "no filled-in values (%)",
                                              "pct_of_people_with_imputation": "some filled-in values (%)"}).set_index("profile").map(lambda x: f"{x:.1f}"))


# ==================================================================================================
# PAGE 2
# ==================================================================================================
def esc(x):
    """HTML-escape text; also protects the dollar sign, which Streamlit's markdown would read as the start of a formula."""
    return html.escape(str(x), quote=True).replace("$", "&#36;")


def plan_card(profile, compact=False):
    """The plan for one decision, from the playbook table. Hover the card for how we would test it."""
    r = pb[pb.profile == profile].iloc[0]

    def row(label, text):
        return f'<div class="lab">{label}</div><div class="txt">{esc(text)}</div>'
    return (f'<div class="pcard" style="border-left:6px solid {COLORS.get(profile, DARK)}" title="{esc("How we would test it: " + r.test_design)}">'
            f'{badge(profile)}<b>{esc(DECISIONS[profile][1])}</b>' + row("What we do", r.action)
            + (row("Who acts", r.who_acts) if compact else row("Who acts, and when", f"{r.who_acts}. When: {r.when}.")) + row("How we know it works", r.kpi)
            + ("" if compact else row("Where we start (MEPS 2024)", r.starting_point)) + f'<div class="caut">Caution: {esc(r.caution)}</div></div>')


def page_actions():
    h, b1, b2, b3 = st.columns([5, 2, 2, 2])
    h.header("Where do we act first, and who is missed?",
             help="**Questions 4, 5 and 7.** The table puts the three decisions side by side on the same yardsticks. The section below it sizes the sick adults "
                  "with no care and shows who is most affected (same definition: high need and no contact with care all year). Each decision then has a plan from "
                  "the playbook.  \n\n" + ABOUT)
    if b1.button("Equity: all groups", width="stretch"):
        equity_dialog()
    if b2.button("Who are the disengaged?", width="stretch"):
        traits_dialog()
    if b3.button("Validation and data readiness", width="stretch"):
        validation_dialog()
    st.caption("Page 1 showed where the cost sits. Here: the three decisions side by side, who is missed, and the plan. Plans are proposals to test, not proven results.")

    # ---- The three decisions on the same yardsticks
    spd = spend.set_index("profile")
    total_b = metric_row("All adults", "mean_spend_usd")[0] * millions / 1000           # all adult spending, US$ billion
    when = pb.set_index("profile").when
    sd = q4[(q4.group == "Sick but disengaged") & (q4.measure == "pct_of_adults")].iloc[0]
    pri = q4[(q4.group == "Priority (plus access barrier)") & (q4.measure == "pct_of_adults")].iloc[0]

    def usd(share):
        v = share / 100 * total_b
        return f"${v / 1000:.1f}T" if v >= 1000 else f"${v:.0f}B"

    def pct(x):
        return "under 1%" if x < 1 else f"{x:.0f}%"

    def spend_txt(prof):
        sh = float(spd.loc[prof, "share_of_total_spend_pct"])
        return f"{sh:.0f}% ({usd(sh)})"
    items = [
        (R_, f"{spd.loc[R_, 'pct_of_adults'] / 100 * millions:.0f}M", "the whole profile; a watch list would pick a subset of it",
         pct(spd.loc[R_, "share_of_high_cost_adults_pct"]), spend_txt(R_),
         f"Cost. The biggest pool of costly adults, but inside a large group where only about 1 in {round(100 / metric_row(R_, 'pct_high_cost')[0])} is costly. "
         f"Needs a finer way to find them."),
        (NC_, f"{sd.us_adults_millions:.1f}M", f"sick adults with no care; {pri.us_adults_millions:.1f}M of them also uninsured or delayed care for cost",
         pct(spd.loc[NC_, "share_of_high_cost_adults_pct"]) + " *", spend_txt(NC_) + " *",
         "Access and equity. Cost is near zero by definition, so success is a visit, not savings."),
        (HN_, f"{spd.loc[HN_, 'pct_of_adults'] / 100 * millions:.0f}M", "the whole high-need profile",
         pct(spd.loc[HN_, "share_of_high_cost_adults_pct"]), spend_txt(HN_),
         f"Cost and outcomes. The highest cost per adult (${metric_row(HN_, 'mean_spend_usd')[0]:,.0f} a year, {spd.loc[HN_, 'spend_to_population_ratio']:.1f} times "
         f"the average). The clearest target.")]
    rows = ""
    for prof, adults, adults_note, hc, sp_txt, case in items:
        rows += (f'<tr><td style="border-left:6px solid {COLORS[prof]}">{badge(prof)}<b>{esc(DECISIONS[prof][1])}</b></td>'
                 f'<td><div class="n">{esc(adults)}</div><div class="s">{esc(adults_note)}</div></td>'
                 f'<td><div class="n">{esc(hc)}</div></td><td><div class="n">{esc(sp_txt)}</div></td>'
                 f'<td>{esc(case)}</td><td>{esc(when[prof])}</td></tr>')
    heads = [("Decision", ""), ("Adults involved", ""), ("Costliest adults reached", "Share of the costliest 10% of adults (by spending) who are in this group."),
             ("Share of all spending", "Share of all adult health spending, and in brackets the dollar amount, in 2024."), ("The case", ""), ("When", "")]
    head = "".join(f'<th title="{esc(t)}">{h_}</th>' for h_, t in heads)
    widths = "".join(f'<col style="width:{w}%">' for w in (19, 17, 11, 14, 25, 14))
    st.markdown(f'<table class="cmp"><colgroup>{widths}</colgroup><thead><tr>{head}</tr></thead><tbody>{rows}</tbody></table>', unsafe_allow_html=True)
    st.caption("Costliest = the top 10% of adults by spending. * Decision B's group sits inside the No-contact profile, so these two figures are for the whole profile "
               "and are an upper limit for the sick adults with no care.")

    # ---- Decision B: how many are missed, and who
    uni_cost = metric_row(NC_, "mean_spend_usd")[0]
    st.header(f"Ⓑ {sd.us_adults_millions:.1f} million sick adults had no care in 2024, most often the uninsured",
              help="**Questions 4 and 5.** Q4 sizes the group, Q5 shows who is most affected. They use the same definition: high need and no contact with care all year.  \n\n" + ABOUT)
    st.caption(f"In MEPS this group costs almost nothing (the No-contact profile averages ${uni_cost:,.0f} a year), so the case is access and equity. "
               f"Success is a visit, not savings.")
    lB, rB = st.columns(2, gap="large")
    with lB:
        g = q4[q4.measure == "pct_of_adults"].set_index("group")
        sick, dis = g.loc["High need (any contact)"], g.loc["Sick but disengaged"]
        steps = [("Sick adults", sick, SLATE_LIGHT), ("Sick, no care<br>in 2024", dis, COLORS[NC_]),
                 ("...and uninsured or<br>delayed care for cost", pri, COLORS[NC_])]
        fig = go.Figure(go.Bar(
            y=[t[0] for t in steps], x=[t[1].estimate for t in steps], orientation="h", marker_color=[t[2] for t in steps], width=0.6,
            error_x=dict(type="data", symmetric=False, array=[t[1].ci_high - t[1].estimate for t in steps],
                         arrayminus=[t[1].estimate - t[1].ci_low for t in steps], color="#5f6f78", thickness=1.2, width=3),
            hovertemplate="%{y}<br>%{x:.1f}% of US adults (95% interval %{customdata[0]:.1f} to %{customdata[1]:.1f})<extra></extra>",
            customdata=[[t[1].ci_low, t[1].ci_high] for t in steps]))
        fig.add_trace(go.Scatter(y=[t[0] for t in steps], x=[t[1].ci_high for t in steps], mode="text", hoverinfo="skip",
                                 text=[f"  {t[1].estimate:.0f}% ({t[1].us_adults_millions:.0f}M)" if t[1].estimate >= 10 else
                                       f"  {t[1].estimate:.1f}% ({t[1].us_adults_millions:.1f}M)" for t in steps], textposition="middle right"))
        fig.update_layout(title="How many? % of US adults (millions in brackets)", height=210, margin=dict(t=40, b=10, l=10, r=10), showlegend=False,
                          xaxis=dict(range=[0, sick.estimate * 1.75], ticksuffix="%"), yaxis=dict(autorange="reversed"))
        show(fig)
        st.caption(f"Sick = 2+ chronic conditions, a functional limitation, or fair/poor health. No care = no office, outpatient, ER or hospital visit in 2024. "
                   f"About 1 in {round(sick.estimate / dis.estimate)} sick adults had no care contact. Priority group: {int(pri.people_in_sample)} people in the sample, "
                   f"so its interval is wide.")
    with rB:
        u = ua[ua.group == "Uninsured"].iloc[0]
        names = ["Uninsured,<br>observed", "Uninsured, adjusted<br>for other factors", "All high-need<br>adults"]
        vals, lo, hi = [u.observed_pct, u.adjusted_pct, u.overall_pct], [u.obs_lo, u.adj_lo, u.overall_pct], [u.obs_hi, u.adj_hi, u.overall_pct]
        fig = go.Figure(go.Bar(
            y=names, x=vals, orientation="h", width=0.6, marker_color=[COLORS[NC_], COLORS[NC_], GREY],
            error_x=dict(type="data", symmetric=False, array=[h_ - v for h_, v in zip(hi, vals)], arrayminus=[v - l_ for l_, v in zip(lo, vals)],
                         color="#5f6f78", thickness=1.2, width=3),
            hovertemplate="%{y}: %{x:.1f}%<extra></extra>"))
        fig.add_trace(go.Scatter(y=names, x=hi, mode="text", hoverinfo="skip", text=[f"  {v:.0f}%" for v in vals], textposition="middle right"))
        fig.update_layout(title="Who? High-need adults with no care contact (%)", height=210, margin=dict(t=40, b=10, l=10, r=10), showlegend=False,
                          xaxis=dict(range=[0, 62], ticksuffix="%"), yaxis=dict(autorange="reversed"))
        show(fig)
        others = [x for x in ua[ua.obs_flag == "above"].group if x != "Uninsured"]
        st.caption("Uninsured adults are most affected, and the gap persists after adjusting for age, income, sex and race. "
                   + (f"Also clearly above average: {', '.join(others)}. " if others else "") + "All groups: Equity button.")

    # ---- The plan for each decision
    st.subheader("The plan for each decision")
    pA, pB, pC = st.columns(3, gap="large")
    pA.markdown(plan_card(R_, compact=True), unsafe_allow_html=True)
    pB.markdown(plan_card(NC_, compact=True), unsafe_allow_html=True)
    pC.markdown(plan_card(HN_, compact=True), unsafe_allow_html=True)
    st.subheader("Also: a pilot and an equity check")
    sA, sB = st.columns(2, gap="large")
    sA.markdown(plan_card(SR_), unsafe_allow_html=True)
    sB.markdown(plan_card("All profiles (equity safeguard)"), unsafe_allow_html=True)


# ==================================================================================================
# Navigation: page links in a top bar (no sidebar)
# ==================================================================================================
navigation = st.navigation(
    [st.Page(page_patients, title="Who are our patients?", url_path="patients", default=True),
     st.Page(page_actions, title="Where do we act first?", url_path="actions")],
    position="top")
navigation.run()
