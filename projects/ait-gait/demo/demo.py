"""Generate a synthetic motion signal, detect cycle markers, and score them."""

import argparse
import csv
import json
import math
import random
from pathlib import Path

SAMPLE_RATE = 50
DURATION_SECONDS = 12
TOLERANCE_SECONDS = 0.10


def generate_signal():
    rng = random.Random(2026)
    period = 1.1
    time = [index / SAMPLE_RATE for index in range(SAMPLE_RATE * DURATION_SECONDS)]
    reference = [0.55 + index * period for index in range(11)]
    signal = [
        -math.cos(2 * math.pi * (t - reference[0]) / period)
        + 0.12 * math.sin(0.7 * t)
        + rng.gauss(0, 0.05)
        for t in time
    ]
    return time, signal, reference


def detect_markers(time, signal):
    smoothed = [
        sum(signal[index - 2:index + 3]) / 5
        for index in range(2, len(signal) - 2)
    ]
    candidates = [
        index for index in range(1, len(smoothed) - 1)
        if smoothed[index] < -0.65
        and smoothed[index] <= smoothed[index - 1]
        and smoothed[index] < smoothed[index + 1]
    ]
    picked = []
    for index in sorted(candidates, key=smoothed.__getitem__):
        marker = time[index + 2]
        if all(abs(marker - previous) >= 0.55 for previous in picked):
            picked.append(marker)
    return sorted(picked)


def evaluate(reference, detected, tolerance):
    """Match markers one-to-one in chronological order."""
    i = j = 0
    errors = []
    while i < len(reference) and j < len(detected):
        delta = detected[j] - reference[i]
        if delta < -tolerance:
            j += 1
        elif delta > tolerance:
            i += 1
        else:
            errors.append(abs(delta) * 1000)
            i += 1
            j += 1
    matches = len(errors)
    return {
        "data_source": "synthetic",
        "matching_tolerance_seconds": tolerance,
        "reference_markers": len(reference),
        "detected_markers": len(detected),
        "matched_markers": matches,
        "false_positives": len(detected) - matches,
        "missed_markers": len(reference) - matches,
        "mean_absolute_timing_error_ms": round(sum(errors) / matches, 2) if matches else None,
        "reference_times_seconds": [round(value, 3) for value in reference],
        "detected_times_seconds": detected,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=Path("example"))
    args = parser.parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=True)
    time, signal, reference = generate_signal()
    detected = detect_markers(time, signal)
    report = evaluate(reference, detected, TOLERANCE_SECONDS)

    with (args.output_dir / "synthetic_signal.csv").open("w", newline="") as file:
        writer = csv.writer(file, lineterminator="\n")
        writer.writerow(("time_s", "synthetic_signal_arbitrary_units"))
        writer.writerows((f"{t:.2f}", f"{value:.6f}") for t, value in zip(time, signal))
    report_text = json.dumps(report, indent=2) + "\n"
    (args.output_dir / "results.json").write_text(report_text, encoding="utf-8")
    print(report_text, end="")


if __name__ == "__main__":
    main()
