---
name: causal-inference
description: 'Conventions and best practices for causal inference implementations in this project. Use this skill whenever writing, reviewing, or debugging code that implements difference-in-differences, event studies, regression discontinuity, instrumental variables, synthetic control, or any other quasi-experimental design. Also use when the user mentions parallel trends, first stage, treatment effects, TWFE, staggered adoption, bandwidth selection, placebo tests, or identification strategy.'
---

# Causal Inference Conventions

This skill contains the standards for implementing quasi-experimental designs across projects in this folder. Follow these when writing estimation code or reviewing existing implementations.

## General Principles

- Always separate data construction from estimation. The script that builds the analysis sample should not be the same script that runs regressions.
- Every estimation script should begin with a comment block stating: the estimand, the identification assumption, the sample, and the clustering level.
- Report effect sizes in interpretable units (percent change, standard deviations) alongside raw coefficients.
- Always store regression output in a machine-readable format (CSV, .rds, .dta, .pkl) in addition to formatted tables. This enables re-rendering tables without re-running estimation.

## Difference-in-Differences

### Staggered adoption (heterogeneous treatment timing)
TWFE with `i.unit i.time` is only unbiased when treatment effects are homogeneous across cohorts and over time. This is rarely defensible. Default choices by language:

**R (preferred for DiD)**:
- `did` package (Callaway & Sant'Anna 2021) for ATT(g,t) with `att_gt()` → aggregate with `aggte()`
- `fixest::sunab()` for Sun & Abraham (2021) interaction-weighted estimator
- `did2s` for Gardner (2022) two-stage approach
- Use `fixest` for standard TWFE only as a comparison/baseline specification

**Python**:
- `pydid` for Callaway-Sant'Anna
- `linearmodels.PanelOLS` for basic TWFE (baseline only)
- For Sun-Abraham, implement manually or use R via `rpy2`

**Stata**:
- `csdid` for Callaway-Sant'Anna
- `eventstudyinteract` for Sun-Abraham
- `did_imputation` for Borusyak, Jaravel & Spiess (2024)
- `did_multiplegt_dyn` for de Chaisemartin & D'Haultfoeuille

### Event study plots
- Always show pre-treatment coefficients. Omit period t=-1 as reference.
- Include 95% confidence intervals (not standard error bars).
- Use `fixest::iplot()` or `ggplot2` with `geom_pointrange()`. In Python, matplotlib with `errorbar()`.
- If pre-trends look non-zero, run Rambachan & Roth (2023) sensitivity analysis via `HonestDiD` (R) before claiming parallel trends hold.

### Standard errors
- Cluster at the level of treatment assignment (Abadie, Athey, Imbens & Wooldridge 2023).
- If few clusters (<50), use wild cluster bootstrap: `fwildclusterboot` (R), `wildboottest` (Python/Stata).
- Report the number of clusters alongside every clustered standard error.

## Regression Discontinuity

- Use `rdrobust` (available in R, Stata, Python) for bandwidth selection and local polynomial estimation. MSE-optimal bandwidth by default, but always report CER-optimal as robustness.
- Manipulation test: `rddensity` (Cattaneo, Jansson & Ma 2020), not McCrary (2008) unless there's a specific reason.
- Always show: (1) RD plot with binned means + polynomial fit, (2) coefficient table with multiple bandwidths, (3) placebo cutoff tests, (4) covariate balance at the cutoff.
- Donut-hole specification as robustness (exclude observations very close to cutoff).
- Functional form: triangular kernel, local linear (p=1) as default. Local quadratic (p=2) as robustness.

## Instrumental Variables

- Report first-stage F-statistic. Use effective F from Montiel Olea & Pflueger (2013) for heteroskedastic/clustered errors, not the standard Cragg-Donald.
- If F < ~10 (or effective F below critical values), discuss weak instrument concerns. Consider Anderson-Rubin confidence sets.
- Discuss exclusion restriction in prose — this cannot be tested, only argued.
- Reduced form should always be shown alongside 2SLS.
- For overidentified models, report Hansen J test but note its well-known size distortions.

## Synthetic Control

- Use `Synth` or `tidysynth` (R), `SparseSC` for penalized approaches.
- Pre-treatment fit: report RMSPE. If pre-treatment fit is poor, flag this prominently.
- Inference: permutation/placebo tests (reassign treatment to each donor). Report rank and p-value.
- Always show: (1) treated vs synthetic trajectory, (2) gap plot, (3) placebo distribution.

## Table and Figure Standards

- All regression tables use `booktabs` formatting in LaTeX.
- Dependent variable mean in the table footer.
- Observation count and cluster count.
- Stars: `* p<0.10, ** p<0.05, *** p<0.01` (note: some journals want `* p<0.05, ** p<0.01, *** p<0.001` — check the target journal).
- Never report more than 3 decimal places for coefficients unless the scale demands it.
