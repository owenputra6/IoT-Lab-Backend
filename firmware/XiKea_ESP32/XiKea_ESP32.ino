// XiKea: ESP32 + DHT11.
// Arduino IDE board: ESP32 Dev Module, for an ESP32-WROOM board with these GPIOs.
// Arduino-ESP32 core 3.x (LEDC API), MQTT JSON transport. Verify board labels.
#include <Arduino.h>
#include <WiFi.h>
#include <Wire.h>
#include <time.h>
#include <DHT.h>
#include <Adafruit_GFX.h>
#include <Adafruit_SSD1306.h>
#include <ArduinoJson.h>
#include <PubSubClient.h>
#include "credentials.h"  // Copy credentials.example.h to credentials.h and fill in your values.

#define DHT_SENSOR_TYPE DHT11
const char *SENSOR_TYPE = (DHT_SENSOR_TYPE == DHT22) ? "DHT22" : "DHT11";

constexpr int PIN_DHT = 4;
constexpr int PIN_BUTTON = 16;  // GPIO16; on some boards marked RX2.
constexpr int PIN_BUZZER = 17;  // GPIO17; on some boards marked TX2.
constexpr int PIN_OCC_LED = 2;  // Built-in LED only if your board has one on GPIO2.
constexpr int PIN_SDA = 21;
constexpr int PIN_SCL = 22;
constexpr int SCREEN_WIDTH = 128;
constexpr int SCREEN_HEIGHT = 64;
constexpr unsigned long SENSOR_INTERVAL_MS = 20000;
constexpr int HISTORY_LENGTH = 30;  // 10 minutes at 20-second intervals.

WiFiClient net;
PubSubClient mqtt(net);
DHT dht(PIN_DHT, DHT_SENSOR_TYPE);
Adafruit_SSD1306 display(SCREEN_WIDTH, SCREEN_HEIGHT, &Wire, -1);

struct Sample {
  time_t ts;
  float temperature;
  float humidity;
  float ratio;
  int occupancy;  // -1 while server prediction is still pending.
};
Sample history[HISTORY_LENGTH];
int historyCount = 0;
int historyNext = 0;
int occupancy = -1;
unsigned long occupancyCount = 0;
bool buzzerEnabled = true;
bool lastButton = false;
unsigned long lastButtonChange = 0;
unsigned long lastRead = 0;
unsigned long lastSampleId = 0;
unsigned long rpcRequestId = 0;
unsigned long pendingRecommendationId = 0;
unsigned long recommendationRequestedAt = 0;
constexpr unsigned long RECOMMENDATION_TIMEOUT_MS = 15000;
String recommendation = "No recommendation yet";

float computeRatio(float temp, float rh) {
  float psat = 6.112f * expf(17.67f * temp / (temp + 243.5f));
  float vapor = psat * rh / 100.0f;
  return 0.622f * vapor / (1013.25f - vapor);
}

String isoLocal(time_t epoch) {
  // NTP epoch is UTC. This project displays Asia/Jakarta (+07:00).
  struct tm local;
  epoch += 7 * 3600;
  gmtime_r(&epoch, &local);
  char buffer[36];
  strftime(buffer, sizeof(buffer), "%Y-%m-%dT%H:%M:%S+07:00", &local);
  return String(buffer);
}

void drawDisplay() {
  display.clearDisplay();
  display.setTextSize(1);
  display.setTextColor(SSD1306_WHITE);
  display.setCursor(0, 0);
  display.println("XiKea Occupancy");
  display.print("WiFi: "); display.println(WiFi.status() == WL_CONNECTED ? "OK" : "OFF");
  display.print("MQTT: "); display.println(mqtt.connected() ? "OK" : "OFF");
  display.print("Room: ");
  display.println(occupancy < 0 ? "Waiting" : (occupancy ? "Occupied" : "Empty"));
  display.print("Events: "); display.println(occupancyCount);
  display.println(recommendation.substring(0, 25));
  display.display();
}

void setOutputs() {
  digitalWrite(PIN_OCC_LED, occupancy == 1 ? HIGH : LOW);
  ledcWriteTone(PIN_BUZZER, occupancy == 1 && buzzerEnabled ? 2200 : 0);
  drawDisplay();
}

void publishEventCount(bool newEvent = false) {
  JsonDocument event;
  event["kind"] = newEvent ? "occupancy_event" : "occupancy_state";
  event["occupancyCount"] = occupancyCount;
  event["buzzerEnabled"] = buzzerEnabled;
  String payload;
  serializeJson(event, payload);
  mqtt.publish("v1/devices/me/telemetry", payload.c_str());
}

void applyPrediction(JsonVariantConst payload) {
  if (!payload["occupancy"].is<int>()) return;
  unsigned long sampleId = payload["sampleId"] | 0UL;
  if (sampleId != lastSampleId) return;  // Ignore stale/out-of-order results.
  int next = payload["occupancy"].as<int>();
  if (next != 0 && next != 1) return;
  if (next == 1 && occupancy != 1) {
    occupancyCount++;  // Count entries, not every 20-second measurement.
    publishEventCount(true);
  }
  occupancy = next;
  if (historyCount > 0) {
    int latestIndex = (historyNext + HISTORY_LENGTH - 1) % HISTORY_LENGTH;
    history[latestIndex].occupancy = next;
  }
  setOutputs();
}

void onMessage(char *topic, byte *bytes, unsigned int size) {
  JsonDocument message;
  if (deserializeJson(message, bytes, size)) return;
  String path(topic);
  const String incoming = "v1/devices/me/rpc/request/";
  const String response = "v1/devices/me/rpc/response/";
  if (path.startsWith(incoming)) {
    String requestId = path.substring(incoming.length());
    String method = message["method"] | "";
    JsonDocument reply;
    if (method == "applyPrediction") {
      applyPrediction(message["params"]);
      reply["ok"] = true;
    } else if (method == "setBuzzer") {
      buzzerEnabled = message["params"].as<bool>();
      setOutputs();
      publishEventCount();
      reply["ok"] = true;
      reply["buzzerEnabled"] = buzzerEnabled;
    } else {
      reply["error"] = "unknown method";
    }
    String replyText;
    serializeJson(reply, replyText);
    mqtt.publish((response + requestId).c_str(), replyText.c_str());
  } else if (path.startsWith(response)) {
    // Response to button-triggered client-side RPC.
    unsigned long receivedId = path.substring(response.length()).toInt();
    if (!pendingRecommendationId || receivedId != pendingRecommendationId) return;
    pendingRecommendationId = 0;
    String result = message["hourLabel"] | "";
    if (result.length()) recommendation = "Best: " + result;
    else recommendation = "No recommendation";
    drawDisplay();
  }
}

void ensureConnections() {
  if (WiFi.status() != WL_CONNECTED) {
    WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
    return;
  }
  if (mqtt.connected()) return;
  String clientId = "xikea-" + String((uint32_t)ESP.getEfuseMac(), HEX);
  if (mqtt.connect(clientId.c_str(), TB_ACCESS_TOKEN, nullptr)) {
    mqtt.subscribe("v1/devices/me/rpc/request/+");
    mqtt.subscribe("v1/devices/me/rpc/response/+");
    publishEventCount();
    drawDisplay();
  }
}

void readAndPublish() {
  float temperature = dht.readTemperature();
  float humidity = dht.readHumidity();
  if (!isfinite(temperature) || !isfinite(humidity)) {
    Serial.println("DHT read failed");
    return;
  }
  time_t now = time(nullptr);
  if (now < 1700000000) {
    Serial.println("NTP clock not synchronized; retry next cycle");
    return;
  }
  float ratio = computeRatio(temperature, humidity);
  lastSampleId++;
  history[historyNext] = {now, temperature, humidity, ratio, -1};
  historyNext = (historyNext + 1) % HISTORY_LENGTH;
  if (historyCount < HISTORY_LENGTH) historyCount++;

  JsonDocument data;
  data["temperature"] = temperature;
  data["humidity"] = humidity;
  data["humidityRatio"] = ratio;
  data["sensorType"] = SENSOR_TYPE;
  data["sampleId"] = lastSampleId;
  data["timestamp"] = isoLocal(now);
  data["kind"] = "measurement";
  String payload;
  serializeJson(data, payload);
  if (mqtt.connected()) mqtt.publish("v1/devices/me/telemetry", payload.c_str());
  Serial.println(payload);
}

void requestRecommendation() {
  if (!historyCount) {
    recommendation = "No sensor data";
    drawDisplay();
    return;
  }
  if (!mqtt.connected()) {
    recommendation = "MQTT offline";
    drawDisplay();
    return;
  }
  JsonDocument request;
  request["method"] = "getRecommendation";
  JsonObject params = request["params"].to<JsonObject>();
  params["sensorType"] = SENSOR_TYPE;
  params["tz_offset_minutes"] = 420;
  JsonArray samples = params["history"].to<JsonArray>();
  for (int i = 0; i < historyCount; i++) {
    int index = (historyNext + HISTORY_LENGTH - historyCount + i) % HISTORY_LENGTH;
    const Sample &entry = history[index];
    JsonObject item = samples.add<JsonObject>();
    item["timestamp"] = isoLocal(entry.ts);
    item["temperature"] = entry.temperature;
    item["humidity"] = entry.humidity;
    item["humidityRatio"] = entry.ratio;
    if (entry.occupancy >= 0) item["occupancy"] = entry.occupancy;
  }
  String payload;
  serializeJson(request, payload);
  unsigned long requestId = ++rpcRequestId;
  String path = "v1/devices/me/rpc/request/" + String(requestId);
  if (!mqtt.publish(path.c_str(), payload.c_str())) {
    pendingRecommendationId = 0;
    recommendation = "Request too large";
  } else {
    pendingRecommendationId = requestId;
    recommendationRequestedAt = millis();
    recommendation = "Calculating...";
  }
  drawDisplay();
}

void setup() {
  Serial.begin(115200);
  pinMode(PIN_BUTTON, INPUT_PULLUP);  // Button between GPIO and GND.
  pinMode(PIN_OCC_LED, OUTPUT);       // Check that the board's built-in LED is on GPIO2.
  Wire.begin(PIN_SDA, PIN_SCL);
  display.begin(SSD1306_SWITCHCAPVCC, 0x3C);
  dht.begin();
  ledcAttach(PIN_BUZZER, 2000, 8);  // Passive buzzer on core 3.x.
  setOutputs();
  WiFi.mode(WIFI_STA);
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
  configTime(0, 0, "pool.ntp.org", "time.google.com");
  mqtt.setServer(TB_HOST, TB_PORT);
  mqtt.setCallback(onMessage);
  mqtt.setBufferSize(8192);
  mqtt.setKeepAlive(30);
  lastRead = millis() - SENSOR_INTERVAL_MS;
}

void loop() {
  static unsigned long lastReconnect = 0;
  if (!mqtt.connected() && millis() - lastReconnect > 5000) {
    lastReconnect = millis();
    ensureConnections();
  }
  mqtt.loop();
  if (pendingRecommendationId &&
      millis() - recommendationRequestedAt >= RECOMMENDATION_TIMEOUT_MS) {
    pendingRecommendationId = 0;
    recommendation = "Cloud timeout";
    drawDisplay();
  }
  if (millis() - lastRead >= SENSOR_INTERVAL_MS) {
    lastRead = millis();
    readAndPublish();
  }
  bool pressed = digitalRead(PIN_BUTTON) == LOW;
  if (pressed != lastButton && millis() - lastButtonChange > 60) {
    lastButton = pressed;
    lastButtonChange = millis();
    if (pressed) requestRecommendation();
  }
}