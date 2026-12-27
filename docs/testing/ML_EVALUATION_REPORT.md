# Priority and duplicate evaluation

The checked-in CSV contains 2,360 generated examples. The target is the output of the project's own priority rules. Seed 42 gives a stratified split of 1,770 training and 590 held-out rows. Only declared input features enter the pipeline. Preprocessing is fitted on training rows and feature combinations did not repeat across the CSV. The shared label-generating policy makes this a test of rule imitation. Independent Kerala incident labels and a time- or incident-separated external validation cohort are unavailable.

| Actual class | Predicted Critical | High | Medium | Low | Precision | Recall | F1 |
|---|---:|---:|---:|---:|---:|---:|---:|
| Critical | 203 | 0 | 0 | 0 | 1.000 | 1.000 | 1.000 |
| High | 0 | 262 | 0 | 0 | 1.000 | 1.000 | 1.000 |
| Medium | 0 | 0 | 115 | 0 | .991 | 1.000 | .996 |
| Low | 0 | 0 | 1 | 9 | 1.000 | .900 | .947 |

Held-out accuracy was 589/590 (99.83%). Macro precision, recall and F1 were .998, .975 and .986. Low had just 42 examples in the whole dataset and 10 in the holdout. There were zero observed misses among 203 **synthetic** Critical examples. This supplies no estimate of recall in an actual rescue. An unseen disaster category went through the fitted encoder. The ordinary web form validates missing structured inputs. Voice-only reports retain unknown fields and await human review. Integration tests exercise missing, damaged and disabled artifacts and preserve the recommendation when an authority overrides the final priority.

Seven deliberately selected text pairs illustrate review burden. Three were true positive candidates, one was a true negative, two were false negatives and one was a false positive against fictional household identities. The detector matched a spelling variation and same-language Malayalam. A very short description and an English/Malayalam translation were missed. Two distinct households using identical shelter wording were flagged. These are diagnostic examples, too few for population estimates. Time and distance cutoffs also have dedicated unit tests. A flag alone never deletes a report. Separate households can be attached to one incident. Explicit authority confirmation of a duplicate invokes the existing removal workflow.

Run `python -m tests.qa.evaluate` from the project root. The trainer writes the model to a temporary directory. Full metrics, class balance, feature-data digest and per-pair measurements are in [ml.json](results/ml.json).
