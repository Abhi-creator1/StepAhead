// StepAhead – test 2.5: shin node -> Pi over UDP (protocol: docs/protocol.md)
// WIRING - Arduino Nano ESP32 (3.3 V logic: never put 5 V on a GPIO pin)
//   No. 9 Vibration motor module (DFR0440): signal -> D5 (PWM), VCC -> VBUS (5 V from USB), GND -> GND
//   (accelerometer not needed for this test)
//
// Sends to the Pi (or laptop) on UDP 5005:
//   STATUS 4x per second: {"t":"STATUS","seq":n,"p":0.00,"fi":0.0,"batt":-1}   (p, fi, batt are placeholders for now)
//   every 15 s a test freeze: FREEZE_START (3x, same seq) + motor pulse, 3 s later FREEZE_END (3x, same seq)
// Listens on UDP 5006 for: {"t":"CANCEL"}  {"t":"CUE_ON"}  {"t":"THRESHOLD","v":0.72}
// Wi-Fi name, password and receiver IP go in secrets.h (second tab). Do NOT push secrets.h to the repo.
#include <WiFi.h>
#include <WiFiUdp.h>
#include "secrets.h"

const int MOTOR = D5, PULSE_PWM = 255, PULSE_MS = 150;
const uint16_t PI_PORT = 5005, CMD_PORT = 5006;

WiFiUDP udp;
IPAddress piIp;
uint32_t seq = 0, sent = 0, nextStatus = 0, testStart = 0, lastStats = 0;
bool testFreeze = false;
unsigned long motorOffAt = 0;

void pulse() { analogWrite(MOTOR, PULSE_PWM); motorOffAt = millis() + PULSE_MS; }

void sendJson(const char *json) {
  udp.beginPacket(piIp, PI_PORT); udp.print(json); udp.endPacket(); sent++;
}

void sendEvent(const char *type, float p) {       // events: 3x with the current STATUS seq (no new seq)
  char b[80]; snprintf(b, sizeof(b), "{\"t\":\"%s\",\"seq\":%lu,\"p\":%.2f}", type, (unsigned long)seq, p);
  for (int i = 0; i < 3; i++) sendJson(b);
  Serial.printf(">>> %s seq=%lu\n", type, (unsigned long)seq);
}

void connectWifi() {
  Serial.printf("Connecting to Wi-Fi \"%s\" ", WIFI_SSID);
  WiFi.mode(WIFI_STA); WiFi.begin(WIFI_SSID, WIFI_PASS);
  unsigned long t0 = millis();
  while (WiFi.status() != WL_CONNECTED && millis() - t0 < 20000) { delay(300); Serial.print("."); }
  if (WiFi.status() == WL_CONNECTED) {
    Serial.printf("\nConnected. ESP32 IP: %s  RSSI: %d dBm\n", WiFi.localIP().toString().c_str(), WiFi.RSSI());
    udp.begin(CMD_PORT);
  } else Serial.println("\nWi-Fi NOT connected - check name/password in secrets.h (2.4 GHz only)");
}

void setup() {
  Serial.begin(115200); delay(1500);
  pinMode(MOTOR, OUTPUT); analogWrite(MOTOR, 0);
  Serial.println("=== 2.5 UDP sender ===");
  piIp.fromString(PI_IP);
  Serial.printf("Sending to %s:%u, listening on %u\n", PI_IP, PI_PORT, CMD_PORT);
  connectWifi();
  nextStatus = testStart = lastStats = millis();
}

void loop() {
  unsigned long now = millis();
  if (motorOffAt && now >= motorOffAt) { analogWrite(MOTOR, 0); motorOffAt = 0; }

  if (WiFi.status() != WL_CONNECTED) { Serial.println("Wi-Fi lost, reconnecting..."); connectWifi(); return; }

  // STATUS 4x per second
  if ((int32_t)(now - nextStatus) >= 0) {
    nextStatus += 250; seq++;
    char b[96]; snprintf(b, sizeof(b), "{\"t\":\"STATUS\",\"seq\":%lu,\"p\":0.00,\"fi\":0.0,\"batt\":-1}", (unsigned long)seq);
    sendJson(b);
  }

  // test freeze every 15 s: start at 10 s, end at 13 s
  unsigned long phase = (now - testStart) % 15000;
  if (!testFreeze && phase >= 10000 && phase < 13000) { testFreeze = true; sendEvent("FREEZE_START", 0.91); pulse(); }
  if (testFreeze && phase >= 13000) { testFreeze = false; sendEvent("FREEZE_END", 0.12); }

  // commands from the Pi on UDP 5006
  int n = udp.parsePacket();
  if (n > 0) {
    char in[128]; int len = udp.read(in, sizeof(in) - 1); in[len > 0 ? len : 0] = 0;
    Serial.printf("<<< from %s: %s\n", udp.remoteIP().toString().c_str(), in);
    if (strstr(in, "\"CUE_ON\"")) { Serial.println("    CUE_ON -> motor pulse"); pulse(); }
    else if (strstr(in, "\"CANCEL\"")) Serial.println("    CANCEL received");
    else if (strstr(in, "\"THRESHOLD\"")) { const char *v = strstr(in, "\"v\":"); Serial.printf("    THRESHOLD %s\n", v ? v + 4 : "?"); }
  }

  // stats every 10 s
  if (now - lastStats >= 10000) {
    lastStats = now;
    Serial.printf("--- seq=%lu, packets sent=%lu, RSSI=%d dBm ---\n", (unsigned long)seq, (unsigned long)sent, WiFi.RSSI());
  }
}
