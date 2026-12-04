# ML Problem Types — Detailed Examples

## Binary Classification

### Container Inspection Prioritization
- **Entity**: Container arriving at port
- **Event**: Extended inspection (held > 72 hours)
- **Decision point**: Moment of arrival
- **Label**: 1 if extended inspection within 7 days, 0 otherwise
- **Action**: Route to immediate inspection lane
- **Capacity**: 15% of arrivals can be immediately inspected
- **Key metric**: precision@15%

### Student Dropout Prediction
- **Entity**: Student enrolled in semester
- **Event**: Drops out (doesn't re-enroll)
- **Decision point**: Start of semester
- **Label**: 1 if student doesn't enroll next semester, 0 otherwise
- **Action**: Proactive advising outreach
- **Capacity**: Advisors can handle 50 students/month
- **Key metric**: precision@50 (absolute, not percentage)

## Early Warning System

### Facility Safety Violations
- **Entity**: Industrial facility
- **Event**: Critical safety violation
- **Decision point**: Monthly planning meeting
- **Label**: 1 if critical violation in next 6 months, 0 otherwise
- **Action**: Schedule preventive inspection
- **Lead time matters**: 6 months allows intervention; 1 week does not
- **Key metric**: detection rate with ≥ 3 month lead time

### Hospital Readmission
- **Entity**: Patient after discharge
- **Event**: Unplanned readmission
- **Decision point**: Moment of discharge
- **Label**: 1 if readmission within 30 days
- **Action**: Enhanced follow-up protocol
- **Key metric**: precision@20% (target top quintile of risk)

## Resource Prioritization / Inspection Targeting

### Restaurant Health Inspections
- **Entity**: Licensed restaurant
- **Event**: Health code violation found during inspection
- **Decision point**: Monthly inspection schedule creation
- **Label**: 1 if violation found at next inspection, 0 otherwise
- **Action**: Prioritize for inspection this month
- **Hard constraint**: 200 inspectors × 4 inspections/month = 800 capacity
- **Key metric**: precision@800 (absolute capacity)

### Tax Audit Selection
- **Entity**: Tax filing
- **Event**: Underreporting found during audit
- **Decision point**: Annual audit planning
- **Label**: 1 if underreporting > $10K found, 0 otherwise
- **Action**: Select for audit
- **Capacity**: Can audit 2% of filings
- **Key metric**: lift over random at 2%, total recovered amount

## Visit-Level Prediction

### Inspection Outcome Prediction
- **Entity**: Inspection visit (not facility!)
- **Event**: Violation found during this specific visit
- **Decision point**: When inspector arrives
- **Label**: 1 if this visit finds violation
- **Distinction**: Same facility can have multiple visits; predicting per-visit
- **Action**: Inform inspector which areas to focus on
- **Key metric**: precision@k% of visit pool

## Regression

### Customs Clearance Time
- **Entity**: Shipment at customs
- **Event**: Clearance completed
- **Decision point**: Shipment arrives at customs
- **Label**: Number of days until clearance (continuous)
- **Action**: Alert importers of expected delay, allocate resources
- **Key metric**: RMSE, MAE, prediction intervals
- **triage-pg**: native — allocation regression → `problem_type: regression_ranking` (prioritize the worst cases; lift@k primary)

### Demand Forecasting (level forecasting — distinct from allocation regression)
- **Entity**: Product-location pair
- **Event**: Sales transactions
- **Decision point**: Weekly replenishment planning
- **Label**: Units sold in next 7 days (continuous)
- **Action**: Order quantity decision
- **Key metric**: **WAPE** (primary; zero-robust, unlike MAPE) + **bias**
  (systematic over/under-forecast — compounds into over/under-stock) +
  **seasonal-naive skill score** (`RMSE_model / RMSE_seasonal_naive`; must be
  < 1 to be worth anything). MAPE / quantile-coverage@95 are secondaries.
- **triage-pg**: native — `problem_type: regression` (pure/level regression).
- **Note**: This is *level* forecasting — the predicted number is the
  deliverable — so error magnitude is primary, NOT lift@k. Routes to the
  `ml-evaluate` §4a **forecasting branch**, not the allocation/ranking
  leaderboard. (Contrast with "Customs Clearance Time" above, which is
  allocation regression: prioritize the worst cases → lift@k primary.)

## Survival / Time-to-Event

### Equipment Failure Prediction
- **Entity**: Machine/equipment unit
- **Event**: Failure requiring replacement
- **Decision point**: Maintenance scheduling (monthly)
- **Label**: Time until next failure (right-censored if still operating)
- **Action**: Schedule preventive maintenance
- **Key metric**: **C-index** — Harrell's at low censoring, **Uno's IPCW C**
  when censoring > ~50% (Harrell's is optimistically biased under heavy
  censoring); **time-dependent AUC(t)** at the maintenance horizon when the
  decision is horizon-bound; **integrated Brier score** + calibration gate
  when actual probabilities feed a downstream calc. See `ml-evaluate` §4b for
  the audition leaderboard and selection rules.
- **triage-pg**: native — `problem_type: survival` (survival-ready labels;
  scikit-survival estimators via the `survival` extra, C-index computed in-PG)
  for fitting; use **lifelines** (Cox PH, Weibull AFT) /
  **scikit-survival** for the censoring-aware evaluation metrics (IPCW C, AUC(t),
  IBS) that the in-PG evaluator doesn't cover — see `ml-evaluate` §4b.

## Reinforcement Learning

### Inspection Routing
- **Entity**: Inspector with daily route
- **State**: Current location, time, inspection results so far
- **Action**: Next facility to visit
- **Reward**: Violations found per day, weighted by severity
- **Framework**: Stable-baselines3, custom gym environment
- **triage-pg**: residue — RL is outside triage-pg (custom framework). Consider if resource prioritization (simpler) achieves the same goal.
