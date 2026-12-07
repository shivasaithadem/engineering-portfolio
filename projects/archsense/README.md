# ArchSense insole for arch-index estimation

ArchSense is a wearable insole prototype for estimating arch index during standing and walking. Seven force-sensitive resistors (FSRs) sample plantar loading across the heel, midfoot, and forefoot. The force-based estimate uses the midfoot's share of the total force measured by the sensors.

[Portfolio case study](https://shiva-sai-thadem-portfolio.groovy-crow-4079.chatgpt.site/projects/archsense/index.html)

## Insole design and sensor placement

![Insole design views and layered sensor assembly](images/insole-design.webp)

![Plantar loading illustration and candidate sensor placements](images/sensor-placement.webp)

The design images show several prototype layouts. The sketch reads seven FSRs on multiplexer channels 9–15. It preserves the original calculation's grouping, which uses F3 and F7 for the midfoot numerator. Verify those channel assignments against the physical insole because the comments in the original sketch and the placement drawings use different labels.

## Electronics and prototype

![Prototype insole, force sensors and assembled electronics](images/circuit-and-insole-prototype.webp)

![Front, rear and side views of the prototype insole during fit checks](images/worn-prototype.webp)

[Prototype wiring drawing](images/prototype-wiring.webp). Check the supply and signal levels before wiring. Keep the multiplexer output and ESP32 logic within their respective input limits, and keep GPIO34 within the configured ADC measurement range. The 5 V rail in the drawing must never reach GPIO34 directly. See the [Espressif ADC reference](https://docs.espressif.com/projects/arduino-esp32/en/latest/api/adc.html).

## Calibration

[Calibration procedure and cubic fit](calibration/README.md) · [Bench measurements (CSV)](calibration/bench-weights.csv)

![Exploratory project calibration plot with experimental points and a cubic fit](images/exploratory-calibration-plot.webp)

The exploratory plot and the seven bench measurements use different scales and fit coefficients. The firmware uses its own piecewise calibration for 12-bit ADC counts.

## ESP32 firmware

Open [ArchSense.ino](firmware/ArchSense/ArchSense.ino) in Arduino IDE, select the matching ESP32 board, and open Serial Monitor at 115200 baud. The multiplexer select pins are GPIO18, GPIO27, GPIO26, and GPIO33. The analog input is GPIO34. The sketch targets one sweep every 100 ms under light load.

Serial output works by default. To enable the local Wi-Fi access point and its `GET /data` endpoint, create a local `secrets.h` next to the sketch and define `ARCHSENSE_AP_PASSWORD` as your own 8–63 character string. The sketch prints the access-point IP to Serial when Wi-Fi starts. Keep the password file local.

| Output | Interpretation |
| --- | --- |
| `SAI` | Current frame's midfoot-to-total sampled force ratio. Use loaded frames from a stable standing trial to estimate static arch index. |
| `MeanDA` and `PeakDA` | Mean and maximum frame ratios across loaded samples since boot. |
| `CDAI` | Sum of midfoot readings divided by the sum of total readings across loaded samples. |
| `CMF` | Running sum of calibrated midfoot readings in calibration-output units. It has no elapsed-time weighting. |

The running metrics reset on reboot and do not automatically segment individual steps. Use separate trial windows to compare standing and walking captures.
