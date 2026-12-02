# %% [markdown]
# # Care Pathway Profiles for US Adults: MEPS 2024
# **Exercise A1.** Group US adults into care-pathway profiles, link the profiles to cost and
# acute-care use, check fairness, and export tables for the Streamlit dashboard.
#
# **Source:** Agency for Healthcare Research and Quality (AHRQ), Medical Expenditure Panel Survey
# (MEPS), 2024 Full-Year Consolidated Data File (h256). Public, de-identified, no confidential data.
# https://meps.ahrq.gov/data_stats/download_data_files.jsp
#
# **To reproduce:** download `h256` (Stata format) into `data/raw/meps2024/`, run
# `scripts/00_prepare_meps.py` (writes the small extract and data dictionary), then run this
# notebook top to bottom. Every number in the deck and dashboard comes from here.

# %%
# --- Setup: load the tools (libraries) and the data -------------------------------------------
import warnings
from pathlib import Path

import numpy as np      # numbers and arrays (fast maths on whole columns at once)
import pandas as pd     # tables ("DataFrames"): like Excel sheets you can program

warnings.filterwarnings("ignore")  # hide non-critical warning messages to keep output readable
# Display settings only: show wider tables in the output. They do not change any numbers.
pd.set_option("display.width", 170, "display.max_columns", 40, "display.max_colwidth", 70)

# Find the project folder, whether we run from the project root or from inside notebooks/.
ROOT = Path.cwd().parent if Path.cwd().name == "notebooks" else Path.cwd()
OUT = ROOT / "outputs"   # every table we save goes here, in one sub-folder per stage (00_source ... 08_sensitivity)
for _d in ["00_source", "01_readiness", "02_features", "03_profiles", "04_validation", "05_outcomes",
           "06_fairness", "07_playbook", "08_sensitivity"]:
    (OUT / _d).mkdir(parents=True, exist_ok=True)
SEED = 42                # fixed random seed so results can be reproduced (used later, for clustering)

# raw = one row per person (19,140 rows). dd = the data dictionary: what each column means.
raw = pd.read_csv(OUT / "00_source" / "meps_extract_2024.csv")
dd = pd.read_csv(OUT / "00_source" / "meps_data_dictionary.csv")
print(raw.shape)  # (rows, columns)

# %% [markdown]
# ## 1. Framing and analysis choices
# Decided before looking at results. Each has a reason you can give.
#
# | Choice | Decision | Why |
# |---|---|---|
# | Population | Adults 18+ with survey weight > 0 | Chronic-condition questions are asked of adults; children follow different pathways. Zero-weight people cannot speak for the population and may have partial-year data. |
# | Design | Cross-sectional (same year) | One year of data. We describe profiles and their cost; we do not claim to predict future cost. |
# | Weights | All population statements are survey-weighted; intervals use VARSTR/VARPSU | MEPS over-samples some groups on purpose. Unweighted numbers describe the sample, not US adults. |
# | Clustering inputs | Baseline need, social risk, and the **mix** of care (acute vs routine share), not volume | Cost is built from visits and stays. Clustering on volume and then reporting cost would be circular. |
# | Clustering weights | Unweighted, with a weighted re-run as robustness check | Clustering finds patterns among people; weights matter for counting how many people have each pattern. |
# | Outcomes | Total spending (US dollars), any ER visit, any inpatient stay, out-of-pocket burden | Real dollars; no proxies needed. |
# | High-cost | Top 10% of weighted adult spending | Standard way to define concentration of spend. |
# | Fairness dimensions | Race/ethnicity, insurance, poverty, sex, age band | Access and equity lenses relevant to care pathways. |

# %% [markdown]
# ## 2. Data Readiness Validation (the gate)
# Goal: show the data is fit for purpose **before** any modeling. Thresholds are set in advance.
# Status is **PASS**, **FLAG** (usable, with a documented handling rule), or **FAIL** (blocks the work).
# Any FAIL means no-go.

# %%
# --- The gate's "scoreboard" and helper tools ---------------------------------------------------
# Every check below adds one row to this list. At the end it becomes the gate table.
checks = []


def add(area, check, result, threshold, status, note=""):
    """Record one check: what we looked at, what we found, the rule, and PASS/FLAG/FAIL."""
    assert status in ("PASS", "FLAG", "FAIL")  # stop with an error if a typo sneaks in
    checks.append(dict(area=area, check=check, result=result, threshold=threshold,
                       status=status, note=note))


def ok(cond, flag_if_not=True):
    """Turn a True/False test into a status.
    True -> PASS. False -> FLAG (usable with caveats), or FAIL if flag_if_not=False (a blocker)."""
    return "PASS" if cond else ("FLAG" if flag_if_not else "FAIL")


def wmean(x, w):
    """Survey-weighted average: each person counts in proportion to how many Americans they represent.
    Blank values are skipped."""
    x, w = np.asarray(x, float), np.asarray(w, float)
    m = ~np.isnan(x)                      # m = "this person has a value"
    return (x[m] * w[m]).sum() / w[m].sum()


def wquantile(x, w, q):
    """Survey-weighted percentile. Example: q=0.9 is the spending level that 90% of US adults are under.
    Method: sort people by value, add up their weights, and stop where the running total reaches q."""
    o = np.argsort(np.asarray(x))         # order that sorts people from lowest to highest value
    xs, ws = np.asarray(x)[o], np.asarray(w)[o]
    return xs[np.searchsorted(np.cumsum(ws) / ws.sum(), q)]


# MEPS stores "missing" as negative numbers. This dictionary translates the codes into words.
MISSING_CODES = {-1: "Inapplicable", -7: "Refused", -8: "Don't know", -9: "Not ascertained",
                 -10: "Not ascertained", -15: "Cannot be computed"}

# %% [markdown]
# ### 2a. Structure and survey design
# Questions answered: Is this the file we think it is? Is anyone counted twice? Can we compute
# correct uncertainty? Do the weights make sense?

# %%
# Column names we expect to see (taken from the data dictionary).
expected_cols = dd.column.tolist()

# Is any person listed twice? .duplicated() marks repeats; .sum() counts them. We expect 0.
n_dup = raw.DUPERSID.duplicated().sum()
# ok(..., False) means: if this fails it is a blocker (FAIL), not just a caveat (FLAG).
add("Structure", "Duplicate person IDs", int(n_dup), "= 0", ok(n_dup == 0, False))
# Set subtraction: columns we expected minus columns present. Empty = nothing is missing.
add("Structure", "All expected columns present", len(set(expected_cols) - set(raw.columns)) == 0,
    "all 39", ok(set(expected_cols) <= set(raw.columns), False))
# We know AHRQ's file has 19,140 people. If the count differs, we loaded the wrong file.
add("Structure", "Rows", f"{len(raw):,}", "19,140 (matches AHRQ file h256)", ok(len(raw) == 19140, False))

# Survey weights: must exist and not be negative.
w_all = raw.PERWT24F
add("Design", "Weights missing or negative", int(((w_all < 0) | w_all.isna()).sum()), "= 0",
    ok(((w_all < 0) | w_all.isna()).sum() == 0, False))
# All weights added together should equal the US population (about 340 million).
# If it came out as 5 million or 5 billion, the weights would be broken.
add("Design", "Sum of all weights (million)", f"{w_all.sum() / 1e6:.1f}",
    "300-360 (plausible US population)", ok(300 <= w_all.sum() / 1e6 <= 360, False),
    "Sanity check that weights scale to a national population")
# VARSTR and VARPSU tell us how the survey was clustered. We need them for correct confidence intervals.
add("Design", "Missing VARSTR/VARPSU", int(raw[["VARSTR", "VARPSU"]].isna().sum().sum()), "= 0",
    ok(raw[["VARSTR", "VARPSU"]].isna().sum().sum() == 0, False))

# %% [markdown]
# ### 2b. Who is in the analysis? (denominator waterfall)
# Every figure on the dashboard must say who it is about. This shows how 19,140 people become the
# analysis population.

# %%
# Step by step, narrow from everyone to our analysis group, counting people at each step.
n0 = len(raw)                              # everyone in the file
adults = raw[raw.AGELAST >= 18]            # keep only rows where age is 18 or more
n1 = len(adults)
cohort = adults[adults.PERWT24F > 0].copy()  # keep adults with a positive weight. .copy() = our own table to edit
n2 = len(cohort)
waterfall = pd.DataFrame({
    "step": ["All people in file", "Adults (age 18+)", "Adults with survey weight > 0 (analysis cohort)"],
    "people": [n0, n1, n2],
    # Weighted total = how many US adults this group stands for, in millions.
    "us_adults_millions_weighted": [np.nan, adults.PERWT24F.sum() / 1e6, cohort.PERWT24F.sum() / 1e6],
})
# .diff() = change from the row above. Negated = how many people dropped out at each step.
waterfall["dropped"] = (-waterfall.people.diff()).fillna(0).astype(int)
waterfall.round(1).to_csv(OUT / "01_readiness" / "readiness_waterfall.csv", index=False)  # save for the dashboard / appendix
add("Denominator", "Analysis cohort size", f"{n2:,} people ({cohort.PERWT24F.sum() / 1e6:.1f}M US adults)",
    ">= 10,000 for stable clustering", ok(n2 >= 10000, False))
waterfall.round(1)

# %% [markdown]
# **Zero-weight adults.** We exclude them. This table is the evidence: they differ from the rest
# (younger, lower spending), and may have only part-year data.

# %%
# Compare the excluded adults (weight = 0) with the adults we keep, on a few simple measures.
zw = adults[adults.PERWT24F == 0]
cmp_rows = {}
for name, d in [("Zero weight (excluded)", zw), ("Weight > 0 (analysis cohort)", cohort)]:
    cmp_rows[name] = {
        "adults": len(d), "mean_age": d.AGELAST.mean(), "pct_zero_spend": (d.TOTEXP24 == 0).mean() * 100,
        "mean_spend_unweighted": d.TOTEXP24.mean(), "pct_uninsured": (d.INSCOV24 == 3).mean() * 100,
    }
# .T flips rows and columns so each group is a row. These are unweighted: the excluded people have no weight.
zw_tbl = pd.DataFrame(cmp_rows).T.round(1)
zw_tbl.to_csv(OUT / "01_readiness" / "readiness_zero_weight.csv")
add("Denominator", "Zero-weight adults excluded", f"{len(zw):,} ({len(zw) / n1:.1%} of adults)", "<5% of adults",
    ok(len(zw) / n1 < 0.05), "They differ from cohort; a sensitivity test re-includes them later")
zw_tbl

# %% [markdown]
# ### 2c. Validity: are the values possible?

# %%
# Logic checks: values that are impossible would mean a data error.
add("Validity", "Age range in cohort", f"{cohort.AGELAST.min()}-{cohort.AGELAST.max()}", "18-85",
    ok(cohort.AGELAST.between(18, 85).all(), False))  # .all() = true only if every person is in range
# MEPS records everyone older than 85 as "85", so the oldest group is lumped together.
top = (cohort.AGELAST == 85).sum()
add("Validity", "Age top-coded at 85", f"{top} people ({top / n2:.1%})", "note only", "PASS",
    "'85' means 85 or older; do not over-interpret the oldest age band")
# Counts of visits and stays cannot be below zero.
cnt_cols = ["ERTOT24", "IPDIS24", "IPNGTD24", "OBTOTV24", "OPTOTV24", "RXTOT24"]
neg_cnt = int((cohort[cnt_cols] < 0).sum().sum())
add("Validity", "Negative utilization counts", neg_cnt, "= 0", ok(neg_cnt == 0, False))
# Spending cannot be negative either.
neg_cost = int((cohort[["TOTEXP24", "TOTSLF24"]] < 0).sum().sum())
add("Validity", "Negative spending", neg_cost, "= 0", ok(neg_cost == 0, False))
# What a person pays out of pocket is part of total spending, so it cannot exceed it.
# The "+ 1" allows for a one-dollar rounding difference.
oop_gt = (cohort.TOTSLF24 > cohort.TOTEXP24 + 1).mean()
add("Validity", "Out-of-pocket exceeds total spending", f"{oop_gt:.2%} of people", "<1%", ok(oop_gt < 0.01),
    "Out-of-pocket is a component of total, so should not exceed it")
# Nights in hospital with zero hospital stays would be a contradiction.
ip_logic = ((cohort.IPDIS24 == 0) & (cohort.IPNGTD24 > 0)).sum()
add("Validity", "Hospital nights without a hospital stay", int(ip_logic), "= 0", ok(ip_logic == 0))
print(f"Out-of-pocket > total spending: {(cohort.TOTSLF24 > cohort.TOTEXP24 + 1).sum()} people")

# %% [markdown]
# ### 2d. Missing data
# In MEPS, missing values are **negative codes**, not blanks. If left in, they would pull averages
# down and create fake categories. We count them by code and set a handling rule per column.

# %%
# For each analysis column, count how many people have a negative (missing) code, and which code.
# Keep the columns whose role in the dictionary is segment, fairness, outcome or context
# (leave out design columns and the ID, which are never missing).
analysis_cols = dd[dd.role.str.contains("segment|fairness|outcome|context")].column.tolist()
analysis_cols = [c for c in analysis_cols if c not in ("DUPERSID",)]
rows = []
for c in analysis_cols:
    s = cohort[c]                       # this column, for all people in the cohort
    codes = s[s < 0].value_counts()     # how many people have each negative code
    # One row per column: share of people with a missing code, plus counts per code type.
    rows.append(dict(column=c, group=dd.set_index("column").group[c], pct_missing_code=(s < 0).mean() * 100,
                     **{MISSING_CODES.get(k, str(k)): int(v) for k, v in codes.items()}))
miss = pd.DataFrame(rows).fillna(0).sort_values("pct_missing_code", ascending=False)  # worst first
miss = miss[miss.pct_missing_code > 0]   # only show columns that actually have some missing values
# Handling rule per column. Two have a specific note; the rest share the default rule.
rule = {"FOODST24": "Recode to missing; impute most common answer; 'refused' is most of it",
        "COGLIM31": "Recode to missing; impute most common answer"}
miss["handling"] = [rule.get(c, "Recode to missing; impute median/mode (<5% missing)") for c in miss.column]
miss.round(1).to_csv(OUT / "01_readiness" / "readiness_missing_codes.csv", index=False)
worst = miss.iloc[0]   # first row = column with the most missing values
add("Missingness", "Highest share of missing codes in any analysis column",
    f"{worst.column} {worst.pct_missing_code:.1f}%", "<=5% per column", ok(worst.pct_missing_code <= 5),
    "All columns under threshold means simple imputation is defensible")
over5 = miss[miss.pct_missing_code > 5]   # any columns above our 5% limit
add("Missingness", "Columns above 5% missing", ", ".join(over5.column) or "none", "none", ok(over5.empty))
miss.round(1)

# %% [markdown]
# **Adults with `-1` ("inapplicable") on chronic-condition questions.** These questions apply to
# adults, so an adult with `-1` is unexpected. We check who they are before choosing a rule.

# %%
# Find adults with -1 on any adult-only condition question, then look at how old they are.
chronic = ["HIBPDX", "CHOLDX", "CHDDX", "MIDX", "STRKDX", "EMPHDX", "ARTHDX", "CANCERDX"]
odd = cohort[(cohort[chronic] == -1).any(axis=1)]   # .any(axis=1) = true if ANY of the columns is -1
print(f"{len(odd)} adults in cohort with -1 on an adult-only chronic question")
print("Age of these adults:", odd.AGELAST.describe()[["min", "50%", "max"]].to_dict())  # 50% = median
print("Share aged 18-19:", round((odd.AGELAST <= 19).mean(), 3))  # most are probably newly turned 18
add("Missingness", "Adults with 'inapplicable' on adult-only conditions", f"{len(odd)} ({len(odd) / n2:.2%})",
    "<2%", ok(len(odd) / n2 < 0.02), "Treated as unknown; imputed as no diagnosis (most common answer)")

# %% [markdown]
# ### 2e. Outcome definitions and distribution

# %%
# Build the outcome flags we will use to compare profiles. 1 = yes, 0 = no.
w = cohort.PERWT24F.values                          # weights as a plain array, for the helper functions
cohort["any_er"] = (cohort.ERTOT24 > 0).astype(int)  # at least one ER visit
cohort["any_ip"] = (cohort.IPDIS24 > 0).astype(int)  # at least one hospital stay
# High-cost: spending at or above the weighted 90th percentile, i.e. the top 10% of US adults.
p90 = wquantile(cohort.TOTEXP24.values, w, 0.90)
cohort["high_cost"] = (cohort.TOTEXP24 >= p90).astype(int)
out_tbl = pd.DataFrame({
    "outcome": ["Any ER visit", "Any inpatient stay", "High-cost (top 10% of weighted spend)", "Zero spending"],
    # Weighted % = share of US adults. Average of a 0/1 flag = proportion of people with a 1.
    "weighted_pct": [wmean(cohort.any_er, w) * 100, wmean(cohort.any_ip, w) * 100,
                     wmean(cohort.high_cost, w) * 100, wmean(cohort.TOTEXP24 == 0, w) * 100],
    # Unweighted count of real people in the sample: this is what limits how precise subgroup results are.
    "events_in_sample": [cohort.any_er.sum(), cohort.any_ip.sum(), cohort.high_cost.sum(), (cohort.TOTEXP24 == 0).sum()],
}).round(1)
out_tbl.to_csv(OUT / "01_readiness" / "readiness_outcomes.csv", index=False)
add("Outcome", "Outcome columns missing", int(cohort[["TOTEXP24", "ERTOT24", "IPDIS24"]].isna().sum().sum()), "= 0",
    ok(cohort[["TOTEXP24", "ERTOT24", "IPDIS24"]].isna().sum().sum() == 0, False))
# We need enough "events" to compare groups. 500 inpatient stays across the cohort is our minimum.
add("Outcome", "Rarest outcome events (any inpatient stay)", f"{cohort.any_ip.sum():,}",
    ">=500 for subgroup estimates", ok(cohort.any_ip.sum() >= 500, False))
# Share of all dollars spent by the top 10% of spenders: person's spend x their weight, summed, as a share of the total.
share_top10 = (cohort.TOTEXP24 * w)[cohort.TOTEXP24 >= p90].sum() / (cohort.TOTEXP24 * w).sum()
add("Outcome", "Spending concentration: top-10% share of total spend", f"{share_top10:.1%}", "note only", "PASS",
    f"90th percentile = ${p90:,.0f}. Heavy skew: report medians and shares, not only means")
print(f"90th percentile of weighted spending: ${p90:,.0f}")
out_tbl

# %% [markdown]
# ### 2f. Leakage and circularity screen
# **Leakage** means a model input that carries the answer. **Circularity** is our specific risk:
# cost is built from visits and stays, so clustering on visit *volume* and then reporting that
# clusters differ in cost proves nothing.
#
# Two tests: (1) a logical rule, that no outcome column is a clustering input; (2) a numeric screen
# of how strongly each utilization count tracks spending. High correlation is the reason we will
# cluster on the **mix** of care, not the volume.

# %%
# Test 1 (logic): the list of outcome columns, to be kept out of the clustering later.
outcomes = dd[dd.role == "outcome"].column.tolist()
add("Leakage", "Outcome columns used as clustering inputs", "none (by design)", "none", "PASS",
    "Clustering inputs are need, social risk, and care mix. Outcomes are compared afterwards")
# Test 2 (numbers): Spearman correlation between each utilization count and total spending.
# Spearman compares rankings, so it is not thrown off by a few extreme spenders.
# 1.0 = they rise together perfectly, 0 = unrelated. At 0.5 or above we call it "circular".
circ = pd.DataFrame({"spearman_vs_total_spend": {c: cohort[c].corr(cohort.TOTEXP24, method="spearman") for c in cnt_cols}}).round(2)
circ["volume_would_be_circular"] = np.where(circ.spearman_vs_total_spend.abs() >= 0.5, "YES", "no")
circ.to_csv(OUT / "01_readiness" / "readiness_circularity.csv")
n_circ = (circ.volume_would_be_circular == "YES").sum()
add("Leakage", "Utilization counts strongly tied to spend (|rho|>=0.5)", f"{n_circ} of {len(cnt_cols)}", "note only",
    "FLAG" if n_circ else "PASS", "Reason to cluster on care mix (shares), not volume. Re-screen after features are built")
circ

# %% [markdown]
# ### 2g. Representation and bias screen
# Fairness checks need enough people per group. We also check whether **data quality** differs by
# group, since gaps in recording can look like gaps in care.

# %%
# Plain-English names for the numeric codes in the fairness columns.
LABELS = {
    "RACETHX": {1: "Hispanic", 2: "White non-Hispanic", 3: "Black non-Hispanic", 4: "Asian non-Hispanic", 5: "Other/multiple"},
    "INSCOV24": {1: "Any private", 2: "Public only", 3: "Uninsured"},
    "POVCAT24": {1: "Poor", 2: "Near poor", 3: "Low income", 4: "Middle income", 5: "High income"},
    "SEX": {1: "Male", 2: "Female"},
}
# Group exact ages into four bands. Bins (17,39] means "older than 17, up to 39", so 18-39, and so on.
cohort["age_band"] = pd.cut(cohort.AGELAST, [17, 39, 59, 79, 200], labels=["18-39", "40-59", "60-79", "80+"]).astype(str)
# The five lenses we will use for the fairness checks: name on the slide -> column in the data.
fair_dims = {"Race/ethnicity": "RACETHX", "Insurance": "INSCOV24", "Poverty": "POVCAT24", "Sex": "SEX", "Age band": "age_band"}
# For each person: do they have at least one missing code among the columns we might cluster on? (1 = yes)
seg_cols = dd[dd.role.str.contains("segment")].column.tolist()
cohort["any_missing_code"] = (cohort[seg_cols] < 0).any(axis=1).astype(int)

# Build one row per group (for example "Uninsured") showing size, events and data-quality.
rep = []
for dim, col in fair_dims.items():
    for k, g in cohort.groupby(col):   # g = the people in one group
        rep.append(dict(dimension=dim, group=LABELS.get(col, {}).get(k, k), people=len(g),
                        us_adults_millions=g.PERWT24F.sum() / 1e6,
                        pct_of_adults=g.PERWT24F.sum() / cohort.PERWT24F.sum() * 100,
                        er_events=int(g.any_er.sum()), ip_events=int(g.any_ip.sum()),
                        pct_any_missing_code=g.any_missing_code.mean() * 100))
rep = pd.DataFrame(rep)
rep.round(1).to_csv(OUT / "01_readiness" / "readiness_representation.csv", index=False)
# Groups too small to compare reliably: under 300 people or under 30 inpatient stays.
small = rep[(rep.people < 300) | (rep.ip_events < 30)]
add("Bias", "Groups with <300 people or <30 inpatient events", ", ".join(small.group) or "none", "none",
    ok(small.empty), "Wide intervals; report and caveat, do not over-interpret")
# For each lens, the gap between the group with the most and the least missing data. We report the biggest gap.
gap = rep.groupby("dimension").pct_any_missing_code.agg(lambda s: s.max() - s.min()).max()
worst_dim = rep.groupby("dimension").pct_any_missing_code.agg(lambda s: s.max() - s.min()).idxmax()
add("Bias", "Max gap in missing-code rate across groups", f"{gap:.1f} points ({worst_dim})", "<5 points", ok(gap < 5),
    "Differential missingness can mimic group differences")
rep.round(1)

# %% [markdown]
# ### 2h. Gate decision

# %%
# Turn the scoreboard into a table and save it.
gate = pd.DataFrame(checks)
gate.to_csv(OUT / "01_readiness" / "readiness_gate.csv", index=False)
gate

# %%
# Decision rule: any FAIL = NO-GO. Otherwise GO, noting the FLAGS as residual risks.
n_fail = (gate.status == "FAIL").sum()
n_flag = (gate.status == "FLAG").sum()
decision = "NO-GO" if n_fail else ("GO with documented residual risks" if n_flag else "GO")
print("GATE DECISION:", decision)
print(f"{(gate.status == 'PASS').sum()} pass, {n_flag} flag, {n_fail} fail")
gate[gate.status != "PASS"][["area", "check", "result", "status", "note"]]

# %% [markdown]
# ## 3. Feature engineering
# Turn raw survey columns into measures a clinician would recognise. Three groups, matching the
# decisions in `docs/decisions.md`:
# - **Need** (how sick): chronic condition count, functional limitation count, fair/poor physical
#   health, fair/poor mental health.
# - **Social risk**: delayed care because of cost, food stamps, low education.
# - **Care mix** (how people use care): share of contacts that are acute, and a no-contact flag.
#   These are a share and a flag, **not** visit volumes, to limit circularity with cost. Any
#   prescription fill is kept as a *description* of each profile but is not a clustering input,
#   because it tracks spending too closely (see 3d and decision 16 in `docs/decisions.md`).
#
# **Audit-only** columns (race, sex, age band, insurance, poverty) are kept in the table but are
# never used to build the profiles. This keeps the fairness check honest.

# %% [markdown]
# ### 3a. Clean the missing codes
# Rule from the gate: negative codes become "missing", then we fill with the most common answer
# (the median for years of education). We log how many people were filled for each column.

# %%
feat = cohort.copy()   # work on a copy of the analysis cohort so the gate tables above stay untouched

conditions = ["HIBPDX", "CHOLDX", "DIABDX_M18", "CHDDX", "MIDX", "STRKDX", "EMPHDX", "ASTHDX", "ARTHDX", "CANCERDX"]
limitations = ["WLKLIM31", "ACTLIM31", "COGLIM31", "ADLHLP31", "IADLHP31"]
to_clean = conditions + limitations + ["RTHLTH53", "MNHLTH53", "FOODST24", "DLAYCA42", "EDUCYR"]

imputation_log = []
feat["any_imputed"] = 0   # 1 if any value for this person had to be filled in
for col in to_clean:
    bad = feat[col] < 0                             # True where the value is a missing code
    valid = feat.loc[~bad, col]                     # the real answers
    # Education is a number of years, so use the median. Everything else is a category, so use the most common answer.
    fill = valid.median() if col == "EDUCYR" else valid.mode().iloc[0]
    feat.loc[bad, col] = fill
    feat["any_imputed"] |= bad.astype(int)          # remember who had something filled in
    imputation_log.append(dict(column=col, people_filled=int(bad.sum()), pct_filled=bad.mean() * 100, filled_with=fill))
imputation_log = pd.DataFrame(imputation_log).round(2)
imputation_log.to_csv(OUT / "02_features" / "features_imputation_log.csv", index=False)
assert (feat[to_clean] >= 0).all().all()            # safety check: no negative codes remain
print(f"{feat.any_imputed.sum():,} people ({feat.any_imputed.mean():.1%}) had at least one value filled in")
imputation_log

# %% [markdown]
# ### 3b. Build the features
# In MEPS a yes/no answer is coded **1 = yes, 2 = no**, so "yes" is `== 1`. Health status runs from
# 1 (excellent) to 5 (poor), so fair or poor is 4 or 5.

# %%
yes = lambda col: (feat[col] == 1).astype(int)       # helper: turn a 1/2 answer into 1 (yes) / 0 (no)

# --- Need: how sick
feat["n_chronic"] = sum(yes(c) for c in conditions)   # number of the 10 chronic conditions ever diagnosed
feat["n_limit"] = sum(yes(c) for c in limitations)    # number of the 5 functional limitations
feat["poor_phys"] = feat.RTHLTH53.isin([4, 5]).astype(int)   # fair or poor physical health
feat["poor_ment"] = feat.MNHLTH53.isin([4, 5]).astype(int)   # fair or poor mental health

# --- Social risk
feat["delay_care_cost"] = yes("DLAYCA42")             # delayed medical care because of cost
feat["food_stamps"] = yes("FOODST24")                 # household received food stamps
feat["low_educ"] = (feat.EDUCYR < 12).astype(int)     # fewer than 12 years of education

# --- Care mix: split contacts into acute (ER + hospital stays) and routine (office + outpatient visits)
feat["acute_contacts"] = feat.ERTOT24 + feat.IPDIS24
feat["routine_contacts"] = feat.OBTOTV24 + feat.OPTOTV24
total_contacts = feat.acute_contacts + feat.routine_contacts
feat["no_contact"] = (total_contacts == 0).astype(int)        # no ER, stay, office or outpatient visit all year
# Acute share = acute contacts / all contacts. Undefined with no contact, so set to 0 (the no_contact flag covers them).
feat["acute_share"] = (feat.acute_contacts / total_contacts.replace(0, np.nan)).fillna(0)
feat["any_rx"] = (feat.RXTOT24 > 0).astype(int)               # at least one prescription fill
# A plain-language label for describing people later. It is NOT a clustering input.
feat["care_pattern"] = np.select(
    [feat.no_contact == 1, feat.acute_contacts == 0, feat.routine_contacts == 0],
    ["No contact", "Routine only", "Acute only"], "Routine and acute")

# --- "Sick but disengaged" (Q4): high need and no contact with care all year
feat["high_need"] = ((feat.n_chronic >= 2) | (feat.n_limit >= 1) | (feat.poor_phys == 1)).astype(int)
feat["sick_disengaged"] = ((feat.high_need == 1) & (feat.no_contact == 1)).astype(int)
feat["access_barrier"] = ((feat.INSCOV24 == 3) | (feat.delay_care_cost == 1)).astype(int)  # uninsured or cost delay
feat["priority_disengaged"] = ((feat.sick_disengaged == 1) & (feat.access_barrier == 1)).astype(int)

# The nine columns that will feed the clustering. Nothing else goes in.
# any_rx (any prescription fill) is deliberately NOT here: it tracks spending too closely (rho 0.61).
CLUSTER_FEATURES = ["n_chronic", "n_limit", "poor_phys", "poor_ment",
                    "delay_care_cost", "food_stamps", "low_educ",
                    "acute_share", "no_contact"]
DESCRIPTIVE_ONLY = ["any_rx", "care_pattern"]   # shown in profile descriptions, never used to build profiles
AUDIT_ONLY = ["RACETHX", "SEX", "age_band", "INSCOV24", "POVCAT24"]
OUTCOME_COLS = ["TOTEXP24", "TOTSLF24", "ERTOT24", "IPDIS24", "IPNGTD24", "OBTOTV24", "OPTOTV24", "RXTOT24",
                "any_er", "any_ip", "high_cost"]
# Safety checks: clustering inputs must not include outcomes or audit variables, and must be complete.
assert not set(CLUSTER_FEATURES) & set(OUTCOME_COLS), "an outcome is a clustering input"
assert not set(CLUSTER_FEATURES) & set(AUDIT_ONLY), "an audit-only variable is a clustering input"
assert not set(CLUSTER_FEATURES) & set(DESCRIPTIVE_ONLY), "a descriptive-only variable is a clustering input"
assert feat[CLUSTER_FEATURES].notna().all().all(), "missing values in clustering inputs"
assert feat.n_chronic.between(0, 10).all() and feat.acute_share.between(0, 1).all()

# %% [markdown]
# ### 3c. Do the features look right?
# Weighted means (so, for US adults). For flags, the mean is the share of adults with a 1.

# %%
w = feat.PERWT24F.values
summary = pd.DataFrame({
    "feature": CLUSTER_FEATURES + ["any_rx", "high_need", "sick_disengaged", "access_barrier", "priority_disengaged"],
})
summary["weighted_mean"] = [wmean(feat[c], w) for c in summary.feature]
summary["unweighted_people_with_1_or_above_0"] = [int((feat[c] > 0).sum()) for c in summary.feature]
summary.round(3).to_csv(OUT / "02_features" / "features_summary.csv", index=False)
pattern_tbl = (feat.groupby("care_pattern")
               .apply(lambda g: pd.Series({"people": len(g), "pct_of_adults": g.PERWT24F.sum() / w.sum() * 100,
                                           "mean_chronic": wmean(g.n_chronic, g.PERWT24F),
                                           "mean_spend_usd": wmean(g.TOTEXP24, g.PERWT24F)}))
               .round(1))
pattern_tbl.to_csv(OUT / "02_features" / "features_care_pattern.csv")
print(f"Sick but disengaged: {wmean(feat.sick_disengaged, w):.1%} of adults ({feat.sick_disengaged.sum()} people)")
print(f"  of whom with an access barrier (priority): {wmean(feat.priority_disengaged, w):.1%} ({feat.priority_disengaged.sum()} people)")
display(summary.round(3)) if "display" in dir() else print(summary.round(3))
pattern_tbl

# %% [markdown]
# ### 3d. Circularity re-screen on the new features
# The gate flagged that visit *volumes* track spending too closely. Now we check the **care-mix**
# features. Need features also relate to spending (sicker people cost more), which is legitimate and
# is not a circularity problem, so we show them but only judge the care-mix ones.
#
# First run of this screen: acute_share 0.42 (ok), no_contact -0.62 and any_rx +0.61 (both over 0.5).
# Having any care is close to having any spending. Decision 16: drop any_rx from the clustering inputs.
# no_contact stays because the "sick but disengaged" question (Q4) is defined by it. Its link to
# cost is therefore mechanical, and we say so rather than treat low cost as a finding.

# %%
feature_type = {**{c: "Need" for c in ["n_chronic", "n_limit", "poor_phys", "poor_ment"]},
                **{c: "Social risk" for c in ["delay_care_cost", "food_stamps", "low_educ"]},
                **{c: "Care mix" for c in ["acute_share", "no_contact"]}}
# Accepted exceptions: features that exceed the threshold on purpose, with the reason.
KNOWN_EXCEPTIONS = {"no_contact": "kept for Q4; cost link is mechanical"}
circ2 = pd.DataFrame({"type": feature_type,
                      "spearman_vs_total_spend": {c: feat[c].corr(feat.TOTEXP24, method="spearman") for c in CLUSTER_FEATURES}}).round(2)
circ2["verdict"] = np.where(circ2.type != "Care mix", "expected (clinical link)",
                            np.where(circ2.spearman_vs_total_spend.abs() >= 0.5, "CIRCULAR RISK", "ok"))
for c, why in KNOWN_EXCEPTIONS.items():   # relabel accepted exceptions so they are visible, not hidden
    if circ2.loc[c, "verdict"] == "CIRCULAR RISK":
        circ2.loc[c, "verdict"] = "KNOWN EXCEPTION: " + why
circ2.to_csv(OUT / "02_features" / "features_circularity.csv")
circ_risk = (circ2.verdict == "CIRCULAR RISK").sum()
print("Care-mix features at circular risk (unexplained):", int(circ_risk))
assert circ_risk == 0, "a clustering input is circular with cost and is not a documented exception"
circ2

# %% [markdown]
# ### 3e. Export the person-level feature table
# One row per adult: identifiers and survey design, the clustering inputs, audit-only variables,
# outcomes, and the flags. The clustering step reads this table, and so does the dashboard.

# %%
export_cols = (["DUPERSID", "PERWT24F", "VARSTR", "VARPSU", "AGELAST"] + CLUSTER_FEATURES + ["care_pattern"]
               + ["any_rx", "high_need", "sick_disengaged", "access_barrier", "priority_disengaged", "any_imputed"]
               + AUDIT_ONLY + ["REGION24"] + OUTCOME_COLS)
feat[export_cols].to_csv(OUT / "02_features" / "features_person_level.csv", index=False)
print(f"Exported {len(feat):,} adults x {len(export_cols)} columns -> outputs/02_features/features_person_level.csv")

# %% [markdown]
# ## 4. Clustering and validation
# Goal: group adults into a small number of care-pathway profiles that are **stable**, **distinct**
# and **clinically recognisable**. Choices (decisions 18-21 in `docs/decisions.md`):
# - **Scaling:** min-max, so every input runs from 0 to 1. (Z-scoring was unstable: rare flags got huge weight.)
# - **Domain balance:** need, social risk and care mix each get one third of the influence, shared
#   among their inputs. Without this, the seven 0/1 flags take over and the profiles become flag combinations.
# - **Method:** k-means (simple to explain, handles 15,000 people). Ward hierarchical clustering is the cross-check.
# - **Number of profiles:** k = 4 as the main result, k = 5 as a sensitivity check.
# - Clustering is **unweighted** (each person counts once). Weights are used when we count how many US adults
#   have each profile, and as a robustness re-run below.

# %%
from sklearn.cluster import AgglomerativeClustering, KMeans
from sklearn.metrics import (adjusted_rand_score, calinski_harabasz_score, davies_bouldin_score,
                             silhouette_score)
from sklearn.preprocessing import MinMaxScaler

NEED = ["n_chronic", "n_limit", "poor_phys", "poor_ment"]
SOCIAL = ["delay_care_cost", "food_stamps", "low_educ"]
MIX = ["acute_share", "no_contact"]
assert sorted(NEED + SOCIAL + MIX) == sorted(CLUSTER_FEATURES)   # the same 9 inputs decided in section 3

# Step 1: scale every input to run from 0 to 1.
X01 = pd.DataFrame(MinMaxScaler().fit_transform(feat[CLUSTER_FEATURES]), columns=CLUSTER_FEATURES, index=feat.index)
# Step 2: give each domain one third of the influence. K-means measures squared distance, so multiplying a
# column by sqrt(weight) gives it that share. A domain's third is split evenly among its inputs.
domain_scale = {c: np.sqrt((1 / 3) / len(dom)) for dom in (NEED, SOCIAL, MIX) for c in dom}
X = X01 * pd.Series(domain_scale)
print("Share of influence per domain:",
      {n: round(sum(domain_scale[c] ** 2 for c in d), 3) for n, d in [("need", NEED), ("social", SOCIAL), ("mix", MIX)]})

# %% [markdown]
# ### 4a. How many profiles? (k selection)
# For each k we report: **silhouette** (how well each person fits their own profile vs the next nearest,
# 1 is perfect, near 0 is overlapping), **Davies-Bouldin** (lower is better), the **smallest profile's share**,
# and **stability**: re-cluster 50 random resamples of the people and measure how closely the profiles
# match the original (adjusted Rand index; 1.0 = identical, 0 = no better than chance).
#
# **Screen set in advance:** mean stability >= 0.85 and the smallest profile has >= 5% of adults (so fairness
# checks stay possible). This removes k = 6 and above, where profiles shrink to about 4% of adults.
# Silhouette keeps rising with k only because small flag-defined clumps appear, so it is not used alone.
#
# **The screen does not pick one k.** k = 2 to 5 all pass. The choice of k = 4 is a judgment, made on
# clinical grounds and checked against the numbers:
# - k = 2 only separates people with contact from people with none.
# - k = 3 adds a high-need, acute-heavy group.
# - k = 4 adds a social-risk group, which the brief asks us to examine.
# - k = 5 splits that social-risk group again into groups that would likely receive the same action,
#   with a smaller smallest profile (6.5%) and lower stability.
#
# **Stability caveat (important).** With 50 resamples, k = 3 is very stable (every resample reproduces it)
# but k = 4 is not: only about half of the resamples reproduce the same four groups closely, and the others
# find a different four-way split. The per-profile table in 4d shows why: three profiles are solid and the
# fourth, the social-risk profile, is only a loose pattern. We keep k = 4 because the brief asks about social
# risk, but we present the fourth profile as tentative.

# %%
rng = np.random.RandomState(SEED)
B = 50   # number of resamples for stability
k_rows = []
for k in range(2, 9):
    base = KMeans(k, n_init=10, random_state=SEED).fit(X)
    lab = base.labels_
    stab = []
    for b in range(B):
        idx = rng.choice(len(X), len(X), replace=True)                  # resample people with replacement
        kb = KMeans(k, n_init=5, random_state=b).fit(X.values[idx])     # re-cluster the resample
        stab.append(adjusted_rand_score(lab, kb.predict(X.values)))     # does it reproduce the original profiles?
    k_rows.append(dict(k=k, silhouette=silhouette_score(X, lab, sample_size=6000, random_state=SEED),
                       davies_bouldin=davies_bouldin_score(X, lab),
                       smallest_profile_pct=np.bincount(lab).min() / len(lab) * 100,
                       stability_mean=np.mean(stab), stability_worst=np.min(stab),
                       share_resamples_ari_ge_0_9=np.mean(np.array(stab) >= 0.9)))
k_tbl = pd.DataFrame(k_rows).round(3)
k_tbl["meets_rule"] = (k_tbl.stability_mean >= 0.85) & (k_tbl.smallest_profile_pct >= 5)
k_tbl.to_csv(OUT / "04_validation" / "cluster_k_selection.csv", index=False)
K = 4
print("k values passing the stability and size screen:", k_tbl[k_tbl.meets_rule].k.tolist(), "| chosen k (judgment, see above):", K)
k_tbl

# %% [markdown]
# ### 4b. Final model (k = 4) and naming the profiles
# Names come from a rule applied to the data, not from cluster numbers (which are arbitrary and change from
# run to run). If the data ever stops matching the rule, the notebook stops with an error instead of
# attaching the wrong name.

# %%
km = KMeans(K, n_init=10, random_state=SEED).fit(X)
feat["cluster_raw"] = km.labels_
prof = feat.groupby("cluster_raw")[CLUSTER_FEATURES + ["any_er"]].mean()   # unweighted means, only used to name

name_nocontact = prof.no_contact.idxmax()                                    # almost everyone has no contact
name_highneed = prof.drop(index=name_nocontact).poor_phys.idxmax()           # nearly all fair/poor physical health
rest = prof.drop(index=[name_nocontact, name_highneed])
name_social = rest.low_educ.idxmax()                                         # low-education group
name_routine = [c for c in rest.index if c != name_social][0]                # the remaining, largest group
assert prof.no_contact[name_nocontact] > 0.9 and prof.poor_phys[name_highneed] > 0.9, "profiles do not match naming rule"
assert prof.any_er[name_social] > prof.any_er[name_routine], "social-risk profile should have higher ER use than routine"

PROFILE_NAMES = {name_routine: "Established routine users", name_nocontact: "No contact, mostly low need",
                 name_highneed: "High need, acute-heavy", name_social: "Social risk, higher ER use"}
PROFILE_ORDER = ["Established routine users", "No contact, mostly low need", "High need, acute-heavy",
                 "Social risk, higher ER use"]
feat["profile"] = feat.cluster_raw.map(PROFILE_NAMES)
feat["profile_id"] = feat.profile.map({n: i + 1 for i, n in enumerate(PROFILE_ORDER)})
print(feat.profile.value_counts().reindex(PROFILE_ORDER))

# %% [markdown]
# ### 4c. Do the profiles make clinical sense? (face validity)
# Weighted (US adult) averages of each clustering input, plus a few descriptive columns not used to build them.
# A clinician should be able to say "yes, I know those patients".

# %%
rows = []
for name in PROFILE_ORDER:
    g = feat[feat.profile == name]
    r = {"profile_id": PROFILE_ORDER.index(name) + 1, "profile": name, "people": len(g),
         "pct_of_us_adults": g.PERWT24F.sum() / feat.PERWT24F.sum() * 100,
         "us_adults_millions": g.PERWT24F.sum() / 1e6, "mean_age": wmean(g.AGELAST, g.PERWT24F)}
    for c in CLUSTER_FEATURES + ["any_rx", "sick_disengaged"]:
        r[c] = wmean(g[c], g.PERWT24F)
    rows.append(r)
profile_desc = pd.DataFrame(rows)
profile_desc.round(3).to_csv(OUT / "03_profiles" / "profiles_description.csv", index=False)
profile_desc.round(2).set_index("profile").drop(columns="profile_id")

# %% [markdown]
# ### 4d. Validation
# Four checks that the profiles are not an accident of method, weights or imputation:
# 1. **Internal metrics and resampling stability** for the chosen k.
# 2. **Different method:** Ward hierarchical clustering on 5,000 people, compared with k-means on the same people.
# 3. **Weighted re-run:** k-means that counts each person by their survey weight.
# 4. **Imputation check:** re-fit using only people with no filled-in values, then see whether everyone is
#    assigned to the same profiles. (This addresses the gate flag on uneven missing data.)

# %%
lab = feat.cluster_raw.values
val = {}
val["silhouette"] = silhouette_score(X, lab, sample_size=8000, random_state=SEED)
val["davies_bouldin"] = davies_bouldin_score(X, lab)
val["calinski_harabasz"] = calinski_harabasz_score(X, lab)
row = k_tbl[k_tbl.k == K].iloc[0]
val[f"stability_ari_mean_{B}_resamples"] = row.stability_mean
val[f"stability_ari_worst_{B}_resamples"] = row.stability_worst
val[f"share_of_{B}_resamples_with_ari_ge_0_9"] = row.share_resamples_ari_ge_0_9

# 2. Different method on a sample (hierarchical clustering is too heavy for all 15,126 people)
samp = np.random.RandomState(SEED).choice(len(X), 5000, replace=False)
ward = AgglomerativeClustering(n_clusters=K, linkage="ward").fit_predict(X.values[samp])
val["agreement_with_ward_ari"] = adjusted_rand_score(lab[samp], ward)

# 3. Weighted k-means: each person counts in proportion to how many US adults they represent
km_w = KMeans(K, n_init=10, random_state=SEED).fit(X, sample_weight=feat.PERWT24F)
val["agreement_with_weighted_kmeans_ari"] = adjusted_rand_score(lab, km_w.labels_)

# 4. Re-fit on people with no imputed values, then assign everyone using those centres
complete = feat.any_imputed == 0
km_c = KMeans(K, n_init=10, random_state=SEED).fit(X[complete])
val["agreement_complete_cases_ari"] = adjusted_rand_score(lab, km_c.predict(X))
val["n_complete_cases"] = int(complete.sum())

validation = pd.DataFrame({"metric": list(val), "value": [round(float(v), 3) for v in val.values()]})
validation.to_csv(OUT / "04_validation" / "cluster_validation.csv", index=False)
validation

# %% [markdown]
# **Which profiles are stable?** The overall stability score hides that some profiles may be solid while
# one is not. For each profile we re-cluster 50 resamples and ask: how much of this profile's membership
# reappears together in the best-matching new group? (Jaccard overlap: 1 = same people, 0 = none.)
# Common reading: above 0.85 highly stable, 0.75 to 0.85 stable, 0.60 to 0.75 only a pattern, below 0.60 unstable.

# %%
def profile_stability(Xm, labels, k, B=50, seed=SEED):
    """Per-profile stability: average best-match Jaccard overlap across resamples."""
    r = np.random.RandomState(seed + 1)
    res = {c: [] for c in range(k)}
    for b in range(B):
        idx = r.choice(len(Xm), len(Xm), replace=True)
        new = KMeans(k, n_init=5, random_state=b).fit(Xm[idx]).predict(Xm)
        for c in range(k):
            a = labels == c
            res[c].append(max((a & (new == j)).sum() / (a | (new == j)).sum() for j in range(k)))
    return res


ps = profile_stability(X.values, feat.cluster_raw.values, K)
ps_tbl = pd.DataFrame({
    "profile": [PROFILE_NAMES[c] for c in range(K)],
    "mean_overlap_jaccard": [np.mean(ps[c]) for c in range(K)],
    "worst_overlap": [np.min(ps[c]) for c in range(K)],
    "share_resamples_overlap_ge_0_75": [np.mean(np.array(ps[c]) >= 0.75) for c in range(K)],
}).set_index("profile").reindex(PROFILE_ORDER).round(3)
ps_tbl.to_csv(OUT / "04_validation" / "cluster_profile_stability.csv")
ps_tbl

# %% [markdown]
# **Do people with filled-in values land in different profiles?** If the share in each profile differs a
# lot between people with and without imputed values, the imputation could be driving the profiles.

# %%
imp_mix = (pd.crosstab(feat.profile, feat.any_imputed, normalize="columns") * 100).round(1)
imp_mix.columns = ["pct_of_people_with_no_imputation", "pct_of_people_with_imputation"]
imp_mix.reindex(PROFILE_ORDER).to_csv(OUT / "04_validation" / "cluster_imputation_check.csv")
imp_mix.reindex(PROFILE_ORDER)

# %% [markdown]
# **Reading this table.** People with filled-in values are over-represented in the "No contact" and
# "Social risk" profiles. That does not prove the filling drives the profiles. People who skip survey
# questions may also be less engaged with care. The complete-case re-fit above gives a moderate
# agreement, not a near-perfect one, so this is reported as a limitation.

# %% [markdown]
# ### 4e. Sensitivity: five profiles instead of four
# Which of the four profiles splits when we allow five? Rows are the four profiles, columns the five-profile
# groups (numbers are share of that row's people).

# %%
km5 = KMeans(5, n_init=10, random_state=SEED).fit(X)
feat["cluster_k5"] = km5.labels_
k5 = feat.groupby("cluster_k5").agg(people=("DUPERSID", "size"), chronic=("n_chronic", "mean"),
                                    no_contact=("no_contact", "mean"), food_stamps=("food_stamps", "mean"),
                                    low_educ=("low_educ", "mean"), any_er=("any_er", "mean")).round(2)
k5.to_csv(OUT / "04_validation" / "cluster_k5_sensitivity.csv")
split = (pd.crosstab(feat.profile, feat.cluster_k5, normalize="index") * 100).round(1).reindex(PROFILE_ORDER)
print("Five-profile groups (unweighted means):")
print(k5.to_string())
print("\nWhere each four-profile group goes (% of its people):")
split

# %% [markdown]
# ### 4f. Export the scored table
# One row per adult with their profile. The outcome, cost and fairness steps and the dashboard read this.

# %%
scored = feat[export_cols + ["profile_id", "profile"]]
scored.to_csv(OUT / "03_profiles" / "scored_person_level.csv", index=False)
print(f"Exported {len(scored):,} adults -> outputs/03_profiles/scored_person_level.csv")

# %% [markdown]
# ### 4g. A two-dimensional picture for the dashboard
# The profiles are built from nine inputs, which cannot be drawn directly. We squeeze them into two axes
# with principal component analysis (PCA), which finds the two directions that capture the most variation.
# This picture is for **looking at** the profiles. It loses information (see the variance explained), and
# it is not what the clustering used. Axes are flipped where needed so that "more" reads as more.

# %%
from sklearn.decomposition import PCA

pca = PCA(n_components=2, random_state=SEED).fit(X)
Z = pca.transform(X.values)
load = pd.DataFrame(pca.components_.T, index=CLUSTER_FEATURES, columns=["pc1", "pc2"])
# Orientation: higher PC1 = no contact with care; higher PC2 = more health and social need
if load.loc["no_contact", "pc1"] < 0:
    Z[:, 0], load["pc1"] = -Z[:, 0], -load["pc1"]
if load.loc["poor_phys", "pc2"] < 0:
    Z[:, 1], load["pc2"] = -Z[:, 1], -load["pc2"]
pd.DataFrame({"pc1": Z[:, 0], "pc2": Z[:, 1], "profile": feat.profile.values, "weight": feat.PERWT24F.values}
             ).round(4).to_csv(OUT / "03_profiles" / "profiles_pca_coords.csv", index=False)
load.round(3).rename_axis("input").to_csv(OUT / "03_profiles" / "profiles_pca_loadings.csv")
pd.DataFrame({"component": ["pc1", "pc2"], "variance_explained": pca.explained_variance_ratio_}).round(4).to_csv(
    OUT / "03_profiles" / "profiles_pca_variance.csv", index=False)
print("Variance explained by the two axes:", pca.explained_variance_ratio_.round(3), "total", pca.explained_variance_ratio_.sum().round(3))
load.round(2)

# %% [markdown]
# ## 5. Links to outcomes and cost (Q1-Q4)
# For each profile: how many US adults, what they cost, how much of total spending they account for,
# and how they use acute care. Outcomes were **not** used to build the profiles (except no-contact,
# a documented exception), so differences here are real comparisons.
#
# **Uncertainty.** MEPS is a clustered survey, so we use the survey's design variables (strata and
# primary sampling units) to get confidence intervals. Method: Taylor linearisation of a ratio estimator,
# the standard approach for survey data. Every estimate below is a ratio: a weighted total divided by
# another weighted total (for example, total spending of the group divided by the group's weighted headcount).

# %%
from scipy import stats


def ratio_ci(a, b, df=feat, level=0.95):
    """Survey-weighted ratio  sum(w*a) / sum(w*b)  with a 95% design-based confidence interval.
    a, b: arrays (one value per person). Examples:
      mean of y in group g        -> a = y * in_g,         b = in_g
      share of adults in group g  -> a = in_g,             b = 1
      share of total spending     -> a = spend * in_g,     b = spend
    """
    w = df.PERWT24F.values
    a, b = np.asarray(a, float), np.asarray(b, float)
    denom = (w * b).sum()
    if denom == 0:
        return np.nan, np.nan, np.nan
    r = (w * a).sum() / denom
    z = w * (a - r * b) / denom                       # each person's contribution to the uncertainty
    tab = pd.DataFrame({"s": df.VARSTR.values, "p": df.VARPSU.values, "z": z}).groupby(["s", "p"]).z.sum().reset_index()
    var = 0.0
    for _, g in tab.groupby("s"):                     # within each stratum, how much do the PSU totals vary?
        n = len(g)
        if n > 1:
            var += n / (n - 1) * ((g.z - g.z.mean()) ** 2).sum()
    dof = len(tab) - tab.s.nunique()                  # degrees of freedom = PSUs minus strata
    t = stats.t.ppf(1 - (1 - level) / 2, dof)
    se = np.sqrt(var)
    return r, r - t * se, r + t * se


# Quick check of the helper against the naive calculation (design-based should be a bit wider):
r, lo, hi = ratio_ci(feat.TOTEXP24, np.ones(len(feat)))
print(f"All adults, mean annual spending: ${r:,.0f}  (95% CI ${lo:,.0f} to ${hi:,.0f})")

# %%
# One row per profile and metric. "All adults" is the comparison row.
groups = {"All adults": np.ones(len(feat))}
groups.update({n: (feat.profile == n).values.astype(float) for n in PROFILE_ORDER})
y = feat.TOTEXP24.values.astype(float)
metric_defs = {   # name: (numerator column or None, denominator kind, scale, unit)
    "pct_of_adults":            (lambda I: I, lambda I: np.ones(len(I)), 100, "%"),
    "mean_spend_usd":           (lambda I: y * I, lambda I: I, 1, "$"),
    "share_of_total_spend_pct": (lambda I: y * I, lambda I: y, 100, "%"),
    "pct_any_er":               (lambda I: feat.any_er.values * I, lambda I: I, 100, "%"),
    "pct_any_inpatient":        (lambda I: feat.any_ip.values * I, lambda I: I, 100, "%"),
    "pct_high_cost":            (lambda I: feat.high_cost.values * I, lambda I: I, 100, "%"),
    "pct_zero_spend":           (lambda I: (y == 0).astype(float) * I, lambda I: I, 100, "%"),
    # Where do the high-cost adults (top 10% of spend) sit? Shares add to 100% across profiles.
    "share_of_high_cost_adults_pct": (lambda I: feat.high_cost.values * I, lambda I: feat.high_cost.values, 100, "%"),
    "mean_out_of_pocket_usd":   (lambda I: feat.TOTSLF24.values * I, lambda I: I, 1, "$"),
    "out_of_pocket_share_of_spend_pct": (lambda I: feat.TOTSLF24.values * I, lambda I: y * I, 100, "%"),
    "mean_er_visits":           (lambda I: feat.ERTOT24.values * I, lambda I: I, 1, "visits"),
    "mean_office_visits":       (lambda I: feat.OBTOTV24.values * I, lambda I: I, 1, "visits"),
    "mean_rx_fills":            (lambda I: feat.RXTOT24.values * I, lambda I: I, 1, "fills"),
}
out_rows = []
for gname, I in groups.items():
    for m, (num, den, scale, unit) in metric_defs.items():
        est, lo, hi = ratio_ci(num(I), den(I))
        out_rows.append(dict(profile=gname, metric=m, estimate=est * scale, ci_low=lo * scale, ci_high=hi * scale, unit=unit))
# Median spending: weighted point estimate only (a confidence interval for a median needs resampling; not shown)
for gname, I in groups.items():
    m_ = I == 1
    out_rows.append(dict(profile=gname, metric="median_spend_usd", estimate=wquantile(y[m_], feat.PERWT24F.values[m_], 0.5),
                         ci_low=np.nan, ci_high=np.nan, unit="$"))
outcomes_long = pd.DataFrame(out_rows)
# A percentage cannot be below 0 or above 100. The simple confidence-interval formula can overshoot for small
# groups, so cut the interval at those limits.
is_pct = outcomes_long.unit == "%"
outcomes_long.loc[is_pct, ["ci_low", "ci_high"]] = outcomes_long.loc[is_pct, ["ci_low", "ci_high"]].clip(0, 100)
outcomes_long.round(2).to_csv(OUT / "05_outcomes" / "outcomes_by_profile.csv", index=False)

# Checks: shares must add up to 100%
chk = outcomes_long[outcomes_long.profile != "All adults"].groupby("metric").estimate.sum()
assert abs(chk["pct_of_adults"] - 100) < 1e-6 and abs(chk["share_of_total_spend_pct"] - 100) < 1e-6

# A readable view: estimate (95% CI)
def fmt(r):
    if pd.isna(r.ci_low):
        return f"{r.estimate:,.0f}"
    d = 0 if r.unit == "$" else (2 if r.unit in ("visits", "fills") else 1)
    return f"{r.estimate:,.{d}f} ({r.ci_low:,.{d}f} to {r.ci_high:,.{d}f})"
outcomes_long["shown"] = outcomes_long.apply(fmt, axis=1)
view = outcomes_long.pivot(index="metric", columns="profile", values="shown")[["All adults"] + PROFILE_ORDER]
view

# %% [markdown]
# ### 5a. Where does the spending sit? (Q3)
# Compare each profile's share of adults with its share of total spending. A ratio above 1 means the
# profile costs more than its size suggests. We also show where the high-cost adults sit: if they are
# spread across profiles, targeting one profile will miss many of them.

# %%
ob = outcomes_long.pivot(index="profile", columns="metric", values="estimate").reindex(PROFILE_ORDER)
spend_view = pd.DataFrame({"pct_of_adults": ob.pct_of_adults, "share_of_total_spend_pct": ob.share_of_total_spend_pct,
                           "share_of_high_cost_adults_pct": ob.share_of_high_cost_adults_pct})
spend_view["spend_to_population_ratio"] = spend_view.share_of_total_spend_pct / spend_view.pct_of_adults
# Lift: how many times more high-cost adults per head than the average adult (1.0 = no better than random)
spend_view["high_cost_lift"] = spend_view.share_of_high_cost_adults_pct / spend_view.pct_of_adults
spend_view.round(2).to_csv(OUT / "05_outcomes" / "spend_concentration.csv")
spend_view.round(2)

# %% [markdown]
# ### 5b. Sick but disengaged (Q4)
# High need (2+ chronic conditions, or any limitation, or fair/poor physical health) and no contact with
# care all year. The priority subset also faces an access barrier (uninsured or delayed care for cost).
# This is a small group, so its intervals are wide.
#
# **What the words mean.** *Sick* comes from survey answers (conditions a doctor has told the person about,
# limitations, self-rated health), so it is a broad definition. *No contact* means zero office, outpatient, ER or
# hospital visits during 2024; it does not mean "came once and did not return". Prescription fills do not count as
# contact, so some of these adults still fill prescriptions. The comparison group is sick adults who did have contact.

# %%
q4_rows = []
sd, pr = feat.sick_disengaged.values.astype(float), feat.priority_disengaged.values.astype(float)
for label, I in [("Sick but disengaged", sd), ("Priority (plus access barrier)", pr)]:
    est, lo, hi = ratio_ci(I, np.ones(len(feat)))
    q4_rows.append(dict(group=label, measure="pct_of_adults", estimate=est * 100, ci_low=lo * 100, ci_high=hi * 100,
                        people_in_sample=int(I.sum()), us_adults_millions=(feat.PERWT24F.values * I).sum() / 1e6))
# Context for the dashboard chart: how many adults count as "sick" at all (high need), and the comparison group,
# sick adults who DID have contact with care. Without a comparison, "34% fill a prescription" has no meaning.
hn_ind = feat.high_need.values.astype(float)
hc_ind = hn_ind * (1 - sd)                  # high need WITH at least one contact
for label, I in [("High need (any contact)", hn_ind), ("High need, with contact", hc_ind)]:
    est, lo, hi = ratio_ci(I, np.ones(len(feat)))
    q4_rows.append(dict(group=label, measure="pct_of_adults", estimate=est * 100, ci_low=lo * 100, ci_high=hi * 100,
                        people_in_sample=int(I.sum()), us_adults_millions=(feat.PERWT24F.values * I).sum() / 1e6))
# Who are they? Share with each characteristic, within the sick-but-disengaged group and within the comparison group
q4_traits = [("uninsured", (feat.INSCOV24 == 3)), ("delayed care for cost", (feat.delay_care_cost == 1)),
             ("fair/poor physical health", (feat.poor_phys == 1)), ("2+ chronic conditions", (feat.n_chronic >= 2)),
             ("any prescription fill", (feat.any_rx == 1)), ("income below low-income band", feat.POVCAT24.isin([1, 2, 3]))]
for grp, I in [("Sick but disengaged", sd), ("High need, with contact", hc_ind)]:
    for lab_, col in q4_traits:
        est, lo, hi = ratio_ci(col.values.astype(float) * I, I)
        q4_rows.append(dict(group=grp, measure=f"pct_{lab_}", estimate=est * 100, ci_low=lo * 100, ci_high=hi * 100,
                            people_in_sample=int(I.sum()), us_adults_millions=np.nan))
# Which profile are the sick-but-disengaged in? (They are defined by "no contact", so almost all sit in the No-contact profile.)
in_nc = feat.profile.eq("No contact, mostly low need").values.astype(float)
est, lo, hi = ratio_ci(in_nc * sd, sd)
q4_rows.append(dict(group="Sick but disengaged", measure="pct_in_no_contact_profile", estimate=est * 100, ci_low=lo * 100,
                    ci_high=hi * 100, people_in_sample=int(sd.sum()), us_adults_millions=np.nan))
q4 = pd.DataFrame(q4_rows)
q4.round(2).to_csv(OUT / "05_outcomes" / "q4_sick_disengaged.csv", index=False)
q4.round(2)

# %% [markdown]
# ## 6. Fairness and bias checks (Q5)
# Race/ethnicity, insurance, poverty, sex and age band were **not** used to build the profiles. We now ask:
# 1. **Who ends up where?** Does each group's mix of profiles differ from the overall mix?
# 2. **Same profile, same experience?** Within a profile, do ER use or spending differ for a group compared
#    with everyone else in that profile?
# 3. **Unmet need.** Among adults with high need, what share had no contact with care, by group?
#
# **What counts as a gap worth flagging (set before looking, change here if you disagree):**
# - Statistical: the **99%** confidence interval excludes "no difference". We use 99%, not 95%, because
#   we run many comparisons and about 1 in 100 would otherwise look like a gap by chance.
# - Practical: the gap is large enough to matter: **5 percentage points** for shares and ER use, **20% of the
#   profile's average** for spending.
# - Thin data: groups with **fewer than 100 people** in a comparison are marked "too thin" and not judged.
#
# **How to read a flag.** A flag means "look closer", not "discrimination". Some gaps are expected
# (older adults are more often in the high-need profile). Gaps that matter most for equity are the
# within-profile ER and unmet-need gaps by insurance, income and race.
# The No-contact profile is left out of ER and spending comparisons because those are zero by definition.

# %%
LEVEL = 0.99
MIN_N = 100
GAP_PP = 5.0          # percentage points
GAP_SPEND_REL = 0.20  # fraction of the profile's mean spend


def diff_ci(a1, b1, a2, b2, df=feat, level=LEVEL):
    """Difference between two survey-weighted ratios (group 1 minus group 2) with a design-based interval.
    Both groups come from the same survey clusters, so we combine their contributions before measuring variability."""
    w = df.PERWT24F.values
    d1, d2 = (w * b1).sum(), (w * b2).sum()
    if d1 == 0 or d2 == 0:
        return np.nan, np.nan, np.nan, np.nan, np.nan
    r1, r2 = (w * a1).sum() / d1, (w * a2).sum() / d2
    z = w * (a1 - r1 * b1) / d1 - w * (a2 - r2 * b2) / d2
    tab = pd.DataFrame({"s": df.VARSTR.values, "p": df.VARPSU.values, "z": z}).groupby(["s", "p"]).z.sum().reset_index()
    var = sum(len(g) / (len(g) - 1) * ((g.z - g.z.mean()) ** 2).sum() for _, g in tab.groupby("s") if len(g) > 1)
    t = stats.t.ppf(1 - (1 - level) / 2, len(tab) - tab.s.nunique())
    se = np.sqrt(var)
    return r1 - r2, r1 - r2 - t * se, r1 - r2 + t * se, r1, r2


# Every group we audit: (dimension name, group label, 0/1 membership array)
audit_groups = []
for dim, col in fair_dims.items():
    for k in sorted(feat[col].unique()):
        label = LABELS.get(col, {}).get(k, k)
        audit_groups.append((dim, label, (feat[col] == k).values.astype(float)))
prof_ind = {n: (feat.profile == n).values.astype(float) for n in PROFILE_ORDER}
ones = np.ones(len(feat))

# %% [markdown]
# ### 6a. Who ends up in which profile?

# %%
mix_rows = []
overall = {n: ratio_ci(prof_ind[n], ones)[0] * 100 for n in PROFILE_ORDER}   # overall share of adults per profile
for dim, label, g in audit_groups:
    n_people = int(g.sum())
    for n in PROFILE_ORDER:
        est, lo, hi = ratio_ci(prof_ind[n] * g, g, level=LEVEL)
        est, lo, hi = est * 100, max(lo * 100, 0), min(hi * 100, 100)
        gap = est - overall[n]
        sig = (overall[n] < lo) or (overall[n] > hi)       # interval excludes the overall share
        flag = "too thin" if n_people < MIN_N else (
            ("over-represented" if gap > 0 else "under-represented") if (sig and abs(gap) >= GAP_PP) else "")
        mix_rows.append(dict(dimension=dim, group=label, people=n_people, profile=n, pct_of_group=est, ci_low=lo, ci_high=hi,
                             overall_pct=overall[n], gap_pp=gap, flag=flag))
fair_mix = pd.DataFrame(mix_rows)
fair_mix.round(2).to_csv(OUT / "06_fairness" / "fairness_profile_mix.csv", index=False)
print(f"Profile-mix comparisons: {len(fair_mix)}; flagged: {(fair_mix.flag.isin(['over-represented','under-represented'])).sum()}")
fair_mix[fair_mix.flag.isin(["over-represented", "under-represented"])].round(1)[
    ["dimension", "group", "profile", "pct_of_group", "overall_pct", "gap_pp", "flag"]]

# %% [markdown]
# ### 6b. Same profile, same experience? (within-profile gaps)
# For each group and profile: the group's ER rate (and mean spend) compared with everyone else **in that profile**.

# %%
within = []
for dim, label, g in audit_groups:
    for n in PROFILE_ORDER:
        if n == "No contact, mostly low need":
            continue                                       # ER and spending are zero or near zero by definition
        P = prof_ind[n]
        in_g, in_rest = g * P, (1 - g) * P
        n_cell = int(in_g.sum())
        for outcome, vec, unit in [("any_er", feat.any_er.values.astype(float), "pct"), ("mean_spend", y, "usd")]:
            d, lo, hi, r1, r2 = diff_ci(vec * in_g, in_g, vec * in_rest, in_rest)
            scale = 100 if unit == "pct" else 1
            profile_mean = (feat.PERWT24F.values * vec * P).sum() / (feat.PERWT24F.values * P).sum()
            big = abs(d * scale) >= GAP_PP if unit == "pct" else abs(d) >= GAP_SPEND_REL * profile_mean
            sig = (lo > 0) or (hi < 0)
            flag = "too thin" if n_cell < MIN_N else (("higher" if d > 0 else "lower") if (sig and big) else "")
            within.append(dict(dimension=dim, group=label, profile=n, people_in_cell=n_cell, outcome=outcome,
                               group_value=r1 * scale, rest_of_profile=r2 * scale, difference=d * scale,
                               ci_low=lo * scale, ci_high=hi * scale, flag=flag))
fair_within = pd.DataFrame(within)
fair_within.round(2).to_csv(OUT / "06_fairness" / "fairness_within_profile.csv", index=False)
n_tests = int((fair_within.flag != "too thin").sum())
n_flag = int(fair_within.flag.isin(["higher", "lower"]).sum())
print(f"Within-profile comparisons judged: {n_tests}; flagged: {n_flag}; expected by chance alone at 99%: about {0.01 * n_tests:.0f}")
print(f"Too thin to judge: {(fair_within.flag == 'too thin').sum()}")
fair_within[fair_within.flag.isin(["higher", "lower"])].round(1)[
    ["dimension", "group", "profile", "people_in_cell", "outcome", "group_value", "rest_of_profile", "difference", "flag"]]

# %% [markdown]
# ### 6c. Unmet need: high-need adults with no contact with care

# %%
hn = feat.high_need.values.astype(float)
nc = feat.no_contact.values.astype(float)
unmet = []
for dim, label, g in audit_groups:
    in_g, in_rest = g * hn, (1 - g) * hn
    n_cell = int(in_g.sum())
    d, lo, hi, r1, r2 = diff_ci(nc * in_g, in_g, nc * in_rest, in_rest)
    flag = "too thin" if n_cell < MIN_N else (("higher" if d > 0 else "lower") if ((lo > 0) or (hi < 0)) and abs(d * 100) >= GAP_PP else "")
    unmet.append(dict(dimension=dim, group=label, high_need_people=n_cell, pct_no_contact=r1 * 100,
                      rest_of_high_need_pct=r2 * 100, difference_pp=d * 100, ci_low=lo * 100, ci_high=hi * 100, flag=flag))
fair_unmet = pd.DataFrame(unmet)
fair_unmet.round(2).to_csv(OUT / "06_fairness" / "fairness_unmet_need.csv", index=False)
fair_unmet.round(1)

# %% [markdown]
# ### 6d. Is the race gap in unmet need just insurance, age and income? (adjusted check)
# The gaps above are **unadjusted**. Hispanic and Black adults are, on average, younger and less often
# privately insured, so part of the gap could come from that. To check, we fit one model on high-need adults:
# the chance of **no contact with care**, using race/ethnicity, age band, insurance, income and sex together.
# If a race gap shrinks toward 1 after adjustment, the other factors explain it. If it stays, they do not.
#
# Method (plain version): weighted logistic regression, with confidence intervals that account for survey
# clustering (grouped by sampling unit). Results are **odds ratios**: 1.0 = no difference from the reference
# group, 2.0 = twice the odds of having no contact. Reference groups: White non-Hispanic, any private
# insurance, high income, female, age 40-59.
#
# Limit: this is the ordinary robust-variance approximation to the survey design (it ignores stratification,
# which makes it slightly conservative). It shows association, not cause.

# %%
import statsmodels.formula.api as smf
import statsmodels.api as sm

hn_df = feat[feat.high_need == 1].copy()
hn_df["race_lbl"] = hn_df.RACETHX.map(LABELS["RACETHX"])
hn_df["ins_lbl"] = hn_df.INSCOV24.map(LABELS["INSCOV24"])
hn_df["pov_lbl"] = hn_df.POVCAT24.map(LABELS["POVCAT24"])
hn_df["sex_lbl"] = hn_df.SEX.map(LABELS["SEX"])
hn_df["psu_id"] = hn_df.VARSTR.astype(str) + "_" + hn_df.VARPSU.astype(str)   # one id per sampling unit
codes = pd.factorize(hn_df.psu_id)[0]


def fit(formula):
    """Weighted logistic regression with standard errors clustered by sampling unit."""
    m = smf.glm(formula, data=hn_df, family=sm.families.Binomial(), freq_weights=hn_df.PERWT24F)
    with warnings.catch_warnings():
        # statsmodels warns that clustered errors are "not fully supported" with weights. We therefore
        # cross-check the intervals with a survey bootstrap below.
        warnings.simplefilter("ignore")
        return m.fit(cov_type="cluster", cov_kwds={"groups": codes})


REF = {"race": "White non-Hispanic", "ins": "Any private", "pov": "High income", "sex": "Female", "age": "40-59"}
f_race = f"no_contact ~ C(race_lbl, Treatment('{REF['race']}'))"
f_full = (f_race + f" + C(age_band, Treatment('{REF['age']}')) + C(ins_lbl, Treatment('{REF['ins']}'))"
          f" + C(pov_lbl, Treatment('{REF['pov']}')) + C(sex_lbl, Treatment('{REF['sex']}'))")
m_unadj, m_adj = fit(f_race), fit(f_full)


def or_table(model, label):
    ci = model.conf_int(alpha=0.01)                     # 99% interval, same level as the rest of the fairness checks
    t = pd.DataFrame({"odds_ratio": np.exp(model.params), "ci_low": np.exp(ci[0]), "ci_high": np.exp(ci[1]),
                      "p_value": model.pvalues})
    t = t.drop(index="Intercept")
    t.index = [i.split("[T.")[0].replace("C(", "").split(",")[0] + ": " + i.split("[T.")[1].rstrip("]") for i in t.index]
    t.insert(0, "model", label)
    return t


or_all = pd.concat([or_table(m_unadj, "Race only (unadjusted)"), or_table(m_adj, "Adjusted: race + age + insurance + income + sex")])
or_all.index.name = "term"
or_all.round(3).to_csv(OUT / "06_fairness" / "fairness_adjusted_unmet_need.csv")

# Same thing in percentages: share with no contact for each race group if every high-need adult had the SAME
# age, insurance, income and sex mix (the average mix of all high-need adults). This is "standardisation".
std = []
for lvl in LABELS["RACETHX"].values():
    d = hn_df.copy()
    d["race_lbl"] = lvl
    p_adj = np.average(m_adj.predict(d), weights=hn_df.PERWT24F)
    g = hn_df[hn_df.race_lbl == lvl]
    std.append(dict(race=lvl, high_need_people=len(g), observed_pct_no_contact=np.average(g.no_contact, weights=g.PERWT24F) * 100,
                    adjusted_pct_no_contact=p_adj * 100))
std = pd.DataFrame(std)
std.round(1).to_csv(OUT / "06_fairness" / "fairness_adjusted_race_standardised.csv", index=False)
print("Odds ratios for the race terms, unadjusted vs adjusted (99% intervals):")
race_terms = or_all[or_all.index.str.startswith("race_lbl")]
race_terms.round(2)

# %%
std.round(1)

# %%
other_terms = or_all[(or_all.model.str.startswith("Adjusted")) & (~or_all.index.str.startswith("race_lbl"))]
other_terms.round(2)

# %% [markdown]
# **Cross-check of the intervals.** statsmodels warns that clustered standard errors are "not fully supported"
# together with survey weights. So we check the race odds ratios against a survey bootstrap: resample whole
# sampling units within each stratum 300 times, refit, and take the 0.5th and 99.5th percentiles.

# %%
def fit_plain(df):
    return smf.glm(f_full, data=df, family=sm.families.Binomial(), freq_weights=df.PERWT24F).fit()


base_fit = fit_plain(hn_df)
race_cols = [t for t in base_fit.params.index if t.startswith("C(race_lbl")]
strata_units = {s_: [g for _, g in sub.groupby("VARPSU")] for s_, sub in hn_df.groupby("VARSTR")}
rb = np.random.RandomState(SEED)
boot = []
for _ in range(300):
    parts = []
    for units in strata_units.values():
        pick = rb.choice(len(units), len(units), replace=True)   # resample sampling units within the stratum
        parts.extend(units[i] for i in pick)
    try:
        boot.append(fit_plain(pd.concat(parts, ignore_index=True)).params[race_cols])
    except Exception:
        continue
boot = pd.DataFrame(boot)
adj_race = or_all[(or_all.model.str.startswith("Adjusted")) & or_all.index.str.startswith("race_lbl")]
chk_rows = []
for t in race_cols:
    name = "race_lbl: " + t.split("[T.")[1].rstrip("]")
    lo, hi = np.exp(boot[t].quantile([0.005, 0.995]))
    chk_rows.append(dict(term=name, odds_ratio=np.exp(base_fit.params[t]), bootstrap_ci_low=lo, bootstrap_ci_high=hi,
                         reported_ci_low=adj_race.loc[name, "ci_low"], reported_ci_high=adj_race.loc[name, "ci_high"],
                         same_conclusion=((lo > 1) or (hi < 1)) == ((adj_race.loc[name, "ci_low"] > 1) or (adj_race.loc[name, "ci_high"] < 1))))
boot_chk = pd.DataFrame(chk_rows).round(2)
boot_chk.to_csv(OUT / "06_fairness" / "fairness_adjusted_bootstrap_check.csv", index=False)
print(f"{len(boot)} bootstrap fits; all conclusions agree: {bool(boot_chk.same_conclusion.all())}")
boot_chk

# %% [markdown]
# ### 6e. Observed vs adjusted unmet need for every group (for the fairness slide; not shown in the dashboard)
# For each group (race, insurance, income, sex, age) we show two numbers for high-need adults:
# - **Observed:** the share with no contact with care, as in the data.
# - **Adjusted:** the share we would expect if every high-need adult had the same mix of the *other* factors
#   (the average mix of all high-need adults). This is "standardisation": take the model from 6d, set one factor to a
#   given group for everybody, predict, and average. It answers "is this gap explained by the other factors?" in the
#   same units as the observed number.
#
# Intervals: observed uses the survey-design method (99%); adjusted uses the survey bootstrap (300 resamples of sampling
# units within strata, 99% percentile interval). A group is marked "above" or "below" only when its interval excludes the
# overall high-need average **and** it differs from it by at least 5 points. Groups with under 100 high-need people are "too thin".

# %%
factor_col = {"Race/ethnicity": "race_lbl", "Insurance": "ins_lbl", "Poverty": "pov_lbl", "Sex": "sex_lbl", "Age band": "age_band"}


def adjusted_levels(model, df):
    """Adjusted share with no contact for every group: set one factor to a level for everybody, predict, average (weighted)."""
    out = {}
    for dim_, label_, _ in audit_groups:
        d_ = df.copy()
        d_[factor_col[dim_]] = label_
        out[(dim_, label_)] = np.average(model.predict(d_), weights=df.PERWT24F) * 100
    return pd.Series(out)


adj_point = adjusted_levels(base_fit, hn_df)
rb2 = np.random.RandomState(SEED + 7)
draws = []
for _ in range(300):
    parts = []
    for units in strata_units.values():
        pick = rb2.choice(len(units), len(units), replace=True)
        parts.extend(units[i] for i in pick)
    bs = pd.concat(parts, ignore_index=True)
    try:
        draws.append(adjusted_levels(fit_plain(bs), bs))
    except Exception:
        continue
draws = pd.DataFrame(draws)
adj_lo, adj_hi = draws.quantile(0.005), draws.quantile(0.995)

overall_obs, _, _ = ratio_ci(nc * hn, hn)
rows = []
for dim_, label_, g_ in audit_groups:
    est, lo, hi = ratio_ci(nc * g_ * hn, g_ * hn, level=0.99)
    n_hn = int((g_ * hn).sum())
    key = (dim_, label_)
    row = dict(dimension=dim_, group=label_, high_need_people=n_hn, overall_pct=overall_obs * 100,
               observed_pct=est * 100, obs_lo=max(lo, 0) * 100, obs_hi=min(hi, 1) * 100,
               adjusted_pct=adj_point[key], adj_lo=adj_lo[key], adj_hi=adj_hi[key])
    for tag, e, l, h in [("obs", row["observed_pct"], row["obs_lo"], row["obs_hi"]), ("adj", row["adjusted_pct"], row["adj_lo"], row["adj_hi"])]:
        ov = row["overall_pct"]
        row[f"{tag}_flag"] = ("too thin" if n_hn < MIN_N else
                              "above" if (l > ov and e - ov >= GAP_PP) else
                              "below" if (h < ov and ov - e >= GAP_PP) else "")
    rows.append(row)
unmet_adj = pd.DataFrame(rows)
unmet_adj.round(2).to_csv(OUT / "06_fairness" / "fairness_unmet_observed_vs_adjusted.csv", index=False)

# Cross-check: for race this must match the standardised table from 6d
chk_ = unmet_adj[unmet_adj.dimension == "Race/ethnicity"].set_index("group").adjusted_pct
assert (chk_ - std.set_index("race").adjusted_pct_no_contact.reindex(chk_.index)).abs().max() < 0.1, "adjusted percentages differ from 6d"
print(f"{len(draws)} bootstrap fits; overall high-need adults with no contact: {overall_obs * 100:.1f}%")
unmet_adj.round(1)[["dimension", "group", "high_need_people", "observed_pct", "obs_lo", "obs_hi", "adjusted_pct", "adj_lo", "adj_hi", "obs_flag", "adj_flag"]]

# %% [markdown]
# ## 7. Decision playbook (Q7)
# For each profile: **who acts, what changes, when, which KPI tracks it, and how we would test it.**
# The *baseline* numbers are computed from this analysis (MEPS 2024). The *actions* are proposals drawn
# from the findings, not results. MEPS tells us who and how many, not what works, so each action comes with a
# test design. **Targets are left for the clinical and operations owners to set.**
#
# The wording of actions is written here and can be edited directly in the table below.

# %%
def ob(metric, prof):
    """Look up an estimate (and interval) from the outcomes table."""
    r = outcomes_long[(outcomes_long.profile == prof) & (outcomes_long.metric == metric)].iloc[0]
    return r.estimate, r.ci_low, r.ci_high


def show(metric, prof, unit="%", d=1):
    e, lo, hi = ob(metric, prof)
    if unit == "$":
        return f"${e:,.0f} (${lo:,.0f} to ${hi:,.0f})"
    return f"{e:.{d}f}% ({lo:.{d}f} to {hi:.{d}f})"


def prof_share(mask, prof):
    """Share of a profile's adults with some characteristic, with 95% interval."""
    I = prof_ind[prof]
    e, lo, hi = ratio_ci(mask.astype(float) * I, I)
    return f"{e * 100:.1f}% ({max(lo, 0) * 100:.1f} to {hi * 100:.1f})"


R, NC, HN, SR = PROFILE_ORDER
sd_in_nc = prof_share(feat.sick_disengaged.values == 1, NC)
hn_in_nc_pct = ratio_ci((feat.high_need.values == 1).astype(float) * prof_ind[NC], prof_ind[NC])[0] * 100   # plain-text figure for the playbook
sd_all, sd_lo, sd_hi = ratio_ci(feat.sick_disengaged.values.astype(float), np.ones(len(feat)))
unins_row = fair_unmet[(fair_unmet.dimension == "Insurance") & (fair_unmet.group == "Uninsured")].iloc[0]
black_or = or_all[(or_all.model.str.startswith("Adjusted")) & (or_all.index == "race_lbl: Black non-Hispanic")].iloc[0]
hisp_or = or_all[(or_all.model.str.startswith("Adjusted")) & (or_all.index == "race_lbl: Hispanic")].iloc[0]
hc_share_routine = show("share_of_high_cost_adults_pct", R)
hc_share_highneed = show("share_of_high_cost_adults_pct", HN)

playbook = pd.DataFrame([
    dict(profile=R, share_of_adults=show("pct_of_adults", R),
         headline="Build an early-warning list: flag routine users whose health is getting worse (a recent ER visit or a new chronic condition).",
         who_they_are=f"Adults who use regular care (office visits, prescriptions) and are mostly stable. {ob('pct_any_er', R)[0]:.0f}% had an ER visit.",
         action="Keep care as it is; no new program for the whole group. Build an early-warning list that flags people whose health is "
                "getting worse (a recent ER visit or a new chronic condition), so a care team can step in before they become high-cost.",
         starting_point=f"{ob('share_of_high_cost_adults_pct', R)[0]:.0f}% of the costliest adults are in this group. A program aimed only at "
                        f"the high-need group would reach just {ob('share_of_high_cost_adults_pct', HN)[0]:.0f}% of them.",
         who_acts="Analytics and care management; market access for program targeting",
         what_changes="No blanket program. Add a within-profile rising-risk watch (for example a recent ER visit or a new "
                      "chronic condition) so the high-cost adults who sit in this large group are reached early.",
         when="Design in months 0-3; pilot in months 3-9",
         kpi="Share of high-cost adults reached by any program",
         baseline=f"{hc_share_routine} of high-cost adults sit in this profile; targeting only the high-need profile "
                  f"would reach {hc_share_highneed}",
         test_design="Staggered rollout of the watch list across sites; compare ER use and spending with sites not yet started",
         caution="Cross-sectional data cannot tell who will become high-cost next year. A trajectory model is needed (exercise B1)."),
    dict(profile=NC, share_of_adults=show("pct_of_adults", NC),
         headline=f"Find the sick adults with no care (about {(feat.PERWT24F * feat.sick_disengaged).sum() / 1e6:.0f} million) and invite them to book a visit. Help the uninsured enrol first.",
         who_they_are=f"Adults with no office, outpatient, ER or hospital visit all year. Mostly younger and healthy; {hn_in_nc_pct:.0f}% report several chronic conditions, a limitation or fair/poor health.",
         action=f"Do not contact everyone: only about {hn_in_nc_pct:.0f}% of this group are sick. Find the sick ones "
                f"(about {(feat.PERWT24F * feat.sick_disengaged).sum() / 1e6:.0f} million adults) and invite them to book a visit. "
                f"Help the uninsured enrol in coverage first.",
         starting_point=f"{sd_all * 100:.1f}% of all adults are sick with no care contact. "
                        f"{unins_row.pct_no_contact:.0f}% of uninsured high-need adults had none, against {unins_row.rest_of_high_need_pct:.0f}% of the others.",
         who_acts="Operations (outreach), clinical (triage), market access (enrollment help)",
         what_changes=f"Do not treat the whole profile: {sd_in_nc} are high need. Reach out only to the sick-but-disengaged subset. "
                      f"For uninsured adults, start with enrollment navigation.",
         when="Define list and outreach script in months 0-3; enrollment support in months 3-6",
         kpi="Share of high-need adults with at least one office or outpatient contact in 12 months",
         baseline=f"{sd_all * 100:.1f}% of adults ({sd_lo * 100:.1f} to {sd_hi * 100:.1f}), about "
                  f"{(feat.PERWT24F * feat.sick_disengaged).sum() / 1e6:.1f} million, are sick but disengaged; "
                  f"{unins_row.pct_no_contact:.1f}% of uninsured high-need adults had no contact vs {unins_row.rest_of_high_need_pct:.1f}% of others",
         test_design="Randomise eligible sick-but-disengaged adults to outreach or usual care; primary outcome is a contact within 90 days",
         caution="'No contact' is a proxy for unmet need, not a measure of it. This profile's low cost is true by definition."),
    dict(profile=HN, share_of_adults=show("pct_of_adults", HN),
         headline="Assign care managers: hospital follow-up, medicine review, mental health screening and specialist coordination.",
         who_they_are=f"Adults with the most health problems, who often need the ER or hospital. {ob('pct_any_er', HN)[0]:.0f}% had an ER visit; "
                      f"they account for {ob('share_of_total_spend_pct', HN)[0]:.0f}% of all spending.",
         action="Assign care managers. Follow up after every hospital stay, review medicines, screen for depression and anxiety, "
                "and coordinate specialist visits.",
         starting_point=f"{ob('pct_any_er', HN)[0]:.0f}% had an ER visit and {ob('pct_any_inpatient', HN)[0]:.0f}% a hospital stay. "
                        f"Average spending is ${ob('mean_spend_usd', HN)[0]:,.0f} a year.",
         who_acts="Clinical (care management, pharmacy), operations (discharge follow-up), behavioral health",
         what_changes=f"Intensive care management: follow-up after hospital stays, medication review "
                      f"({ob('mean_rx_fills', HN)[0]:.0f} prescription fills a year on average), mental health screening "
                      f"({prof_share(feat.poor_ment.values == 1, HN)} report fair or poor mental health), and specialist coordination.",
         when="Months 0-6",
         kpi="Any ER visit and any inpatient stay in the year",
         baseline=f"ER {show('pct_any_er', HN)}; inpatient {show('pct_any_inpatient', HN)}; mean spend {show('mean_spend_usd', HN, '$')}; "
                  f"{show('share_of_total_spend_pct', HN)} of all spending",
         test_design="Waitlist-control pilot: enrol half now and half later, then compare",
         caution="People chosen for being high-cost tend to cost less the next year anyway (regression to the mean), so a control group is essential."),
    dict(profile=SR, share_of_adults=show("pct_of_adults", SR),
         headline="Screen for food, transport and cost problems and connect people to help; offer a nurse line and urgent-care clinics instead of the ER. Pilot first.",
         who_they_are=f"Adults facing cost and social barriers (low education, delayed care because of cost, public insurance) who use the ER more. "
                      f"{ob('pct_any_er', SR)[0]:.0f}% had an ER visit.",
         action="Ask about food, transport and cost problems and connect people to help. Offer a nurse phone line and urgent-care "
                "clinics as an alternative to the ER. Treat this as a pilot, because this profile is the least stable.",
         starting_point=f"{ob('pct_any_er', SR)[0]:.0f}% had an ER visit, against {ob('pct_any_er', R)[0]:.0f}% of routine users. "
                        f"{prof_share(feat.delay_care_cost.values == 1, SR).split(' (')[0]} delayed care because of cost.",
         who_acts="Operations with community partners; market access (public programs); clinical (nurse line)",
         what_changes="Screen for social needs and connect people to food, transport and cost help; offer a nurse line and urgent-care "
                      "alternatives to the ER.",
         when="Months 3-9",
         kpi="Any ER visit in the year; delayed care for cost",
         baseline=f"ER {show('pct_any_er', SR)} vs {show('pct_any_er', R)} for routine users; "
                  f"delayed care for cost {prof_share(feat.delay_care_cost.values == 1, SR)}; "
                  f"public-only coverage {prof_share(feat.INSCOV24.values == 2, SR)}",
         test_design="Stepped rollout by clinic or region; compare ER use before and after with sites not yet started",
         caution="This profile is separated mainly by low education. Its higher ER use is an association, and its spending is not clearly "
                 "different from routine users."),
    dict(profile="All profiles (equity safeguard)", share_of_adults="100%",
         headline="Check each quarter whether some groups (uninsured, Hispanic, Black, low-income) go without care. Pair with help to enrol in insurance.",
         who_they_are="All adults, looked at by insurance, race and ethnicity, income, sex and age.",
         action="Every quarter, check whether some groups (for example uninsured, Hispanic, Black or low-income adults) are going without care. "
                "Pair this with help to enrol in insurance.",
         starting_point=f"Uninsured high-need adults are {unins_row.difference_pp:.0f} points more likely to have had no care contact "
                        f"(99% interval {unins_row.ci_low:.0f} to {unins_row.ci_high:.0f}).",
         who_acts="Analytics, compliance and clinical leadership",
         what_changes="Track unmet need each quarter by insurance, race and ethnicity, income, sex and age, using the same flag rule. "
                      "Pair with insurance enrollment support.",
         when="Start now; review quarterly",
         kpi="Gap in 'no contact' among high-need adults, uninsured vs all other high-need adults",
         baseline=f"{unins_row.difference_pp:.0f} percentage points (99% interval {unins_row.ci_low:.0f} to {unins_row.ci_high:.0f}); after "
                  f"adjustment, odds ratios are {black_or.odds_ratio:.1f} for Black and {hisp_or.odds_ratio:.1f} for Hispanic adults",
         test_design="Monitoring, not a trial. Re-run the fairness checks each quarter and investigate flagged gaps",
         caution="Comparisons are unadjusted except the one model. Asian, other and uninsured groups are too thin for several comparisons."),
])
playbook.insert(1, "profile_id", [1, 2, 3, 4, 0])
playbook["target"] = "To be set with the clinical and operations owners"
playbook.to_csv(OUT / "07_playbook" / "playbook.csv", index=False)
playbook[["profile", "who_acts", "when", "kpi", "baseline"]]

# %% [markdown]
# ## 8. Sensitivity tests
# Do the main conclusions hold if we change the choices we made? Four tests:
# 1. **Re-include the zero-weight adults** we excluded.
# 2. **Different scaling of the inputs** (z-score vs plain min-max vs our domain-balanced version).
# 3. **Different definitions of "sick but disengaged"** (broad, medium, strict).
# 4. **Different high-cost thresholds** (top 5%, 10%, 20%).

# %% [markdown]
# ### 8a. Re-include the zero-weight adults
# The 358 adults with a survey weight of zero are left out of the main analysis. Here we build the same
# features for them (using the same fill values), re-run the whole clustering on all 15,484 adults, and
# compare. Because their weight is zero, population estimates cannot change; the question is whether
# **who is in which profile** changes.

# %%
fills = dict(zip(imputation_log.column, imputation_log.filled_with))   # same fill values as the main analysis


def build_features(df):
    """Rebuild the nine clustering inputs from raw columns, exactly as in section 3."""
    d = df.copy()
    for col in to_clean:
        d.loc[d[col] < 0, col] = fills[col]
    y_ = lambda c: (d[c] == 1).astype(int)
    out = pd.DataFrame(index=d.index)
    out["n_chronic"] = sum(y_(c) for c in conditions)
    out["n_limit"] = sum(y_(c) for c in limitations)
    out["poor_phys"] = d.RTHLTH53.isin([4, 5]).astype(int)
    out["poor_ment"] = d.MNHLTH53.isin([4, 5]).astype(int)
    out["delay_care_cost"] = y_("DLAYCA42")
    out["food_stamps"] = y_("FOODST24")
    out["low_educ"] = (d.EDUCYR < 12).astype(int)
    tot = (d.ERTOT24 + d.IPDIS24) + (d.OBTOTV24 + d.OPTOTV24)
    out["acute_share"] = ((d.ERTOT24 + d.IPDIS24) / tot.replace(0, np.nan)).fillna(0)
    out["no_contact"] = (tot == 0).astype(int)
    return out[CLUSTER_FEATURES]


# Safety check: the rebuilt features for the main cohort must match section 3 exactly
check = build_features(cohort)
assert np.allclose(check.values, feat[CLUSTER_FEATURES].values), "rebuilt features differ from section 3"

zw_feat = build_features(zw)
all_feat = pd.concat([check, zw_feat])                       # 15,126 main adults + 358 zero-weight adults
Xall01 = pd.DataFrame(MinMaxScaler().fit_transform(all_feat), columns=CLUSTER_FEATURES, index=all_feat.index)
Xall = Xall01 * pd.Series(domain_scale)
km_all = KMeans(K, n_init=10, random_state=SEED).fit(Xall)
lab_all = pd.Series(km_all.labels_, index=all_feat.index)

main_idx = check.index
ari_zw = adjusted_rand_score(feat.cluster_raw.values, lab_all.loc[main_idx].values)
# Name the new groups after the main profile they overlap most with
overlap = pd.crosstab(lab_all.loc[main_idx].values, feat.profile.values)
new_names = overlap.idxmax(axis=1).to_dict()
assert len(set(new_names.values())) == K, "re-clustering produced a different profile structure"
zw_place = lab_all.loc[zw_feat.index].map(new_names).value_counts(normalize=True).reindex(PROFILE_ORDER).fillna(0) * 100
main_place = feat.profile.value_counts(normalize=True).reindex(PROFILE_ORDER) * 100
zw_tbl2 = pd.DataFrame({"main_cohort_pct_unweighted": main_place, "zero_weight_adults_pct": zw_place}).round(1)
zw_tbl2.to_csv(OUT / "08_sensitivity" / "sensitivity_zero_weight.csv")
print(f"Agreement of main-cohort assignments after re-including zero-weight adults (ARI): {ari_zw:.3f}")
zw_tbl2

# %% [markdown]
# ### 8b. Different ways of scaling the inputs
# The same k = 4 clustering under three scalings. Stability = agreement over 30 resamples; the last column is the share of resamples that reproduce the profiles closely (agreement of 0.9 or more).

# %%
from sklearn.preprocessing import StandardScaler
variants = {
    "Z-score (all inputs equal spread)": pd.DataFrame(StandardScaler().fit_transform(feat[CLUSTER_FEATURES]), columns=CLUSTER_FEATURES).values,
    "Min-max, no domain balance": X01.values,
    "Min-max, domain-balanced (chosen)": X.values,
}
rng2 = np.random.RandomState(SEED)
B2 = 30
rows = []
for name, M in variants.items():
    base_lab = KMeans(K, n_init=10, random_state=SEED).fit_predict(M)
    st = []
    for b in range(B2):
        idx = rng2.choice(len(M), len(M), replace=True)
        st.append(adjusted_rand_score(base_lab, KMeans(K, n_init=5, random_state=b).fit(M[idx]).predict(M)))
    rows.append(dict(scaling=name, silhouette=silhouette_score(M, base_lab, sample_size=6000, random_state=SEED),
                     stability_mean=np.mean(st), stability_worst=np.min(st), share_resamples_ari_ge_0_9=np.mean(np.array(st) >= 0.9),
                     smallest_profile_pct=np.bincount(base_lab).min() / len(base_lab) * 100,
                     agreement_with_chosen_ari=adjusted_rand_score(base_lab, feat.cluster_raw.values)))
scal = pd.DataFrame(rows).round(3)
scal.to_csv(OUT / "08_sensitivity" / "sensitivity_scaling.csv", index=False)
scal

# %% [markdown]
# ### 8c. Different definitions of "sick but disengaged" (Q4)

# %%
nc_ = feat.no_contact.values == 1
defs = {
    "Broad (chosen): 2+ chronic, or any limitation, or fair/poor health": (feat.n_chronic >= 2) | (feat.n_limit >= 1) | (feat.poor_phys == 1),
    "Medium: 3+ chronic, or any limitation, or fair/poor health": (feat.n_chronic >= 3) | (feat.n_limit >= 1) | (feat.poor_phys == 1),
    "Strict: 2+ chronic conditions only": feat.n_chronic >= 2,
}
rows = []
for name, m in defs.items():
    a = (m.values & nc_).astype(float)
    e, lo, hi = ratio_ci(a, np.ones(len(feat)))
    rows.append(dict(definition=name, pct_of_adults=e * 100, ci_low=lo * 100, ci_high=hi * 100,
                     people_in_sample=int(a.sum()), us_adults_millions=(feat.PERWT24F.values * a).sum() / 1e6))
q4_sens = pd.DataFrame(rows).round(2)
q4_sens.to_csv(OUT / "08_sensitivity" / "sensitivity_q4_definition.csv", index=False)
q4_sens

# %% [markdown]
# ### 8d. Different "high-cost" thresholds
# Share of high-cost adults who sit in each profile, if high-cost means the top 5%, 10% or 20% of spenders.

# %%
rows = []
for top_pct in (5, 10, 20):
    thr = wquantile(y, feat.PERWT24F.values, 1 - top_pct / 100)
    hc_ = (y >= thr).astype(float)
    for n in PROFILE_ORDER:
        e, lo, hi = ratio_ci(hc_ * prof_ind[n], hc_)
        rows.append(dict(high_cost_definition=f"Top {top_pct}% (spend >= ${thr:,.0f})", profile=n,
                         share_of_high_cost_adults_pct=e * 100, ci_low=max(lo, 0) * 100, ci_high=min(hi, 1) * 100))
hc_sens = pd.DataFrame(rows).round(1)
hc_sens.to_csv(OUT / "08_sensitivity" / "sensitivity_high_cost_threshold.csv", index=False)
hc_sens.pivot(index="profile", columns="high_cost_definition", values="share_of_high_cost_adults_pct").reindex(PROFILE_ORDER)
