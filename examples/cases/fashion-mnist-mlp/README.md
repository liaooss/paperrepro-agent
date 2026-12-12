# Case: Fashion-MNIST MLP benchmark (level L3)

A real, executed reproduction of the paper's supervised benchmark, using the
authors' IDX data and the scikit-learn configuration declared in Table 3.

| | |
|---|---|
| Paper | [arXiv:1708.07747](https://arxiv.org/abs/1708.07747) — Xiao, Rasul, Vollgraf, *Fashion-MNIST: a Novel Image Dataset for Benchmarking Machine Learning Algorithms* (2017) |
| Claim | Table 3, "Benchmark on Fashion-MNIST", `MLPClassifier`, Fashion column: **0.871** test accuracy (mean of 5 shuffles) |
| Release | [zalandoresearch/fashion-mnist](https://github.com/zalandoresearch/fashion-mnist), commit `b2617bb` |
| Level | L3 — trains the model from the released dataset; no pretrained weights |
| Licence | MIT — `LICENSE` at `b2617bb` (Copyright © 2017 Zalando SE) |

## Result

```
paper     0.871  (Table 3, fraction scale -> 87.10 points)
measured  0.8793 (seed 42, 60k train / 10k test -> 87.93 points)
delta     +0.83 points (tolerance_abs = 3.0 points)
status    within tolerance; authoritative status in result/results.json
```

The measured number is real, not a paper quote. It was produced by
`eval_mlp.py` on 60,000 training and 10,000 test images; the same command was
run by hand (`.scratch/realcases/fm/manual_eval.log`:
`data: train=60000 test=10000 seed=42`, `fit: n_iter=115 loss=0.027284`,
`accuracy: 0.8793`) and then by `paperrepro`. The log line that produced the
number is preserved under `result/artifacts/`.

Full report: [`result/run_report.md`](result/run_report.md) · raw metrics,
commands and outcomes: [`result/results.json`](result/results.json) ·
producing log: `result/artifacts/99-eval.log`.

## What was run

`eval_mlp.py` mirrors `benchmark/runner.py` and `benchmark/baselines.json` at
`b2617bb`:

1. load the four official IDX `.gz` files with the release's
   `utils/mnist_reader.py`;
2. fit `preprocessing.StandardScaler` on the training split and apply it to
   both splits (float32);
3. shuffle the training split with `sklearn.utils.shuffle(random_state=42)`;
4. fit `MLPClassifier(hidden_layer_sizes=(100,), activation='relu',
   random_state=42, max_iter=200)` and score the 10k test split;
5. print `accuracy: 0.8793` as the single machine-readable metric line.

Environment: Python 3.14, scikit-learn 1.10.0, numpy 2.5.5, scipy 1.18.1,
pandas 3.1.2. Wall clock about 51 s for training; 2 GB disk budget.

## Data

The four gz files were placed in `.scratch/realcases/fm/data/fashion/`
(downloaded from GitHub raw `zalandoresearch/fashion-mnist/master/data/fashion`;
the S3 mirror was unreachable from the sandbox):

| File | Bytes |
|---|---|
| `train-images-idx3-ubyte.gz` | 26,421,880 |
| `train-labels-idx1-ubyte.gz` | 29,515 |
| `t10k-images-idx3-ubyte.gz` | 4,422,102 |
| `t10k-labels-idx1-ubyte.gz` | 5,148 |

All four passed `gzip -t`; the test split decodes to `(10000, 784)` images and
`10000` labels. `utils/mnist_reader.py` is copied verbatim from commit
`b2617bb`. The data is not committed (26 MB is too large for an evidence repo);
`prepare.py` below fetches the exact SHA-256-verified bytes and is required
before re-running.

From a fresh clone, check out the fixed commit and prepare the data:

```bash
git clone --depth 1 https://github.com/zalandoresearch/fashion-mnist.git .scratch/realcases/fm
git -C .scratch/realcases/fm checkout b2617bb
python examples/cases/fashion-mnist-mlp/prepare.py --dest .scratch/realcases/fm
```

Prepare an isolated interpreter with scikit-learn / numpy / pandas (the recorded
run used Python 3.14 + scikit-learn 1.10.0). Note the harness
`eval_mlp.py` is shipped in this case directory and injected via `harness_dir`.
Then reproduce the full audit:

```bash
PYTHONPATH=src python -m paperrepro run https://arxiv.org/abs/1708.07747 \
  --repo ".scratch/realcases/fm" \
  --recipe "examples/cases/fashion-mnist-mlp/recipe.json" \
  --out "examples/cases/fashion-mnist-mlp/result" \
  --domain computer_vision
```

The large `train-images` file can take several minutes on a slow link;
`prepare.py` resumes interrupted downloads via HTTP Range and refuses to accept
a file whose checksum does not match.

## Risks and limits

- The paper's 0.871 is the **mean of five shuffles**; this run uses one fixed
  seed (42) for determinism. A single-seed value of 0.8793 is not evidence
  that the five-shuffle mean was reproduced exactly. `tolerance_abs=3.0`
  points was chosen to cover ordinary seed spread, and is deliberately
  generous; do not read a MATCH here as exact agreement.
- `compare.py` normalises both values to percentage points before taking the
  delta: 0.871 -> 87.10, 0.8793 -> 87.93, delta +0.83 points.
- The release used an older scikit-learn; this run uses 1.10.0. Default solver
  parameters may have changed since 2017. The protocol (scaling, shuffle,
  hyperparameters) was read from the release at `b2617bb`, not guessed.
- Sandbox adaptation only: `recipe.install` is empty because the reusable
  `.paperrepro-venv` already contains the dependencies and this sandbox denies
  the file deletions that `pip` needs for temporary directories. A
  `sitecustomize.py` inside that venv presets a workspace temp directory and
  makes throwaway cleanup tolerant; it changes no study artifact or number.
- One machine, one seed, one dependency resolution. A match here is evidence,
  not proof; quote the measured value, not the paper's, in comparisons.
