// StepAhead – test 5.5 step B: which sensor axis is forward / vertical / lateral on the shin? (for ml/axis_map.py)
// WIRING - Arduino Nano ESP32: No. 29 LIS2DH (SEN0224) SDA -> A4, SCL -> A5, VCC -> 3.3V, GND -> GND
// Wear the pod on the shin as at the demo. Serial Monitor 115200.
//   Phase 1 (10 s): stand still  -> mean x/y/z; the axis near +-1000 mg is VERTICAL (sign so it reads +1000).
//   Phase 2 (10 s): walk slowly forward a few steps -> the axis with the biggest swing (besides vertical) is FORWARD.
//   Phase 3 (8 s): bend the knee forward and HOLD (shin tilted ~30 deg forward) -> sign of FORWARD:
//     tilting forward points the forward axis slightly down, so it must read MORE NEGATIVE than standing.
#include <Wire.h>
const uint8_t ADDR = 0x18;
void wr(uint8_t r, uint8_t v) { Wire.beginTransmission(ADDR); Wire.write(r); Wire.write(v); Wire.endTransmission(); }
void readXYZ(float *a) {
  Wire.beginTransmission(ADDR); Wire.write(0x28 | 0x80); Wire.endTransmission(false); Wire.requestFrom((int)ADDR, 6);
  for (int i = 0; i < 3; i++) { uint8_t lo = Wire.read(), hi = Wire.read(); a[i] = ((int16_t)((hi << 8) | lo) >> 4) * 4.0f; }
}
void phase(const char *title, int seconds, double *mean, double *sd) {
  Serial.printf("\n>>> %s for %d s, starting in 3 s ...\n", title, seconds); delay(3000); Serial.println(">>> GO");
  double s[3] = {0}, s2[3] = {0}; long n = 0; uint32_t t0 = millis(), next = micros();
  while (millis() - t0 < (uint32_t)seconds * 1000) {
    if ((int32_t)(micros() - next) < 0) continue; next += 10000;      // 100 Hz
    float a[3]; readXYZ(a); n++;
    for (int i = 0; i < 3; i++) { s[i] += a[i]; s2[i] += (double)a[i] * a[i]; }
  }
  for (int i = 0; i < 3; i++) { mean[i] = s[i] / n; sd[i] = sqrt(s2[i] / n - mean[i] * mean[i]); }
  Serial.printf("    %ld samples   mean x %6.0f  y %6.0f  z %6.0f mg   movement (std) x %5.0f  y %5.0f  z %5.0f mg\n",
                n, mean[0], mean[1], mean[2], sd[0], sd[1], sd[2]);
}
void setup() {
  Serial.begin(115200); delay(2000); Wire.begin();
  wr(0x20, 0x57); wr(0x23, 0xA8);                                    // 100 Hz, +-8 g, high-res
  Serial.println("=== 5.5 axis mapping (pod on the shin) ===");
  double m1[3], s1[3], m2[3], s2[3], m3[3], s3[3];
  phase("PHASE 1: STAND STILL", 10, m1, s1);
  phase("PHASE 2: WALK SLOWLY FORWARD", 10, m2, s2);
  phase("PHASE 3: BEND THE KNEE FORWARD AND HOLD STILL", 8, m3, s3);
  const char *ax = "xyz";
  int v = 0; for (int i = 1; i < 3; i++) if (fabs(m1[i]) > fabs(m1[v])) v = i;
  int f = -1; for (int i = 0; i < 3; i++) if (i != v && (f < 0 || s2[i] > s2[f])) f = i;
  int l = 3 - v - f;
  int sv = m1[v] > 0 ? 1 : -1;
  double dF = m3[f] - m1[f];                       // change of the forward axis when leaning forward
  int sf = dF < 0 ? 1 : -1;                        // must get more negative when leaning forward
  Serial.printf("\nRESULT\n  vertical = %c (sign %+d, reads %.0f mg standing)\n", ax[v], sv, m1[v]);
  Serial.printf("  forward  = %c (sign %+d): %c changed by %+.0f mg when leaning forward%s\n", ax[f], sf, ax[f], dF,
                fabs(dF) < 100 ? "   WARNING: small change, lean further and repeat" : "");
  Serial.printf("  lateral  = %c (sign +1, not checked; the features do not depend on it)\n", ax[l]);
  Serial.printf("\nFor ml/axis_map.py:\n  MAPPING = {\"fwd\": (\"%c\", %+d), \"vert\": (\"%c\", %+d), \"lat\": (\"%c\", +1)}\n",
                ax[f], sf, ax[v], sv, ax[l]);
  Serial.println("Send all lines to Claude.");
}
void loop() {}
