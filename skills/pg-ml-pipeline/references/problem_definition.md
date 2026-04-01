# Problem Definition Reference

The most important step in the entire ML pipeline. Everything downstream —
features, labels, evaluation, deployment — depends on getting these five
questions right.

## The Five Questions

### 1. Entity: What are we predicting about?

An entity is a *thing* that exists across time and that we make decisions about.
It must have a **stable identifier** — the same entity observed at different
times must be recognizable as the same entity.

Good entities:
- Container (identified by container number or booking ID)
- Person (identified by CURP, RFC, or internal ID)
- Legal case (identified by case number)
- Electoral section (identified by section code)
- Facility / location (identified by registry or code)

Bad entities (unstable identifiers):
- "A shipment" (if the same physical container gets multiple shipment IDs)
- "A transaction" (transactions don't persist — they're events, not entities)
- "A complaint" (complaints are events that happen to entities like people or facilities)

**Test**: Can you observe this entity at multiple points in time and ask
"what has happened to it so far?" If yes, it's a good entity.

### 2. Outcome event: What happens that we want to predict?

The outcome must be:
- **Observable**: you can determine whether it happened from data
- **Time-stamped**: you know *when* it happened
- **Binary or quantifiable**: it either happened or didn't (for classification),
  or it has a measurable magnitude (for regression)

Good outcomes:
- Container held for extended inspection (>72 hours) — binary
- Case results in conviction — binary
- Time to container departure — regression / survival
- Customer churns (no purchase in 90 days) — binary
- Voter turnout below threshold — binary

**Non-events matter too**: if you define "extended_inspection" as the outcome,
you also need to know about containers that were *not* inspected for an
extended period. This absence of the outcome event defines the negative class.

### 3. Decision point: When do we need the prediction?

This is the moment when a human (or system) needs to act. The prediction
must be available *at this moment* — which means all features must be
computable from data available before this point.

Examples:
- Container arrives at port → decision: which containers to inspect first
- Legal case is filed → decision: which cases need urgent attention
- Monthly review of electoral sections → decision: where to allocate observers

The decision point determines the **as-of date** for each prediction. All
features use only events before this date. The label uses events after this date.

### 4. Action: What will someone do differently?

This is the most neglected question. If no one will act differently based on
the prediction, the model is useless regardless of its accuracy.

Good actions:
- Route high-risk containers to immediate physical inspection
- Assign experienced prosecutors to high-priority cases
- Deploy additional observers to sections with predicted anomalies

**Capacity constraint**: the action must be scarce. If you can inspect every
container, you don't need a prioritization model. The model is valuable because
it helps allocate *limited* inspection capacity.

This also determines evaluation metrics: if you can only inspect the top 10%,
then precision@10% is the metric that matters, not AUC.

### 5. Label timespan: How far ahead are we predicting?

The label window defines the period after the as-of date during which the
outcome must occur to count as positive.

- Too short: miss outcomes that take time to manifest
- Too long: model is less actionable (prediction too far ahead to be useful)

Examples:
- "Extended inspection within 7 days of arrival" — tight, operational
- "Case conviction within 2 years of filing" — long, strategic
- "Voter irregularity in next election cycle" — event-driven

## How These Questions Shape the Pipeline

| Question | Determines |
|---|---|
| Entity | `ontology.entities` table, entity_type |
| Outcome event | Label definition, `ontology.events` event_type |
| Decision point | As-of dates, feature temporal boundary |
| Action | Evaluation metrics (precision@k), deployment interface |
| Label timespan | Label window, temporal split configuration |

## Common Mistakes

**Mistake: Defining the entity too broadly.**
"Predict fraud for all transactions." Transactions are events, not entities.
The entity might be "account" or "merchant" — predict whether an *account*
will have a fraudulent transaction.

**Mistake: Outcome that isn't observable in data.**
"Predict customer satisfaction." Unless you have survey data with timestamps,
you can't label this. Use a proxy: "predict customer complaint within 30 days."

**Mistake: Decision point that doesn't match reality.**
"Predict at time of data load." But the human makes decisions during the
weekly team meeting. The as-of date should be the meeting date.

**Mistake: No action or unbounded capacity.**
"We want to know which students are at risk." But what will you *do*?
If the answer is "counsel them" — how many counselors? That capacity
determines the threshold and metric.

**Mistake: Label timespan mismatched with action horizon.**
If the action is "inspect within 48 hours" but the label window is "1 year,"
the model optimizes for something different from the operational need.
