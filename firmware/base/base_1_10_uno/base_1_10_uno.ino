// StepAhead – 1.10: Uno R4 base station, serial commands
// WIRING - Arduino UNO R4 (5 V logic)
//   No. 32 16x2 RGB LCD (DFR0464 V2.0), I2C text 0x3E / backlight 0x2D: SDA -> SDA, SCL -> SCL, VCC -> 5V, GND -> GND
//   No. 11 Digital speaker module (FIT0449): signal -> D9, VCC -> 5V, GND -> GND
//   No. 5 Push button (DFR0029): signal -> D2, VCC + GND to the Uno (idle LOW, pressed HIGH)
//   USB -> laptop or Pi 5: serial 115200 baud, line ending "New Line"
// LCD No.32 (DFR0464, 0x2D) | Speaker No.11 (FIT0449) on D9 | Button No.5 (DFR0029) on D2
#include <Wire.h>
#include "DFRobot_RGBLCD1602.h"

const int SPK = 9, BTN = 2;
DFRobot_RGBLCD1602 lcd(0x2D, 16, 2);

String line = "";
bool alertOn = false;
int bpm = 102, count = 0;
unsigned long lastBeat = 0;
int lastStable, lastRead; unsigned long lastChange = 0;

void showOK() {
  lcd.clear(); lcd.setRGB(0, 200, 0);
  lcd.setCursor(0, 0); lcd.print("StepAhead  OK");
  lcd.setCursor(0, 1); lcd.print(count); lcd.print(" freezes today");
}
void showAlert() {
  lcd.clear(); lcd.setRGB(255, 0, 0);
  lcd.setCursor(0, 0); lcd.print("FREEZE!");
  lcd.setCursor(0, 1); lcd.print("Step to the beat");
}

void handle(String cmd) {
  cmd.trim();
  if (cmd.startsWith("ALERT")) {
    int c = cmd.indexOf(',');
    bpm = (c > 0) ? cmd.substring(c + 1).toInt() : 102;
    if (bpm < 30 || bpm > 200) bpm = 102;
    alertOn = true; lastBeat = 0; showAlert();
    Serial.print("OK ALERT bpm="); Serial.println(bpm);
  } else if (cmd == "CLEAR") {
    alertOn = false; noTone(SPK); showOK();
    Serial.println("OK CLEAR");
  } else if (cmd.startsWith("COUNT")) {
    int c = cmd.indexOf(',');
    count = (c > 0) ? cmd.substring(c + 1).toInt() : 0;
    if (!alertOn) showOK();
    Serial.print("OK COUNT "); Serial.println(count);
  } else if (cmd.length() > 0) {
    Serial.print("UNKNOWN: "); Serial.println(cmd);
  }
}

void setup() {
  Serial.begin(115200); delay(2000);
  pinMode(BTN, INPUT);
  lastStable = lastRead = digitalRead(BTN);
  lcd.init();
  showOK();
  Serial.println("BASE READY - type ALERT,102 or CLEAR or COUNT,3");
}

void loop() {
  // 1) read commands line by line
  while (Serial.available()) {
    char ch = Serial.read();
    if (ch == '\n') { handle(line); line = ""; }
    else if (ch != '\r' && line.length() < 40) line += ch;
  }
  // 2) metronome while alert is on
  if (alertOn && millis() - lastBeat >= 60000UL / bpm) {
    lastBeat = millis();
    tone(SPK, 1000, 80);
  }
  // 3) false-alarm button (debounced)
  int r = digitalRead(BTN);
  if (r != lastRead) { lastRead = r; lastChange = millis(); }
  if (millis() - lastChange > 30 && r != lastStable) {
    lastStable = r;
    if (r == HIGH) Serial.println("LABEL,false_alarm");
  }
}