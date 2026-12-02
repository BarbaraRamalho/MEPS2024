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
    q4 = load("q4_sick_disengaged")
    pb = load("playbook")
    val, ksel, gate = load("cluster_validation"), load("cluster_k_selection"), load("readiness_gate")
    pstab = load("cluster_profile_stability")
    wf, imp = load("readiness_waterfall"), load("cluster_imputation_check")
    coords_raw, loadings, pvar = load("profiles_pca_coords"), load("profiles_pca_loadings"), load("profiles_pca_variance")
    mix = load("fairness_profile_mix")
except FileNotFoundError as e:
    st.error(f"Missing output table: {Path(str(e.filename)).name}. Run notebooks/meps_pathways.py first.")
    st.stop()

mix["flag"] = mix["flag"].fillna("")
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
.cmp td {{ padding: 5px 10px; border-bottom: 1px solid {PALE_GREY}; vertical-align: top; }}
.cmp .n {{ font-size: 1.3rem; font-weight: 700; color: {DARK}; line-height: 1.2; }}
.cmp.sm {{ font-size: 0.8rem; }}
.cmp.sm td {{ padding: 5px 8px; }}
.cmp .s {{ font-size: 0.76rem; color: {SLATE}; margin-top: 2px; line-height: 1.3; }}
/* Focus drop-down (page 1): lifted into the top bar, left of the page links. On narrow windows it stays in the page flow. */
.st-key-focus {{ position: fixed; top: {(NAV_HEIGHT - 42) // 2}px; right: 690px; width: 215px; z-index: 1000002; }}
@media (max-width: 1250px) {{ .st-key-focus {{ position: static; width: 215px; }} }}
/* Decision cards, plan cards and tiles: cancel the -1rem bottom margin Streamlit puts on the last element of a markdown block */
.dcard {{ margin-bottom: 1rem !important; }}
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


def b_numbers():
    """The figures behind Decision B, in one place (used by the page 1 header, charts and caption)."""
    g = q4[q4.measure == "pct_of_adults"].set_index("group")
    nc = outc[(outc.profile == NC_) & (outc.metric == "pct_of_adults")].iloc[0]
    nc_m = pd.Series(dict(estimate=nc.estimate, ci_low=nc.ci_low, ci_high=nc.ci_high, us_adults_millions=nc.estimate / 100 * millions))
    dis, pri, sick = g.loc["Sick but disengaged"], g.loc["Priority (plus access barrier)"], g.loc["High need (any contact)"]
    in_nc = q4[(q4.group == "Sick but disengaged") & (q4.measure == "pct_in_no_contact_profile")].estimate.iloc[0] / 100
    return dict(nc=nc_m, dis=dis, pri=pri, sick=sick, share_sick_in_nc=dis.us_adults_millions * in_nc / nc_m.us_adults_millions)


def b_funnel(violet, height=210):
    """Decision B: how many sick adults had no care. Starts from the No-contact profile (no visits all year) and narrows to the sick adults inside it.
    `violet` is the colour of the No-contact profile (faded when another profile is in focus)."""
    n = b_numbers()
    parent = faded(violet, 0.45)                                      # the whole No-contact profile, lighter than the sick adults inside it
    steps = [("No-contact<br>profile", n["nc"], parent), ("...of whom<br>sick", n["dis"], violet), ("...also uninsured or<br>delayed care", n["pri"], violet)]
    fig = go.Figure(go.Bar(
        y=[t[0] for t in steps], x=[t[1].estimate for t in steps], orientation="h", marker_color=[t[2] for t in steps], width=0.6,
        error_x=dict(type="data", symmetric=False, array=[t[1].ci_high - t[1].estimate for t in steps],
                     arrayminus=[t[1].estimate - t[1].ci_low for t in steps], color="#5f6f78", thickness=1.2, width=3),
        hovertemplate="%{y}<br>%{x:.1f}% of US adults (95% interval %{customdata[0]:.1f} to %{customdata[1]:.1f})<extra></extra>",
        customdata=[[t[1].ci_low, t[1].ci_high] for t in steps]))
    fig.add_trace(go.Scatter(y=[t[0] for t in steps], x=[t[1].ci_high for t in steps], mode="text", hoverinfo="skip",
                             text=[f"  {t[1].estimate:.0f}% ({t[1].us_adults_millions:.0f}M)" if t[1].estimate >= 10 else
                                   f"  {t[1].estimate:.1f}% ({t[1].us_adults_millions:.1f}M)" for t in steps], textposition="middle right"))
    fig.update_layout(title="How many? Inside the<br>No-contact profile (% of adults)", height=height, margin=dict(t=56, b=8, l=10, r=10), showlegend=False,
                      xaxis=dict(range=[0, n["nc"].estimate * 2.6], ticksuffix="%"), yaxis=dict(autorange="reversed"))
    return fig


def social_risk_chart(dim, focus, height=210):
    """The pilot: who is in the Social-risk profile? Share of each group (race, insurance, income, age, sex) that falls in it, with 99% intervals.
    Full colour = clearly different from all adults (interval excludes the average and the gap is 5+ points); pale = not clearly different."""
    t = mix[(mix.profile == SR_) & (mix.dimension == dim)].reset_index(drop=True)
    overall = float(t.overall_pct.iloc[0])
    base = COLORS[SR_]
    tone = (lambda c: faded(c)) if focus not in (None, SR_) else (lambda c: c)        # dimmed when another profile is in focus
    sig = t.flag.isin(["over-represented", "under-represented"])
    thin = t.flag.eq("too thin")
    colors = ["white" if th else (tone(base) if sg else tone(faded(base, 0.55))) for sg, th in zip(sig, thin)]
    fig = go.Figure(go.Scatter(
        x=t.pct_of_group, y=t.group, mode="markers", marker=dict(color=colors, size=12, line=dict(color=[GREY if th else c for th, c in zip(thin, colors)], width=1.5)),
        error_x=dict(type="data", symmetric=False, array=t.ci_high - t.pct_of_group, arrayminus=t.pct_of_group - t.ci_low, color="#8a9aa0", thickness=1.3, width=3),
        customdata=np.c_[t.ci_low, t.ci_high, t.people],
        hovertemplate="%{y}: %{x:.1f}% of the group are in this profile<br>99% interval %{customdata[0]:.1f} to %{customdata[1]:.1f}; %{customdata[2]:.0f} people<extra></extra>"))
    xmax = float(t.ci_high.max()) * 1.35
    fig.add_trace(go.Scatter(x=[xmax] * len(t), y=t.group, mode="text", text=[f"{v:.0f}%" for v in t.pct_of_group], textposition="middle left",
                             hoverinfo="skip", textfont=dict(size=12, color=DARK)))
    fig.add_vline(x=overall, line_dash="dash", line_color=DARK)
    fig.update_layout(title=f"Who is in it? % of each group<br>(dashed line: all adults, {overall:.1f}%)", height=height, margin=dict(t=56, b=8, l=10, r=10),
                      showlegend=False, xaxis=dict(range=[0, xmax], ticksuffix="%"), yaxis=dict(autorange="reversed"))
    return fig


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

    bn = b_numbers()
    dis_row, pri_row = bn["dis"], bn["pri"]
    c_spend, c_b, c_p = st.columns([5, 3.5, 3.5])
    with c_spend:
        st.header(f"Ⓐ Ⓒ Where the costliest adults sit: {sp.loc[R_, 'share_of_high_cost_adults_pct']:.0f}% in the routine group",
                  help="Questions 2 and 3. How do care use and cost differ? Audience: clinical, market access, commercial. Decision: where to focus first, and where to shift care from acute to routine.")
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
                          yaxis=dict(autorange="reversed"), legend=dict(orientation="h", y=-0.12, traceorder="normal", font=dict(size=11), entrywidth=100, entrywidthmode="pixels"), bargap=0.3)
        show(fig)
    with c_b:
        st.header(f"Ⓑ {dis_row.us_adults_millions:.1f}M sick adults had no care in 2024",
                  help="**Questions 4 and 5.** The 11.1 million are the sick adults inside the No-contact profile (adults with no office, outpatient, ER or hospital visit all year). "
                       f"They are about {bn['share_sick_in_nc'] * 100:.0f}% of that profile; the rest are mostly healthy adults with no need for a visit. "
                       f"Of all {bn['sick'].us_adults_millions:.0f} million sick adults, about 1 in {round(bn['sick'].estimate / dis_row.estimate)} had no care.  \n"
                       "'No contact' is a proxy for unmet need: some people may be stable and not need a visit. "
                       f"Priority group (also uninsured or delayed care for cost): {int(pri_row.people_in_sample)} people, so its interval is wide.  \n\n" + ABOUT)
        show(b_funnel(cmap[NC_]))
        st.caption(f"About {bn['share_sick_in_nc'] * 100:.0f}% of the No-contact profile is sick; the rest are mostly healthy adults with no need for a visit. "
                   "Sick = 2+ chronic conditions, a functional limitation, or fair/poor health. No care = no office, outpatient, ER or hospital visit in 2024.")
    with c_p:
        d_sr, d_r = desc.set_index("profile").loc[SR_], desc.set_index("profile").loc[R_]
        stab = float(pstab.set_index("profile").loc[SR_, "mean_overlap_jaccard"])
        er_sr, er_r = metric_row(SR_, "pct_any_er")[0], metric_row(R_, "pct_any_er")[0]
        st.header("Pilot: who is in the social-risk profile?",
                  help=f"**The Social-risk profile** is {sp.loc[SR_, 'pct_of_adults']:.1f}% of adults ({sp.loc[SR_, 'pct_of_adults'] / 100 * millions:.0f} million): adults facing cost and "
                       f"social barriers who use the ER more ({er_sr:.0f}% had an ER visit, against {er_r:.0f}% of routine users).  \nIt is built from need, social-risk inputs "
                       f"(delayed care for cost, food stamps, low education) and care mix. Race, insurance, age and sex were not inputs, so over- or under-representation there "
                       f"is a real pattern. It is separated mainly by low education, and its higher ER use is an association, not a cause. It is the least stable of the four "
                       f"profiles (overlap {stab:.2f}), so treat it as a pilot.  \n\n" + ABOUT)
        dims = list(mix.dimension.unique())
        dim = st.selectbox("Compare by", dims, index=dims.index("Insurance") if "Insurance" in dims else 0, key="sr_dim",
                           label_visibility="collapsed", format_func=lambda x: f"Compare by: {x}")
        show(social_risk_chart(dim, focus))
        st.caption("Full colour = clearly different from all adults (99% interval excludes the average, gap of 5+ points). "
                   f"Defined mainly by low education ({d_sr.low_educ * 100:.0f}% under 12 years; routine users {d_r.low_educ * 100:.0f}%) and food stamps "
                   f"({d_sr.food_stamps * 100:.0f}% vs {d_r.food_stamps * 100:.0f}%). Least stable profile (overlap {stab:.2f}), so a pilot."
                   + (" Income gaps are partly built in, because food stamps and education relate to income." if dim == "Poverty" else ""))


def traits_chart(height):
    """Who are the sick adults with no care? Share with each trait, compared with sick adults who did have care."""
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
    fig.update_layout(title="Share of each group with each trait (%)", height=height, margin=dict(t=36, b=8, l=10, r=10),
                      xaxis=dict(range=[0, 100], ticksuffix="%"), yaxis=dict(autorange="reversed"), legend=dict(orientation="h", y=-0.14, font=dict(size=11)))
    rx_a, rx_b = no_care.loc["pct_any prescription fill", "estimate"], had_care.loc["pct_any prescription fill", "estimate"]
    un_a, un_b = no_care.loc["pct_uninsured", "estimate"], had_care.loc["pct_uninsured", "estimate"]
    cap = (f"They are far more often uninsured ({un_a:.0f}% vs {un_b:.0f}%), and only {rx_a:.0f}% fill any prescription ({rx_b:.0f}% of sick adults "
           f"with care). {no_care.loc['pct_in_no_contact_profile', 'estimate']:.1f}% of them sit in the No-contact profile (violet).")
    return fig, cap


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


def page_actions():
    spd = spend.set_index("profile")
    when = pb.set_index("profile").when
    total_b = metric_row("All adults", "mean_spend_usd")[0] * millions / 1000           # all adult spending, US$ billion
    sd = q4[(q4.group == "Sick but disengaged") & (q4.measure == "pct_of_adults")].iloc[0]

    # ---- Title states the finding; the line under it says what this page adds to page 1
    st.header("C is the clearest target, A the biggest pool, B an access gap",
              help="**Questions 4 and 7.** Section 1 puts the three decisions side by side on the same yardsticks. Section 2 describes the sick adults with no care "
                   "(same definition: high need and no contact with care all year). Section 3 is the plan from the playbook.  \n\n" + ABOUT)
    cap_col, b3 = st.columns([8, 2])
    cap_col.caption("**What this page adds.** Page 1 showed where the cost sits and how many adults are missed. Here: (1) the three decisions compared, "
                    "(2) who the missed adults are, (3) the plan.")
    if b3.button("Validation and readiness", width="stretch"):
        validation_dialog()

    # ---- 1. The three decisions on the same yardsticks
    def usd(share):
        v = share / 100 * total_b
        return f"${v / 1000:.1f}T" if v >= 1000 else f"${v:.0f}B"

    def pct(x):
        return "under 1%" if x < 1 else f"{x:.0f}%"

    def spend_txt(prof):
        sh = float(spd.loc[prof, "share_of_total_spend_pct"])
        return f"{sh:.0f}% ({usd(sh)})"
    items = [
        (R_, f"{spd.loc[R_, 'pct_of_adults'] / 100 * millions:.0f}M", pct(spd.loc[R_, "share_of_high_cost_adults_pct"]), spend_txt(R_),
         f"Biggest pool, but only 1 in {round(100 / metric_row(R_, 'pct_high_cost')[0])} is costly. Needs a finer method (exercise B1)."),
        (NC_, f"{sd.us_adults_millions:.1f}M", pct(spd.loc[NC_, "share_of_high_cost_adults_pct"]) + " *", spend_txt(NC_) + " *",
         "Access and equity. Cost is near zero, so success is a visit, not savings."),
        (HN_, f"{spd.loc[HN_, 'pct_of_adults'] / 100 * millions:.0f}M", pct(spd.loc[HN_, "share_of_high_cost_adults_pct"]), spend_txt(HN_),
         f"Clearest target: ${metric_row(HN_, 'mean_spend_usd')[0]:,.0f} a year per adult, {spd.loc[HN_, 'spend_to_population_ratio']:.1f}x the average.")]
    rows = ""
    for prof, adults, hc, sp_txt, case in items:
        rows += (f'<tr><td style="border-left:6px solid {COLORS[prof]}">{badge(prof)}<b>{esc(DECISIONS[prof][1])}</b></td>'
                 f'<td><div class="n">{esc(adults)}</div></td><td><div class="n">{esc(hc)}</div></td><td><div class="n">{esc(sp_txt)}</div></td>'
                 f'<td>{esc(case)}</td></tr>')
    heads = [("Decision", ""), ("Adults involved", "A and C: the whole profile. B: the sick adults with no care."),
             ("Costliest adults reached", "Share of the costliest 10% of adults (by spending) who are in this group."),
             ("Share of all spending", "Share of all adult health spending in 2024, and in brackets the dollar amount."), ("What it tells us", "")]
    head = "".join(f'<th title="{esc(t)}">{h_}</th>' for h_, t in heads)
    widths = "".join(f'<col style="width:{w}%">' for w in (21, 10, 14, 16, 39))
    st.subheader("1. How the three decisions compare")
    st.markdown(f'<table class="cmp"><colgroup>{widths}</colgroup><thead><tr>{head}</tr></thead><tbody>{rows}</tbody></table>', unsafe_allow_html=True)
    st.caption("Costliest = the top 10% of adults by spending. * B's group sits inside the No-contact profile, so these two figures cover the whole profile "
               "and are an upper limit for the sick adults with no care.")

    # ---- 2 and 3: who is missed (B), and the plan
    left, right = st.columns([4, 8], gap="large")
    with left:
        st.subheader("2. Ⓑ Who are the disengaged?")
        fig, cap = traits_chart(290)
        show(fig)
        st.caption("Sick = 2+ chronic conditions, a functional limitation, or fair/poor health. No care = no office, outpatient, ER or hospital visit in 2024 "
                   "(not 'came once and did not return'). " + cap)

    with right:
        st.subheader("3. The plan: who does what, when, and how we track it")
        rows = ""
        for prof in (R_, NC_, HN_):
            r = pb[pb.profile == prof].iloc[0]
            tip = f"{r.action}   |   How we would test it: {r.test_design}   |   Caution: {r.caution}"
            rows += (f'<tr><td style="border-left:6px solid {COLORS[prof]}">{badge(prof)}<b>{esc(DECISIONS[prof][1])}</b></td>'
                     f'<td title="{esc(tip)}">{esc(r.headline)}</td><td>{esc(r.who_acts)}</td><td>{esc(r.when)}</td><td>{esc(r.kpi)}</td></tr>')
        head = "".join(f"<th>{h_}</th>" for h_ in ["Decision", "What we do", "Who acts", "When", "How we track it"])
        widths = "".join(f'<col style="width:{w}%">' for w in (15, 30, 20, 19, 16))
        st.markdown(f'<table class="cmp sm"><colgroup>{widths}</colgroup><thead><tr>{head}</tr></thead><tbody>{rows}</tbody></table>', unsafe_allow_html=True)
        eq = "All profiles (equity safeguard)"
        st.markdown(f'<div style="font-size:0.86rem;margin-top:10px;color:{TEXT}"><b>Also:</b> &nbsp;{badge(SR_)}{esc(DECISIONS[SR_][1])} ({esc(when[SR_])}); '
                    f'&nbsp;{badge(eq)}{esc(DECISIONS[eq][1])} ({esc(when[eq].lower())})</div>', unsafe_allow_html=True)
        st.caption("Plans are proposals to test, not proven results. Hover a row for the full action, how we would test it and the main caution.")


# ==================================================================================================
# Navigation: page links in a top bar (no sidebar)
# ==================================================================================================
navigation = st.navigation(
    [st.Page(page_patients, title="Who are our patients?", url_path="patients", default=True),
     st.Page(page_actions, title="Where do we act first?", url_path="actions")],
    position="top")
navigation.run()
