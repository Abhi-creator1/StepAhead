// StepAhead – Wi-Fi check for the Nano ESP32: why does it not join the Pi hotspot?
// Uses secrets.h (WIFI_SSID, WIFI_PASS). Prints every network it sees, then tries to join and prints the exact reason.
#include <WiFi.h>
#include "secrets.h"

const char *enc(wifi_auth_mode_t m) {
  switch (m) { case WIFI_AUTH_OPEN: return "open"; case WIFI_AUTH_WEP: return "WEP"; case WIFI_AUTH_WPA_PSK: return "WPA";
    case WIFI_AUTH_WPA2_PSK: return "WPA2"; case WIFI_AUTH_WPA_WPA2_PSK: return "WPA/WPA2"; case WIFI_AUTH_WPA2_ENTERPRISE: return "WPA2-ENT";
    case WIFI_AUTH_WPA3_PSK: return "WPA3"; case WIFI_AUTH_WPA2_WPA3_PSK: return "WPA2/WPA3"; default: return "other"; }
}
const char *st(int s) {
  switch (s) { case WL_IDLE_STATUS: return "IDLE"; case WL_NO_SSID_AVAIL: return "NO_SSID_AVAIL (network not found)";
    case WL_CONNECTED: return "CONNECTED"; case WL_CONNECT_FAILED: return "CONNECT_FAILED (wrong password or security type)";
    case WL_CONNECTION_LOST: return "CONNECTION_LOST"; case WL_DISCONNECTED: return "DISCONNECTED"; default: return "?"; }
}

void setup() {
  Serial.begin(115200); delay(2000);
  Serial.println("=== Wi-Fi check ===");
  WiFi.mode(WIFI_STA); WiFi.disconnect(); delay(200);
  int n = WiFi.scanNetworks();
  Serial.printf("%d networks found:\n", n);
  for (int i = 0; i < n; i++)
    Serial.printf("  %-24s ch %2d  RSSI %4d  %s%s\n", WiFi.SSID(i).c_str(), WiFi.channel(i), WiFi.RSSI(i), enc(WiFi.encryptionType(i)),
                  WiFi.SSID(i) == WIFI_SSID ? "   <== target" : "");
  Serial.printf("\nPassword length in secrets.h: %d characters\n", (int)strlen(WIFI_PASS));
  Serial.printf("Joining \"%s\" ...\n", WIFI_SSID);
  WiFi.begin(WIFI_SSID, WIFI_PASS);
  for (int i = 0; i < 40 && WiFi.status() != WL_CONNECTED; i++) { delay(500); Serial.printf("  status: %s\n", st(WiFi.status())); }
  if (WiFi.status() == WL_CONNECTED)
    Serial.printf("CONNECTED. IP %s, gateway %s, RSSI %d dBm\n", WiFi.localIP().toString().c_str(), WiFi.gatewayIP().toString().c_str(), WiFi.RSSI());
  else Serial.println("NOT connected. Send these lines to Claude.");
}
void loop() {}
