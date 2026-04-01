# Interpretation Guide: From Diagnostics to Action

This guide maps diagnostic findings to concrete actions on the data product,
the model, or the operational deployment.

---

## Decision Framework

Every diagnostic finding leads to one of four action categories:

1. **Feature engineering** — add, transform, or remove features
2. **Label refinement** — change the definition of the target variable or the cohort
3. **Model adjustment** — change algorithm, hyperparameters, or model structure
4. **Operational decision** — change threshold, program design, or communication

The key discipline is: **diagnose before prescribing**. Each finding below
includes the diagnostic question to ask before taking action.

---

## Cross-tabs: What the razones tell you

### High ratio (>2x), substantively valid
- **Meaning**: Model prioritizes entities with this characteristic. Domain
  expert confirms this makes sense.
- **Diagnostic question**: Is this feature causally relevant, or is it a proxy?
- **Action**: No corrective action needed. Use for **narrative construction** —
  this is how you explain to the decision-maker what the model "looks for."
- **Communication**: "The model prioritizes entities whose [feature] is [ratio]x
  higher than the general population."

### High ratio (>2x), substantively suspicious
- **Meaning**: Model is using a feature that the domain expert doesn't endorse.
- **Diagnostic question**: Is this a leaky feature (data from the future)?
  Is it a proxy for a protected attribute? Is it an artifact of data coverage?
- **Actions (in order)**:
  1. Check temporal validity — could this feature contain post-outcome information?
  2. Check correlation with protected attributes (connect to Aequitas)
  3. Test removal: retrain without this feature and compare performance
     - If performance drops <2% → remove it, it was proxy/noise
     - If performance drops significantly → feature is informative but
       problematic. Discuss with stakeholder whether to keep it.
- **Communication**: Flag to decision-maker as a finding that requires
  policy judgment, not a technical decision.

### Ratio near 1x on a feature the expert considers important
- **Meaning**: Model doesn't differentiate on this dimension.
- **Diagnostic question**: Is the feature well-constructed? Is there enough
  variance? Is the temporal aggregation appropriate?
- **Actions**:
  1. Check missing rate for this feature among positives vs negatives
  2. Check if feature needs transformation (log, binning, interaction)
  3. Check temporal granularity — a 1-year average might wash out signal
     that exists at the 3-month level
  4. If feature is genuinely non-predictive in the data, accept it —
     domain intuition doesn't always match empirical reality

### High ratio but non-significant p-value
- **Meaning**: Small sample in one of the groups.
- **Action**: Do not use this ratio for decisions. Note the sample size
  limitation. If this feature matters, consider whether the evaluation
  cohort is large enough.

---

## Precision-Recall-k Curve: Reading the shape

### Flat from the start
- **Meaning**: Model has almost no discriminative capacity.
- **Diagnostic question**: Is the label too noisy? Are the features too weak?
  Is the base rate too low for the sample size?
- **Actions**:
  1. Verify label quality — how was the outcome defined? Is there
     systematic mislabeling?
  2. Check feature coverage — what fraction of entities have non-null
     values for the most important features?
  3. Consider if the problem is learnable at all with available data

### High precision at small k, sharp drop
- **Meaning**: Model identifies a small, high-confidence core but can't
  discriminate beyond it.
- **Diagnostic question**: What distinguishes the core from the "gray zone"?
- **Actions**:
  1. Run cross-tabs specifically for the core (top 5%) vs gray zone (5-20%)
  2. The features that differ between core and gray zone are your targets
     for engineering improvement
  3. Consider: do you need a second model for the gray zone?
- **Operational**: If intervention capacity exceeds the core size, tell
  the decision-maker that expanding the program requires accepting
  significantly lower precision.

### Flattening at k = N%
- **Meaning**: Beyond N%, model is no better than random for marginal entities.
- **Operational action**: Program should not be dimensioned beyond N% of
  the population. Resources beyond that are wasted.
- **Data product action**: If N% is too low for operational needs, the
  path forward is better features or better labels, not more tuning.

### Two models cross on the curve
- **Meaning**: Model A is better for small programs, Model B for large.
- **Action**: This is an operational choice, not a technical one. Present
  both curves to the decision-maker with their capacity marked.

---

## Error Tree: From rules to actions

### FP rule points to a feature not in the model
- **Meaning**: There exists a distinguishing characteristic that the model
  couldn't use because it wasn't available as a feature.
- **Action**: Engineer this feature into the data product and retrain.

### FP rule points to a feature in the model
- **Meaning**: The model uses this feature but not in the right way for
  this subgroup.
- **Actions**:
  1. Consider interaction features (this feature × another)
  2. Consider non-linear transforms
  3. Consider a separate model for this subgroup if it's large enough

### FN rule points to high missing-data rate
- **Meaning**: Model can't predict well because it has no information.
- **Actions**:
  1. Investigate why data is missing for this subgroup — is it systematic?
  2. If systematic (certain entities are never measured), this is a data
     coverage problem, not a modeling problem
  3. Consider fallback rules (business rules) for entities with low
     feature coverage

### FN rule points to label noise
- **Meaning**: These entities are labeled positive but the labeling process
  is unreliable for this subgroup.
- **Action**: Refine the label definition. This is a cohort/label problem,
  not a model problem.

### Error rule concentrates on a temporal period
- **Meaning**: Concept drift or data pipeline issue at a specific time.
- **Actions**:
  1. Investigate whether the data pipeline had issues during that period
  2. Check if external events changed the data-generating process
  3. Consider time-aware features or retraining schedule

---

## Calibration: When it matters

### Scores used only for ranking
- Calibration is informational only. Note it but don't act on it.

### Scores used as probabilities (risk communication, expected value calculations)
- **Overconfident model** (predicted > observed): Decision-maker is being
  told risks are higher than they are. May lead to over-intervention.
- **Underconfident model** (predicted < observed): Decision-maker is being
  told risks are lower than they are. May lead to under-intervention.
- **Action**: Apply Platt scaling or isotonic regression to the scores
  before presenting them as probabilities.

---

## Near-Miss Analysis: Threshold robustness

### Near-miss base rate ≈ prioritized base rate
- **Meaning**: Threshold is cutting through a region of similar entities.
  Small changes in score flip who gets intervened.
- **Actions**:
  1. Consider widening the intervention band
  2. If capacity is fixed, communicate to decision-maker that the
     specific entities near the threshold are essentially interchangeable
  3. Consider randomization in the near-miss zone for fairness

### Near-miss features indistinguishable from prioritized
- Same as above — entities are substantively similar.
- **Communication**: "The entities just below the cutoff look essentially
  identical to those just above it."

### Near-miss clearly distinct from prioritized
- **Meaning**: Threshold is in a good separation zone. Model is confident.
- **Action**: None needed. This is a healthy sign.

---

## Temporal Stability: Degradation patterns

### Linear decline
- **Meaning**: Gradual concept drift. Model is slowly aging.
- **Action**: Establish a retraining cadence based on the slope.
  If precision drops X% per month, retrain before it crosses your
  acceptable threshold.

### Sudden step-change
- **Meaning**: Structural break — something changed abruptly.
- **Actions**:
  1. Investigate: data pipeline change? Policy change? External event?
  2. If identifiable cause, consider adding a feature that captures it
  3. If the break is permanent, retrain on post-break data only

### Oscillation
- **Meaning**: Seasonal or cyclical patterns in the data.
- **Action**: Add temporal features (month, quarter, cycle phase) to the model.

---

## Combining diagnostics: the full picture

The diagnostics are most powerful when read together:

1. **Cross-tabs** tell you WHAT the model prioritizes
2. **Precision-recall-k** tells you HOW WELL it prioritizes
3. **Error tree** tells you WHERE it fails
4. **Calibration** tells you WHETHER to trust the scores
5. **Near-miss** tells you HOW ROBUST the threshold is
6. **Temporal stability** tells you HOW LONG it will work
7. **Jaccard** tells you WHETHER model choice matters
8. **Prototypes** give you CASES to show stakeholders

The narrative for the decision-maker weaves these together:
"The model identifies entities with [cross-tab narrative] at [precision]%
precision when you intervene on [k]% of the population, capturing [recall]%
of actual cases. It tends to make mistakes when [error tree rules]. The
boundary at [k]% is [robust/fragile]. Performance has been [stable/declining]
over the past [N] periods."
