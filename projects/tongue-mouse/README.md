# Tongue-controlled assistive mouse

This bench prototype explores a hands-free way to move a computer cursor. An MPU6050 senses how its mounting angle changes, and an nRF52840 running Zephyr and Nordic's Bluetooth HID service sends relative X/Y mouse movement to a paired host. The current milestone is Bluetooth cursor control on the bench.

**Signal path:** MPU6050 → I²C → nRF52840 → neutral calibration and cursor mapping → Bluetooth LE HID → computer cursor.

## MPU6050 bench prototype

| Component | What it does |
| --- | --- |
| MPU6050 | Supplies three-axis acceleration readings. The firmware checks the sensor identity and uses the device at I²C address `0x68`. |
| nRF52840 | Reads the sensor over the board's `i2c1` devicetree node, processes the readings, and sends cursor movement. |
| Bluetooth host | Receives signed relative X/Y movement through the standard HID mouse interface. |

The code reads six consecutive accelerometer bytes, decodes signed X, Y, and Z samples, and uses X and Y for cursor control. It configures the gyroscope range during initialization. Gyroscope readings and sensor fusion are absent from the cursor calculation.

## How the firmware turns tilt into movement

1. **Set neutral.** After a two-second settling period, the code attempts 100 readings, 10 ms apart. It requires at least 80 valid samples and averages their X and Y values as the neutral reference. Rebooting repeats calibration.
2. **Smooth the signal.** Each filtered axis uses three parts of the previous filtered value and one part of the new measurement. The firmware subtracts the neutral baseline to obtain a signed deflection.
3. **Apply the dead zone and gain.** The code ignores the first 300 counts of deflection, then adds one report step for every 220 counts of residual deflection. Integer truncation means the first nonzero step occurs at 520 counts of absolute deflection. Each axis is capped at ±12 steps per report. X is unchanged and Y is inverted to match the prototype orientation.
4. **Send relative movement.** The loop sleeps for 20 ms after processing, giving an upper bound of about 50 sensor-processing iterations per second. Report timing also depends on processing and the BLE connection. Reports are sent only for nonzero movement once the connection reaches BLE security level L2. The firmware handles HID report mode and boot mouse mode. The button byte stays zero in normal reports, so clicking and scrolling are outside this version's scope.

At rest, changing the mounting angle changes how gravity projects onto X and Y. Holding a deflection therefore continues to move the cursor. A sideways shift at a fixed angle may register briefly while accelerating, but the code does not estimate sustained translation or position.

## Schematic

[![KiCad schematic of the compact ICM-45605 SPI front-end draft](schematic.webp)](schematic.webp)

The image shows the **ICM-45605 SPI front-end draft** for a later compact board. It shows the bench interface and sensor circuit. The **MPU6050 code in this repository runs over I²C** on the existing bench prototype. The schematic is a partial design draft.

## Prototype source

The [supplied prototype firmware](firmware/main.c) is the Zephyr application source. Building it also requires the board target, project-level configuration for I²C and Nordic HIDS, and a devicetree configuration matching the actual SDA/SCL wiring. The supplied file requests an encrypted Bluetooth connection and auto-confirms numeric pairing for the bench demo. Restrict tests to a controlled bench setup with a known host. This project documents a bench prototype for future assistive use.

References: [MPU6050 register map](https://invensense.tdk.com/wp-content/uploads/2015/02/MPU-6000-Register-Map.pdf) · [Nordic BLE HID mouse sample](https://nrfconnectdocs.nordicsemi.com/ncs/latest/nrf/samples/bluetooth/peripheral_hids_mouse/README.html)

[Read the portfolio case study](https://shiva-sai-thadem-portfolio.groovy-crow-4079.chatgpt.site/projects/tongue-mouse/)
