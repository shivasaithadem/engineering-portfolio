"""Train a 1D CNN on right-foot accelerometry in HuGaDB format."""

import argparse
import json
import re
from pathlib import Path
from zipfile import ZipFile

import numpy as np
from numpy.lib.stride_tricks import sliding_window_view

CLASSES = ("Level walking", "Stair ascent", "Stair descent")
ACTIVITY_IDS = (1, 3, 4)
WINDOW = 128
STRIDE = 64
KERNEL = 17
FILTERS = 24
SEED = 42


def read_windows(archive_path):
    windows, labels, subjects = [], [], []
    columns = ["RF_acc_x", "RF_acc_y", "RF_acc_z"]
    with ZipFile(archive_path) as archive:
        for name in sorted(archive.namelist()):
            file = Path(name)
            match = re.fullmatch(r"HuGaDB_v1_.+_(\d+)_(\d+)\.txt", file.name)
            if not match:
                continue
            with archive.open(name) as stream:
                header = stream.readline().decode("utf-8-sig")
                while header.startswith("#"):
                    header = stream.readline().decode("utf-8-sig")
                fields = header.split()
                if not fields:
                    continue
                if len(fields) != 39:
                    raise ValueError(f"Expected 39 columns in {file.name}")
                data = np.loadtxt(stream, dtype=np.float32, ndmin=2,
                                  usecols=[fields.index(c) for c in columns] + [38])
            if data.size == 0:
                continue
            activity = data[:, -1]
            cuts = np.flatnonzero(np.diff(activity)) + 1
            boundaries = np.r_[0, cuts, len(data)]
            for start, end in zip(boundaries[:-1], boundaries[1:]):
                label = int(activity[start])
                if label not in ACTIVITY_IDS or end - start < WINDOW:
                    continue
                spans = sliding_window_view(data[start:end, :3], WINDOW, axis=0)
                segments = spans[::STRIDE].transpose(0, 2, 1)
                windows.append(segments)
                labels.extend([ACTIVITY_IDS.index(label)] * len(segments))
                subjects.extend([int(match[1])] * len(segments))
    if not windows:
        raise ValueError("No eligible windows found in the HuGaDB v1 ZIP.")
    return np.concatenate(windows), np.array(labels), np.array(subjects)


def patches(windows):
    spans = sliding_window_view(windows, KERNEL, axis=1)
    return spans.transpose(0, 1, 3, 2).reshape(len(windows), WINDOW - KERNEL + 1, -1)


def forward(windows, weights):
    kernel, bias, head, intercept = weights
    inputs = patches(windows)
    activations = np.maximum(inputs @ kernel + bias, 0)
    peak = activations.argmax(axis=1)
    pooled = np.concatenate((activations.mean(axis=1), activations.max(axis=1)), axis=1)
    logits = pooled @ head + intercept
    probability = np.exp(logits - logits.max(axis=1, keepdims=True))
    probability /= probability.sum(axis=1, keepdims=True)
    return probability, inputs, activations, peak, pooled


def gradients(windows, labels, weights, class_weights):
    probability, inputs, activations, peak, pooled = forward(windows, weights)
    row = np.arange(len(labels))
    probability[row, labels] -= 1
    sample_weight = class_weights[labels]
    delta = probability * (sample_weight / sample_weight.sum())[:, None]
    pooled_delta = delta @ weights[2].T
    mean_delta, peak_delta = np.split(pooled_delta, 2, axis=1)
    slope = np.broadcast_to(mean_delta[:, None, :] / activations.shape[1], activations.shape).copy()
    slope[row[:, None], peak, np.arange(FILTERS)] += peak_delta
    slope *= activations > 0
    kernel_delta = inputs.reshape(-1, KERNEL * 3).T @ slope.reshape(-1, FILTERS)
    return kernel_delta, slope.sum(axis=(0, 1)), pooled.T @ delta, delta.sum(axis=0)


def score(windows, labels, weights):
    predicted = np.concatenate([forward(batch, weights)[0].argmax(axis=1)
                                for batch in np.array_split(windows, max(1, len(windows) // 128))])
    matrix = np.zeros((3, 3), dtype=int)
    np.add.at(matrix, (labels, predicted), 1)
    denominator = matrix.sum(axis=0) + matrix.sum(axis=1)
    f1 = np.divide(2 * matrix.diagonal(), denominator, out=np.zeros(3), where=denominator > 0)
    return {
        "accuracy": round(float(np.trace(matrix) / matrix.sum()), 6),
        "macro_f1": round(float(f1.mean()), 6),
        "per_class_f1": dict(zip(CLASSES, f1.round(6).tolist())),
        "confusion_matrix": matrix.tolist(),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dataset", type=Path, help="HuGaDB v1 ZIP or the bundled synthetic demo ZIP")
    parser.add_argument("--output", type=Path, default=Path("results.json"))
    args = parser.parse_args()

    with ZipFile(args.dataset) as archive:
        synthetic = "synthetic-demo.txt" in archive.namelist()
    x, y, subjects = read_windows(args.dataset)
    rng = np.random.default_rng(SEED)
    participants = rng.permutation(np.unique(subjects))
    if len(participants) < 8:
        raise ValueError("At least eight participants are required.")
    train, validation, test = participants[:-6], participants[-6:-3], participants[-3:]
    masks = [np.isin(subjects, group) for group in (train, validation, test)]
    if any(len(np.unique(y[mask])) != len(CLASSES) for mask in masks):
        raise ValueError("Every split must contain all three activities.")
    train_x = x[masks[0]]
    mean = train_x.mean(axis=(0, 1))
    scale = np.maximum(train_x.std(axis=(0, 1)), 1e-6)
    x = (x - mean) / scale
    train_x, val_x, test_x = [x[mask] for mask in masks]
    train_y, val_y, test_y = [y[mask] for mask in masks]

    normal = lambda shape, scale: (rng.standard_normal(shape) * scale).astype(np.float32)
    weights = [normal((KERNEL * 3, FILTERS), 0.14), np.zeros(FILTERS, dtype=np.float32),
               normal((2 * FILTERS, 3), 0.12), np.zeros(3, dtype=np.float32)]
    moments = [np.zeros_like(weight) for weight in weights]
    squares = [np.zeros_like(weight) for weight in weights]
    counts = np.bincount(train_y)
    class_weights = (len(train_y) / (len(CLASSES) * counts)).astype(np.float32)
    step = 0
    best_f1 = -1
    for epoch in range(1, 26):
        order = rng.permutation(len(train_y))
        for start in range(0, len(order), 64):
            batch = order[start:start + 64]
            step += 1
            for w, m, v, g in zip(weights, moments, squares, gradients(train_x[batch], train_y[batch], weights, class_weights)):
                m *= 0.9
                m += 0.1 * g
                v *= 0.999
                v += 0.001 * g * g
                w -= 0.002 * (m / (1 - 0.9 ** step)) / (np.sqrt(v / (1 - 0.999 ** step)) + 1e-8)
        validation_metrics = score(val_x, val_y, weights)
        if validation_metrics["macro_f1"] > best_f1:
            best_f1 = validation_metrics["macro_f1"]
            best_weights = [weight.copy() for weight in weights]
            best_epoch = epoch

    dataset_name = "Synthetic Smart Socks demo" if synthetic else "HuGaDB v1"
    report = {"dataset": dataset_name, "seed": SEED, "window_samples": WINDOW,
              "stride_samples": STRIDE, "class_order": CLASSES, "selected_epoch": best_epoch,
              "split": {name: {"participants": sorted(group.tolist()), "windows": int(mask.sum())}
                        for name, group, mask in zip(("train", "validation", "test"), (train, validation, test), masks)},
              "validation": score(val_x, val_y, best_weights),
              "test": score(test_x, test_y, best_weights)}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(report, indent=2) + "\n"
    args.output.write_text(text, encoding="utf-8")
    print(text, end="")


if __name__ == "__main__":
    main()
