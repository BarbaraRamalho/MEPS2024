# Care pathway profiles for US adults (MEPS 2024)

Business case exercise A1 (hands-on) with B1 (conceptual). Decisions and reasons: `docs/decisions.md`.
One-page memory aid: `docs/story_spine.md`. Questions and where they are answered: `docs/dashboard_questions.md`. Likely questions and answers: `docs/qa_prep.md`.

## About the data
- **Source:** Medical Expenditure Panel Survey (MEPS), 2024 Full-Year Consolidated file (h256), from the US Agency for Healthcare Research and Quality (AHRQ). Public and de-identified; no confidential data.
- **What it is:** a nationally representative survey of the US civilian, non-institutionalised population. It records health conditions, insurance, social factors, healthcare use (office, outpatient, ER, inpatient, prescriptions) and spending for each person.
- **Who is analysed:** adults 18+ with a positive survey weight: 15,126 people, representing about 267 million US adults.
- **Design:** one year only (cross-sectional), so results describe associations, not prediction or cause. Population figures use the survey weights and design (strata and sampling units).
- **Limits:** "no contact with care" is a proxy for unmet need, and some groups are small (wide intervals). See `docs/decisions.md` for every choice and limitation.

## Reproduce
1. Install packages: `python3 -m venv .venv && .venv/bin/pip install -r requirements.txt`
2. Download the MEPS 2024 Full-Year Consolidated file (h256, Stata format) from
   https://meps.ahrq.gov/data_stats/download_data_files.jsp into `data/raw/meps2024/`.
3. `.venv/bin/python scripts/00_prepare_meps.py`   (writes the small extract and data dictionary)
4. `.venv/bin/python notebooks/meps_pathways.py`   (gate, features, clustering, outcomes, fairness, playbook; writes all tables to `outputs/`, one sub-folder per stage)
5. `.venv/bin/python scripts/01_dashboard_manifest.py`   (writes `outputs/dashboard_manifest.csv`: every table, and which ones feed the dashboard)
6. `.venv/bin/streamlit run app/dashboard.py`      (one-page dashboard at http://localhost:8501; run from this folder so the colour theme loads)

7. (Optional) `.venv/bin/pip install python-pptx && .venv/bin/python scripts/02_build_deck.py`   (builds `deck/MEPS_care_pathways.pptx` from the output tables: 7 main slides with speaker notes, plus an appendix)
Raw data is not included. All tables the dashboard reads are in `outputs/`, grouped by stage:
`00_source` (extract, data dictionary), `01_readiness` (data readiness gate), `02_features`, `03_profiles` (profiles, scored people, PCA),
`04_validation` (stability and cluster checks), `05_outcomes` (cost, ER use, sick but disengaged), `06_fairness`, `07_playbook`, `08_sensitivity`.
Screenshots (backup for the live demo): `docs/screenshots/` (the dashboard with all profiles, and with the focus on the No-contact and High-need profiles).
