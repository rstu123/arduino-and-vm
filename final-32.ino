#include <WiFi.h>
#include <WiFiClientSecure.h>
#include <PubSubClient.h>
#include <WiFiManager.h>
#include <ESPmDNS.h>

/* ================== CONFIG ================== */

// Device ID - Auto-generated from chip ID
String DEVICE_SERIAL;  // Will be "PLUG-ESP32-XXXX" where XXXX is unique

// MQTT - LOCAL (VM Broker) - Auto-discovered via mDNS
String localMqttServer = "";
const int localMqttPort = 1883;
bool localMqttFound = false;

// MQTT - CLOUD (HiveMQ)
const char* cloudMqttServer = "bcb8def1c4eb4e90a1bf63724b6c7b88.s1.eu.hivemq.cloud";
const int cloudMqttPort = 8883;
const char* cloudMqttUser = "esp32_user";
const char* cloudMqttPassword = "MyGvuQx8dmD325Z";

// ✨ NEW: Power Management
float currentPower = 0.0;
unsigned long lastPowerPublish = 0;
const unsigned long POWER_PUBLISH_INTERVAL = 2000; // Publish every 2 seconds

// GPIO Pins
#define RELAY1_PIN 17
#define RELAY2_PIN 16
#define LED1_PIN   2
#define LED2_PIN   4
#define RESET_BUTTON_PIN 0

/* ============================================ */

WiFiClient localWifiClient;
WiFiClientSecure cloudWifiClient;

PubSubClient localMqtt(localWifiClient);
PubSubClient cloudMqtt(cloudWifiClient);

WiFiManager wm;

// Timing
unsigned long lastHeartbeat = 0;
const unsigned long HEARTBEAT_INTERVAL = 5000;
unsigned long buttonPressTime = 0;
bool buttonPressed = false;

// MQTT Topics - Will be initialized in setup() after DEVICE_SERIAL is set
String TOPIC_RELAY1_CMD;
String TOPIC_RELAY2_CMD;
String TOPIC_STATE;
String TOPIC_LWT;
String TOPIC_POWER; // ✨ NEW

const char* hivemq_ca_cert = \
"-----BEGIN CERTIFICATE-----\n" \
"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\n" \
"-----END CERTIFICATE-----\n";

/* ============================================ */

void generateDeviceSerial() {
  // Get unique 48-bit chip ID
  uint64_t chipid = ESP.getEfuseMac();
  
  // Create unique serial from chip ID (last 4 hex digits)
  DEVICE_SERIAL = "PLUG-ESP32-" + String((uint16_t)(chipid >> 32), HEX);
  DEVICE_SERIAL.toUpperCase();
  
  Serial.print("🔑 Generated Device Serial: ");
  Serial.println(DEVICE_SERIAL);
}

void initializeMQTTTopics() {
  // Initialize MQTT topics with unique device serial
  TOPIC_RELAY1_CMD = String("home/") + DEVICE_SERIAL + "/relay1/cmd";
  TOPIC_RELAY2_CMD = String("home/") + DEVICE_SERIAL + "/relay2/cmd";
  TOPIC_STATE = String("home/") + DEVICE_SERIAL + "/state";
  TOPIC_LWT = String("home/") + DEVICE_SERIAL + "/lwt";
  TOPIC_POWER = String("home/") + DEVICE_SERIAL + "/power"; // ✨ NEW
  
  Serial.println("📡 MQTT Topics initialized:");
  Serial.println("   → " + TOPIC_RELAY1_CMD);
  Serial.println("   → " + TOPIC_RELAY2_CMD);
  Serial.println("   → " + TOPIC_STATE);
  Serial.println("   → " + TOPIC_LWT);
  Serial.println("   → " + TOPIC_POWER); // ✨ NEW
}

// ✨ NEW: Simulate realistic power consumption
float getSimulatedPower(bool relay1State, bool relay2State) {
  float power = 0.0;
  
  // Relay 1 - simulate a 100W appliance (e.g., lamp)
  if (relay1State) {
    power += 95.0 + random(-8, 8); // 87-103W with realistic fluctuation
  } else {
    power += random(0, 3) * 0.1; // 0-0.3W standby (nearly zero)
  }
  
  // Relay 2 - simulate a 60W appliance (e.g., fan)
  if (relay2State) {
    power += 57.0 + random(-5, 5); // 52-62W with fluctuation
  } else {
    power += random(0, 2) * 0.1; // 0-0.2W standby
  }
  
  // Add random noise to make it realistic
  power += random(-2, 2) * 0.1;
  
  // Ensure non-negative
  if (power < 0) power = 0;
  
  return power;
}

// ✨ NEW: Publish power data to MQTT
void publishPowerData() {
  if (millis() - lastPowerPublish >= POWER_PUBLISH_INTERVAL) {
    // Get current relay states
    bool relay1State = digitalRead(RELAY1_PIN);
    bool relay2State = digitalRead(RELAY2_PIN);
    
    // Calculate current power based on relay states
    currentPower = getSimulatedPower(relay1State, relay2State);
    
    // Prepare MQTT payload (2 decimal places)
    String powerPayload = String(currentPower, 2);
    
    bool localOk = false;
    bool cloudOk = false;
    
    // Publish to LOCAL MQTT (if connected)
    if (localMqttFound && localMqtt.connected()) {
      localOk = localMqtt.publish(TOPIC_POWER.c_str(), powerPayload.c_str());
      if (localOk) {
        Serial.printf("[LOCAL] ⚡ Power: %.2fW\n", currentPower);
      }
    }
    
    // Publish to CLOUD MQTT (if connected)
    if (cloudMqtt.connected()) {
      cloudOk = cloudMqtt.publish(TOPIC_POWER.c_str(), powerPayload.c_str());
      if (cloudOk) {
        Serial.printf("[CLOUD] ⚡ Power: %.2fW\n", currentPower);
      }
    }
    
    // Show relay states for debugging
    if (localOk || cloudOk) {
      Serial.printf("         (R1:%s, R2:%s)\n", 
                    relay1State ? "ON" : "OFF",
                    relay2State ? "ON" : "OFF");
    }
    
    lastPowerPublish = millis();
  }
}

void ledStatus(String status) {
  if (status == "setup") {
    digitalWrite(LED1_PIN, millis() % 1000 < 500);
  } else if (status == "connecting") {
    digitalWrite(LED1_PIN, millis() % 400 < 200);
  } else if (status == "connected") {
    digitalWrite(LED1_PIN, HIGH);
  } else if (status == "error") {
    digitalWrite(LED1_PIN, millis() % 200 < 100);
  }
}

void discoverLocalBroker() {
  Serial.println("\n🔍 Searching for local controller...");
  
  // Start mDNS
  if (!MDNS.begin("esp32-smartplug")) {
    Serial.println("⚠️  mDNS failed to start");
    return;
  }
  
  Serial.println("Querying for 'smartplug-controller.local'...");
  
  // Query for the controller (timeout 5 seconds)
  IPAddress serverIP = MDNS.queryHost("smartplug-controller", 5000);
  
  if (serverIP == IPAddress(0, 0, 0, 0)) {
    Serial.println("❌ Local controller not found on network");
    Serial.println("→ Will use cloud MQTT only");
    localMqttFound = false;
  } else {
    localMqttServer = serverIP.toString();
    localMqttFound = true;
    Serial.print("✅ Found controller at: ");
    Serial.println(localMqttServer);
  }
}

void setupWiFi() {
  Serial.println("\n========================================");
  Serial.println("  🔌 Smart Plug - Customer Setup Mode");
  Serial.print("  Device: ");
  Serial.println(DEVICE_SERIAL);
  Serial.println("========================================\n");

  wm.setConfigPortalTimeout(180);
  wm.setConnectTimeout(30);
  wm.setAPCallback(configModeCallback);
  
  // Use last 4 chars of device serial for AP name
  String apName = "SmartPlug-" + DEVICE_SERIAL.substring(DEVICE_SERIAL.length() - 4);
  
  Serial.println("Starting WiFi setup...");
  Serial.println("If not connected, will create AP: " + apName);
  
  bool connected = wm.autoConnect(apName.c_str(), "12345678");
  
  if (!connected) {
    Serial.println("❌ Failed to connect - restarting...");
    delay(3000);
    ESP.restart();
  }

  Serial.println("\n✅ WiFi connected!");
  Serial.print("SSID: ");
  Serial.println(WiFi.SSID());
  Serial.print("IP: ");
  Serial.println(WiFi.localIP());
  Serial.print("Signal: ");
  Serial.print(WiFi.RSSI());
  Serial.println(" dBm\n");
  
  // Auto-discover local broker
  discoverLocalBroker();
}

void configModeCallback(WiFiManager *myWiFiManager) {
  Serial.println("\n📱 SETUP MODE ACTIVATED!");
  Serial.println("═══════════════════════════════════");
  Serial.println("Connect your phone to:");
  Serial.println("WiFi: " + String(myWiFiManager->getConfigPortalSSID()));
  Serial.println("Password: 12345678");
  Serial.println("Then follow on-screen instructions");
  Serial.println("═══════════════════════════════════\n");
}

void publishState() {
  String payload = "{";
  payload += "\"relay1\":\"" + String(digitalRead(RELAY1_PIN) ? "ON" : "OFF") + "\",";
  payload += "\"relay2\":\"" + String(digitalRead(RELAY2_PIN) ? "ON" : "OFF") + "\"";
  payload += "}";

  bool localOk = false;
  bool cloudOk = false;

  // Only try local if broker was found
  if (localMqttFound && localMqtt.connected()) {
    localOk = localMqtt.publish(TOPIC_STATE.c_str(), payload.c_str(), true);
    if (localOk) Serial.println("[LOCAL] State published");
  }
  
  // Always try cloud
  if (cloudMqtt.connected()) {
    cloudOk = cloudMqtt.publish(TOPIC_STATE.c_str(), payload.c_str(), true);
    if (cloudOk) Serial.println("[CLOUD] State published");
  }
}

void mqttCallback(char* topic, byte* message, unsigned int length) {
  String msg;
  for (unsigned int i = 0; i < length; i++) {
    msg += (char)message[i];
  }

  String topicStr = String(topic);
  Serial.printf("📨 MQTT [%s] -> %s\n", topic, msg.c_str());

  if (topicStr == TOPIC_RELAY1_CMD) {
    bool on = (msg == "ON");
    digitalWrite(RELAY1_PIN, on ? HIGH : LOW);
    digitalWrite(LED2_PIN, on ? HIGH : LOW);
    Serial.printf("⚡ Relay 1: %s\n", on ? "ON" : "OFF");
  }

  if (topicStr == TOPIC_RELAY2_CMD) {
    bool on = (msg == "ON");
    digitalWrite(RELAY2_PIN, on ? HIGH : LOW);
    Serial.printf("⚡ Relay 2: %s\n", on ? "ON" : "OFF");
  }

  publishState();
  
  // ✨ NEW: Immediately publish power after state change
  lastPowerPublish = 0; // Force immediate power update
}

void reconnectLocalMQTT() {
  // Skip if local broker not found
  if (!localMqttFound) return;
  
  if (localMqtt.connected()) return;

  Serial.print("[LOCAL] Connecting to MQTT... ");

  if (localMqtt.connect(
        DEVICE_SERIAL.c_str(),
        TOPIC_LWT.c_str(),
        0,
        true,
        "offline"
      )) {

    Serial.println("✓ connected");

    localMqtt.subscribe(TOPIC_RELAY1_CMD.c_str());
    localMqtt.subscribe(TOPIC_RELAY2_CMD.c_str());

    localMqtt.publish(TOPIC_LWT.c_str(), "online", true);
    publishState();

  } else {
    Serial.print("✗ failed, rc=");
    Serial.println(localMqtt.state());
  }
}

void reconnectCloudMQTT() {
  if (cloudMqtt.connected()) return;

  Serial.print("[CLOUD] Connecting to HiveMQ... ");

  if (cloudMqtt.connect(
        DEVICE_SERIAL.c_str(),
        cloudMqttUser,
        cloudMqttPassword,
        TOPIC_LWT.c_str(),
        0,
        true,
        "offline"
      )) {

    Serial.println("✓ connected");

    cloudMqtt.subscribe(TOPIC_RELAY1_CMD.c_str());
    cloudMqtt.subscribe(TOPIC_RELAY2_CMD.c_str());

    cloudMqtt.publish(TOPIC_LWT.c_str(), "online", true);
    publishState();

  } else {
    Serial.print("✗ failed, rc=");
    Serial.println(cloudMqtt.state());
  }
}

void checkResetButton() {
  if (digitalRead(RESET_BUTTON_PIN) == LOW) {
    if (!buttonPressed) {
      buttonPressed = true;
      buttonPressTime = millis();
    }
    
    if (millis() - buttonPressTime > 5000) {
      Serial.println("\n🔄 RESET BUTTON HELD - Erasing WiFi credentials...");
      wm.resetSettings();
      Serial.println("✓ WiFi credentials erased!");
      Serial.println("🔄 Rebooting into setup mode...\n");
      delay(1000);
      ESP.restart();
    }
  } else {
    buttonPressed = false;
  }
}

void setup() {
  Serial.begin(115200);
  delay(1000);

  Serial.println("\n");
  Serial.println("╔════════════════════════════════════════╗");
  Serial.println("║   Smart Plug - Initializing...        ║");
  Serial.println("╚════════════════════════════════════════╝");
  Serial.println();

  // 1. Generate unique device serial FIRST
  generateDeviceSerial();
  
  // 2. Initialize MQTT topics with the serial
  initializeMQTTTopics();

  pinMode(RELAY1_PIN, OUTPUT);
  pinMode(RELAY2_PIN, OUTPUT);
  pinMode(LED1_PIN, OUTPUT);
  pinMode(LED2_PIN, OUTPUT);
  pinMode(RESET_BUTTON_PIN, INPUT_PULLUP);

  digitalWrite(RELAY1_PIN, LOW);
  digitalWrite(RELAY2_PIN, LOW);
  digitalWrite(LED1_PIN, LOW);
  digitalWrite(LED2_PIN, LOW);

  setupWiFi();

  // Setup LOCAL MQTT (only if found)
  if (localMqttFound) {
    localMqtt.setServer(localMqttServer.c_str(), localMqttPort);
    localMqtt.setCallback(mqttCallback);
    Serial.printf("[LOCAL] Broker: %s:%d\n", localMqttServer.c_str(), localMqttPort);
  }

  // Setup CLOUD MQTT (always)
  cloudWifiClient.setCACert(hivemq_ca_cert);
  cloudMqtt.setServer(cloudMqttServer, cloudMqttPort);
  cloudMqtt.setCallback(mqttCallback);
  Serial.printf("[CLOUD] Broker: %s:%d\n", cloudMqttServer, cloudMqttPort);

  Serial.println("\n🚀 Setup complete! Smart Plug ready!\n");
}

void loop() {
  checkResetButton();

  // Maintain LOCAL connection (if broker found)
  if (localMqttFound) {
    if (!localMqtt.connected()) {
      ledStatus("connecting");
      reconnectLocalMQTT();
      delay(100);
    }
    localMqtt.loop();
  }

  // Maintain CLOUD connection (always)
  if (!cloudMqtt.connected()) {
    reconnectCloudMQTT();
    delay(100);
  }
  cloudMqtt.loop();

  // Update LED status
  if ((localMqttFound && localMqtt.connected()) || cloudMqtt.connected()) {
    ledStatus("connected");
  } else {
    ledStatus("error");
  }

  // Heartbeat
  unsigned long now = millis();
  if (now - lastHeartbeat > HEARTBEAT_INTERVAL) {
    lastHeartbeat = now;
    
    if ((localMqttFound && localMqtt.connected()) || cloudMqtt.connected()) {
      publishState();
    }
  }
  
  // ✨ NEW: Publish power data every 2 seconds
  publishPowerData();
}