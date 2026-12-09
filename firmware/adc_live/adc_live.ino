// ESP32 ADC characterization - live OLED demo
//
// Turn the potentiometer -> it sets the DAC output -> the ADC reads it back
// through the loopback wire -> the OLED shows naive / eFuse / LUT readings
// and each one's error vs. the DAC reference.
//
// Wiring:
//   D25 -> D34                     (loopback wire, unchanged)
//   Potentiometer: outer legs to 3V3 and GND, middle leg to D35
//   OLED (SSD1306, I2C): GND->GND, VCC->3V3, SCL->D22, SDA->D21
//
// Needs adc_lut.h (from analysis/calibrate.py) in this sketch folder,
// and the "Adafruit SSD1306" library (installs Adafruit GFX with it).

#include <Wire.h>
#include <Adafruit_GFX.h>
#include <Adafruit_SSD1306.h>
#include "adc_lut.h"

const int   DAC_PIN = 25;
const int   ADC_PIN = 34;
const int   POT_PIN = 35;
const int   SAMPLES = 64;
const float VREF_MV = 3300.0;   // same DAC reference assumption as calibrate.py

Adafruit_SSD1306 display(128, 64, &Wire, -1);
bool oledOk = false;
int dacCode = -1;

int readPotCode() {
  long sum = 0;
  for (int i = 0; i < 16; i++) sum += analogRead(POT_PIN);
  return (int)((sum / 16) * 255 / 4095);
}

void setup() {
  Serial.begin(115200);
  analogReadResolution(12);
  oledOk = display.begin(SSD1306_SWITCHCAPVCC, 0x3C);
  if (!oledOk) Serial.println("OLED not found - check wiring (SDA=D21, SCL=D22)");
}

void loop() {
  // Follow the knob, ignoring 1-code jitter.
  int code = readPotCode();
  if (dacCode < 0 || abs(code - dacCode) > 1) {
    dacCode = code;
    dacWrite(DAC_PIN, dacCode);
    delay(5);
  }

  double rawSum = 0, mvSum = 0, lutSum = 0;
  for (int i = 0; i < SAMPLES; i++) {
    int r = analogRead(ADC_PIN);
    rawSum += r;
    lutSum += ADC_LUT_MV[r];
    mvSum  += analogReadMilliVolts(ADC_PIN);
  }
  float raw   = rawSum / SAMPLES;
  float efuse = mvSum / SAMPLES;
  float lut   = lutSum / SAMPLES;
  float ref   = dacCode / 255.0 * VREF_MV;
  float naive = raw / 4095.0 * VREF_MV;

  Serial.printf("dac=%d ref=%.0f naive=%.0f efuse=%.0f lut=%.0f\n",
                dacCode, ref, naive, efuse, lut);

  if (oledOk) {
    display.clearDisplay();
    display.setTextSize(1);
    display.setTextColor(SSD1306_WHITE);
    display.setCursor(0, 0);
    display.printf("DAC %3d  ref %4.0fmV", dacCode, ref);
    display.drawFastHLine(0, 10, 128, SSD1306_WHITE);
    display.setCursor(0, 14);
    display.print("method    mV    err");
    display.setCursor(0, 26);
    display.printf("naive  %5.0f  %+5.0f", naive, naive - ref);
    display.setCursor(0, 38);
    display.printf("eFuse  %5.0f  %+5.0f", efuse, efuse - ref);
    display.setCursor(0, 50);
    display.printf("LUT    %5.0f  %+5.0f", lut, lut - ref);
    display.display();
  }

  delay(150);
}
