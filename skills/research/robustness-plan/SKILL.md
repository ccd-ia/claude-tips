---
name: robustness-plan
description: 'Propose a prioritized list of robustness checks based on a paper identification strategy. Each check includes what, why, how, and where. Invoke with /robustness-plan [path].'
---

Read the paper/analysis at: $ARGUMENTS

Based on the identification strategy and main results, propose a concrete list of robustness checks, ordered by priority:

For each check:
1. **What**: Description of the test
2. **Why**: What concern it addresses (what a referee would worry about)
3. **How**: Pseudocode or concrete implementation steps (which variables, which subsample, which specification change)
4. **Where**: Which table/figure it would go in (main text vs appendix)

Standard checks to always consider (skip if clearly irrelevant):
- Alternative clustering of standard errors
- Dropping outliers / winsorizing
- Alternative functional forms
- Placebo tests (fake treatment timing, fake treatment group, fake outcome)
- Sensitivity to sample restrictions
- Alternative control variables
- Heterogeneity by pre-determined characteristics
- Bounding exercises (Oster 2019 for omitted variable bias, Lee bounds for attrition)
- Alternative treatment definitions or intensity measures

For ML papers, also consider:
- Alternative model architectures
- Different train/test splits or cross-validation schemes
- Ablation studies
- Performance on subgroups
- Comparison against simple baselines (logistic regression, majority class)

Be specific to the paper. Generic "run more robustness checks" is useless.
