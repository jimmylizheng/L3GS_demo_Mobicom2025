#!/bin/bash

# Configuration
FLASK_PORT=5000
TOXIPROXY_PORT=5100
PROXY_NAME="flask_api"
BANDWIDTH_LIMIT_KBPS=125000  # 1gbps = 1000000 kbps = 125000 Kilobytes/sec

# Detect OS and set correct toxiproxy-cli executable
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
$TOXIPROXY_CLI delete $PROXY_NAME 2>/dev/null

# Step 2: Create the proxy
$TOXIPROXY_CLI create --listen 127.0.0.1:$TOXIPROXY_PORT --upstream 127.0.0.1:$FLASK_PORT $PROXY_NAME

# Step 3: Add bandwidth limitation
$TOXIPROXY_CLI toxic add -t bandwidth -a rate=$BANDWIDTH_LIMIT_KBPS -d $PROXY_NAME

echo "Toxiproxy is now limiting upload bandwidth to $BANDWIDTH_LIMIT_KBPS Kilobytes/secs."
echo "Send requests to http://127.0.0.1:$TOXIPROXY_PORT instead of $FLASK_PORT."
