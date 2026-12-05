// StepAhead – test 1.6 (visual): motor buzz vs accelerometer on the Serial Plotter
// WIRING - Arduino Nano ESP32 (3.3 V logic: never put 5 V on a GPIO pin)
//   No. 29 LIS2DH accelerometer (SEN0224), I2C addr 0x18: SDA -> A4, SCL -> A5, VCC -> 3.3V, GND -> GND
//   No. 9 Vibration motor module (DFR0440): signal -> D5 (PWM), VCC -> VBUS (5 V from USB), GND -> GND
#include <Wire.h>
const int MOTOR = D5, MOTOR_PWM = 255;
const uint8_t ADDR = 0x18;
uint32_t nextSample; unsigned long lastPulse = 0, phaseStart = 0; bool on = false;

void writeReg(uint8_t r, uint8_t v){ Wire.beginTransmission(ADDR); Wire.write(r); Wire.write(v); Wire.endTransmission(); }

void setup() {
  Serial.begin(115200); delay(1500);
  pinMode(MOTOR, OUTPUT); Wire.begin();
  writeReg(0x20, 0x57); writeReg(0x23, 0xA8);
  nextSample = micros();
}

void loop() {
  unsigned long now = millis();
  if (now - phaseStart >= 5000) { on = !on; phaseStart = now; }          // 5 s off, 5 s on
  if (on && now - lastPulse >= 588) lastPulse = now;
  bool buzz = on && (now - lastPulse < 150);
  analogWrite(MOTOR, buzz ? MOTOR_PWM : 0);

  if ((int32_t)(micros() - nextSample) < 0) return;
  nextSample += 10000;
  Wire.beginTransmission(ADDR); Wire.write(0x28 | 0x80); Wire.endTransmission(false);
  Wire.requestFrom((int)ADDR, 6);
  float s = 0;
  for (int i = 0; i < 3; i++) { uint8_t lo = Wire.read(), hi = Wire.read(); float v = ((int16_t)((hi << 8) | lo) >> 4) * 4.0f; s += v * v; }
  Serial.print("accel_minus_1g:"); Serial.print(sqrtf(s) - 1000);   // ~0 when still
  Serial.print(",motor:"); Serial.println(buzz ? 200 : 0);           // shows when it buzzes
}