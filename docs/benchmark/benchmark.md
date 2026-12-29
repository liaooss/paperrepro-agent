# Reproduction benchmark

Cases: **21**  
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
| smb-lte-blocked | nlp | BLOCKED | BLOCKED | yes | 45.3 | — | — |
| superconductor-tc | scientific_ml | REPRODUCED | REPRODUCED | yes | 0.92 | 92.24 | 0.24 |
| ua-breast-cancer | scientific_ml | REPRODUCED | REPRODUCED | yes | 0.98 | 98.25 | 0.25 |
| ua-pima-diabetes | scientific_ml | REPRODUCED | REPRODUCED | yes | 0.8021 | 80.52 | 0.31 |
| ua-uci-wine | scientific_ml | REPRODUCED | REPRODUCED | yes | 0.9815 | 98.15 | 0.0 |
| ua-wine-quality | scientific_ml | REPRODUCED | REPRODUCED | yes | 0.46216 | 46.758 | 0.542 |
| ub-concrete-rf | scientific_ml | REPRODUCED | REPRODUCED | yes | 0.903 | 90.31 | 0.01 |
| ub-concrete-svr | scientific_ml | REPRODUCED | REPRODUCED | yes | 0.643 | 64.29 | -0.01 |
| ub-energy-cooling-rf | scientific_ml | REPRODUCED | REPRODUCED | yes | 0.969 | 96.87 | -0.03 |
| ub-energy-heating-gp | scientific_ml | REPRODUCED | REPRODUCED | yes | 0.998 | 99.82 | 0.02 |
| uc-adult-income | scientific_ml | REPRODUCED | REPRODUCED | yes | 0.8816 | 87.46 | -0.7 |
| uc-iris-mlp | scientific_ml | REPRODUCED | REPRODUCED | yes | 0.956 | 95.56 | -0.04 |
| uc-wdbc-mlp | scientific_ml | REPRODUCED | REPRODUCED | yes | 0.9472 | 96.49 | 1.77 |
| uc-wine-gd | scientific_ml | REPRODUCED | REPRODUCED | yes | 0.9259 | 92.59 | 0.0 |
| pima-dcc-rf-not-reproduced | clinical | NOT_REPRODUCED | NOT_REPRODUCED | yes | 0.892 | 77.92 | -11.28 |

## Per-class precision / recall

| Verdict | Precision | Recall |
|---|---:|---:|
| BLOCKED | 1.00 | 1.00 |
| INSUFFICIENT_EVIDENCE | 1.00 | 1.00 |
| NOT_REPRODUCED | 1.00 | 1.00 |
| PARTIALLY_REPRODUCED | 0.00 | 0.00 |
| REPRODUCED | 1.00 | 1.00 |

## Confusion matrix

| expected \ predicted | BLOCKED | INSUFFICIENT_EVIDENCE | NOT_REPRODUCED | PARTIALLY_REPRODUCED | REPRODUCED |
|---|---:|---:|---:|---:|---:|
| BLOCKED | 1 | 0 | 0 | 0 | 0 |
| INSUFFICIENT_EVIDENCE | 0 | 1 | 0 | 0 | 0 |
| NOT_REPRODUCED | 0 | 0 | 1 | 0 | 0 |
| PARTIALLY_REPRODUCED | 0 | 0 | 0 | 0 | 0 |
| REPRODUCED | 0 | 0 | 0 | 0 | 18 |

## Limits

- The benchmark scores verdict agreement with human labels, not scientific novelty.
- A class with few examples has unstable precision/recall; read the confusion matrix too.
- A high agreement figure is **not** proof that the tool is correct: this sample is small and the human labels were assigned by the same analysis of the committed evidence. Independent labels on a larger sample are needed to claim accuracy.
- Paper/Measured/Delta are copied verbatim from each case's `outcomes[0]` (measured and delta are in the tool's normalised points; MSE-style metrics are scaled by 100). An em dash means the run produced no value.
- Results are read from committed artifacts. The benchmark does not re-run experiments.
