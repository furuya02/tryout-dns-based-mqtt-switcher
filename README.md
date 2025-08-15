# MQTT DNS-based Region Switching Sample

## 概要

このプロジェクトは、DRや定期保守をイメージしたMQTTサーバの切り替えを一気に変更する要領を検証するためのツールセットです。Route53のCNAMEレコード切り替えによる自動リージョン切り替えと、Delete Connection APIを使用した強制切断・再接続機能をテストできます。

## 主要機能

- **DNS-based Region Switching**: Route53のCNAMEレコードを切り替えてリージョン間で自動切り替え
- **Forced Disconnection**: Delete Connection APIによる強制切断
- **Automatic Reconnection**: 切断時に新しいDNS解決結果を使用した自動再接続
- **Multiple MQTT Libraries**: AWS IoT SDKとpaho-mqttの2種類のライブラリで動作確認

## 必要条件

- Python 3.10+
- AWS アカウントとIoT Coreへのアクセス権限
- boto3用のAWS認証情報設定済み
- Route53でのDNSホストゾーン管理権限

## セットアップ

```bash
# 依存関係のインストール
pip install -r requirements.txt  # awsiotsdk==1.21.5
pip install boto3                # Required for dr.py
pip install paho-mqtt             # Required for client_paho_01.py

# 証明書の生成（テスト用）
# CA証明書とサーバ証明書を生成
# 注意: certs/配下は.gitignoreによりcommitされません
./generate_ca_and_cert.sh
```

## クライアント実装

DNS切り替え時の挙動が異なるため、2種類のMQTTライブラリで実装したものを用意して動作確認しています：

### AWS IoT SDK版クライアント
```bash
python client_awsiot_01.py  # mqtt1.example.com に接続
python client_awsiot_02.py  # mqtt2.example.com に接続
```

### paho-mqtt版クライアント
```bash
python client_paho_01.py    # mqtt1.example.com に接続
python client_paho_02.py    # mqtt2.example.com に接続
```

### クライアント設定

- **01系**: CLIENT_ID = "client_01", ENDPOINT = "mqtt1.example.com"
- **02系**: CLIENT_ID = "client_02", ENDPOINT = "mqtt2.example.com"

各クライアントは以下の動作をします：
- 指定されたエンドポイントに接続
- `device/{client_id}`トピックに1秒ごとにメッセージを発行
- 接続が切断された場合の自動再接続（ライブラリごとに異なる手法）
- Ctrl+Cで停止

## DNS切り替えと強制切断（dr.py）

**実行前に環境変数の設定が必要です**:
```bash
export HOSTED_ZONE_ID="/hostedzone/ZXXXXXXXXXXXXX"  # 実際のHosted Zone IDを設定
```

```bash
python dr.py mode=1  # 両方とも us-east-1
python dr.py mode=2  # client_01: us-east-1, client_02: ap-northeast-1  
python dr.py mode=3  # 両方とも ap-northeast-1
python dr.py mode=4  # client_01: ap-northeast-1, client_02: us-east-1
```

### DNS切り替えパターン

|mode|client_01|client_02|
|:--|:--|:--|
|1|us-east-1|us-east-1|
|2|us-east-1|ap-northeast-1|
|3|ap-northeast-1|ap-northeast-1|
|4|ap-northeast-1|us-east-1|

### dr.pyの動作フロー

1. **Route53レコード更新**: mqtt1/mqtt2.example.comのCNAMEレコードを指定パターンに更新（TTL=0秒）
2. **強制切断**: Delete Connection APIを使用してすべてのクライアントを強制切断
3. **自動再接続**: クライアントは切断を検知して再接続プロセスを実行
4. **新リージョン接続**: 更新されたDNS解決結果で新しいリージョンに接続

## DNSキャッシュ対応

DNSレコードのTTLは0に設定されていますが、様々なレベルでのキャッシュ（OS、ライブラリ、ネットワーク機器など）が影響するため、以下の工夫を実装しています：

### 共通対応
- **5秒の待機時間**: DNS切り替え後にDNS伝播を待つ
- **3回連続DNS解決**: `resolve_dns()`関数で確実な切り替えを保証

### ライブラリ別対応

**AWS IoT SDK版**:
- **プロセス全体の再起動**: ライブラリ自体がエンドポイントをキャッシュするため、`os.execl()`で完全再起動
- **手動再接続制御**: `on_connection_interrupted`コールバックで再接続処理を制御

**paho-mqtt版**:
- **自動再接続機能**: ライブラリの内蔵機能を活用した自動再接続
- **DNS切り替え対応**: プロセス再起動なしでもDNS切り替えに確実に対応

## 技術仕様

### メッセージフォーマット
```
"🐸🐸🐸🐸🐸 123456"  # 絵文字 + ランダム番号（client_01/paho版）
"🐹🐹🐹🐹🐹 123456"  # 絵文字 + ランダム番号（client_02版）
```

### 証明書設定

**⚠️ 重要**: `certs/`配下のファイルは`.gitignore`によりcommitされません。初回セットアップ時に必要な証明書を準備してください。

```
certs/
├── client.crt                   # クライアント証明書（AWS IoT Core発行が必要）
├── client.key                   # クライアント秘密鍵（AWS IoT Core発行が必要）
├── ca.crt                       # CA証明書（generate_ca_and_cert.sh生成）
├── mqtt1.example.com.crt        # サーバ証明書（mqtt1用、generate_ca_and_cert.sh生成）
├── mqtt1.example.com.key        # サーバ秘密鍵（mqtt1用、generate_ca_and_cert.sh生成）
├── mqtt2.example.com.crt        # サーバ証明書（mqtt2用、generate_ca_and_cert.sh生成）
└── mqtt2.example.com.key        # サーバ秘密鍵（mqtt2用、generate_ca_and_cert.sh生成）
```

**証明書の準備手順**：

1. **CA/サーバ証明書の生成** （自動）:
   ```bash
   ./generate_ca_and_cert.sh
   ```

2. **クライアント証明書の準備** （手動）:
   - どちらかのAWSリージョン（us-east-1またはap-northeast-1）でIoT Coreからクライアント証明書を発行
   - 発行した証明書をもう一方のリージョンにも登録
   - `client.crt`と`client.key`として`certs/`ディレクトリに配置
   - 両リージョンでIoT Coreに接続できるように設定

### Route53設定
- **環境変数設定が必要**: dr.pyは環境変数`HOSTED_ZONE_ID`からHosted Zone IDを取得します
  ```bash
  export HOSTED_ZONE_ID="/hostedzone/ZXXXXXXXXXXXXX"  # 実際のIDを設定
  ```
- TTL=0 for immediate DNS propagation
- CNAME records: mqtt1/mqtt2.example.com

## 再接続メカニズムの違い

### AWS IoT SDK
- Delete Connection APIで強制切断 → `on_connection_interrupted`コールバック発火
- DNS伝播待機（5秒） → DNS解決実行 → プロセス全体再起動
- 新プロセスで新しいDNS解決結果を使用して再接続

### paho-mqtt
- Delete Connection APIで強制切断 → `on_disconnect`コールバック発火
- DNS伝播待機（5秒） → DNS解決実行
- ライブラリの自動再接続機能で新しいエンドポイントに接続
- **検証結果**: プロセス再起動なしでもDNS切り替えが確実に動作することを確認

## トラブルシューティング

### DNS切り替えが機能しない
- Route53のホストゾーンIDが正しく設定されているか確認
- TTL=0でも実際の伝播には時間がかかる場合がある
- 複数回の切り替え試行が必要な場合がある

### 接続エラー
- 証明書がAWS IoTでアクティブ化されているか確認
- IoTポリシーが正しくアタッチされているか確認
- エンドポイントのDNS解決が正しく動作しているか確認

### ライブラリ別の動作確認結果
- **AWS IoT SDK**: プロセス再起動が必須（内部キャッシュのため）
- **paho-mqtt**: 自動再接続のみでDNS切り替えが確実に動作（検証済み）

## ライセンス

MIT