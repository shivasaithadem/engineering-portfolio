# Independent gait-cycle detection demo

This standalone Python example detects one marker per cycle in a simulated motion signal. It uses a fixed-seed periodic waveform with drift and noise, a five-sample moving average, and local-minimum detection with minimum spacing between markers. It was written independently for the portfolio.

## Run it

Use Python 3 with its standard library.

```sh
python demo.py --output-dir example
```

- [Synthetic signal CSV](example/synthetic_signal.csv) contains 12 seconds of samples at 50 Hz.
- [Evaluation JSON](example/results.json) contains the simulated reference times, detected times, and scoring results.

All 11 simulated markers matched within 100 ms, with a mean absolute timing error of 15.45 ms. These figures describe the generated waveform only. The example has no validation on participant recordings.
