# Care pathway profiles for US adults (MEPS 2024)

Business case exercise A1 (hands-on) with B1 (conceptual). Decisions and reasons: `docs/decisions.md`.
One-page memory aid: `docs/story_spine.md`.

## Reproduce
1. Install packages: `python3 -m venv .venv && .venv/bin/pip install -r requirements.txt`
2. Download the MEPS 2024 Full-Year Consolidated file (h256, Stata format) from
   https://meps.ahrq.gov/data_stats/download_data_files.jsp into `data/raw/meps2024/`.
3. `.venv/bin/python scripts/00_prepare_meps.py`   (writes the small extract and data dictionary)
4. `.venv/bin/python notebooks/meps_pathways.py`   (gate, features, clustering, outcomes, fairness, playbook; writes all tables to `outputs/`, one sub-folder per stage)
5. `.venv/bin/python scripts/01_dashboard_manifest.py`   (writes `outputs/dashboard_manifest.csv`: every table, and which ones feed the dashboard)
6. `.venv/bin/streamlit run app/dashboard.py`      (dashboard, run from this folder so the colour theme loads; page 2 opens directly at http://localhost:8501/actions)

Raw data is not included. All tables the dashboard reads are in `outputs/`, grouped by stage:
`00_source` (extract, data dictionary), `01_readiness` (data readiness gate), `02_features`, `03_profiles` (profiles, scored people, PCA),
`04_validation` (stability and cluster checks), `05_outcomes` (cost, ER use, sick but disengaged), `06_fairness`, `07_playbook`, `08_sensitivity`.
Screenshots (backup for the live demo): `docs/screenshots/`.
