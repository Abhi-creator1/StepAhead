// StepAhead - shin node v1 (whole-pipeline test): real accelerometer -> freeze index on the ESP32 -> cue + UDP to the Pi
// Protocol: docs/protocol.md.  Wiring: firmware/WIRING.md (LIS2DH on A4/A5 at 0x18, motor on D5).
// This is the freeze-index detector (task 4.3 baseline). The ML model (5.5) later replaces computeP().
//
// Every 0.25 s: 2 s window of |acc| at 100 Hz -> band power 0.5-3 Hz (walking) and 3-8 Hz (trembling)
//   fi = ln(P_freeze / P_walk), p = logistic(fi). Standing still (low total power) gives p = 0.
// Cue: p > threshold in 2 windows in a row -> FREEZE_START + vibration 150 ms at 102 per minute
//      p < 0.3 for 1 s, or CANCEL from the Pi -> FREEZE_END.
// Samples taken while the motor is on are replaced by the previous sample (task 1.6 gating).
// Serial Monitor at 115200 prints fi, power and p every 0.25 s: use it to tune FI0 and POWER_MIN.
#include <Wire.h>
#include <WiFi.h>
#include <WiFiUdp.h>
#include <math.h>
#include "secrets.h"   // WIFI_SSID, WIFI_PASS, PI_IP  (copy secrets.example.h; do not push secrets.h)

// ---- tuning ----
float THRESH   = 0.80;   // p to start the cue (Pi can change it with THRESHOLD)
const float P_OFF   = 0.30;   // p below this for 1 s stops the cue
const float FI0     = 0.0;    // fi where p = 0.5  (fi > 0 means more 3-8 Hz than 0.5-3 Hz power)
const float FI_K    = 2.5;    // steepness of the logistic
const float POWER_MIN = 1500; // total band power (mg^2) below this = standing still, p = 0
const int   CUE_PWM = 255, CUE_ON_MS = 150, CUE_PERIOD_MS = 588;   // 102 per minute

// ---- hardware / protocol ----
const int MOTOR = D5;
const uint16_t PI_PORT = 5005, CMD_PORT = 5006;
const int FS = 100, N = 200, HOP = 25;          // 100 Hz, 2 s window, 0.25 s hop
uint8_t acc = 0;
WiFiUDP udp; IPAddress piIp;

float buf[N]; int head = 0, filled = 0, sinceHop = 0;
float cosT[N], sinT[N];
float lastMag = 1000;
uint32_t seq = 0; uint32_t nextSample;
bool cueOn = false, motorOn = false; unsigned long cueT0 = 0, suppressUntil = 0;
int above = 0, belowWins = 0;
float lastP = 0, lastFi = 0;

void wr(uint8_t r, uint8_t v) { Wire.beginTransmission(acc); Wire.write(r); Wire.write(v); Wire.endTransmission(); }
int rd(uint8_t r) { Wire.beginTransmission(acc); Wire.write(r); if (Wire.endTransmission(false)) return -1;
                    if (Wire.requestFrom((int)acc, 1) != 1) return -1; return Wire.read(); }

float readMag() {   // |acc| in mg
  Wire.beginTransmission(acc); Wire.write(0x28 | 0x80); Wire.endTransmission(false);
  if (Wire.requestFrom((int)acc, 6) != 6) return lastMag;
  int16_t raw[3];
  for (int i = 0; i < 3; i++) { uint8_t lo = Wire.read(), hi = Wire.read(); raw[i] = (int16_t)((hi << 8) | lo); }
  float x = (raw[0] >> 4) * 4.0f, y = (raw[1] >> 4) * 4.0f, z = (raw[2] >> 4) * 4.0f;
  return sqrtf(x * x + y * y + z * z);
}

void send(const char *j) { if (WiFi.status() == WL_CONNECTED) { udp.beginPacket(piIp, PI_PORT); udp.print(j); udp.endPacket(); } }
void event(const char *t) {
  char b[80]; snprintf(b, sizeof(b), "{\"t\":\"%s\",\"seq\":%lu,\"p\":%.2f}", t, (unsigned long)seq, lastP);
  for (int i = 0; i < 3; i++) send(b);
  Serial.printf(">>> %s\n", t);
}
void startCue() { if (cueOn) return; cueOn = true; cueT0 = millis(); belowWins = 0; event("FREEZE_START"); }
void stopCue()  { if (!cueOn) return; cueOn = false; analogWrite(MOTOR, 0); motorOn = false; above = 0; event("FREEZE_END"); }

void computeP() {
  float mean = 0; for (int i = 0; i < N; i++) mean += buf[i]; mean /= N;
  float walk = 0, frz = 0;
  for (int k = 1; k <= 15; k++) {                 // bin k = k * 0.5 Hz
    float re = 0, im = 0;
    for (int n = 0; n < N; n++) {
      float v = buf[(head + n) % N] - mean;      // oldest -> newest
      int idx = (k * n) % N;
      re += v * cosT[idx]; im -= v * sinT[idx];
    }
    float pw = (re * re + im * im) / ((float)N * N);
    if (k <= 5) walk += pw; else frz += pw;     // 0.5-2.5 Hz | 3-7.5 Hz
  }
  float total = walk + frz;
  lastFi = logf((frz + 1e-3f) / (walk + 1e-3f));
  lastP = (total < POWER_MIN) ? 0.0f : 1.0f / (1.0f + expf(-FI_K * (lastFi - FI0)));
  Serial.printf("fi %6.2f  power %8.0f  p %.2f %s\n", lastFi, total, lastP, cueOn ? "CUE" : "");
}

void connectWifi() {
  Serial.printf("Wi-Fi \"%s\" ", WIFI_SSID); WiFi.mode(WIFI_STA); WiFi.begin(WIFI_SSID, WIFI_PASS);
  unsigned long t0 = millis();
  while (WiFi.status() != WL_CONNECTED && millis() - t0 < 15000) { delay(300); Serial.print("."); }
  if (WiFi.status() == WL_CONNECTED) { Serial.printf(" connected, IP %s\n", WiFi.localIP().toString().c_str()); udp.begin(CMD_PORT); }
  else Serial.println(" NOT connected (cue still works offline)");
}

void setup() {
  Serial.begin(115200); delay(1500);
  pinMode(MOTOR, OUTPUT); analogWrite(MOTOR, 0);
  Wire.begin(); Wire.setClock(400000);
  for (uint8_t a : {0x18, 0x19}) { acc = a; if (rd(0x0F) == 0x33) break; acc = 0; }
  if (!acc) { Serial.println("LIS2DH NOT found - check wiring"); while (1) delay(1000); }
  wr(0x20, 0x57); wr(0x23, 0xA8);                 // 100 Hz XYZ, +-8 g high-res
  for (int i = 0; i < N; i++) { cosT[i] = cosf(2 * PI * i / N); sinT[i] = sinf(2 * PI * i / N); }
  piIp.fromString(PI_IP);
  connectWifi();
  nextSample = micros();
}

unsigned long lastWifiTry = 0;
void loop() {
  unsigned long now = millis();

  // cue pattern (non-blocking)
  if (cueOn) {
    bool on = ((now - cueT0) % CUE_PERIOD_MS) < CUE_ON_MS;
    if (on != motorOn) { motorOn = on; analogWrite(MOTOR, on ? CUE_PWM : 0); }
  }

  // 100 Hz sampling; hold the previous value while the motor buzzes (1.6 gating)
  if ((int32_t)(micros() - nextSample) >= 0) {
    nextSample += 1000000 / FS;
    float m = readMag();
    if (motorOn) m = lastMag; else lastMag = m;
    buf[head] = m; head = (head + 1) % N; if (filled < N) filled++;
    if (++sinceHop >= HOP && filled == N) {
      sinceHop = 0; seq++;
      computeP();
      if (!cueOn) {
        above = (lastP > THRESH && now > suppressUntil) ? above + 1 : 0;
        if (above >= 2) startCue();
      } else {
        belowWins = (lastP < P_OFF) ? belowWins + 1 : 0;
        if (belowWins >= 4) stopCue();
      }
      char b[96]; snprintf(b, sizeof(b), "{\"t\":\"STATUS\",\"seq\":%lu,\"p\":%.2f,\"fi\":%.2f,\"batt\":-1}", (unsigned long)seq, lastP, lastFi);
      send(b);
    }
  }

  // commands from the Pi
  if (WiFi.status() == WL_CONNECTED) {
    int n = udp.parsePacket();
    if (n > 0) {
      char in[128]; int len = udp.read(in, sizeof(in) - 1); in[len > 0 ? len : 0] = 0;
      Serial.printf("<<< %s\n", in);
      if (strstr(in, "\"CANCEL\"")) { stopCue(); suppressUntil = millis() + 5000; }
      else if (strstr(in, "\"CUE_ON\"")) startCue();
      else if (strstr(in, "\"THRESHOLD\"")) { const char *v = strstr(in, "\"v\":"); if (v) { float t = atof(v + 4); if (t > 0.3 && t < 0.99) THRESH = t; } }
    }
  } else if (now - lastWifiTry > 10000) { lastWifiTry = now; WiFi.reconnect(); }
}
