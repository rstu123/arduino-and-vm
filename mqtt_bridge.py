import os
import ssl
import json
from datetime import datetime
import paho.mqtt.client as mqtt
from dotenv import load_dotenv
from supabase_client import get_supabase, reconnect_supabase

load_dotenv()

# Clients
local_client = None
cloud_client = None
supabase = get_supabase()

# ✨ NEW: Connection retry helper
def execute_with_retry(func, max_retries=3):
    """
    Execute a Supabase function with automatic retry on connection error
    """
    global supabase
    
    for attempt in range(max_retries):
        try:
            return func()
        except Exception as e:
            error_msg = str(e).lower()
            if "disconnected" in error_msg or "connection" in error_msg:
                print(f"[DB] ⚠️  Connection error (attempt {attempt + 1}/{max_retries})")
                if attempt < max_retries - 1:
                    supabase = reconnect_supabase()
                    continue
            # If not a connection error or last attempt, raise
            if attempt == max_retries - 1:
                raise

# ===== AUTO-REGISTRATION FUNCTION =====
def ensure_device_exists(serial):
    """
    Check if device exists in database, if not, create it.
    This allows auto-registration of new devices.
    """
    try:
        def check_and_create():
            # Check if device exists
            result = supabase.table("devices").select("*").eq("serial", serial).execute()
            
            if not result.data:
                # Device doesn't exist - create it!
                print(f"[DB] 🆕 New device detected: {serial}")
                print(f"[DB] 📝 Auto-registering device...")
                
                new_device = supabase.table("devices").insert({
                    "serial": serial,
                    "name": serial,
                    "device_type": "esp32",
                    "is_online": False,
                    "current_state": "OFF",
                    "room": "Unassigned",
                    "power_watts": 0
                }).execute()
                
                if new_device.data:
                    print(f"[DB] ✅ Device registered: {serial}")
                    print(f"[DB] 💡 Assign to user in admin dashboard!")
                    return True
                else:
                    print(f"[DB] ❌ Failed to register device")
                    return False
            else:
                return True
        
        return execute_with_retry(check_and_create)
            
    except Exception as e:
        print(f"[DB ERROR] Failed to check/create device: {e}")
        return False

# ===== LOCAL MQTT (Mosquitto on localhost) =====
def on_local_connect(client, userdata, flags, rc):
    print(f"[LOCAL] Connected with result code {rc}")
    client.subscribe("home/+/state")
    client.subscribe("home/+/lwt")
    client.subscribe("home/+/power")

def on_local_message(client, userdata, msg):
    topic = msg.topic
    payload = msg.payload.decode()
    
    print(f"[LOCAL] {topic}: {payload}")
    
    parts = topic.split("/")
    if len(parts) < 3:
        return
    
    serial = parts[1]
    msg_type = parts[2]
    
    # Auto-register device if needed
    ensure_device_exists(serial)
    
    # Handle POWER data
    if msg_type == "power":
        try:
            power_watts = float(payload)
            
            def save_power():
                # Get device ID from database
                device_result = supabase.table("devices")\
                    .select("id, user_id")\
                    .eq("serial", serial)\
                    .execute()
                
                if device_result.data and len(device_result.data) > 0:
                    device = device_result.data[0]
                    device_id = device['id']
                    
                    # Update current power in devices table
                    supabase.table("devices").update({
                        "power_watts": power_watts,
                        "last_seen": datetime.utcnow().isoformat()
                    }).eq("serial", serial).execute()
                    
                    # ✨ OPTIMIZED: Only save to power_readings every 10 seconds
                    # (reduces database load while keeping real-time display)
                    import time
                    current_time = int(time.time())
                    if not hasattr(save_power, 'last_save'):
                        save_power.last_save = {}
                    
                    if serial not in save_power.last_save or current_time - save_power.last_save.get(serial, 0) >= 10:
                        # Insert into power_readings for historical data
                        supabase.table("power_readings").insert({
                            "device_id": device_id,
                            "power_watts": power_watts
                        }).execute()
                        save_power.last_save[serial] = current_time
                        print(f"[DB] ⚡ {serial} = {power_watts:.2f}W (saved to history)")
                    else:
                        print(f"[DB] ⚡ {serial} = {power_watts:.2f}W (updated)")
                    
                    return True
                else:
                    print(f"[DB] ⚠️  Device not found: {serial}")
                    return False
            
            execute_with_retry(save_power)
                
        except ValueError:
            print(f"[ERROR] Invalid power value: {payload}")
        except Exception as e:
            print(f"[ERROR] Failed to save power data: {e}")
    
    # Update device state
    elif msg_type == "state":
        try:
            data = json.loads(payload)
            
            relay1_state = data.get("relay1", "OFF")
            relay2_state = data.get("relay2", "OFF")
            overall_state = "ON" if (relay1_state == "ON" or relay2_state == "ON") else "OFF"
            
            def update_state():
                supabase.table("devices").update({
                    "current_state": overall_state,
                    "is_online": True,
                    "last_seen": datetime.utcnow().isoformat()
                }).eq("serial", serial).execute()
                print(f"[DB] ✅ State: {serial} -> {overall_state} (R1:{relay1_state}, R2:{relay2_state})")
            
            execute_with_retry(update_state)
            
        except json.JSONDecodeError as e:
            print(f"[ERROR] Invalid JSON: {e}")
        except Exception as e:
            print(f"[ERROR] Failed to update device state: {e}")
    
    elif msg_type == "lwt":
        try:
            online = payload == "online"
            
            def update_lwt():
                supabase.table("devices").update({
                    "is_online": online,
                    "last_seen": datetime.utcnow().isoformat()
                }).eq("serial", serial).execute()
                print(f"[DB] ✅ {serial} is {'online' if online else 'offline'}")
            
            execute_with_retry(update_lwt)
                
        except Exception as e:
            print(f"[ERROR] Failed to update LWT: {e}")

def start_local_mqtt():
    global local_client
    local_client = mqtt.Client()
    local_client.on_connect = on_local_connect
    local_client.on_message = on_local_message
    
    broker = os.getenv("LOCAL_MQTT_BROKER", "localhost")
    port = int(os.getenv("LOCAL_MQTT_PORT", 1883))
    
    local_client.connect(broker, port, 60)
    local_client.loop_start()
    print(f"[LOCAL MQTT] Started on {broker}:{port}")

# ===== CLOUD MQTT (HiveMQ) =====
def on_cloud_connect(client, userdata, flags, rc):
    print(f"[CLOUD] Connected with result code {rc}")
    client.subscribe("home/+/relay1/cmd")
    client.subscribe("home/+/relay2/cmd")
    client.subscribe("home/+/power")

def on_cloud_message(client, userdata, msg):
    topic = msg.topic
    payload = msg.payload.decode()
    
    print(f"[CLOUD] Received: {topic}: {payload}")
    
    parts = topic.split("/")
    if len(parts) < 3:
        return
    
    serial = parts[1]
    msg_type = parts[2]
    
    # Handle power data from cloud
    if msg_type == "power":
        # Reuse local handler
        on_local_message(local_client, None, msg)
        return
    
    # Bridge cloud COMMAND to local devices
    if msg_type in ["relay1", "relay2"] and len(parts) == 4 and parts[3] == "cmd":
        if local_client:
            local_client.publish(topic, payload)
            print(f"[BRIDGE] ✅ Forwarded to local: {topic} -> {payload}")

def start_cloud_mqtt():
    global cloud_client
    cloud_client = mqtt.Client()
    cloud_client.on_connect = on_cloud_connect
    cloud_client.on_message = on_cloud_message
    
    # TLS/SSL setup for HiveMQ Cloud
    cloud_client.tls_set(cert_reqs=ssl.CERT_REQUIRED, tls_version=ssl.PROTOCOL_TLS)
    
    broker = os.getenv("CLOUD_MQTT_BROKER")
    port = int(os.getenv("CLOUD_MQTT_PORT", 8883))
    user = os.getenv("CLOUD_MQTT_USER")
    password = os.getenv("CLOUD_MQTT_PASSWORD")
    
    cloud_client.username_pw_set(user, password)
    cloud_client.connect(broker, port, 60)
    cloud_client.loop_start()
    print(f"[CLOUD MQTT] Started on {broker}:{port}")

def publish_command(serial: str, relay: str, command: str):
    """
    Publish command to specific relay on BOTH local and cloud
    relay: "relay1" or "relay2"
    command: "ON" or "OFF"
    """
    topic = f"home/{serial}/{relay}/cmd"
    
    published = False
    
    if local_client:
        result = local_client.publish(topic, command)
        if result.rc == 0:
            print(f"[LOCAL] 📤 Published {topic}: {command}")
            published = True
        else:
            print(f"[LOCAL] ❌ Failed to publish (rc={result.rc})")
    
    if cloud_client:
        result = cloud_client.publish(topic, command)
        if result.rc == 0:
            print(f"[CLOUD] 📤 Published {topic}: {command}")
            published = True
        else:
            print(f"[CLOUD] ❌ Failed to publish (rc={result.rc})")
    
    return published

# Start both on import
start_local_mqtt()
start_cloud_mqtt()