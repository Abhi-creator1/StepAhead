// StepAhead – TFT wiring finder for the UNO R4: tries every way the 4 signal wires could be swapped.
// The display signals go D13, D11, D10, D8 through 1k resistors to SCL, SDA, CS, DC (in some order).
// For each of the 24 orders the sketch initialises the display and fills it with a colour + a number.
// Watch the display: the attempt where it turns COLOURED shows the right order. Also printed on Serial (115200).
#include <Adafruit_GFX.h>
#include <Adafruit_ST7735.h>

const int P[4] = {13, 11, 10, 8};
const char *NAME[4] = {"SCL", "SDA", "CS", "DC"};

void setup() {
  Serial.begin(115200); delay(1500);
  Serial.println("=== TFT pin finder: watch the display, note the number when it shows colour ===");
  int perm[24][4], k = 0;
  for (int a = 0; a < 4; a++) for (int b = 0; b < 4; b++) for (int c = 0; c < 4; c++) for (int d = 0; d < 4; d++)
    if (a != b && a != c && a != d && b != c && b != d && c != d) { perm[k][0] = a; perm[k][1] = b; perm[k][2] = c; perm[k][3] = d; k++; }
  for (int i = 0; i < 24; i++) {
    int sclk = P[perm[i][0]], mosi = P[perm[i][1]], cs = P[perm[i][2]], dc = P[perm[i][3]];
    char b[64]; snprintf(b, sizeof(b), "#%2d  SCL<-D%d  SDA<-D%d  CS<-D%d  DC<-D%d", i + 1, sclk, mosi, cs, dc); Serial.println(b);
    for (int j = 0; j < 4; j++) pinMode(P[j], INPUT);
    Adafruit_ST7735 t(cs, dc, mosi, sclk, -1);
    t.initR(INITR_BLACKTAB);
    t.fillScreen(i % 2 ? ST77XX_BLUE : ST77XX_RED);
    t.setTextColor(ST77XX_WHITE); t.setTextSize(4); t.setCursor(30, 60); t.print(i + 1);
    delay(2500);
  }
  Serial.println("Done. Tell Claude which number showed colour.");
}
void loop() {}
