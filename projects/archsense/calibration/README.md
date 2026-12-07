# Bench calibration

Seven known masses from 30 to 80 g were paired with the corresponding force-sensitive resistor (FSR) readings. The observed pairs are in [bench-weights.csv](bench-weights.csv). The original calibration notes rounded the cubic fit to:

```text
estimated_mass_g = 5.254e-10 × x³ − 1.726e-5 × x² + 0.1931 × x − 694.1
```

Here, `x` is the recorded FSR value in this bench calibration. A cubic least-squares refit of the CSV reproduces the rounded coefficients. Use this fit only within the recorded range, 9,123–14,483. The bench reading scale was not documented and exceeds the 0–4,095 range of a single 12-bit ADC reading. The firmware retains its separate piecewise ADC calibration. A conversion between the two scales has not been established.

The [exploratory calibration plot](../images/exploratory-calibration-plot.webp) uses separate plotted axes and a different cubic fit. Its displayed R² of 0.96606 applies to that plot.
