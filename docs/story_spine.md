# Story spine (one page): what to remember

Full detail is in `docs/decisions.md`. This page is the memory aid. Numbers are from the notebook; they
will be refreshed after fairness is done.

## The story in four sentences
1. US health spending is concentrated: the top 10% of adults account for about 63% of it.
2. Using 2024 MEPS data on 15,126 adults (representing 267 million), we found four care-pathway profiles.
3. The profiles differ a lot in need, acute-care use, and cost, and each calls for a different action.
4. Profile alone is not enough to find the costliest adults, and some people who need care are not getting any.

## The numbers to know
| Profile | Share of adults | Share of spend | Any ER visit | Action direction |
|---|---|---|---|---|
| Established routine users | 61% | 63% | 15% | Keep, monitor |
| No contact, mostly low need | 22% | 1.3% | 0% | Outreach to the sick subset |
| High need, acute-heavy | 9.6% | 27% | 36% | Intensive care management |
| Social risk, higher ER use | 7.1% | 8.6% | 28% | Access and social support |

- **Where the costly adults are:** routine users hold 63% of the top-10% spenders, the high-need profile 28%. A program
  aimed only at the high-need profile reaches 28% of them (about 2.9 times better than random, but misses most).
- **Sick but disengaged:** 4.2% of adults (11.1 million; 3.7% to 4.6%) have high need and no contact all year.
  The priority subset, who are also uninsured or delayed care for cost, is 1.0% (2.7 million).
  Of the sick-but-disengaged, 18% are uninsured (7% of all adults), and only 34% fill any prescription.

## The equity finding (unadjusted)
- **Uninsured adults:** 67% are in the No-contact profile (22% overall). Among high-need adults, 43% had no contact
  with care, vs 8% of other high-need adults (a 35-point gap, 99% interval 26 to 44).
- Hispanic (17%) and Black (14%) high-need adults also have higher no-contact rates than White non-Hispanic (7%).
- Within the same profile, publicly insured adults have 8 to 14 points more ER use than others.
- After adjusting for the other factors (high-need adults with no contact): uninsured 43% falls to 31%, still far above the 9% average;
  Hispanic 17% falls to 12%; Black 14% stays 14%; ages 18-39 18% falls to 16%. Asian and Other are too thin to judge.
- Caution: the other comparisons are unadjusted, and "no contact" is only a proxy for unmet need.

## Five choices you must be able to defend (each is in the decision log)
1. **Survey weights:** unweighted numbers overstate average spend by 13%.
2. **Cross-sectional:** we describe profiles, we do not predict or claim causes.
3. **Care mix, not volume:** visit counts track cost too closely (rho 0.75), so clustering on them would be circular.
4. **Fairness variables kept out of the clustering** (race, sex, age, insurance, poverty), so the audit is not built in.
5. **k = 4 is a judgment, not a rule output.** Three profiles are solid (stability 0.82 to 1.0); the fourth, social risk, is tentative (0.64). With 3 profiles everything is very stable.

## Five limitations to state before someone else does
1. Cost of the no-contact profile is near zero by definition, not a finding.
2. About half of resamples find a different four-way split. Agreement with a different method is moderate (Ward 0.69), and with complete cases 0.76.
3. People with filled-in values are over-represented in the No-contact and Social-risk profiles.
4. The social-risk profile is separated mainly by low education; the ER difference is an association.
5. Some groups are small (uninsured: 18 inpatient events), so their intervals are wide.
