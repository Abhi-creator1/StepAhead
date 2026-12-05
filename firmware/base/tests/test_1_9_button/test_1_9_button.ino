// StepAhead – test 1.9: push button on the Uno R4 (D2), with debounce
// WIRING - Arduino UNO R4 (5 V logic)
//   No. 5 Push button (DFR0029): signal -> D2, VCC + GND to the Uno (idle LOW, pressed HIGH)
const int BTN = 2;
int lastStable, lastRead;
unsigned long lastChange = 0;
int presses = 0;

void setup() {
  Serial.begin(115200); delay(2000);
  pinMode(BTN, INPUT);
  lastStable = lastRead = digitalRead(BTN);
  Serial.print("Button idle level: "); Serial.println(lastStable == HIGH ? "HIGH" : "LOW");
}

void loop() {
  int r = digitalRead(BTN);
  if (r != lastRead) { lastRead = r; lastChange = millis(); }          // something changed
  if (millis() - lastChange > 30 && r != lastStable) {                 // stable for 30 ms
    lastStable = r;
    Serial.print("State changed to "); Serial.println(r == HIGH ? "HIGH" : "LOW");
    if (r == HIGH) { presses++; Serial.print("BUTTON pressed, count = "); Serial.println(presses); }
  }
}