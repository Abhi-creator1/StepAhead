// StepAhead – test 1.4: LIS2DH on Nano ESP32 (no library needed)
// WIRING - Arduino Nano ESP32 (3.3 V logic: never put 5 V on a GPIO pin)
//   No. 29 LIS2DH accelerometer (SEN0224), I2C addr 0x18: SDA -> A4, SCL -> A5, VCC -> 3.3V, GND -> GND
#include <Wire.h>

uint8_t addr = 0;
unsigned long samples = 0, tCount = 0, tPrint = 0;
uint32_t nextSample;

void writeReg(uint8_t reg, uint8_t val) {
  Wire.beginTransmission(addr); Wire.write(reg); Wire.write(val); Wire.endTransmission();
}
int readReg(uint8_t reg) {
  Wire.beginTransmission(addr); Wire.write(reg);
  if (Wire.endTransmission(false) != 0) return -1;
  if (Wire.requestFrom((int)addr, 1) != 1) return -1;
  return Wire.read();
}

void setup() {
  Serial.begin(115200);
  delay(1500);
  Wire.begin();                       // SDA = A4, SCL = A5

  Serial.print("I2C devices found:");
  for (uint8_t a = 1; a < 127; a++) {
    Wire.beginTransmission(a);
    if (Wire.endTransmission() == 0) { Serial.print(" 0x"); Serial.print(a, HEX); }
  }
  Serial.println();

  for (uint8_t a : {0x18, 0x19}) {     // LIS2DH can be at either address
    addr = a;
    if (readReg(0x0F) == 0x33) break; // WHO_AM_I = 0x33 means LIS2DH
    addr = 0;
  }
  if (!addr) { Serial.println("LIS2DH NOT found - check wiring"); while (1) delay(1000); }
  Serial.print("LIS2DH found at 0x"); Serial.println(addr, HEX);

  writeReg(0x20, 0x57);   // 100 Hz, X/Y/Z on
  writeReg(0x23, 0xA8);   // +-8 g, high resolution (4 mg per step)
  nextSample = micros();
  tCount = tPrint = millis();
}

void loop() {
  if ((int32_t)(micros() - nextSample) < 0) return;
  nextSample += 10000;                // every 10 ms = 100 Hz

  Wire.beginTransmission(addr); Wire.write(0x28 | 0x80);
  Wire.endTransmission(false);
  Wire.requestFrom((int)addr, 6);
  int16_t raw[3];
  for (int i = 0; i < 3; i++) { uint8_t lo = Wire.read(), hi = Wire.read(); raw[i] = (int16_t)((hi << 8) | lo); }
  float x = (raw[0] >> 4) * 4.0f, y = (raw[1] >> 4) * 4.0f, z = (raw[2] >> 4) * 4.0f;  // in mg
  samples++;

  if (millis() - tPrint >= 200) {     // print 5 times a second so it's readable
    tPrint = millis();
    Serial.printf("X %6.0f mg   Y %6.0f mg   Z %6.0f mg\n", x, y, z);
  }
  if (millis() - tCount >= 10000) {   // every 10 s: real sample rate
    Serial.printf("--- %lu samples in 10 s (target 1000) ---\n", samples);
    samples = 0; tCount = millis();
  }
}
