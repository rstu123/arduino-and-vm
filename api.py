from fastapi import FastAPI, HTTPException, Depends, Header
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse
from pydantic import BaseModel
from typing import Optional
import jwt
import paho.mqtt.client as mqtt
from supabase_client import get_supabase
from mqtt_bridge import publish_command

app = FastAPI()

# CORS for Next.js
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # In production, specify your Vercel domain
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

mqtt_client = mqtt.Client()
try:
    mqtt_client.connect("localhost", 1883, 60)
    mqtt_client.loop_start()
    print("✅ Local MQTT client connected")
except Exception as e:
    print(f"⚠️  Local MQTT client failed: {e}")

supabase = get_supabase()

# ===== MODELS =====
class DeviceCommand(BaseModel):
    relay: str   # ✨ UPDATED: "relay1" or "relay2"
    action: str  # ✨ UPDATED: "ON" or "OFF"

class DeviceRegister(BaseModel):
    serial: str
    name: Optional[str] = None
    room: Optional[str] = None

# ===== AUTH HELPER =====
def get_current_user(authorization: Optional[str] = Header(None)):
    """Extract user from Supabase JWT token"""
    if not authorization:
        raise HTTPException(status_code=401, detail="Not authenticated")
    
    try:
        token = authorization.replace("Bearer ", "")
        # Supabase handles JWT validation
        user = supabase.auth.get_user(token)
        return user.user.id
    except:
        raise HTTPException(status_code=401, detail="Invalid token")

# ===== LOCAL CONTROL INTERFACE (NO AUTH REQUIRED) =====

@app.get("/control", response_class=HTMLResponse)
async def local_control_page():
    """
    Local control interface - works without internet!
    Access at: http://192.168.1.12:8000/control
    NO AUTHENTICATION - only accessible on local network
    """
    html_content = """
    <!DOCTYPE html>
    <html lang="en">
    <head>
        <meta charset="UTF-8">
        <meta name="viewport" content="width=device-width, initial-scale=1.0">
        <title>Smart Plug - Local Control</title>
        <style>
            * {
                margin: 0;
                padding: 0;
                box-sizing: border-box;
            }
            
            body {
                font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Arial, sans-serif;
                background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
                min-height: 100vh;
                padding: 20px;
            }
            
            .container {
                max-width: 800px;
                margin: 0 auto;
            }
            
            .header {
                text-align: center;
                color: white;
                margin-bottom: 30px;
            }
            
            .header h1 {
                font-size: 32px;
                margin-bottom: 10px;
            }
            
            .status {
                background: rgba(255, 255, 255, 0.2);
                padding: 10px 20px;
                border-radius: 20px;
                display: inline-block;
                color: white;
                font-weight: 600;
            }
            
            .device-card {
                background: white;
                border-radius: 20px;
                padding: 30px;
                margin-bottom: 20px;
                box-shadow: 0 10px 40px rgba(0, 0, 0, 0.2);
            }
            
            .device-header {
                display: flex;
                justify-content: space-between;
                align-items: center;
                margin-bottom: 20px;
                padding-bottom: 20px;
                border-bottom: 2px solid #f0f0f0;
            }
            
            .device-name {
                font-size: 24px;
                font-weight: bold;
                color: #333;
            }
            
            .device-serial {
                font-size: 14px;
                color: #666;
                margin-top: 5px;
            }
            
            .relay-controls {
                display: grid;
                grid-template-columns: 1fr 1fr;
                gap: 20px;
            }
            
            .relay-section {
                background: #f8f9fa;
                padding: 20px;
                border-radius: 15px;
            }
            
            .relay-label {
                font-size: 16px;
                font-weight: 600;
                color: #555;
                margin-bottom: 15px;
            }
            
            .button-group {
                display: flex;
                gap: 10px;
            }
            
            button {
                flex: 1;
                padding: 15px;
                border: none;
                border-radius: 10px;
                font-size: 16px;
                font-weight: 600;
                cursor: pointer;
                transition: all 0.3s ease;
            }
            
            .btn-on {
                background: #10b981;
                color: white;
            }
            
            .btn-on:hover {
                background: #059669;
                transform: translateY(-2px);
                box-shadow: 0 5px 15px rgba(16, 185, 129, 0.3);
            }
            
            .btn-off {
                background: #ef4444;
                color: white;
            }
            
            .btn-off:hover {
                background: #dc2626;
                transform: translateY(-2px);
                box-shadow: 0 5px 15px rgba(239, 68, 68, 0.3);
            }
            
            .info-box {
                background: #e0e7ff;
                color: #4338ca;
                padding: 15px;
                border-radius: 10px;
                margin-top: 20px;
                font-size: 14px;
            }
            
            .toast {
                position: fixed;
                bottom: 30px;
                right: 30px;
                background: white;
                padding: 20px 30px;
                border-radius: 10px;
                box-shadow: 0 10px 40px rgba(0, 0, 0, 0.3);
                display: none;
                font-weight: 600;
                z-index: 1000;
            }
            
            .toast.show {
                display: block;
                animation: slideIn 0.3s ease;
            }
            
            @keyframes slideIn {
                from {
                    transform: translateX(400px);
                    opacity: 0;
                }
                to {
                    transform: translateX(0);
                    opacity: 1;
                }
            }
            
            .online-badge {
                background: #10b981;
                color: white;
                padding: 5px 15px;
                border-radius: 20px;
                font-size: 14px;
                font-weight: 600;
            }
            
            @media (max-width: 600px) {
                .relay-controls {
                    grid-template-columns: 1fr;
                }
            }
        </style>
    </head>
    <body>
        <div class="container">
            <div class="header">
                <h1>🔌 Smart Plug Local Control</h1>
                <div class="status">
                    ✅ Local Network Mode - Works Offline
                </div>
            </div>
            
            <div class="device-card">
                <div class="device-header">
                    <div>
                        <div class="device-name">Smart Plug</div>
                        <div class="device-serial">PLUG-ESP32-2878</div>
                    </div>
                    <span class="online-badge">LOCAL</span>
                </div>
                
                <div class="relay-controls">
                    <div class="relay-section">
                        <div class="relay-label">⚡ Relay 1</div>
                        <div class="button-group">
                            <button class="btn-on" onclick="sendCommand('relay1', 'ON')">
                                ON
                            </button>
                            <button class="btn-off" onclick="sendCommand('relay1', 'OFF')">
                                OFF
                            </button>
                        </div>
                    </div>
                    
                    <div class="relay-section">
                        <div class="relay-label">⚡ Relay 2</div>
                        <div class="button-group">
                            <button class="btn-on" onclick="sendCommand('relay2', 'ON')">
                                ON
                            </button>
                            <button class="btn-off" onclick="sendCommand('relay2', 'OFF')">
                                OFF
                            </button>
                        </div>
                    </div>
                </div>
                
                <div class="info-box">
                    ℹ️ <strong>Local Control:</strong> This interface works directly on your home network. 
                    No internet connection required. No login needed.
                    <br><br>
                    📱 <strong>Tip:</strong> Bookmark this page or add to home screen for quick access!
                </div>
            </div>
        </div>
        
        <div class="toast" id="toast"></div>
        
        <script>
            function sendCommand(relay, state) {
                const topic = `home/PLUG-ESP32-2878/${relay}/cmd`;
                
                fetch('/local/mqtt/publish', {
                    method: 'POST',
                    headers: {
                        'Content-Type': 'application/json',
                    },
                    body: JSON.stringify({
                        topic: topic,
                        payload: state
                    })
                })
                .then(response => response.json())
                .then(data => {
                    showToast(`✅ ${relay.toUpperCase()} → ${state}`);
                })
                .catch(error => {
                    showToast(`❌ Failed to send command`);
                    console.error('Error:', error);
                });
            }
            
            function showToast(message) {
                const toast = document.getElementById('toast');
                toast.textContent = message;
                toast.classList.add('show');
                
                setTimeout(() => {
                    toast.classList.remove('show');
                }, 3000);
            }
        </script>
    </body>
    </html>
    """
    return HTMLResponse(content=html_content)


class MQTTPublishRequest(BaseModel):
    topic: str
    payload: str


@app.post("/local/mqtt/publish")
async def local_mqtt_publish(data: MQTTPublishRequest):
    """
    Publish MQTT command locally - NO AUTHENTICATION
    Only accessible on local network!
    """
    try:
        mqtt_client.publish(data.topic, data.payload)
        return {
            "success": True,
            "topic": data.topic,
            "payload": data.payload,
            "message": "Command published to local MQTT"
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"MQTT publish failed: {str(e)}")


# ===== ENDPOINTS =====

@app.get("/")
def home():
    return {
        "status": "Local Controller Running",
        "mqtt": "Connected to local + cloud"
    }

@app.get("/devices")
def list_devices(user_id: str = Depends(get_current_user)):
    """List all devices for current user"""
    result = supabase.table("devices").select("*").eq("user_id", user_id).execute()
    return result.data

@app.post("/devices/register")
def register_device(device: DeviceRegister, user_id: str = Depends(get_current_user)):
    """Register/claim a new device"""
    try:
        result = supabase.table("devices").insert({
            "serial": device.serial,
            "name": device.name or device.serial,
            "room": device.room,
            "user_id": user_id,
            "device_type": "esp32",
            "current_state": "OFF",
            "is_online": False
        }).execute()
        
        return result.data[0]
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

@app.post("/devices/{serial}/command")
def send_command(serial: str, cmd: DeviceCommand, user_id: str = Depends(get_current_user)):
    """
    ✨ UPDATED: Send ON/OFF command to specific relay
    """
    
    # Validate inputs
    if cmd.action not in ["ON", "OFF"]:
        raise HTTPException(status_code=400, detail="Action must be ON or OFF")
    
    if cmd.relay not in ["relay1", "relay2"]:
        raise HTTPException(status_code=400, detail="Relay must be relay1 or relay2")
    
    # Verify device belongs to user
    result = supabase.table("devices").select("*").eq("serial", serial).eq("user_id", user_id).execute()
    
    if not result.data:
        raise HTTPException(status_code=404, detail="Device not found")
    
    device = result.data[0]
    
    # ✨ UPDATED: Publish to MQTT with relay parameter
    try:
        success = publish_command(serial, cmd.relay, cmd.action)
        
        if not success:
            raise HTTPException(status_code=500, detail="Failed to publish MQTT command")
        
        # Log the action
        supabase.table("toggle_logs").insert({
            "device_id": device["id"],
            "user_id": user_id,
            "action": cmd.action,
            "source": "dashboard"
        }).execute()
        
        print(f"[API] ✅ Command sent: {serial}/{cmd.relay} -> {cmd.action}")
        
        return {
            "status": "success",
            "command": cmd.action,
            "relay": cmd.relay,
            "serial": serial
        }
    
    except Exception as e:
        print(f"[API ERROR] Failed to send command: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/devices/{serial}/state")
def get_device_state(serial: str, user_id: str = Depends(get_current_user)):
    """Get current device state"""
    result = supabase.table("devices").select("*").eq("serial", serial).eq("user_id", user_id).execute()
    
    if not result.data:
        raise HTTPException(status_code=404, detail="Device not found")
    
    return result.data[0]

@app.get("/devices/{serial}/logs")
def get_device_logs(serial: str, user_id: str = Depends(get_current_user)):
    """Get toggle history"""
    # First verify device belongs to user
    device_result = supabase.table("devices").select("id").eq("serial", serial).eq("user_id", user_id).execute()
    
    if not device_result.data:
        raise HTTPException(status_code=404, detail="Device not found")
    
    device_id = device_result.data[0]["id"]
    
    # Get logs
    logs = supabase.table("toggle_logs").select("*").eq("device_id", device_id).order("timestamp", desc=True).limit(50).execute()
    
    return logs.data

# ✨ NEW: Power history endpoint
@app.get("/devices/{serial}/power-history")
def get_power_history(serial: str, limit: int = 50, user_id: str = Depends(get_current_user)):
    """
    Get power consumption history for a device
    """
    try:
        # Verify device belongs to user and get device ID
        device_result = supabase.table("devices")\
            .select("id")\
            .eq("serial", serial)\
            .eq("user_id", user_id)\
            .execute()
        
        if not device_result.data:
            raise HTTPException(status_code=404, detail="Device not found")
        
        device_id = device_result.data[0]["id"]
        
        # Get power readings (most recent first, then reverse)
        readings_result = supabase.table("power_readings")\
            .select("power_watts, timestamp")\
            .eq("device_id", device_id)\
            .order("timestamp", desc=True)\
            .limit(limit)\
            .execute()
        
        # Reverse to get chronological order (oldest to newest)
        readings = readings_result.data if readings_result.data else []
        readings.reverse()
        
        return {"readings": readings}
    
    except HTTPException:
        raise
    except Exception as e:
        print(f"[API ERROR] /devices/{serial}/power-history: {e}")
        raise HTTPException(status_code=500, detail=str(e))