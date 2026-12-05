// StepAhead – test 1.8: RGB LCD on the Uno R4 (finds the backlight address itself)
// WIRING - Arduino UNO R4 (5 V logic)
//   No. 32 16x2 RGB LCD (DFR0464 V2.0), I2C text 0x3E / backlight 0x2D: SDA -> SDA, SCL -> SCL, VCC -> 5V, GND -> GND
#include <Wire.h>
#include "DFRobot_RGBLCD1602.h"

DFRobot_RGBLCD1602 *lcd;

bool present(uint8_t a) { Wire.beginTransmission(a); return Wire.endTransmission() == 0; }

void setup() {
  Serial.begin(115200); delay(2000);
  Wire.begin();
  Serial.print("I2C devices:");
  for (uint8_t a = 1; a < 127; a++) if (present(a)) { Serial.print(" 0x"); Serial.print(a, HEX); }
  Serial.println();

  uint8_t rgb = 0x60;                                   // LCD version 1.0
  if (present(0x6B)) rgb = 0x6B;                        // version 1.1
  if (present(0x2D)) rgb = 0x2D;                        // version 2.0
  Serial.print("Using backlight address 0x"); Serial.println(rgb, HEX);

  lcd = new DFRobot_RGBLCD1602(rgb, 16, 2);
  lcd->init();
}

void show(const char *l1, const char *l2, int r, int g, int b) {
  lcd->clear(); lcd->setRGB(r, g, b);
  lcd->setCursor(0, 0); lcd->print(l1);
  lcd->setCursor(0, 1); lcd->print(l2);
}

void loop() {
  show("StepAhead", "Walking", 0, 200, 0);        delay(3000);   // green
  show("FREEZE!", "Step to the beat", 255, 0, 0); delay(3000);   // red
  show("StepAhead", "Standing still", 0, 80, 200); delay(3000);  // blue
}