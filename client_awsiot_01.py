import json
import random
import sys
import os
import socket
from time import sleep
from awsiot import mqtt_connection_builder
from awscrt import mqtt

# ========================================
# MQTT接続設定
# ========================================
MESSAGE = "🐸🐸🐸🐸🐸"  # 送信するメッセージ
CLIENT_ID = "client_01"  # クライアントID（dr.pyのdelete_connectionで使用される識別子）
ENDPOINT = "mqtt1.example.com"  # 接続先エンドポイント（Route53でCNAMEレコードを切り替え可能）
TOPIC = f"device/{CLIENT_ID}"  # メッセージを発行するトピック

# グローバル変数
mqtt_connection = None  # MQTT接続オブジェクト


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


def on_connection_interrupted(connection, error, **kwargs):
    """
    MQTT接続が切断された時のコールバック関数

    dr.pyでdelete_connectionが実行されると、この関数が呼ばれる。
    DNSレコードが変更されている可能性があるため、DNS伝播を待機してから
    プロセス全体を再起動して新しいDNS解決結果を使用する。
    """
    print(f"Lost: {error}")

    # DNS伝播を待つ（TTL=0でも実際の伝播には時間がかかる）
    # テストの結果、5秒の待機が必要であることが判明
    print("Waiting for DNS propagation...")
    sleep(5)

    # AWS IoT SDKが内部でエンドポイントをキャッシュしているため、
    # プロセス全体を再起動して完全にクリアする必要がある
    # （これがないと古いIPアドレスに接続し続ける）
    print("Restarting process to force new DNS resolution...")
    python = sys.executable
    os.execl(
        python, python, *sys.argv
    )  # 現在のプロセスを新しいPythonプロセスで置き換え


def create_connection():
    """
    新しいMQTT接続を作成する

    プロセス再起動後に呼ばれ、新しいDNS解決結果を使用して
    接続を確立する。
    """
    # 接続作成前にDNS解決を実行（重要：古いIPアドレスの使用を防ぐ）
    resolve_dns()

    print(f"Creating connection with client ID: {CLIENT_ID}")

    return mqtt_connection_builder.mtls_from_path(
        endpoint=ENDPOINT,  # 接続先エンドポイント
        port=8883,  # MQTTSポート
        cert_filepath="./certs/client.crt",  # クライアント証明書
        pri_key_filepath="./certs/client.key",  # クライアント秘密鍵
        ca_filepath="./certs/ca.crt",  # CA証明書
        client_id=CLIENT_ID,  # クライアントID（dr.pyで指定されるID）
        on_connection_interrupted=on_connection_interrupted,  # 切断時のコールバック
        # on_connection_resumed=on_connection_resumed,  # 再接続時のコールバック
        clean_session=True,  # クリーンセッション（前回の接続情報を保持しない）
        keep_alive_secs=30,  # キープアライブ間隔（秒）
        reconnect_min_timeout_secs=1,  # 最小再接続待機時間
        reconnect_max_timeout_secs=3,  # 最大再接続待機時間
        servername=ENDPOINT,  # TLS検証用のサーバー名（重要：証明書検証に必要）
    )


# ========================================
# メイン処理
# ========================================
# MQTT接続を作成
mqtt_connection = create_connection()

# 接続を確立
print("Connecting...")
mqtt_connection.connect().result()
print("Connected")

# メッセージ送信ループ
i = 0
try:
    while True:
        # メッセージを作成（カウンタ付きも可能）
        # message = {"device_id": CLIENT_ID, "counter": i}
        message = f"{MESSAGE} {random.randint(1, 1000000)}"
        try:
            # MQTTメッセージを発行
            mqtt_connection.publish(
                topic=TOPIC,  # トピック
                payload=json.dumps(message),  # JSONエンコードしたメッセージ
                qos=mqtt.QoS.AT_LEAST_ONCE,  # QoS 1（少なくとも1回配信）
            )
            print(f"{CLIENT_ID}: {i}")
        except:
            # 発行エラーは無視して続行
            pass
        i += 1
        sleep(1)  # 1秒待機
except KeyboardInterrupt:
    # Ctrl+Cで正常終了
    mqtt_connection.disconnect().result()
