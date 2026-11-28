# Dashboard questions: MEPS 2024, Exercise A1 (care pathway profiles)

## Focus
Among US adults, which distinct care-pathway profiles exist, how do they differ in acute-care use
and cost, who is sick but not getting care, and do people from different racial, income, and
insurance groups end up in these profiles at different rates or with different outcomes?

## Decisions made
- Dataset: MEPS 2024 Full-Year Consolidated file (AHRQ), file h256. Public. Main year: 2024.
- Design: cross-sectional (same-year). No claim of predicting future cost.
- Option 1 for clustering inputs: baseline need and social risk, plus the **mix** of care
  (share of contacts that are acute vs routine), not the volume. Cost and out-of-pocket burden are
  compared across profiles afterwards. Cost is partly mechanical, because it is built from visits
  and stays. The deck must say so.

- Population: adults (age 18+) with a survey weight above zero. Zero-weight adults are excluded;
  a sensitivity test re-includes them.
- Outcomes in real dollars (no proxies). High-cost = top 10% of weighted spending.
- Population statements are survey-weighted; confidence intervals use VARSTR/VARPSU.
- Clustering runs unweighted; a weighted re-run is a robustness check.
- Fairness dimensions: race/ethnicity, insurance, poverty, sex, age band.

## Questions
| # | Question | Audience | Dashboard element | Decision supported |
|---|---|---|---|---|
| 1 | What care-pathway profiles exist, and how many US adults are in each? | Clinical, operations | Profile size and description table; heatmap of features by profile | Which profiles deserve their own pathway |
| 2 | Which profiles are reactive (ER/inpatient, few routine visits) and which are proactive (regular office visits and prescriptions, few acute events)? | Clinical | Utilization mix per profile | Where to shift care from acute to routine |
| 3 | Where does spending sit, and what does each profile cost? | Market access, commercial | Cost per person and share of total spend, with confidence intervals | Where to focus first |
| 4 | Who is sick but disengaged (high need, low use, delayed care because of cost)? | Clinical, operations | Profile flag and counts of people | Outreach and access programs |
| 5 | Who ends up in which profile, and do outcomes within a profile differ by race and ethnicity, insurance, poverty, sex, or age? | Everyone | Profile mix and outcomes by group, gaps flagged | Equity safeguards |
| 6 | How stable and reliable are the profiles? | Analytics | Silhouette score, stability under resampling, uncertainty | Whether to trust the segments |
| 7 | What should we do for each profile: who acts, what changes, when, and which number tracks it? | All | Playbook table | Operational plan |

Not in the hands-on dashboard: the what-if scenario ("if profile X shifted Y% of ER visits to office
visits, what is the saving?") is reserved for the conceptual B1 exercise.

For the live demo (6-7 minutes) the suggested core is 1, 3, 4, 5, 7, with 2 inside 1 and 6 on a slide.

## Mapping to the submission
| Notebook section | Questions | CSV exported for the dashboard |
|---|---|---|
| Data readiness gate | all | readiness checks |
| Feature engineering | 1, 2, 4 | person-level features |
| Clustering and validation | 1, 6 | profile assignment, validation metrics |
| Outcome and cost links | 2, 3 | profile summary (weighted means, intervals) |
| Fairness checks | 5 | profile mix and outcomes by group |
| Playbook | 7 | playbook table |
