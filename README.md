# ESP32 ADC Characterization & Calibration

Measuring how far the ESP32's built-in 12-bit ADC is from ideal, finding where the errors come from, and correcting them with a lookup-table calibration, using only the chip itself: its 8-bit DAC drives the ADC through a single loopback wire.




https://github.com/user-attachments/assets/82d47b48-48fc-4d76-a3c3-3defeaccb12d

*Turning the potentiometer sweeps the DAC. The bottom row (LUT) stays close to zero error while the naive and eFuse rows drift. At DAC code 0 all methods are off because the ADC's dead zone hides voltages below ~100 mV.*



## Results at a glance

Error vs. the DAC reference, measured on a **separate sweep** that was not used to build the calibration:

| Conversion method | Max \|error\| | RMS error |
|---|---|---|
| Naive (`raw / 4095 × 3.3 V`) | 241.7 mV | 154.7 mV |
| Factory eFuse calibration (`analogReadMilliVolts`) | 140.0 mV | 67.7 mV |
| **LUT calibration (this project)** | **10.3 mV** | **2.5 mV** |

> **Reference caveat:** all errors are measured against the DAC's nominal output (`code / 255 × 3300 mV`). The DAC itself is not ideal, so these numbers show how well the ADC tracks the DAC, not absolute accuracy. Verifying the DAC with an external multimeter is the next step (see [Limitations](#limitations-and-next-steps)).

## Setup

| Item | Details |
|---|---|
| Board | ESP32 DevKit, ESP32-D0WD-V3 (rev 3.1), Vref calibration in eFuse |
| Loopback | GPIO25 (DAC1) → GPIO34 (ADC1_CH6), one jumper wire |
| ADC settings | 12-bit, default attenuation (full ~0–3.1 V range), 64 samples averaged per point |
| Live demo | 10 kΩ potentiometer on GPIO35 sets the DAC code; SSD1306 128×64 OLED on I²C (SDA = GPIO21, SCL = GPIO22) |
| Analysis | Python (NumPy, Matplotlib, pySerial) |

ADC1 is used on purpose: ADC2 cannot be used while Wi-Fi is active.

## Method

1. **Sweep:** the firmware steps the DAC through all 256 codes. At each code it waits 5 ms, then takes 64 ADC readings and reports the mean raw code, its standard deviation, the eFuse-calibrated millivolts and (after calibration) the LUT millivolts.
2. **Characterize:** fit a straight line over the linear part of the transfer curve and look at the deviation and the noise.
3. **Calibrate:** invert the measured transfer curve (raw code → DAC voltage) by interpolation and store it as a 4096-entry `uint16_t` table in flash (`adc_lut.h`, 8 KB).
4. **Validate:** run a fresh sweep with the table on the ESP32 and compare naive, eFuse and LUT readings against the DAC reference.

## Findings

![Transfer curve, deviation from a linear fit, and noise](data/sweep_cal.png)

- **Dead zone at the bottom.** The ADC reads exactly 0 (with zero noise) for DAC codes 0–3. Voltages below roughly 100 mV are invisible to it. In this region the eFuse function still returns about 142 mV: that is the calibration's offset, not a measurement.
- **Upper-range nonlinearity.** Above about DAC code 210 the reading bends upward, away from the line, by up to ~240 LSB, and it saturates at 4095 around code 252.
- **Mid-range linearity.** Over DAC codes ~9–205, the deviation from a straight line stays within about ±18 LSB.
- **Periodic steps every 64 DAC codes.** There are sharp downward steps at DAC codes 64 and 192 (and possibly a smaller one at 128), with a sawtooth pattern between them. The ADC readings at these points are not special values for the ADC, so the steps are more likely to come from the DAC's major-carry transitions (e.g. 63 → 64 = `0b00111111` → `0b01000000`). This is a hypothesis, not yet confirmed independently.
- **Noise.** The standard deviation of a single reading is about 10–20 LSB across most of the range and up to ~30 LSB near the top, with no input filtering capacitor.
- **eFuse calibration vs. DAC reference.** The eFuse error is an almost straight, tilted line (from about +120 mV to −140 mV). A linear error points to an offset/gain mismatch rather than nonlinearity. Either the eFuse calibration or the nominal DAC reference is off; an external measurement is needed to tell which.

## Calibration results

![Error of each method on a held-out sweep](data/calibration_eval.png)

The lookup table removes the curvature and the repeatable DAC steps. What is left is mostly random noise, which is why the LUT stays within a few millivolts when it is tested on a different sweep. The largest remaining error (10.3 mV) is at the DAC step near code 63.

## Limitations and next steps

- [ ] **External reference:** measure the DAC output with a multimeter at a few codes, correct the reference (offset and gain), and rebuild the LUT. This turns "tracks the DAC" into absolute accuracy.
- [ ] **Separate DAC and ADC errors:** repeat the low-range sweep with 0 dB attenuation (more linear, ~0–1 V range) to check whether the steps at multiples of 64 stay.
- [ ] **Input filtering:** add a 100 nF capacitor from GPIO34 to GND and compare noise before and after.
- [ ] **Dynamic test:** generate a sine wave with the DAC, sample it, and estimate SNR and ENOB with an FFT.
- [ ] The LUT is specific to this chip and this setup and is not expected to transfer to another board.

## Repository structure

```
firmware/
  adc_sweep/adc_sweep.ino   sweep firmware (serial commands: s, d<n>, r)
  adc_live/adc_live.ino     live OLED demo
analysis/
  sweep_analyze.py          capture a sweep over serial and plot it
  calibrate.py              build adc_lut.h and compare methods
data/                       raw sweeps (CSV) and plots
media/                      demo video / GIF
```

`adc_lut.h` is generated from your own sweep and is not committed. Each chip needs its own.

## How to reproduce

1. Connect GPIO25 to GPIO34 with a jumper wire.
2. Flash `firmware/adc_sweep`. Without `adc_lut.h` in the sketch folder it compiles and runs uncalibrated.
3. Capture a sweep:
   ```
   python3 analysis/sweep_analyze.py --port /dev/cu.usbserial-XXXX --out data/sweep_cal.csv
   ```
4. Build the table, then copy the generated `adc_lut.h` into both sketch folders:
   ```
   python3 analysis/calibrate.py --cal data/sweep_cal.csv
   ```
5. Re-flash, take a second sweep, and evaluate:
   ```
   python3 analysis/sweep_analyze.py --port /dev/cu.usbserial-XXXX --out data/sweep_eval.csv
   python3 analysis/calibrate.py --cal data/sweep_cal.csv --eval data/sweep_eval.csv
   ```
