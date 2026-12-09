"""Capture a DAC->ADC loopback sweep from the ESP32 and plot it.

Usage:
    python sweep_analyze.py --port /dev/cu.usbserial-0001   # capture + plot
    python sweep_analyze.py --file sweep.csv                # plot a saved sweep
"""
import argparse
import time

import matplotlib.pyplot as plt
import numpy as np

FULL_SCALE = 4095


def capture(port: str, out_path: str) -> np.ndarray:
    import serial  # pyserial

    rows = []
    header = "code,raw_mean,raw_std,mv_mean"
    with serial.Serial(port, 115200, timeout=10) as ser:
        time.sleep(2)              # opening the port resets the ESP32
        ser.reset_input_buffer()
        ser.write(b"s\n")
        started = False
        while True:
            line = ser.readline().decode(errors="ignore").strip()
            if not line:
                raise RuntimeError("Timed out waiting for the sweep. Check port and wiring.")
            if line == "BEGIN":
                started = True
            elif line == "END":
                break
            elif started and line.startswith("code"):
                header = line
            elif started:
                rows.append([float(x) for x in line.split(",")])
    data = np.array(rows)
    np.savetxt(out_path, data, delimiter=",", header=header, comments="", fmt="%.3f")
    print(f"saved {len(data)} points to {out_path}")
    return data


def analyze(data: np.ndarray, out_png: str) -> None:
    code, raw, raw_std, mv = data[:, :4].T

    # Fit a straight line only where the ADC is not stuck at either end.
    # Stay below the upper bend (about DAC code 220) so it doesn't skew the fit.
    linear = (raw > 100) & (raw < 3000)
    slope, offset = np.polyfit(code[linear], raw[linear], 1)
    residual = raw - (slope * code + offset)   # deviation from the line, in ADC LSB

    print(f"linear region: DAC codes {int(code[linear].min())}..{int(code[linear].max())}")
    print(f"fit: raw = {slope:.3f} * code + {offset:.1f}")
    print(f"max |deviation| in linear region: {np.abs(residual[linear]).max():.1f} LSB")
    print(f"median noise (std): {np.median(raw_std):.2f} LSB")

    fig, ax = plt.subplots(3, 1, figsize=(8, 10), sharex=True)
    ax[0].plot(code, raw, ".", ms=3, label="measured")
    ax[0].plot(code, slope * code + offset, "--", label="linear fit")
    ax[0].set_ylabel("ADC raw code")
    ax[0].set_title("ESP32 DAC -> ADC loopback")
    ax[0].legend()

    ax[1].plot(code[linear], residual[linear], ".", ms=3)
    ax[1].axhline(0, color="gray", lw=0.8)
    ax[1].set_ylabel("deviation from line [LSB]")

    ax[2].plot(code, raw_std, ".", ms=3)
    ax[2].set_ylabel("noise std [LSB]")
    ax[2].set_xlabel("DAC code")

    for a in ax:
        a.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(out_png, dpi=150)
    print(f"plot saved to {out_png}")
    plt.show()


def main() -> None:
    p = argparse.ArgumentParser()
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--port", help="serial port of the ESP32")
    g.add_argument("--file", help="existing sweep CSV")
    p.add_argument("--out", default="sweep.csv")
    args = p.parse_args()

    if args.port:
        data = capture(args.port, args.out)
        png = args.out.rsplit(".", 1)[0] + ".png"
    else:
        data = np.loadtxt(args.file, delimiter=",", skiprows=1)
        png = args.file.rsplit(".", 1)[0] + ".png"
    analyze(data, png)


if __name__ == "__main__":
    main()
