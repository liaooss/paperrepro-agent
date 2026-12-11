"""Train the paper's Fashion-MNIST MLP and print its test accuracy.

This driver mirrors ``benchmark/runner.py`` in zalandoresearch/fashion-mnist
(commit b2617bb): load the official IDX files with ``utils/mnist_reader.py``,
standardize pixels with a StandardScaler fitted on the training split, shuffle
the training split, fit ``MLPClassifier(hidden_layer_sizes=(100,),
activation='relu')``, and score the 10k test split.

The paper averages five shuffles; here the shuffle and the classifier use one
fixed seed so the number is deterministic and auditable. The final line is the
only machine-readable metric:

    accuracy: 0.8xxx
"""

from __future__ import annotations

import argparse
import importlib.util
import sys
from pathlib import Path


def _load_reader(path: Path):
    spec = importlib.util.spec_from_file_location("fashion_mnist_reader", path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot import mnist_reader from {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", default="data/fashion", help="directory with the four IDX .gz files")
    parser.add_argument("--reader", default="utils/mnist_reader.py", help="path to the release's reader")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--max-iter", type=int, default=200)
    args = parser.parse_args()

    data_dir = Path(args.data)
    reader_path = Path(args.reader)
    if not reader_path.exists():
        # The harness is copied to .paperrepro-harness/; the release (and its
        # utils/) is the process working directory.
        reader_path = Path.cwd() / reader_path
    reader = _load_reader(reader_path)
    X_train, y_train = reader.load_mnist(str(data_dir), kind="train")
    X_test, y_test = reader.load_mnist(str(data_dir), kind="t10k")
    print(f"data: train={len(y_train)} test={len(y_test)} seed={args.seed}", flush=True)

    import numpy as np
    from sklearn.neural_network import MLPClassifier
    from sklearn.preprocessing import StandardScaler
    from sklearn.utils import shuffle

    # paper benchmark/runner.py: StandardScaler().fit(X_train), applied to both
    # splits. float32 keeps the peak memory well inside the recipe's 2 GB budget.
    scaler = StandardScaler().fit(X_train.astype(np.float32))
    X_train = scaler.transform(X_train.astype(np.float32))
    X_test = scaler.transform(X_test.astype(np.float32))
    X_train, y_train = shuffle(X_train, y_train, random_state=args.seed)

    clf = MLPClassifier(
        hidden_layer_sizes=(100,),
        activation="relu",
        random_state=args.seed,
        max_iter=args.max_iter,
    )
    clf.fit(X_train, y_train)
    score = float(clf.score(X_test, y_test))
    print(f"fit: n_iter={clf.n_iter_} loss={clf.loss_:.6f}", flush=True)
    print(f"accuracy: {score:.4f}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
