"""Step 0: read the official MEPS 2024 file and write human-readable companions.

Source: AHRQ, Medical Expenditure Panel Survey (MEPS), 2024 Full Year Consolidated Data File
(file h256). https://meps.ahrq.gov/data_stats/download_data_files.jsp

Outputs (in outputs/00_source/):
  meps_variable_catalogue.csv  every column in the file, with official label and observed codes
  meps_extract_2024.csv        PROVISIONAL short list of columns, RAW codes (no recoding yet)
  meps_data_dictionary.csv     plain-English meaning, group, and role for each extract column

Nothing is cleaned or recoded here. Cleaning is done and justified in the data readiness step.

Why this script exists: the official file has 1,615 columns with cryptic names (FAMID31, RULETR42...)
and is in Stata format, which Excel cannot open. This script (1) lists every column so you can
search it, (2) saves a small CSV with only the columns we chose, and (3) explains each chosen column.
"""
from pathlib import Path

import pandas as pd  # tables ("DataFrames"): like Excel sheets you can program

# --- Where things are ---------------------------------------------------------------------------
# __file__ is this script. parents[1] goes up one folder, to the project root.
ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "data" / "raw" / "meps2024" / "h256.dta"  # the official file from AHRQ (never edited)
OUT = ROOT / "outputs" / "00_source"
OUT.mkdir(parents=True, exist_ok=True)  # create the outputs/00_source folder if it does not exist yet

# Missing-value codes used by MEPS (negative numbers, NOT blanks)
# This dictionary is only printed at the end as a reminder. Recoding happens later, in the notebook.
MEPS_CODES = {-1: "Inapplicable", -7: "Refused", -8: "Don't know", -9: "Not ascertained",
              -10: "Not ascertained (other)", -15: "Cannot be computed"}

# --- Our chosen columns ---------------------------------------------------------------------------
# Each entry: (column name in the file, group, plain-English meaning, role)
# role: design = survey design/weights, segment = candidate input to clustering,
#       outcome = used to compare segments (NOT for clustering), fairness = audit variable, id = identifier
# This list IS the methodological choice of which variables enter the analysis. Add or remove a
# line here and re-run to change the extract. Column names with "24" are 2024 values; "31", "42"
# and "53" are the survey round the question was asked in (first, middle, last of the year).
EXTRACT = [
    ("DUPERSID", "Design", "Unique person ID", "id"),
    ("PANEL", "Design", "Survey panel (which cohort the person belongs to)", "design"),
    ("VARSTR", "Design", "Variance stratum (needed for correct uncertainty)", "design"),
    ("VARPSU", "Design", "Variance primary sampling unit (needed for correct uncertainty)", "design"),
    ("PERWT24F", "Design", "Survey weight: how many US people this person represents", "design"),
    ("AGELAST", "Demographics", "Age at last time eligible", "segment/fairness"),
    ("SEX", "Demographics", "Sex (1=male, 2=female)", "fairness"),
    ("RACETHX", "Demographics", "Race / ethnicity", "fairness"),
    ("REGION24", "Demographics", "Census region at end of 2024", "context"),
    ("EDUCYR", "Demographics", "Years of education when first entered survey", "segment"),
    ("POVCAT24", "Social risk", "Family income as category of poverty line", "segment/fairness"),
    ("INSCOV24", "Social risk", "Insurance coverage (1=any private, 2=public only, 3=uninsured)", "segment/fairness"),
    ("FOODST24", "Social risk", "Household received food stamps", "segment"),
    ("DLAYCA42", "Social risk", "Delayed medical care because of cost", "segment"),
    ("RTHLTH53", "Health status", "Self-rated physical health, last round", "segment"),
    ("MNHLTH53", "Health status", "Self-rated mental health, last round", "segment"),
    ("WLKLIM31", "Function", "Limited in physical functioning, first round", "segment"),
    ("ACTLIM31", "Function", "Limited in work/housework/school, first round", "segment"),
    ("COGLIM31", "Function", "Cognitive limitation, first round", "segment"),
    ("ADLHLP31", "Function", "Needs help with daily living activities, first round", "segment"),
    ("IADLHP31", "Function", "Needs help with instrumental daily activities, first round", "segment"),
    ("HIBPDX", "Chronic conditions", "Ever diagnosed: high blood pressure (adults)", "segment"),
    ("CHOLDX", "Chronic conditions", "Ever diagnosed: high cholesterol (adults)", "segment"),
    ("DIABDX_M18", "Chronic conditions", "Ever diagnosed: diabetes", "segment"),
    ("CHDDX", "Chronic conditions", "Ever diagnosed: coronary heart disease (adults)", "segment"),
    ("MIDX", "Chronic conditions", "Ever diagnosed: heart attack (adults)", "segment"),
    ("STRKDX", "Chronic conditions", "Ever diagnosed: stroke (adults)", "segment"),
    ("EMPHDX", "Chronic conditions", "Ever diagnosed: emphysema (adults)", "segment"),
    ("ASTHDX", "Chronic conditions", "Ever diagnosed: asthma", "segment"),
    ("ARTHDX", "Chronic conditions", "Ever diagnosed: arthritis (adults)", "segment"),
    ("CANCERDX", "Chronic conditions", "Ever diagnosed: cancer (adults)", "segment"),
    ("TOTEXP24", "Outcome: cost", "Total health care expenditure 2024, US dollars", "outcome"),
    ("TOTSLF24", "Outcome: cost", "Amount paid out of pocket by person/family, US dollars", "outcome"),
    ("ERTOT24", "Outcome: use", "Number of emergency room visits 2024", "outcome"),
    ("IPDIS24", "Outcome: use", "Number of hospital discharges (inpatient stays) 2024", "outcome"),
    ("IPNGTD24", "Outcome: use", "Number of hospital nights 2024", "outcome"),
    ("OBTOTV24", "Outcome: use", "Number of office-based provider visits 2024", "outcome"),
    ("OPTOTV24", "Outcome: use", "Number of hospital outpatient visits 2024", "outcome"),
    ("RXTOT24", "Outcome: use", "Number of prescription fills 2024", "outcome"),
]

# --- Read the official file ---------------------------------------------------------------------
print("Reading", SRC.name)
# convert_categoricals=False keeps the raw numeric codes (1, 2, -1...) instead of text labels,
# so what we see here is exactly what is in the official file.
df = pd.read_stata(SRC, convert_categoricals=False)
# The file also stores an official one-line description for each column. Read those separately.
with pd.io.stata.StataReader(SRC) as r:
    labels = r.variable_labels()   # dictionary: column name -> official description
print(f"{df.shape[0]:,} rows x {df.shape[1]:,} columns")

# --- Output 1: the full catalogue (all 1,615 columns) ---------------------------------------------
# One row per column in the official file, so you can search for any variable in Excel.
rows = []
for c in df.columns:
    s = df[c]                          # this column, for all 19,140 people
    nun = s.nunique(dropna=True)       # how many different values appear
    codes = ""
    if nun <= 12:
        # Few distinct values (a category such as yes/no): list each value with its count.
        # This is how you spot the negative missing-value codes.
        vc = s.value_counts(dropna=False).sort_index()
        codes = "; ".join(f"{k}:{v}" for k, v in vc.items())
    rows.append(dict(column=c, label=labels.get(c, ""), dtype=str(s.dtype), n_unique=nun,
                     # share of people with a negative value (a missing-value code), numeric columns only
                     pct_negative_code=round((s < 0).mean() * 100, 1) if pd.api.types.is_numeric_dtype(s) else None,
                     observed_codes_if_few=codes))
pd.DataFrame(rows).to_csv(OUT / "00_source" / "meps_variable_catalogue.csv", index=False)

# --- Output 2 and 3: our short extract and its dictionary -----------------------------------------
# Safety check: stop with a clear message if a column we listed is not in the file (for example a typo).
missing = [c for c, *_ in EXTRACT if c not in df.columns]
assert not missing, f"Columns not in file: {missing}"
cols = [c for c, *_ in EXTRACT]            # just the column names, in our order
df[cols].to_csv(OUT / "00_source" / "meps_extract_2024.csv", index=False)  # the small CSV (39 columns, raw codes)
# The dictionary: our plain-English notes, plus the official description and observed values per column.
dd = pd.DataFrame(EXTRACT, columns=["column", "group", "meaning", "role"])
dd["official_label"] = dd.column.map(labels)
dd["observed_codes_if_few"] = dd.column.map(
    {r["column"]: r["observed_codes_if_few"] for r in rows})   # look up each column in the catalogue above
dd.to_csv(OUT / "00_source" / "meps_data_dictionary.csv", index=False)
print("Wrote catalogue (", len(rows), "cols ), extract (", len(cols), "cols ), dictionary")
print("MEPS missing-value codes:", MEPS_CODES)
