// StepAhead - shin node with the ML model (task 5.5): Shubham's int8 CNN decides freeze / no freeze on the Nano ESP32.
// Everything else as shin_main (Abhishek): Wi-Fi + UDP protocol (docs/protocol.md), CANCEL / CUE_ON / THRESHOLD from the Pi,
// cue 150 ms at 102 per minute, samples held while the motor buzzes. shin_main (freeze index) stays as the fallback.
//
// WIRING - Arduino Nano ESP32 (firmware/WIRING.md)
//   No. 29 LIS2DH accelerometer (SEN0224), I2C 0x18: SDA -> A4, SCL -> A5, VCC -> 3.3V, GND -> GND
//   No. 9 Vibration motor module (DFR0440): signal -> D5 (PWM), VCC -> VBUS, GND -> GND
// AXES (ml/axis_map.py, measured with the pod on the outer shin, TOP to the knee): fwd = +z, vert = +x, lat = +y
// MODEL: fog_model_data.h is a copy of ml/models/fog_model_data.h (re-copy after retraining); numbers from fog_cnn_config.json.
//   Every 0.25 s: last 128 samples at 64 Hz per axis -> 6 features (ml/features.py) + raw window -> p (freeze probability).
//   Cue starts when p > THRESH in 2 windows in a row, stops when p < 0.3 for 1 s or on CANCEL.
// Libraries: Chirale_TensorFLowLite.  Wi-Fi: secrets.h (git-ignored; copy secrets.example.h).
#include <Wire.h>
#include <WiFi.h>
#include <WiFiUdp.h>
#include <math.h>
#include <Chirale_TensorFlowLite.h>
#include "tensorflow/lite/micro/micro_mutable_op_resolver.h"
#include "tensorflow/lite/micro/micro_interpreter.h"
#include "tensorflow/lite/schema/schema_generated.h"
#include "fog_model_data.h"
#include "secrets.h"

// ---- tuning ----
float THRESH = 0.80f;                     // p to start the cue (Pi can change it with THRESHOLD)
const float P_OFF = 0.30f;                // p below this for 1 s stops the cue
const int CUE_PWM = 255, CUE_ON_MS = 150, CUE_PERIOD_MS = 588;   // 102 per minute

// ---- model numbers (ml/models/fog_cnn_config.json) ----
const float FEAT_MEAN[6] = {0.060144f, -0.004408f, 0.306500f, 5.360180f, 5.131886f, 5.091526f};
const float FEAT_STD[6]  = {1.002451f,  1.185462f, 0.951860f, 1.957500f, 1.877204f, 1.647318f};
const float FEAT_SCALE = 0.0467607f; const int FEAT_ZP = 16;
const float X_SCALE = 0.0313725f;    const int X_ZP = -1;   const float X_CLIP_G = 4.0f;
const float OUT_SCALE = 0.00390625f; const int OUT_ZP = -128;

// ---- hardware / protocol ----
const int MOTOR = D5;
const uint8_t ACC = 0x18;
const uint16_t PI_PORT = 5005, CMD_PORT = 5006;
const int FS = 64, WIN = 128, HOP = 16;   // 64 Hz, 2 s window, 0.25 s hop
const uint32_t PERIOD_US = 15625;         // 1 / 64 Hz

WiFiUDP udp; IPAddress piIp;
constexpr int kArena = 60 * 1024;
alignas(16) static uint8_t arena[kArena];
tflite::MicroInterpreter *interp = nullptr;
TfLiteTensor *inFeat, *inX, *out;
bool modelOk = false;

float buf[3][WIN];                        // fwd, vert, lat in mg, ring buffer
int head = 0, filled = 0, sinceHop = 0;
float cosT[WIN], sinT[WIN];
float last[3] = {0, 1000, 0};
uint32_t seq = 0, nextSample = 0;
bool cueOn = false, motorOn = false; unsigned long cueT0 = 0, suppressUntil = 0, lastWifiTry = 0;
int above = 0, belowWins = 0;
float lastP = 0, lastFi = 0;

void wr(uint8_t r, uint8_t v) { Wire.beginTransmission(ACC); Wire.write(r); Wire.write(v); Wire.endTransmission(); }
int rd(uint8_t r) { Wire.beginTransmission(ACC); Wire.write(r); if (Wire.endTransmission(false)) return -1;
                    if (Wire.requestFrom((int)ACC, 1) != 1) return -1; return Wire.read(); }

bool readAxes(float *fvl) {               // -> fwd, vert, lat in mg (mapping from ml/axis_map.py)
  Wire.beginTransmission(ACC); Wire.write(0x28 | 0x80); Wire.endTransmission(false);
  if (Wire.requestFrom((int)ACC, 6) != 6) return false;
  float a[3];
  for (int i = 0; i < 3; i++) { uint8_t lo = Wire.read(), hi = Wire.read(); a[i] = ((int16_t)((hi << 8) | lo) >> 4) * 4.0f; }
  fvl[0] = a[2]; fvl[1] = a[0]; fvl[2] = a[1];   // fwd = +z, vert = +x, lat = +y
  return true;
}

// freeze index + log10 power exactly like ml/features.py (checked against the laptop in test_5_5_model_check)
void features(const float *x, float &fi, float &lp) {
  float m = 0; for (int n = 0; n < WIN; n++) m += x[n]; m /= WIN;
  double pl = 0, pf = 0;
  for (int k = 1; k <= 16; k++) {
    float re = 0, im = 0;
    for (int n = 0; n < WIN; n++) { float v = x[n] - m; int i = (k * n) % WIN; re += v * cosT[i]; im -= v * sinT[i]; }
    double p = ((double)re * re + (double)im * im) / WIN;
    if (k <= 6) pl += p; else pf += p;
  }
  fi = (float)log((pf + 1e-6) / (pl + 1e-6)); lp = (float)log10(pl + pf + 1e-6);
}

static int8_t q8(float v, float s, int zp) { int q = (int)lroundf(v / s) + zp; return q < -128 ? -128 : q > 127 ? 127 : q; }

float computeP() {
  static float w[3][WIN];                 // oldest -> newest
  for (int a = 0; a < 3; a++) for (int n = 0; n < WIN; n++) w[a][n] = buf[a][(head + n) % WIN];
  float f[6];
  for (int a = 0; a < 3; a++) features(w[a], f[a], f[3 + a]);
  lastFi = f[1];                          // vertical freeze index for the dashboard
  if (!modelOk) return (f[1] > -0.5f && f[4] > 4.0f) ? 1.0f : 0.0f;   // fallback: Shubham's freeze-index baseline
  for (int i = 0; i < 6; i++) inFeat->data.int8[i] = q8((f[i] - FEAT_MEAN[i]) / FEAT_STD[i], FEAT_SCALE, FEAT_ZP);
  for (int a = 0; a < 3; a++) {
    float m = 0; for (int n = 0; n < WIN; n++) m += w[a][n]; m /= WIN;
    for (int n = 0; n < WIN; n++) {
      float g = (w[a][n] - m) / 1000.0f; g = g > X_CLIP_G ? X_CLIP_G : g < -X_CLIP_G ? -X_CLIP_G : g;
      inX->data.int8[n * 3 + a] = q8(g, X_SCALE, X_ZP);
    }
  }
  if (interp->Invoke() != kTfLiteOk) { Serial.println("Invoke failed"); return 0; }
  return (out->data.int8[0] - OUT_ZP) * OUT_SCALE;
}

void send(const char *j) { if (WiFi.status() == WL_CONNECTED) { udp.beginPacket(piIp, PI_PORT); udp.print(j); udp.endPacket(); } }
void event(const char *t) {
  char b[80]; snprintf(b, sizeof(b), "{\"t\":\"%s\",\"seq\":%lu,\"p\":%.2f}", t, (unsigned long)seq, lastP);
  for (int i = 0; i < 3; i++) send(b);
  Serial.printf(">>> %s\n", t);
}
void startCue() { if (cueOn) return; cueOn = true; cueT0 = millis(); belowWins = 0; event("FREEZE_START"); }
void stopCue()  { if (!cueOn) return; cueOn = false; analogWrite(MOTOR, 0); motorOn = false; above = 0; event("FREEZE_END"); }

void connectWifi() {
  Serial.printf("Wi-Fi \"%s\" ", WIFI_SSID); WiFi.mode(WIFI_STA); WiFi.begin(WIFI_SSID, WIFI_PASS);
  unsigned long t0 = millis();
  while (WiFi.status() != WL_CONNECTED && millis() - t0 < 15000) { delay(300); Serial.print("."); }
  if (WiFi.status() == WL_CONNECTED) { Serial.printf(" connected, IP %s\n", WiFi.localIP().toString().c_str()); udp.begin(CMD_PORT); }
  else Serial.println(" NOT connected (cue still works offline)");
}

void setupModel() {
  const tflite::Model *model = tflite::GetModel(fog_model_data);
  if (model->version() != TFLITE_SCHEMA_VERSION) { Serial.println("Model schema mismatch -> freeze-index fallback"); return; }
  static tflite::MicroMutableOpResolver<8> r;
  r.AddConv2D(); r.AddMaxPool2D(); r.AddMean(); r.AddReshape(); r.AddExpandDims(); r.AddConcatenation(); r.AddFullyConnected(); r.AddLogistic();
  static tflite::MicroInterpreter ip(model, r, arena, kArena);
  interp = &ip;
  if (interp->AllocateTensors() != kTfLiteOk) { Serial.println("AllocateTensors failed -> freeze-index fallback"); return; }
  inFeat = interp->input(0); inX = interp->input(1); out = interp->output(0);
  modelOk = true;
  Serial.printf("ML model ready: %u bytes, arena %u bytes\n", fog_model_data_len, (unsigned)interp->arena_used_bytes());
}

void setup() {
  Serial.begin(115200); delay(1500);
  Serial.println("=== StepAhead shin node, ML version (shin_ml) ===");
  pinMode(MOTOR, OUTPUT); analogWrite(MOTOR, 0);
  Wire.begin(); Wire.setClock(400000);
  if (rd(0x0F) != 0x33) { Serial.println("LIS2DH NOT found at 0x18 - check wiring"); while (1) delay(1000); }
  wr(0x20, 0x67); wr(0x23, 0xA8);         // 200 Hz XYZ, +-8 g high-res; read on a 64 Hz timer below
  for (int i = 0; i < WIN; i++) { cosT[i] = cosf(2 * PI * i / WIN); sinT[i] = sinf(2 * PI * i / WIN); }
  setupModel();
  piIp.fromString(PI_IP);
  connectWifi();
  nextSample = micros();
}

void loop() {
  unsigned long now = millis();

  if (cueOn) {                             // cue pattern (non-blocking)
    bool on = ((now - cueT0) % CUE_PERIOD_MS) < CUE_ON_MS;
    if (on != motorOn) { motorOn = on; analogWrite(MOTOR, on ? CUE_PWM : 0); }
  }

  if ((int32_t)(micros() - nextSample) >= 0) {   // 64 Hz sampling; hold the last sample while the motor buzzes
    nextSample += PERIOD_US;
    float s[3];
    if (!motorOn && readAxes(s)) for (int a = 0; a < 3; a++) last[a] = s[a];
    for (int a = 0; a < 3; a++) buf[a][head] = last[a];
    head = (head + 1) % WIN; if (filled < WIN) filled++;
    if (++sinceHop >= HOP && filled == WIN) {
      sinceHop = 0; seq++;
      lastP = computeP();
      if (!cueOn) {
        above = (lastP > THRESH && millis() > suppressUntil) ? above + 1 : 0;
        if (above >= 2) startCue();
      } else {
        belowWins = (lastP < P_OFF) ? belowWins + 1 : 0;
        if (belowWins >= 4) stopCue();
      }
      char b[96]; snprintf(b, sizeof(b), "{\"t\":\"STATUS\",\"seq\":%lu,\"p\":%.2f,\"fi\":%.2f,\"batt\":-1}", (unsigned long)seq, lastP, lastFi);
      send(b);
      Serial.printf("p %.2f  fi_vert %6.2f  %s%s\n", lastP, lastFi, modelOk ? "ML" : "FI-fallback", cueOn ? "  CUE" : "");
    }
    if ((int32_t)(micros() - nextSample) > (int32_t)(4 * PERIOD_US)) nextSample = micros();   // never chase a long backlog
  }

  if (WiFi.status() == WL_CONNECTED) {      // commands from the Pi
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
