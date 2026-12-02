# Q&A prep sheet

Where a number appears, the table it comes from is in a sub-folder of `outputs/` (file name in brackets). Decisions and reasons: `docs/decisions.md`.
Say "I tested that" only for items marked tested. Items marked **not tested** are honest gaps.
The dashboard shows the three decisions and their evidence. The validation numbers, the fairness results and the playbook table are not in it: they are in the tables named below (and on the deck's slides).

## 1. Sensitivity tests

| What we changed | Result | What it means | Table |
|---|---|---|---|
| Re-include the 358 zero-weight adults and re-cluster | Assignments of the main adults agree at 0.999. 49% of the zero-weight adults land in No contact (vs 20% of the main cohort, unweighted) | Excluding them does not change the profiles. They are lower-engagement, which supports excluding partial-year-looking records | `sensitivity_zero_weight` |
| Scaling: z-score vs min-max vs min-max with domain balance | Stability 0.75 / 0.88 / 0.91. Share of resamples reproducing the profiles closely: 13% / 47% / 60% | Z-scoring is clearly worse. Domain balance helps only a little, so it is a design choice, not a statistical win | `sensitivity_scaling` |
| Number of profiles | k=3 stability 0.99 (every resample reproduces it); k=4 0.89 (54% reproduce closely); k=5 0.89 (70%) | k=3 is very stable. k=4 adds a tentative fourth profile | `cluster_k_selection` |
| Per-profile stability at k=4 | No contact 0.998, routine 0.944, high need 0.818, **social risk 0.644** | Three solid profiles, one loose pattern | `cluster_profile_stability` |
| Survey-weighted clustering instead of unweighted | Agreement 0.977 | Weighting barely matters for the profiles | `cluster_validation` |
| Different method (Ward hierarchical) | Agreement 0.689 | Moderate. The structure is real but boundaries depend on method | `cluster_validation` |
| Only people with no filled-in values | Agreement 0.764 | Moderate. Imputation matters somewhat | `cluster_validation` |
| Five profiles instead of four | A food-stamp group (9% of people, all on food stamps) and a low-education group (6.5%, all under 12 years of education) appear | The social-risk group is not one clean thing | `cluster_k5_sensitivity` |
| "Sick but disengaged" definition: broad / medium / strict | 4.2% (11.1M) / 2.9% (7.8M) / 2.6% (7.0M) of adults | Size depends on the definition. Always say which | `sensitivity_q4_definition` |
| High-cost threshold: top 5% / 10% / 20% | Routine users hold 57% / 62% / 66% of high-cost adults; high-need profile 34% / 28% / 24% | Main message (most high-cost adults are not in the high-need profile) holds at every threshold | `sensitivity_high_cost_threshold` |

**Not tested:** dropping one clustering input at a time; a different age grouping for the fairness checks; adjusted analysis of the spending gaps (only unmet need was adjusted); a different missing-data rule (for example multiple imputation); a separate year of MEPS.

## 2. Alternative models (why not)

| Alternative | Why not used here | When I would use it |
|---|---|---|
| Latent class analysis | Natural for yes/no inputs, but not in standard Python tools and harder to explain to this audience | If the clustering is a core product and I need model-based fit statistics |
| Gower distance with k-medoids | Handles mixed types but needs a 15,000 x 15,000 distance matrix, too heavy for a live demo | On a sample, as a cross-check |
| Gaussian mixture | Assumes smooth bell-shaped groups; most inputs are 0/1 flags | Mostly continuous inputs |
| Hierarchical (Ward) | Used as the cross-check (agreement 0.69) | Small data, or to look at nested structure |
| Supervised model predicting cost or high-cost status | Answers a different question (who will be costly), not "what pathway profiles exist". Also cross-sectional data cannot predict next year | Exercise B1: needs repeated measures over time |
| Causal or uplift model | Needs an intervention and a comparison group, which MEPS does not have | After the pilots in the playbook |

## 3. Data quality SLAs (proposal for a live version)

These are proposals for an operational data feed, not results. The thresholds mirror the gate in the notebook.

| Dimension | Rule | Action if breached |
|---|---|---|
| Uniqueness | 0 duplicate person IDs | Block the run |
| Completeness | At most 5% missing codes in any analysis column | Flag; block above 10% |
| Validity | No negative counts or costs; out-of-pocket never above total; hospital nights never without a stay | Block the run |
| Weights | No missing or negative weights; weights sum to the expected population (within 10%) | Block the run |
| Representation | At least 300 people and 30 inpatient events in each fairness group | Flag; report wide intervals |
| Fairness data quality | Missing-code rate gap across groups under 5 points | Flag and review before reporting gaps |
| Timeliness | Annual file within 3 months of release (MEPS); monthly or quarterly for claims or EHR | Alert the data owner |
| Lineage | Source file name, version and download date logged with every run | Block publication |

Today's gate result: 24 checks, 21 pass, 3 flag, 0 fail (`readiness_gate`). The three flags are visit counts tied to cost, thin data for uninsured adults (18 inpatient events), and a missing-code gap by age band (up to 8.7 points).

## 4. Refresh and retraining plan

- **Cadence:** re-run once a year when AHRQ releases the next consolidated file. With claims or EHR data, quarterly.
- **What re-runs:** the notebook top to bottom (fixed random seed, versions in `requirements.txt`). Nothing is hand-edited.
- **Drift checks before accepting a new run:**
  - profile shares move by more than 5 percentage points,
  - any profile's per-profile stability falls below 0.75,
  - profile averages move by more than their confidence interval,
  - a fairness flag appears or disappears.
- **Retrain (re-fit) vs just re-score:** re-score new people against the saved centres when the checks pass. Re-fit when they fail, and re-check naming and the playbook.
- **Governance:** an analytics owner for the code, a clinical owner who signs off the profile names and actions, a compliance reviewer for the fairness flags. Each release gets a version, the decision log, and a changed-since-last-time summary.
- **Pilot design (for the playbook):** randomise eligible sick-but-disengaged adults to outreach or usual care. Illustrative sizing: to detect a rise in contact within 90 days from 20% to 30%, about 290 people per arm (two-sided 5% test, 80% power). Replace the 20% with the real baseline from your data.

## 5. Tough questions and answers

1. **"Is this causal?"** No. One year of survey data. Profiles describe patterns, and every action in the playbook comes with a test design.
2. **"The no-contact profile is cheap. So what?"** It is cheap by definition, and I say so. The finding is who is in it: 4.2% of adults are sick but have no contact, and 43% of uninsured high-need adults had none.
3. **"Why not cluster on race or insurance?"** To keep the fairness audit honest. If I cluster on insurance, finding uninsured adults over-represented in a profile would be built in.
4. **"Why is the social-risk profile mostly low education?"** That is what separates it. It is also the least stable profile (0.64), so I treat it as tentative, and its higher ER use as an association.
5. **"Is k=4 right?"** It is a judgment. k=3 is far more stable (0.99 vs 0.89). I kept the fourth because the brief asks about social risk, and I flag it as tentative.
6. **"How do you know 4.2% is not 8%?"** The 95% interval is 3.7% to 4.6%, and definition changes move it between 2.6% and 4.2%. The size depends on the definition, not on noise.
7. **"Did you correct for multiple comparisons?"** I used 99% intervals and a 5-point minimum gap. Of 102 within-profile comparisons, 29 were flagged where about 1 would appear by chance. Comparisons are correlated, so I treat flags as "look closer".
8. **"Is the race gap just insurance?"** Partly for Hispanic adults (odds ratio 2.9 to 1.8 after adjustment), not for Black adults (2.4 to 2.2). The model omits language, immigration status, region and severity. I cross-checked the intervals with a survey bootstrap: they are slightly narrower than the ones I report, with the same conclusions.
9. **"Why trust self-reported data?"** MEPS costs are confirmed with providers. Conditions are self-reported "ever diagnosed", so they may not be active.
10. **"Why not children?"** Chronic-condition questions are asked of adults and their pathways differ.
11. **"Why MEPS and not claims?"** Public, recent, real dollars, and it follows people who use no care, which claims cannot see. Its limits are one year and no readmissions.
12. **"If the high-need profile is 27% of spending, why not just target it?"** It reaches only 28% of the highest-cost adults. 63% of them are in the routine users, because that group is large.
13. **"Why does the dashboard have no fairness chart?"** It is built around the three decisions. The fairness results are on the risks slide (uninsured sick adults: 43% with no care contact against 8%, still 31% after adjusting) and in `outputs/06_fairness`.
14. **"What would you do with more time?"** Use the two-year MEPS panel to test whether profiles predict next-year cost, run the adjusted analysis on spending gaps, and test dropping each input in turn.

## 6. Numbers to keep in your head

15,126 adults = 267.2 million US adults. Gate: 21 pass, 3 flag, 0 fail. Profiles: 60.9% / 22.5% / 9.6% / 7.1%.
High-need profile: 27% of spending, ER 35.8%, 28% of high-cost adults. Routine users: 63% of spending, 62.5% of high-cost adults.
Sick but disengaged: 4.2% (11.1M); priority 1.0% (2.7M). Uninsured high-need with no contact: 43.0% vs 7.9% (gap 35 points).
Stability: no contact 0.998, routine 0.944, high need 0.818, social risk 0.644. Ward agreement 0.69. Weighted re-run 0.98.
