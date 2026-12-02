# Story spine (one page): what to remember
Full detail is in `docs/decisions.md`. This page is the memory aid. Every number is from the notebook outputs.
## The story in four sentences
1. US health spending is concentrated: the top 10% of adults (above $23,351 a year) account for about 63% of it.
2. Using 2024 MEPS data on 15,126 adults (representing 267 million), we found four care-pathway profiles.
3. They lead to three headline decisions: **A** watch the routine users, **B** reach the sick adults who had no care, **C** care-manage the high-need group (plus a social-needs pilot and a quarterly equity check).
4. Profile alone is not enough to find the costliest adults, and 11.1 million sick adults had no care at all.
## The three decisions (same label and colour on the dashboard)
| | Decision | Profile | Share of adults | Share of spend | Share of costliest adults | Any ER visit |
|---|---|---|---|---|---|---|
| **A** | Watch the routine users | Established routine users | 61% | 63% | 62.5% | 15% |
| **B** | Reach the sick but disengaged | No contact, mostly low need | 22% | 1.3% | 0.6% | 0% |
| **C** | Care-manage the high-need group | High need, acute-heavy | 9.6% | 27% | 28% | 36% |
| Pilot | Social-needs support | Social risk, higher ER use | 7.1% | 8.6% | 9.0% | 28% |
- **Costliest adults** = the top 10% by spending. Two different 63%s exist: the top 10% hold 62.9% of spending, and routine users hold 63% of spending. Say which one you mean.
- **A:** the biggest pool of costly adults, but only about 1 in 10 routine users is costly. A program aimed only at the high-need profile reaches 28% of the costliest adults (2.9 times better than random, but it misses most). Finding the rest needs a finer method (exercise B1).
- **B:** 4.2% of adults (11.1 million; 3.7% to 4.6%) are sick with no care contact all year. They are about 18% of the No-contact profile. The priority subset (also uninsured or delayed care for cost) is 1.0% (2.7 million). Of the sick adults with no care, 18% are uninsured (2% of sick adults with care) and only 34% fill any prescription (92%).
- **C:** the high-need profile averages $27,124 a year per adult, 2.8 times the average; 36% had an ER visit and 21% a hospital stay.
- "Sick" = 2+ chronic conditions, a functional limitation, or fair/poor health: 45% of adults.
## The equity finding (not on the dashboard; goes on the risks slide)
- **Uninsured adults:** 67% are in the No-contact profile (22% overall). Among sick adults, 43% of the uninsured had no care contact, against 8% of other sick adults (a 35-point gap, 99% interval 26 to 44).
- Hispanic (17%) and Black (14%) sick adults also have higher no-contact rates than White non-Hispanic (7%).
- Within the same profile, publicly insured adults have 8 to 14 points more ER use than others.
- After adjusting for the other factors (sick adults with no contact): uninsured 43% falls to 31%, still far above the 9% average; Hispanic 17% falls to 12%; Black 14% stays 14%; ages 18-39 18% falls to 16%. Asian and Other are too thin to judge.
- Caution: the other comparisons are unadjusted, and "no contact" is only a proxy for unmet need.
## Five choices you must be able to defend (each is in the decision log)
1. **Survey weights:** unweighted numbers overstate average spend by 13%.
2. **Cross-sectional:** we describe profiles, we do not predict or claim causes.
3. **Care mix, not volume:** visit counts track cost too closely (rho 0.75), so clustering on them would be circular.
4. **Fairness variables kept out of the clustering** (race, sex, age, insurance, poverty), so the audit is not built in.
5. **k = 4 is a judgment, not a rule output.** Three profiles are solid (stability 0.82 to 1.0); the fourth, social risk, is tentative (0.64). With 3 profiles everything is very stable (0.99).
## Five limitations to state before someone else does
1. Cost of the no-contact profile is near zero by definition, not a finding.
2. About half of resamples find a different four-way split. Agreement with a different method is moderate (Ward 0.69), and with complete cases 0.76.
3. People with filled-in values are over-represented in the No-contact and Social-risk profiles.
4. The social-risk profile is separated mainly by low education; its higher ER use is an association.
5. Some groups are small (uninsured: 18 inpatient events), so their intervals are wide.
