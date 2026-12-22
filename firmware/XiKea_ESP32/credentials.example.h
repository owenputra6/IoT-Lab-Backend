#pragma once

// Copy this file to credentials.h in the same folder as XiKea_ESP32.ino.
// Fill in your actual values locally; do not publish credentials.h.
static constexpr const char *WIFI_SSID = "YOUR_WIFI";
static constexpr const char *WIFI_PASSWORD = "YOUR_PASSWORD";
static constexpr const char *TB_HOST = "mqtt.eu.thingsboard.cloud";
static constexpr int TB_PORT = 1883;  // Prototype MQTT; this transport is not encrypted.
static constexpr const char *TB_ACCESS_TOKEN = "YOUR_DEVICE_ACCESS_TOKEN";
