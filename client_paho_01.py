# -*- coding: utf-8 -*-
import json
import random
import socket
import ssl
from time import sleep
import paho.mqtt.client as mqtt

# ========================================
# MQTT接続設定
# ========================================
MESSAGE = "🐸🐸🐸🐸🐸"  # 送信するメッセージ
CLIENT_ID = "client_01"  # クライアントID（dr.pyのdelete_connectionで使用される識別子）
ENDPOINT = "mqtt1.example.com"  # 接続先エンドポイント（Route53でCNAMEレコードを切り替え可能）
TOPIC = f"device/{CLIENT_ID}"  # メッセージを発行するトピック
PORT = 8883  # MQTTSポート

# グローバル変数
is_connected = False  # 接続状態フラグ


def resolve_dns():
    """
    DNS解決を実行してエンドポイントのIPアドレスを確認する

    DNSレコードが変更された後、新しいIPアドレスを取得するために
    以下の処理を実行：
    1. ソケットタイムアウトを設定
    2. 複数回のDNS解決試行で確実性を高める
    """

    # ソケットのタイムアウトを設定
    socket.setdefaulttimeout(1)

    # 確実なDNS解決のため3回試行
    # （1回だけだと古いキャッシュが残る場合があることがテストで判明）
    for attempt in range(3):
        try:
            # IPv4アドレスのみを明示的に要求してDNS解決を実行
            addr_info = socket.getaddrinfo(
                ENDPOINT,
                8883,  # AWS IoT CoreのMQTTポート
                socket.AF_INET,  # IPv4を指定
                socket.SOCK_STREAM,  # TCPソケット
                socket.IPPROTO_TCP,  # TCPプロトコル
                socket.AI_ADDRCONFIG | socket.AI_V4MAPPED,  # アドレス設定オプション
            )
            # 解決されたすべてのIPアドレスを取得して表示
            if addr_info:
                ip_addresses = list(set([info[4][0] for info in addr_info]))
                print(f"DNS attempt {attempt+1} - IPs: {', '.join(ip_addresses)}")
            # 各試行間に1秒待機（DNS伝播のため）
            sleep(1)
        except Exception as e:
            print(f"DNS resolution attempt {attempt+1}: {e}")


def on_connect(client, userdata, flags, rc):
    """
    MQTT接続が確立された時のコールバック関数
    """
    global is_connected
    is_connected = rc == 0
    print("Connected" if rc == 0 else f"Connection failed with code {rc}")


def on_disconnect(client, userdata, rc):
    """
    MQTT接続が切断された時のコールバック関数

    dr.pyでdelete_connectionが実行されると、この関数が呼ばれる。
    DNSレコードが変更されている可能性があるため、DNS伝播を待機する。
    """
    global is_connected
    is_connected = False

    if rc != 0:  # 予期しない切断の場合
        print(f"Lost: Unexpected disconnection (code: {rc})")
        # DNS伝播を待つ（TTL=0でも実際の伝播には時間がかかる）
        # テストの結果、5秒の待機が必要であることが判明
        print("Waiting for DNS propagation...")
        sleep(5)
        resolve_dns()  # DNS解決を再実行して新しいIPアドレスを取得


def create_client():
    """
    新しいMQTTクライアントを作成する

    TLS証明書認証とコールバック関数を設定したクライアントを返す。
    """
    print(f"Creating connection with client ID: {CLIENT_ID}")

    # paho-mqttクライアントを作成
    client = mqtt.Client(client_id=CLIENT_ID, clean_session=True)

    # TLS設定
    context = ssl.create_default_context(ssl.Purpose.SERVER_AUTH)
    context.load_verify_locations("./certs/ca.crt")  # CA証明書
    context.load_cert_chain(
        "./certs/client.crt", "./certs/client.key"
    )  # クライアント証明書と秘密鍵
    client.tls_set_context(context)

    # コールバック関数を設定
    client.on_connect = on_connect
    client.on_disconnect = on_disconnect

    return client


# ========================================
# メイン処理
# ========================================
# MQTTクライアントを作成
client = create_client()

# 接続を確立
print("Connecting...")
client.connect(ENDPOINT, PORT, 60)
client.loop_start()  # ネットワークループを開始

# メッセージ送信ループ
i = 0
try:
    while True:
        if is_connected:
            # メッセージを作成（カウンタ付きも可能）
            message = f"{MESSAGE} {random.randint(1, 1000000)}"
            try:
                # MQTTメッセージを発行
                result = client.publish(TOPIC, json.dumps(message), qos=1)
                if result.rc == mqtt.MQTT_ERR_SUCCESS:
                    print(f"{CLIENT_ID}: {i}")
                else:
                    print(f"Publish failed: {result.rc}")
            except Exception as e:
                # 発行エラーは無視して続行
                print(f"Publish error: {e}")
            i += 1
            sleep(1)  # 1秒待機
        else:
            print("Not connected, waiting...")
            sleep(1)
except KeyboardInterrupt:
    # Ctrl+Cで正常終了
    print("Disconnecting...")
    client.disconnect()
    client.loop_stop()



