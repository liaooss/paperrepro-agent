# Case: Breast Cancer Wisconsin (Diagnostic), SVM accuracy (tabular ML, L3 retrain)

A real scikit-learn SVM on the built-in WDBC data, compared with a numbered
table cell in a real arXiv paper.

| | |
|---|---|
| Paper | *Breast Cancer Diagnosis via Classification Algorithms*, Reihaneh Entezari, arXiv:1807.01334 (2018), [arXiv:1807.01334](https://arxiv.org/abs/1807.01334) |
| Claim | Table 2 "AUC (area under ROC curves)", row **SVM**, column **Accuracy** = **98%**; Table 1 row "SVM (Gaussian Radial Basis)" reports 0.01754386 test error = 2 misses / 114 test cases |
| Code | No author code release is used. The harness in this case directory is authored here; there is no upstream commit to pin. |
| Data | scikit-learn built-in `load_breast_cancer` (UCI WDBC): 569 rows × 30 features, 80/20 stratified split = 455 train / 114 test |
| Level | L3 — real training on the paper's dataset and split size |
| Status | **REPRODUCED** — accuracy 0.9825 vs paper 0.98, delta +0.25 points, MATCH |

## Result — real numbers from a real run

```
paper     accuracy 0.98   (arXiv:1807.01334 Table 2, SVM / Accuracy)
measured  accuracy 0.9825 (2 misses out of 114, exactly the Table 1 miss count)
delta     +0.25 points (tolerance_abs 2.0 points)
status    MATCH
run       ok
```

Verbatim from the run's own log (`result/attempt-1/artifacts/99-eval.log`):

```
dataset: load_breast_cancer rows=569 features=30 train=455 test=114 seed=42
misses: 2
accuracy: 0.9825
```

## How to reproduce

From a fresh clone, confirm the built-in data and an isolated interpreter with
scikit-learn (the recorded run used Python 3.14 + scikit-learn 1.10):

```bash
.scratch/bulk-a/ua-breast-cancer/.paperrepro-venv/Scripts/python.exe examples/cases/ua-breast-cancer/prepare.py
PYTHONPATH=src python -m paperrepro run \
  https://arxiv.org/abs/1807.01334 \
  --repo .scratch/bulk-a/ua-breast-cancer \
  --recipe examples/cases/ua-breast-cancer/recipe.json \
  --out examples/cases/ua-breast-cancer/result \
  --domain off
```

The harness `eval_breast_cancer.py` is shipped in the case directory and injected
via `harness_dir`. Training takes about 1.5 seconds of CPU.

## Risks and limits

- The paper says it randomly splits 569 samples into 455/114 but does not
  publish the seed; this run fixes seed 42 and stratifies the split.
- The paper selects SVM parameters from a finite grid via 10-fold CV without
  publishing the grid; this run uses sklearn's `SVC(C=1, gamma='scale')` with
  train-fitted `StandardScaler`, not a reconstructed grid search.
- The paper prints accuracy only to whole percent (98%); the tolerance of 2
  points matches that precision, not a claim of exact agreement.
- One split, one seed, one environment: no variance claim is made.
- The WDBC data is a public UCI dataset referenced via scikit-learn, not
  redistributed here.

## Licence

The upstream WDBC data is referenced, not redistributed. Upstream terms apply
to the data; the harness in this case is part of this repository.
