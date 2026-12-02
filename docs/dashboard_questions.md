# Dashboard questions: MEPS 2024, Exercise A1 (care pathway profiles)
## Focus
Among US adults, which distinct care-pathway profiles exist, how do they differ in acute-care use and cost, who is sick but not getting care, and what should we do for each?
## Decisions made
- Dataset: MEPS 2024 Full-Year Consolidated file (AHRQ), file h256. Public. Main year: 2024.
- Design: cross-sectional (same-year). No claim of predicting future cost.
- Profiles are built from baseline need and social risk plus the **mix** of care (acute vs routine), not the volume. Cost and out-of-pocket burden are compared across profiles afterwards. Cost is partly mechanical, because it is built from visits and stays.
- Population: adults (age 18+) with a survey weight above zero. Zero-weight adults are excluded; a sensitivity test re-includes them.
- Outcomes in real dollars (no proxies). Costliest adults = top 10% of weighted spending.
- Population statements are survey-weighted; confidence intervals use VARSTR/VARPSU.
- Fairness dimensions: race/ethnicity, insurance, poverty, sex, age band.
## The questions and where each is answered
The dashboard is one page. It answers the questions that carry the three decisions (A, B, C). The rest are answered in the deck.
| # | Question | Answered in | Element |
|---|---|---|---|
| 1 | What care-pathway profiles exist, and how many US adults are in each? | Dashboard | Scatter, size bars (millions of adults), heat map |
| 2 | Which profiles are reactive (ER/inpatient) and which are proactive (routine visits)? | Dashboard | Heat map rows "acute share of contacts" and "no contact" |
| 3 | Where does spending sit, and what does each profile cost? | Dashboard | Stacked bars (adults, spending, costliest adults); decision cards A and C |
| 4 | Who is sick but disengaged? | Dashboard | Card B; funnel inside the No-contact profile; chart comparing sick adults with and without care |
| 5 | Do outcomes differ by race, insurance, poverty, sex or age? | Deck (risks and fairness slide) | `outputs/06_fairness` tables; not shown in the dashboard |
| 6 | How stable and reliable are the profiles? | Deck (validation slide) | `outputs/04_validation` tables; not shown in the dashboard |
| 7 | What should we do for each profile: who acts, what changes, when, which number tracks it? | Cards (one-line action) and deck (full playbook) | Decision cards; `outputs/07_playbook/playbook.csv` |
The focus drop-down in the top bar fades every profile except the one picked, in every chart and card.
Not in the hands-on dashboard: the what-if scenario ("if profile X shifted Y% of ER visits to office visits, what is the saving?") is reserved for the conceptual B1 exercise.
## Mapping to the submission
| Notebook section | Questions | Dashboard tables (see `outputs/dashboard_manifest.csv`) |
|---|---|---|
| Data readiness gate | all | readiness gate and cohort tables (context line) |
| Feature engineering | 1, 2, 4 | profile description (heat map) |
| Clustering and validation | 1, 6 | profile coordinates (scatter) |
| Outcome and cost links | 2, 3 | outcomes by profile, spend concentration |
| Sick but disengaged | 4 | q4 table |
| Fairness checks | 5 | not shown in the dashboard |
| Playbook | 7 | not shown in the dashboard |
