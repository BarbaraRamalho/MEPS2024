# Decision log: MEPS 2024, Exercise A1 (care pathway profiles)

Single place for every choice made and why. If you are asked "why did you do X?", look here first.
Thresholds marked (mine) were set by the analyst as reasonable rules of thumb, not industry standards.

## Scope and data
| # | Decision | Why | Alternative not taken |
|---|---|---|---|
| 1 | Hands-on = A1 (care pathways). Conceptual = B1 (trajectories), including the what-if scenario idea. | Fits the brief; MEPS has utilization, cost, and social risk. | A2/B2 |
| 2 | Dataset = MEPS 2024 Full-Year Consolidated file (AHRQ, file h256). | Recent (2024), real dollars, public, nationally representative. | Diabetes 130-US Hospitals (ends 2008, no cost); MEPS 2022 (older). Both deleted. |
| 3 | Cross-sectional design: segments from need/risk/care mix, outcomes compared in the same year. | One year of data; no claim to predict future cost. | Longitudinal panel (named as next step). |
| 4 | Population = adults 18+ with survey weight > 0 (15,126 people, 267.2M US adults). | Chronic questions asked of adults; zero-weight people cannot represent the population and look different (younger, 21% uninsured, 38% zero spend). | Include zero-weight adults (kept as a sensitivity test). |
| 5 | Population statements are survey-weighted; intervals use VARSTR/VARPSU. | MEPS over-samples groups on purpose. | Unweighted (would overstate average spend by 13%). |
| 6 | Outcomes: total spend (US dollars), any ER visit, any inpatient stay, out-of-pocket. High-cost = top 10% of weighted spend (>= $23,351). | Real dollars, no proxies needed. | |
| 7 | Fairness dimensions: race/ethnicity, insurance, poverty, sex, age band. | Access and equity lenses. | |

## Method
| # | Decision | Why |
|---|---|---|
| 8 | Cluster on need + social risk + care **mix** (shares), not utilization volume. | Cost is built from visits and stays; clustering on volume would make the cost link circular (office visits rho 0.75, prescriptions 0.71 with spend). |
| 9 | Clustering is unweighted; a weighted re-run is a robustness check. | Clustering finds patterns among people; weights matter for counting. |
| 10 | Gate thresholds (mine): <=5% missing per column; <5-point missing-rate gap across groups; >=300 people and >=30 inpatient events per fairness group; |rho| >= 0.5 for circularity; cohort >= 10,000. | Reasonable rules of thumb. |

## Features (feature engineering step)
| # | Decision | Why |
|---|---|---|
| 11 | Need = four separate inputs: chronic condition count (10 conditions), functional limitation count (5), fair/poor physical health, fair/poor mental health. A composite is used only for the "sick" flag. | Separate inputs let clusters find patterns; a composite hides them. |
| 12 | Audit-only (never clustering inputs): race, sex, age band, insurance, poverty. Social-risk inputs: delayed care for cost, food stamps, low education (<12 years). | Clustering on insurance/poverty would make the fairness finding "uninsured are over-represented" partly built in. Caveat: food stamps and education relate to poverty, so the audit is not perfectly independent. |
| 13 | Care mix = two inputs: acute share of contacts (ER + inpatient over ER + inpatient + office + outpatient; 0 if no contact) and a no-contact flag. (Revised by decision 16; any prescription fill was removed.) | Acute share is nearly "had an ER visit" (rho 0.91 with ER count). |
| 14 | "Sick but disengaged" = (2+ chronic conditions OR any limitation OR fair/poor physical health) AND no ER, inpatient, office or outpatient contact all year. Priority subset = also uninsured or delayed care for cost. | Broad definition (4.2% of adults, 635 people); priority subset 1.0% (161 people). Small, so intervals will be wide. |
| 15 | Missing codes (negative numbers) are recoded to missing, then filled with the most common answer (median for years of education). | All columns under 5% missing; simple, explainable. A flag records who was imputed. |
| 16 | Drop the any-prescription-fill flag from the clustering inputs. Keep it as a descriptive column. Keep the no-contact flag. Clustering now uses 9 inputs. | The circularity re-screen after building features: no_contact rho -0.62 and any_rx rho +0.61 with spend (acute_share 0.42 is fine). Both flags are close to "had any spending". no_contact must stay because Q4 (sick but disengaged) is defined by it. The earlier statement that flags avoid circularity was wrong for these two. |
| 17 | The no-contact profile's low cost is mechanical, not a finding. Cost comparisons across the other profiles are the informative ones. | no_contact has a median spend of $0 by construction. Documented as a known exception in the notebook. |
| 18 | Clustering inputs are scaled min-max (0 to 1), not z-scored. | In the notebook (30 resamples) z-score stability was 0.75 (only 13% of resamples reproduced it closely) vs 0.88 to 0.91 for min-max: rare flags get huge weight under z-scoring. |
| 19 | Domain balance: need, social risk and care mix each get one third of the influence, shared among their inputs. | Without it, the seven 0/1 flags dominate and profiles become flag combinations. It is a design choice: stability is similar with or without it (0.91 vs 0.88), so the case for it is conceptual, not statistical. |
| 20 | Method: k-means, with Ward hierarchical clustering as the cross-check. Alternatives named but not used: latent class analysis, Gower distance with k-medoids. | Simple to explain, handles 15,000 people. Ward agreement ARI 0.69 (moderate). |
| 21 | k = 4, with k = 5 as a sensitivity check. The stability/size screen leaves k = 2 to 5; k = 4 is a clinical judgment, not a rule output. The fourth (social-risk) profile is presented as tentative. | k=2 splits contact vs none; k=3 adds high-need acute-heavy; k=4 adds the social-risk group; k=5 splits it again with a smaller smallest profile (6.5%) and lower stability. With 50 resamples k=3 is very stable (mean 0.99) but k=4 is not (mean 0.89; only 54% of resamples reproduce it closely). Per-profile overlap: no-contact 0.998, routine 0.944, high-need 0.818, social-risk 0.644. An earlier 20-resample figure of 0.955 was too optimistic. |
| 22 | Outcome estimates use survey design-based 95% confidence intervals (Taylor linearisation of ratio estimators, strata and PSUs). Medians are point estimates only. Percentage intervals are cut at 0 and 100. | Standard method for clustered survey data; ignoring the design gives intervals about 16% too narrow (standard error $206 vs $244 on mean spend). Median intervals would need resampling. |
| 23 | Fairness flag rule (analyst's choice, one setting in the notebook): 99% design-based interval excludes no-difference AND gap >= 5 percentage points (shares, ER use, unmet need) or >= 20% of the profile mean (spending). Groups with < 100 people in a comparison are marked too thin. No-contact profile excluded from ER and spending comparisons (zero by definition). Comparison group = everyone else in the same profile. | Many comparisons are run, so 99% limits chance flags (about 1 expected by chance in 102 within-profile tests). Practical size avoids flagging trivial gaps. |
| 24 | One adjusted check: weighted logistic regression of no contact among high-need adults on race, age band, insurance, income, sex, with standard errors clustered by sampling unit; 99% intervals; reference groups White non-Hispanic, any private, high income, female, age 40-59. | Answers "is the race gap just insurance, age and income?" Robust-variance approximation (ignores stratification). statsmodels warns that clustered errors are not fully supported with weights, so the race odds ratios were cross-checked with a survey bootstrap (300 resamples of sampling units within strata): the reported intervals are slightly wider (more conservative) and every conclusion is the same. |
| 25 | Playbook is a draft built in the notebook: baselines are computed from the results; actions are proposals; targets are left to clinical and operations owners; each action has a test design. | MEPS shows who and how many, not what works. Regression to the mean and missing causal evidence are named in the caution column. |
| 26 | Q1 shows a 2-D scatter (PCA of the nine scaled inputs, 52.5% of variation) next to the size bars, as a trial. Axes: PC1 is almost only the no-contact flag; PC2 is health and social need. A scatter on plain axes (chronic count vs acute share) was rejected because it shows no separation and would mislead. | The scatter shows how distinct profiles are (the social-risk and high-need profiles overlap, matching the stability finding); the bars show how many US adults each represents. Keep both or replace is the user's call after viewing. |
| 27 | Dashboard condensed for a laptop: shorter charts (one setting, CHART_H), smaller headings, captions moved into "?" tooltips; Q1 shows scatter, size bars and characteristics on one row; Q2/Q3 measure selector sits beside its heading; page 2 puts Q4 and Q5 side by side; Q5's four tabs became one fairness scorecard that colours only flagged gaps (hover for numbers, 99% interval and sample size); the adjusted race check shows under it when comparing by race; the playbook is one table (two lines per cell, full text on hover); validation opens in a pop-up. | Page heights at 1500px wide fell from about 2075 and 2130 pixels to about 1067 and 1159. Nothing was removed: tooltips and the pop-up hold the detail. The playbook keeps a fifth row for the equity safeguard. |
| 28 | Q5 shows one paired chart: high-need adults with no contact for every group, observed (left) vs adjusted for the other factors (right, by standardisation from the 6d model, 99% survey-bootstrap intervals). Colour: solid when the interval excludes the all-high-need average (9.3%) and the gap is 5+ points (decision 23's size rule), light when only statistically different, grey otherwise. The scorecard (profile mix, ER use, spending) moved to a "Detail by profile" pop-up. | One chart answers "is the gap explained by the other factors?" for every group in plain units. The light shade avoids hiding a persistent gap that misses the 5-point rule by a hair (Black adults, adjusted 14.1% vs 9.3%, gap 4.8). |

## Known limitations to state openly
- Cross-sectional: associations, not prediction or causation.
- Cost by care pattern is partly mechanical (ER and inpatient care cost money).
- `AGELAST` is age at last eligibility, not on a fixed date; ages are top-coded at 85.
- Some inputs come from the first survey round, others from the last (see data dictionary).
- Uninsured adults have only 18 inpatient events; comparisons for them will be imprecise.
- Missing-code rate differs by age band (5.1% to 13.8%).
- The acute-only pattern has just 233 people, so it may not form its own profile.
- Stability: three profiles are solid, the social-risk profile is only a loose pattern (overlap 0.64); about half of resamples find a different four-way split.
- Profiles agree only moderately with a different method (Ward ARI 0.69) and with a complete-cases re-fit (ARI 0.76).
- People with filled-in values are over-represented in the No-contact and Social-risk profiles.
- The Social-risk profile is separated mainly by low education; its higher ER use is an association, not a cause.
- Sensitivity test re-including zero-weight adults is still to be done.
- Fairness comparisons are unadjusted: gaps by race, insurance and income overlap with age and each other. They show where to look, not why.
- Poverty gaps in the Social-risk profile are partly built in, because food stamps and delayed care for cost are inputs and relate to income.
- "No contact among high-need adults" is a proxy for unmet need. Some people with a past diagnosis may be stable and not need a visit that year.
- The adjusted model leaves out language, immigration status, region and condition severity, which could explain part of any remaining gap.
- Public-only insurance includes Medicare and Medicaid, which differ in health status, so its higher ER use is not evidence of poorer access by itself.
