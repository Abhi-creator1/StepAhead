// StepAhead – test 5.5 step A: does Shubham's int8 model run on the Nano ESP32? (replaces the 5.7 dummy test)
// Library (Library Manager): "Chirale_TensorFLowLite"
// Model: copy of ml/models/fog_model_data.h (re-copy it here if Shubham retrains). Numbers from ml/models/fog_cnn_config.json.
// No sensor needed: it feeds (1) a still window and (2) a synthetic 5 Hz "trembling" window and prints p for each.
#include <Chirale_TensorFlowLite.h>
#include "tensorflow/lite/micro/micro_mutable_op_resolver.h"
#include "tensorflow/lite/micro/micro_interpreter.h"
#include "tensorflow/lite/schema/schema_generated.h"
#include <math.h>
#include "fog_model_data.h"
#include "test_windows.h"   // 3 realistic windows + the laptop result for each

// ---- from fog_cnn_config.json ----
const float FEAT_MEAN[6] = {0.060144f, -0.004408f, 0.306500f, 5.360180f, 5.131886f, 5.091526f};
const float FEAT_STD[6]  = {1.002451f,  1.185462f, 0.951860f, 1.957500f, 1.877204f, 1.647318f};
const float FEAT_SCALE = 0.0467607f; const int FEAT_ZP = 16;
const float X_SCALE = 0.0313725f;    const int X_ZP = -1;   const float X_CLIP_G = 4.0f;
const float OUT_SCALE = 0.00390625f; const int OUT_ZP = -128;
const int FS = 64, WIN = 128;

constexpr int kArena = 60 * 1024;
alignas(16) static uint8_t arena[kArena];
tflite::MicroInterpreter *interp;
TfLiteTensor *inFeat, *inX, *out;

static int8_t q8(float v, float s, int zp) { int q = (int)lroundf(v / s) + zp; return q < -128 ? -128 : q > 127 ? 127 : q; }

// freeze index + log10 power exactly like ml/features.py: rfft of the mean-removed 128-sample window,
// |X|^2 / 128, loco = 0.5..3.0 Hz (bins 1..6), freeze = >3..8 Hz (bins 7..16)
void features(const float *x, float &fi, float &lp) {
  float m = 0; for (int n = 0; n < WIN; n++) m += x[n]; m /= WIN;
  double pl = 0, pf = 0;
  for (int k = 1; k <= 16; k++) {
    double re = 0, im = 0;
    for (int n = 0; n < WIN; n++) { double a = 2 * M_PI * k * n / WIN, v = x[n] - m; re += v * cos(a); im -= v * sin(a); }
    double p = (re * re + im * im) / WIN;
    if (k <= 6) pl += p; else pf += p;
  }
  fi = (float)log((pf + 1e-6) / (pl + 1e-6)); lp = (float)log10(pl + pf + 1e-6);
}

// win[axis][n] in mg, axes fwd, vert, lat
float runModel(float win[3][WIN]) {
  float f[6];
  for (int a = 0; a < 3; a++) features(win[a], f[a], f[3 + a]);
  for (int i = 0; i < 6; i++) inFeat->data.int8[i] = q8((f[i] - FEAT_MEAN[i]) / FEAT_STD[i], FEAT_SCALE, FEAT_ZP);
  for (int a = 0; a < 3; a++) {
    float m = 0; for (int n = 0; n < WIN; n++) m += win[a][n]; m /= WIN;
    for (int n = 0; n < WIN; n++) {
      float g = (win[a][n] - m) / 1000.0f; g = g > X_CLIP_G ? X_CLIP_G : g < -X_CLIP_G ? -X_CLIP_G : g;
      inX->data.int8[n * 3 + a] = q8(g, X_SCALE, X_ZP);
    }
  }
  int x0 = inX->data.int8[0];          // read BEFORE Invoke: TFLM may reuse the input memory during inference
  unsigned long t0 = micros();
  if (interp->Invoke() != kTfLiteOk) { Serial.println("Invoke FAILED"); return -1; }
  unsigned long us = micros() - t0;
  float p = (out->data.int8[0] - OUT_ZP) * OUT_SCALE;
  Serial.printf("  features fi %.2f %.2f %.2f  logpow %.2f %.2f %.2f\n", f[0], f[1], f[2], f[3], f[4], f[5]);
  Serial.printf("  x[0] = %d   inference %lu us   p = %.3f\n", x0, us, p);
  return p;
}

float win[3][WIN];

void setup() {
  Serial.begin(115200); delay(2000);
  Serial.println("=== 5.5 model check ===");
  const tflite::Model *model = tflite::GetModel(fog_model_data);
  if (model->version() != TFLITE_SCHEMA_VERSION) { Serial.println("Model schema mismatch"); while (1) delay(1000); }
  static tflite::MicroMutableOpResolver<8> r;
  r.AddConv2D(); r.AddMaxPool2D(); r.AddMean(); r.AddReshape(); r.AddExpandDims(); r.AddConcatenation(); r.AddFullyConnected(); r.AddLogistic();
  static tflite::MicroInterpreter ip(model, r, arena, kArena);
  interp = &ip;
  if (interp->AllocateTensors() != kTfLiteOk) { Serial.println("AllocateTensors FAILED (arena too small or missing op)"); while (1) delay(1000); }
  inFeat = interp->input(0); inX = interp->input(1); out = interp->output(0);
  Serial.printf("Model %u bytes, arena used %u of %d bytes\n", fog_model_data_len, (unsigned)interp->arena_used_bytes(), kArena);
  Serial.printf("input0 (feat) %d values, input1 (x) %d values, type %d/%d (9 = int8)\n",
                (int)inFeat->bytes, (int)inX->bytes, inFeat->type, inX->type);

  Serial.println("\n1) Exact still window (Shubham's check: x[0] must be -1, p about 0):");
  for (int n = 0; n < WIN; n++) { win[0][n] = 0; win[1][n] = 1000; win[2][n] = 0; }
  runModel(win);

  const float (*W[3])[3] = {WIN_STILL, WIN_WALK, WIN_TREMBLE};
  const char *name[3] = {"standing with noise", "walking (1-2 Hz)", "trembling (5 Hz) = freeze"};
  const float ref[3] = {P_REF_STILL, P_REF_WALK, P_REF_TREMBLE};
  bool allOk = true;
  for (int k = 0; k < 3; k++) {
    Serial.printf("\n%d) %s, laptop p = %.3f:\n", k + 2, name[k], ref[k]);
    for (int n = 0; n < WIN; n++) for (int a = 0; a < 3; a++) win[a][n] = W[k][n][a];
    float p = runModel(win);
    bool ok = fabsf(p - ref[k]) < 0.05f;
    allOk &= ok;
    Serial.printf("  Nano p = %.3f vs laptop %.3f -> %s\n", p, ref[k], ok ? "MATCH" : "DIFFERENT");
  }
  Serial.printf("\nRESULT: %s\n", allOk ? "Nano matches the laptop on all 3 windows" : "MISMATCH - send these lines to Claude");
  Serial.println("\nDone. Send these lines to Claude.");
}
void loop() {}
