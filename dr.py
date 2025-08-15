#!/usr/bin/env python3
import sys
import os
import boto3

CLIENT_IDS = ["client_01", "client_02"]
REGIONS = ["us-east-1", "ap-northeast-1"]

# Parse mode=N format
mode = None
for arg in sys.argv[1:]:
    if arg.startswith("mode="):
        try:
            mode = int(arg.split("=")[1])
            if mode not in [1, 2, 3, 4]:
                print(f"Error: mode must be 1, 2, 3, or 4 (got {mode})")
                sys.exit(1)
        except ValueError:
            print(f"Error: Invalid mode value: {arg}")
            sys.exit(1)

if mode is None:
    print("Usage: python dr.py mode=N (where N is 1, 2, or 3)")
    sys.exit(1)

print(f"Starting in mode: {mode}")

dr_pattern = [
    {
        "mqtt1": "a10wed1626vai6-ats.iot.us-east-1.amazonaws.com",
        "mqtt2": "a10wed1626vai6-ats.iot.us-east-1.amazonaws.com",
    },
    {
        "mqtt1": "a10wed1626vai6-ats.iot.us-east-1.amazonaws.com",
        "mqtt2": "a10wed1626vai6-ats.iot.ap-northeast-1.amazonaws.com",
    },
    {
        "mqtt1": "a10wed1626vai6-ats.iot.ap-northeast-1.amazonaws.com",
        "mqtt2": "a10wed1626vai6-ats.iot.ap-northeast-1.amazonaws.com",
    },
    {
        "mqtt1": "a10wed1626vai6-ats.iot.ap-northeast-1.amazonaws.com",
        "mqtt2": "a10wed1626vai6-ats.iot.us-east-1.amazonaws.com",
    },
]


# DNS record switching based on mode
route53 = boto3.client("route53")


def update_dns_record(
    hosted_zone_id: str,
    record_name: str,
    record_value: str,
    record_type: str = "CNAME",
    ttl: int = 0,
):
    """Update DNS record in Route53"""
    try:
        response = route53.change_resource_record_sets(
            HostedZoneId=hosted_zone_id,
            ChangeBatch={
                "Changes": [
                    {
                        "Action": "UPSERT",
                        "ResourceRecordSet": {
                            "Name": record_name,
                            "Type": record_type,
                            "TTL": ttl,
                            "ResourceRecords": [{"Value": record_value}],
                        },
                    }
                ]
            },
        )
        print(f"✅ DNS updated: {record_name} -> {record_value}")
        return response
    except Exception as e:
        print(f"❌ DNS update failed: {e}")
        return None


# Configure DNS based on mode
HOSTED_ZONE_ID = os.environ.get("HOSTED_ZONE_ID")
if not HOSTED_ZONE_ID:
    print("Error: HOSTED_ZONE_ID environment variable is required")
    print("Example: export HOSTED_ZONE_ID='/hostedzone/ZXXXXXXXXXXXXX'")
    sys.exit(1)

# Use dr_pattern based on mode (mode is 1-indexed, dr_pattern is 0-indexed)
pattern = dr_pattern[mode - 1]

# Update DNS records for each mqtt endpoint
for endpoint, target in pattern.items():
    record_name = f"{endpoint}.example.com"
    update_dns_record(
        hosted_zone_id=HOSTED_ZONE_ID,
        record_name=record_name,
        record_value=target,
    )

# Disconnect IoT connections
for region in REGIONS:
    client = boto3.client("iot-data", region_name=region)
    for client_id in CLIENT_IDS:
        try:
            client.delete_connection(clientId=client_id, preventWillMessage=True)
            print(f"✅ {region}: {client_id}")
        except Exception as e:
            print(f"❌ {region}: {client_id}")
