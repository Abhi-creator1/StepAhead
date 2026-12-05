// StepAhead – test 1.5: vibration motor on D5
// WIRING - Arduino Nano ESP32 (3.3 V logic: never put 5 V on a GPIO pin)
//   No. 9 Vibration motor module (DFR0440): signal -> D5 (PWM), VCC -> VBUS (5 V from USB), GND -> GND
const int MOTOR = D5;

void setup() {
  Serial.begin(115200);
  delay(1500);
  pinMode(MOTOR, OUTPUT);
  Serial.println("Motor test start");
}

void pulseFor(int pwm, int ms) { analogWrite(MOTOR, pwm); delay(ms); analogWrite(MOTOR, 0); }

void loop() {
  Serial.println("1) ON/OFF full power, 1 s");
  digitalWrite(MOTOR, HIGH); delay(1000); digitalWrite(MOTOR, LOW); delay(1500);

  int levels[] = {80, 160, 255};
  for (int pwm : levels) {
    Serial.print("2) Strength PWM "); Serial.println(pwm);
    pulseFor(pwm, 1500); delay(1500);
  }

  Serial.println("3) Cue pattern: 150 ms buzz, 1.7 times per second, 5 s");
  unsigned long t0 = millis();
  while (millis() - t0 < 5000) { pulseFor(255, 150); delay(588 - 150); }   // 588 ms = 102 per minute
  Serial.println("--- pause 4 s ---\n");
  delay(4000);
}