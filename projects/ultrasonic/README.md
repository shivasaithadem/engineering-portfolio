# Ultrasonic uroflowmeter

A non-contact ultrasonic sensor measures liquid level. The prototype converts distance readings to volume and estimates flow from changes in volume over time.

## Ultrasonic flow simulation

![Simulated ultrasonic readings, estimated cumulative volume, and estimated flow compared with the simulated reference](uroflow_plot.webp)

The [example CSV](uroflow_data.csv) contains 427 simulated ultrasonic distance readings. The analysis flags invalid readings and outliers, resamples the signal, converts distance to cumulative volume, and estimates flow from the change in volume over time. The red curve labeled “Measured flow” in the supplied plot is the estimate from simulated sensor readings.

### Run the demo

Run the [Python script](uroflow_sim.py) from the project folder.

```sh
python -m pip install numpy pandas matplotlib
python uroflow_sim.py
```

The command generates `uroflow_data.csv` and `uroflow_plot.png`. To analyze the supplied CSV directly, run `python uroflow_sim.py uroflow_data.csv`.

[Read the portfolio case study](https://shiva-sai-thadem-portfolio.groovy-crow-4079.chatgpt.site/projects/ultrasonic/)
