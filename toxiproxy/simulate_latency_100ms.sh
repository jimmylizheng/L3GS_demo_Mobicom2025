#!/bin/bash

# Configuration
FLASK_PORT=5000
TOXIPROXY_PORT=5100
PROXY_NAME="flask_api"
LATENCY_MS=100  

if [[ "$OSTYPE" == "msys" || "$OSTYPE" == "cygwin" || "$OSTYPE" == "win32"  ]]; then
    TOXIPROXY_CLI="./toxiproxy-cli.exe"
else
    TOXIPROXY_CLI="toxiproxy-cli"
fi

# Check if toxiproxy-cli is installed
if ! command -v $TOXIPROXY_CLI &> /dev/null
then
    echo "Error: $TOXIPROXY_CLI is not installed. Install it first."
    exit 1
fi

# Step 1: Delete the existing proxy (if it exists)
if ! $TOXIPROXY_CLI inspect $PROXY_NAME &>/dev/null; then
    echo "Proxy $PROXY_NAME does not exist. Creating proxy..."
    # Step 1: Create the proxy
    $TOXIPROXY_CLI create --listen 127.0.0.1:$TOXIPROXY_PORT --upstream 127.0.0.1:$FLASK_PORT $PROXY_NAME
else
    echo "Proxy $PROXY_NAME already exists. Skipping creation."
fi


$TOXIPROXY_CLI create --listen 127.0.0.1:$TOXIPROXY_PORT --upstream 127.0.0.1:$FLASK_PORT $PROXY_NAME

$TOXIPROXY_CLI toxic add -t latency -a latency=$LATENCY_MS -d $PROXY_NAME

echo "Toxiproxy is now adding $LATENCY_MS ms of latency."
echo "Send requests to http://127.0.0.1:$TOXIPROXY_PORT instead of $FLASK_PORT."
