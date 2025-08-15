# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

MQTT DNS-based region switching sample for demonstrating DR and maintenance scenarios. Tests automatic region switching via Route53 CNAME record changes and forced disconnection using delete-connection API. Validates different MQTT library behaviors during DNS switching with TTL=0.

## Key Commands

### Setup
```bash
pip install -r requirements.txt  # Install awsiotsdk==1.21.5
pip install boto3                # Required for dr.py
pip install paho-mqtt             # Required for client_paho_01.py
```

### Running MQTT Clients
```bash
# AWS IoT SDK clients with DNS switching support
python client_awsiot_01.py  # Connects to mqtt1.example.com
python client_awsiot_02.py  # Connects to mqtt2.example.com

# paho-mqtt clients with DNS switching support
python client_paho_01.py    # Connects to mqtt1.example.com using paho-mqtt
python client_paho_02.py    # Connects to mqtt2.example.com using paho-mqtt
```

### DNS Switching and Forced Disconnect (dr.py)
**Requires environment variable setup:**
```bash
export HOSTED_ZONE_ID="/hostedzone/ZXXXXXXXXXXXXX"  # Replace with actual ID
```

```bash
python dr.py mode=1  # Both mqtt1 & mqtt2 -> us-east-1
python dr.py mode=2  # mqtt1 -> us-east-1, mqtt2 -> ap-northeast-1  
python dr.py mode=3  # Both mqtt1 & mqtt2 -> ap-northeast-1
python dr.py mode=4  # mqtt1 -> ap-northeast-1, mqtt2 -> us-east-1
```
Updates Route53 DNS records (TTL=0) then force disconnects all clients.

### Generate Test Certificates
```bash
# Creates CA certificate and server certificates for mqtt1/mqtt2.example.com
./generate_ca_and_cert.sh
```

## Architecture

### DNS-Based Region Switching Flow
1. **dr.py** updates Route53 CNAME records for mqtt1/mqtt2.example.com
2. Executes delete_connection API to force disconnect clients
3. Clients detect disconnection and trigger complete process restart
4. New process resolves updated DNS and reconnects to new region

### Client Reconnection Mechanism 

**AWS IoT SDK clients (client_awsiot_*.py):**
- **5-second wait** after disconnection for DNS propagation
- **3x DNS resolution attempts** with 1-second intervals for cache refresh
- **Complete process restart** via os.execl() to clear AWS IoT SDK internal caches

**paho-mqtt client (client_paho_01.py):**
- **Auto-reconnection** built into paho-mqtt library (no manual restart needed)
- **5-second wait** after disconnection for DNS propagation
- **3x DNS resolution attempts** after disconnection to refresh IP addresses
- **Validated**: DNS switching works reliably without process restart

**Why process restart is needed for AWS IoT SDK:** AWS IoT SDK maintains internal connection endpoint caches that cannot be cleared programmatically. Only a full process restart ensures new DNS resolution results are used.

### Core Functions Architecture
- `resolve_dns()`: DNS resolution with multiple attempts for reliable IP address retrieval
- `on_connection_interrupted()` / `on_disconnect()`: Handles forced disconnection with DNS propagation wait + process restart (AWS IoT SDK) or reconnection (paho-mqtt)
- `create_connection()` / `create_client()`: Creates new MQTT connection with fresh DNS resolution

### dr.py Pattern Configuration (4 modes)
```python
dr_pattern = [
    # Mode 1: All to us-east-1
    {"mqtt1": "us-east-1", "mqtt2": "us-east-1"},
    # Mode 2: Split regions  
    {"mqtt1": "us-east-1", "mqtt2": "ap-northeast-1"},
    # Mode 3: All to ap-northeast-1
    {"mqtt1": "ap-northeast-1", "mqtt2": "ap-northeast-1"},
    # Mode 4: Reverse split
    {"mqtt1": "ap-northeast-1", "mqtt2": "us-east-1"}
]
```

### Required Configuration
⚠️ **Certificate Setup Required**: `certs/` directory is in .gitignore and must be prepared for each environment.

- **Client certificates**: `certs/client.crt`, `certs/client.key` - Must be issued from AWS IoT Core in either region, then registered in both us-east-1 and ap-northeast-1
- **Generated certificates**: `certs/ca.crt`, `certs/mqtt1.example.com.crt/key`, `certs/mqtt2.example.com.crt/key` - Created by generate_ca_and_cert.sh
- Hosted Zone ID in dr.py: `/hostedzone/ZXXXXXXXXXXXXX` for example.com (replace with actual ID)
- TTL=0 for immediate DNS propagation (though actual propagation still takes ~5 seconds)

## Implementation Notes

### DNS Switching Reliability
Each component is essential and cannot be removed:
1. **Multiple DNS resolution attempts**: Single attempt often returns stale cache
2. **5-second propagation wait**: Even with TTL=0, real-world propagation takes time
3. **Process restart** (AWS IoT SDK only): Only way to clear AWS IoT SDK's internal endpoint cache
4. **Auto-reconnection** (paho-mqtt): Built-in reconnection handles DNS changes automatically

### Testing Results
- Removing any single component causes DNS switching to fail intermittently
- All components together provide reliable region switching
- AWS IoT SDK: Process restart approach chosen over connection recreation due to SDK limitations
- paho-mqtt: Auto-reconnection provides simpler but equally reliable DNS switching (validated)

## Known Issues & Solutions

- **DNS not switching (AWS IoT SDK):** Verify components are active (wait + DNS resolution + restart)
- **DNS not switching (paho-mqtt):** Check if auto-reconnection is enabled and DNS resolution is working
- **Connection fails after switch:** Check Route53 hosted zone ID matches configuration
- **Inconsistent switching:** Multiple dr.py attempts may be needed for propagation