// PARKED (Sun 6 Dec, 03:15): display stayed white on the UNO R4 (backlight on, no image), also with all 24 pin orders
// (tests/test_tft_find_pins). Code checked and fine; likely power (VCC 3.3V vs 5V) or wiring/resistors. Base station uses base_1_10_uno (16x2 LCD).
// StepAhead – base station with the 1.8" colour TFT (replaces the 16x2 LCD of base_1_10_uno). Same serial commands.
// WIRING - Arduino UNO R4 WiFi (5 V logic)
//   Joy-IT RB-TFT1.8 (ST7735R, 128x160, 3.3 V logic). Signals through 1 kOhm series resistors (or 1k/2k dividers):
//     D13 -[1k]- SCL   D11 -[1k]- SDA   D8 -[1k]- DC   D10 -[1k]- CS (display CS, next to RES)
//     VCC -> 3.3V   RES -> 3.3V   GND -> GND   SD-card pins (MISO, SCLK, MOSI, CS) not connected
//   No. 11 Digital speaker module (FIT0449): signal -> D9, VCC -> 5V, GND -> GND
//   No. 5 Push button (DFR0029): signal -> D2, VCC -> 5V, GND -> GND (idle LOW, pressed HIGH)
//   USB -> laptop or Pi 5: serial 115200, line ending "New Line"
// Commands (docs/protocol.md): ALERT,bpm  CLEAR  COUNT,n   ->  button sends LABEL,false_alarm
// Libraries: "Adafruit GFX Library" + "Adafruit ST7735 and ST7789 Library"
#include <SPI.h>
#include <Adafruit_GFX.h>
#include <Adafruit_ST7735.h>

const int TFT_CS = 10, TFT_DC = 8, TFT_RST = -1;     // RES is tied to 3.3V: software reset only
const int TFT_MOSI = 11, TFT_SCLK = 13;              // same wires as hardware SPI, but driven in software (slow + clean through the 1k resistors)
const int SPK = 9, BTN = 2;
// If red and blue are swapped or there are stripes at the edge: try INITR_GREENTAB or INITR_REDTAB
#define TFT_TAB INITR_BLACKTAB
Adafruit_ST7735 tft(TFT_CS, TFT_DC, TFT_MOSI, TFT_SCLK, TFT_RST);   // software SPI

String line = "";
bool alertOn = false;
int bpm = 102, count = 0;
unsigned long lastBeat = 0;
int lastStable, lastRead; unsigned long lastChange = 0;

void centered(const char *s, int y, int size, uint16_t col) {
  tft.setTextSize(size); tft.setTextColor(col);
  int w = strlen(s) * 6 * size;
  tft.setCursor((tft.width() - w) / 2, y); tft.print(s);
}

void showOK() {
  tft.fillScreen(0x0320);                               // dark green
  centered("StepAhead", 14, 2, ST77XX_WHITE);
  centered("OK", 50, 4, ST77XX_WHITE);
  char b[12]; snprintf(b, sizeof(b), "%d", count);
  centered(b, 100, 3, ST77XX_WHITE);
  centered("freezes today", 134, 1, ST77XX_WHITE);
}
void showAlert() {
  tft.fillScreen(ST77XX_RED);
  centered("FREEZE!", 24, 3, ST77XX_WHITE);
  centered("Step to", 78, 2, ST77XX_WHITE);
  centered("the beat", 100, 2, ST77XX_WHITE);
  char b[16]; snprintf(b, sizeof(b), "%d bpm", bpm);
  centered(b, 136, 1, ST77XX_WHITE);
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

void colourTest() {                                     // start-up check: frame, then red / green / blue
  tft.fillScreen(ST77XX_BLACK);
  tft.drawRect(0, 0, tft.width(), tft.height(), ST77XX_WHITE);
  centered("frame on", 66, 1, ST77XX_WHITE); centered("all 4 edges?", 80, 1, ST77XX_WHITE);
  delay(1500);
  const uint16_t c[3] = {ST77XX_RED, ST77XX_GREEN, ST77XX_BLUE};
  const char *n[3] = {"RED", "GREEN", "BLUE"};
  for (int i = 0; i < 3; i++) { tft.fillScreen(c[i]); centered(n[i], 70, 2, ST77XX_WHITE); delay(700); }
}

void setup() {
  Serial.begin(115200); delay(1500);
  pinMode(BTN, INPUT);
  lastStable = lastRead = digitalRead(BTN);
  tft.initR(TFT_TAB);
  tft.setRotation(0);                                   // portrait, 128 x 160
  colourTest();
  showOK();
  tone(SPK, 1000, 100);                                 // one short beep: speaker works
  Serial.println("BASE READY (TFT) - type ALERT,102 or CLEAR or COUNT,3");
}

void loop() {
  while (Serial.available()) {
    char ch = Serial.read();
    if (ch == '\n') { handle(line); line = ""; }
    else if (ch != '\r' && line.length() < 40) line += ch;
  }
  if (alertOn && millis() - lastBeat >= 60000UL / bpm) { lastBeat = millis(); tone(SPK, 1000, 80); }
  int r = digitalRead(BTN);
  if (r != lastRead) { lastRead = r; lastChange = millis(); }
  if (millis() - lastChange > 30 && r != lastStable) {
    lastStable = r;
    if (r == HIGH) Serial.println("LABEL,false_alarm");
  }
}
