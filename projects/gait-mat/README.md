# Capacitive gait analysis mat

A multiplexed capacitive sensing mat maps measurements to physical positions to visualize foot loading during walking.

## Real prototype photos

![Four photos of the capacitive mat at heel contact, foot flat, and heel rise](prototype-photos.webp)

## Simulated heatmap

![Simulated 8 × 8 capacitance maps across four snapshots, with a total capacitance change trace](capacitive_mat_heatmap.webp)

The [CSV dataset](capacitive_mat_data.csv) contains 80 simulated frames sampled at 50 Hz. Each row includes a frame number, timestamp in milliseconds, phase label, and 64 sensor readings in simulated counts. Grid row 0 is the toe end and row 7 is the heel end.

### Reproduce the simulation

Run the [Python script](capacitive_mat_sim.py) from this folder or from a separate output folder.

```sh
python -m pip install numpy pandas matplotlib
python capacitive_mat_sim.py
```

The script writes `capacitive_mat_data.csv` and `capacitive_mat_heatmap.png` to the current directory.

[Read the portfolio case study](https://shiva-sai-thadem-portfolio.groovy-crow-4079.chatgpt.site/projects/gait-mat/)
