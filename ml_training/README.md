# Emergency priority model card

**Intended use.** This Random Forest demonstrates advisory priority prediction in the academic prototype. The training labels come from a deterministic development policy. Agreement with that policy cannot establish real emergency triage performance.

## Dataset assessment

HumAID labels tweets with humanitarian topics. Its “requests or urgent needs” category does not distinguish the four requested priorities. [HumAID dataset](https://crisisnlp.qcri.org/humaid_dataset.html)

TREC Incident Streams does distinguish Critical, High, Medium and Low. Its unit of assessment is a tweet's importance to responders. It does not supply this platform's intake fields paired with human-approved request priorities. Neither source was used for training. [TREC Incident Streams study](https://trec.nist.gov/pubs/trec29/papers/UCD-CS.IS.pdf)

## Reproduction and data format

Run `python -m ml_training.train_priority` from the project root. It regenerates `data/synthetic_priority_v1.csv`, trains a 160-tree class-balanced forest, and replaces the development artifact and evaluation JSON in `models_artifacts/`. The JSON includes the scikit-learn version and hash of the canonical CSV. Random generation, the stratified split, and the estimator use seed 42.

Each CSV row represents one synthetic report. The feature contract is in `app/ml/priority.py`.

| Columns | Encoding |
| --- | --- |
| disaster_type, reported_severity, accessibility | Intake categories as strings. Accessibility includes Unknown. The fitted pipeline one-hot encodes categories and tolerates unseen values. |
| people_affected, trapped_count, children_count, elderly_count, other_vulnerable_count | Integer counts. Demographic groups are disjoint. Trapped people may be in any group. |
| has_medical_emergency, medical_required, rescue_required, shelter_required, food_required, water_required | Binary 0/1 indicators. Assistance flags correspond to positive intake quantities. |
| priority | One of critical, high, medium, low. Training target only. |
| provenance | Always synthetic in this dataset. Excluded from prediction. |

Numeric inputs pass through unchanged. The pipeline fits only on the training split. It uses no names, coordinates, contact information, request descriptions, later status, or authority decisions as predictors.

## Synthetic label and fallback rules

The first matching condition determines the recommendation. These thresholds are illustrative and have no field validation.

1. Critical if anyone is trapped or reported severity is Critical.
2. High if there is a medical emergency, rescue assistance is required, access is cut off, or reported severity is High.
3. Medium if reported severity is Moderate, access is difficult, medical assistance is requested, three or more vulnerable people are affected, or ten or more people are affected.
4. Low otherwise.

## Evaluation

After exact feature duplicates were removed, 1,770 rows were used for training and 590 for evaluation. The stored pipeline is the one evaluated. On the synthetic holdout, accuracy was 99.83%, macro precision 99.78%, macro recall 97.50%, and macro F1 98.58%. Critical recall was 203/203. Only ten Low cases appeared in the holdout.

| Actual / predicted | Critical | High | Medium | Low |
| --- | ---: | ---: | ---: | ---: |
| Critical | 203 | 0 | 0 | 0 |
| High | 0 | 262 | 0 | 0 |
| Medium | 0 | 0 | 115 | 0 |
| Low | 0 | 0 | 1 | 9 |

The generator uses the same rules as the fallback, so the holdout measures how well the forest learns those rules on new synthetic combinations. For real-world evaluation, collect authorized de-identified requests with independently reviewed labels, keep incidents separate across training and test sets, and measure Critical misses and per-class support again.
