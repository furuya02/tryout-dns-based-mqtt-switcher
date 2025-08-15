#!/bin/bash
# Generate CA certificate and server certificates for multiple servers

workdir="certs"
serverNameList=("mqtt1.example.com" "mqtt2.example.com")

# Create certificates directory
mkdir -p ${workdir}

echo "=== Generating CA Certificate ==="

# Generate CA private key
openssl genrsa -out ${workdir}/ca.key 2048

# Generate CA certificate
openssl req -new -x509 -key ${workdir}/ca.key -out ${workdir}/ca.crt -days 365 \
  -subj "/C=JP/ST=Tokyo/L=Tokyo/O=Test/OU=CA/CN=Test CA"

echo "=== Generating Server Certificates ==="

# Loop through server names and generate certificates for each
for serverName in "${serverNameList[@]}"; do
  echo "--- Generating certificate for ${serverName} ---"
  
  # Generate server private key
  openssl genrsa -out ${workdir}/${serverName}.key 2048
  
  # Generate server certificate signing request
  openssl req -new -key ${workdir}/${serverName}.key -out ${workdir}/${serverName}.csr \
    -subj "/C=JP/ST=Tokyo/L=Tokyo/O=Test/OU=MQTT/CN=${serverName}"
  
  # Generate server certificate signed by CA
  openssl x509 -req -in ${workdir}/${serverName}.csr -CA ${workdir}/ca.crt -CAkey ${workdir}/ca.key \
    -CAcreateserial -out ${workdir}/${serverName}.crt -days 365
  
  # Set permissions
  chmod 600 ${workdir}/${serverName}.key
  chmod 644 ${workdir}/${serverName}.crt
  
  # Clean up CSR
  rm ${workdir}/${serverName}.csr
done

echo ""
echo "=== Certificate Generation Complete ==="
echo "CA Certificate: ${workdir}/ca.crt"
echo "CA Private Key: ${workdir}/ca.key"

for serverName in "${serverNameList[@]}"; do
  echo "Server Certificate: ${workdir}/${serverName}.crt"
  echo "Server Private Key: ${workdir}/${serverName}.key"
done

echo ""
echo "=== CA Certificate Details ==="
openssl x509 -in ${workdir}/ca.crt -subject -noout

echo ""
echo "=== Server Certificate Details ==="
for serverName in "${serverNameList[@]}"; do
  echo "--- ${serverName} ---"
  openssl x509 -in ${workdir}/${serverName}.crt -subject -noout
  openssl x509 -in ${workdir}/${serverName}.crt -issuer -noout
done

echo ""
echo "=== Verification ==="
for serverName in "${serverNameList[@]}"; do
  echo "Verifying ${serverName} certificate:"
  openssl verify -CAfile ${workdir}/ca.crt ${workdir}/${serverName}.crt
done