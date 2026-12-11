# Reproduction benchmark

Cases: **5**  
Verdict accuracy: **100%**  
Reference recommendation agreement: **100%**

## Cases

| Case | Domain | Human label | Machine verdict | Match |
|---|---|---|---|---|
| distilbert-sst2 | nlp | REPRODUCED | REPRODUCED | yes |
| mimic3-benchmarks | clinical | INSUFFICIENT_EVIDENCE | INSUFFICIENT_EVIDENCE | yes |
| gcn-cora | graph_learning | REPRODUCED | REPRODUCED | yes |
| dlinear-etth1 | time_series | REPRODUCED | REPRODUCED | yes |
| fashion-mnist-mlp | computer_vision | REPRODUCED | REPRODUCED | yes |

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
| REPRODUCED | 0 | 0 | 0 | 0 | 4 |

## Limits

- The benchmark scores verdict agreement with human labels, not scientific novelty.
- A class with few examples has unstable precision/recall; read the confusion matrix too.
- Results are read from committed artifacts. The benchmark does not re-run experiments.
