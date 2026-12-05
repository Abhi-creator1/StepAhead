// StepAhead – test 1.7: speaker on the Uno R4 (D9)
// WIRING - Arduino UNO R4 (5 V logic)
//   No. 11 Digital speaker module (FIT0449): signal -> D9, VCC -> 5V, GND -> GND (volume: knob on the module)
// Metronome version (102 bpm) of the 1.7 test.
const int SPK = 9;

void setup() {
  Serial.begin(115200); delay(1500);
  Serial.println("1) Single beep 1 kHz, 100 ms");
  tone(SPK, 1000, 100); delay(1500);
}

void loop() {
  Serial.println("2) Metronome 102 beats per minute, 10 s");
  unsigned long t0 = millis();
  while (millis() - t0 < 10000) { tone(SPK, 1000, 80); delay(588); }   // 588 ms = 102 bpm
  Serial.println("--- pause 5 s ---");
  delay(5000);
}
