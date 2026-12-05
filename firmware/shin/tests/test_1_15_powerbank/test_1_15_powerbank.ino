// StepAhead – test 1.15 v3: power bank endurance (Nano ESP32)
// WIRING - Arduino Nano ESP32 (3.3 V logic: never put 5 V on a GPIO pin)
//   No. 29 LIS2DH accelerometer (SEN0224), I2C addr 0x18: SDA -> A4, SCL -> A5, VCC -> 3.3V, GND -> GND
//   No. 9 Vibration motor module (DFR0440): signal -> D5 (PWM), VCC -> VBUS (5 V from USB), GND -> GND
//   Power: Nano ESP32 USB-C from the power bank
// No.29 LIS2DH (SEN0224) on A4/A5 | No.9 vibration motor (DFR0440) on D5
// v3: cue pulses at full power (255) so the motor starts reliably
#include <Wire.h>
#include <WiFi.h>
#include <Preferences.h>

const int MOTOR = D5, MOTOR_PWM = 255;          // short pulses need full power to start the motor
const uint8_t ADDR = 0x18;
Preferences prefs;
uint32_t boots, nextSample;
unsigned long samples = 0, lastSave = 0, lastScan = 0, slowWindows = 0;
bool motorOn = false;

void writeReg(uint8_t r, uint8_t v){ Wire.beginTransmission(ADDR); Wire.write(r); Wire.write(v); Wire.endTransmission(); }

void setMotor(bool on) {                       // only touch the PWM when the state changes
  if (on == motorOn) return;
  motorOn = on;
  analogWrite(MOTOR, on ? MOTOR_PWM : 0);
  if (on) Serial.println("BUZZ");
}

void setup() {
  Serial.begin(115200); delay(1500);
  pinMode(LED_BUILTIN, OUTPUT); pinMode(MOTOR, OUTPUT); analogWrite(MOTOR, 0);
  prefs.begin("endur", false);
  boots = prefs.getUInt("boots", 0) + 1; prefs.putUInt("boots", boots);
  Serial.println("=== 1.15 power bank test v3 ===");
  Serial.printf("Previous run lasted: %u s\n", prefs.getUInt("uptime", 0));
  Serial.printf("Slow 10-s windows in previous run: %u\n", prefs.getUInt("slow", 0));
  Serial.printf("Boot count (incl. this one): %u\n", boots);
  Serial.println("Type c + Enter to clear all counters before a new test.");
  prefs.putUInt("uptime", 0); prefs.putUInt("slow", 0);

  Wire.begin(); writeReg(0x20, 0x57); writeReg(0x23, 0xA8);   // 100 Hz, +-8 g
  WiFi.mode(WIFI_STA);                                         // radio on, like the real node
  nextSample = micros();
}

void loop() {
  unsigned long now = millis();
  if (Serial.available() && Serial.read() == 'c') {
    prefs.putUInt("boots", 0); prefs.putUInt("uptime", 0); prefs.putUInt("slow", 0);
    Serial.println("Counters cleared. Now unplug and connect the power bank.");
  }
  if (now - lastScan >= 30000) { lastScan = now; WiFi.scanNetworks(true); }   // keep Wi-Fi busy

  unsigned long t = now % 10000;                                             // every 10 s: 3 cue pulses
  setMotor(t < 150 || (t >= 588 && t < 738) || (t >= 1176 && t < 1326));

  digitalWrite(LED_BUILTIN, (now / 500) % 2);                                // heartbeat blink

  if ((int32_t)(micros() - nextSample) >= 0) {                               // read sensor at 100 Hz
    nextSample += 10000;
    Wire.beginTransmission(ADDR); Wire.write(0x28 | 0x80); Wire.endTransmission(false);
    Wire.requestFrom((int)ADDR, 6); while (Wire.available()) Wire.read();
    samples++;
  }
  if (now - lastSave >= 10000) {                                             // every 10 s: save progress
    lastSave = now;
    if (samples < 950) prefs.putUInt("slow", ++slowWindows);
    samples = 0;
    prefs.putUInt("uptime", now / 1000);
  }
}