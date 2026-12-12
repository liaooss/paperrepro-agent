# Reproduction benchmark

Cases: **6**  
Verdict accuracy: **100%**  
Reference recommendation agreement: **100%**

## Cases

| Case | Domain | Human label | Machine verdict | Match | Paper | Measured | Delta (points) |
|---|---|---|---|---|---:|---:|---:|
| distilbert-sst2 | nlp | REPRODUCED | REPRODUCED | yes | 91.3 | 91.06 | -0.24 |
| mimic3-benchmarks | clinical | INSUFFICIENT_EVIDENCE | INSUFFICIENT_EVIDENCE | yes | 0.91 | — | — |
| gcn-cora | graph_learning | REPRODUCED | REPRODUCED | yes | 81.5 | 82.9 | 1.4 |
| dlinear-etth1 | time_series | REPRODUCED | REPRODUCED | yes | 0.375 | 38.414 | 0.914 |
| fashion-mnist-mlp | computer_vision | REPRODUCED | REPRODUCED | yes | 0.871 | 87.93 | 0.83 |
| perovskite-tau | scientific_ml | REPRODUCED | REPRODUCED | yes | 0.92 | 91.67 | -0.33 |

## Per-class precision / recall

| Verdict | Precision | Recall |
|---|---:|---:|
| BLOCKED | 0.00 | 0.00 |
| INSUFFICIENT_EVIDENCE | 1.00 | 1.00 |
| NOT_REPRODUCED | 0.00 | 0.00 |
| PARTIALLY_REPRODUCED | 0.00 | 0.00 |
| REPRODUCED | 1.00 | 1.00 |

## Confusion matrix

| expected \ predicted | BLOCKED | INSUFFICIENT_EVIDENCE | NOT_REPRODUCED | PARTIALLY_REPRODUCED | REPRODUCED |
|---|---:|---:|---:|---:|---:|
| BLOCKED | 0 | 0 | 0 | 0 | 0 |
| INSUFFICIENT_EVIDENCE | 0 | 1 | 0 | 0 | 0 |
| NOT_REPRODUCED | 0 | 0 | 0 | 0 | 0 |
| PARTIALLY_REPRODUCED | 0 | 0 | 0 | 0 | 0 |
| REPRODUCED | 0 | 0 | 0 | 0 | 5 |

## Limits

- The benchmark scores verdict agreement with human labels, not scientific novelty.
- A class with few examples has unstable precision/recall; read the confusion matrix too.
- A high agreement figure is **not** proof that the tool is correct: this sample is small and the human labels were assigned by the same analysis of the committed evidence. Independent labels on a larger sample are needed to claim accuracy.
- Paper/Measured/Delta are copied verbatim from each case's `outcomes[0]` (measured and delta are in the tool's normalised points; MSE-style metrics are scaled by 100). An em dash means the run produced no value.
- Results are read from committed artifacts. The benchmark does not re-run experiments.
