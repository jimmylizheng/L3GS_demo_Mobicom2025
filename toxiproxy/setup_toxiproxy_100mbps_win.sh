#!/bin/bash

# Configuration
FLASK_PORT=5000
TOXIPROXY_PORT=5100
PROXY_NAME="flask_api"
# kilobytes per second, NOT kilobits!
BANDWIDTH_LIMIT_KBPS=12500  # 100 Mbps = 100000 kbps = 12500 Kilobytes/sec

# Check if toxiproxy-cli is installed
if ! command -v ./toxiproxy-cli.exe &> /dev/null
then
    echo "Error: toxiproxy-cli is not installed. Install it first."
    exit 1
fi

# Step 1: Delete the existing proxy (if it exists)
./toxiproxy-cli.exe delete $PROXY_NAME 2>/dev/null

# Step 2: Create the proxy
./toxiproxy-cli.exe create --listen 127.0.0.1:5100 --upstream 127.0.0.1:5000 flask_api

# Step 3: Add bandwidth limitation
./toxiproxy-cli.exe toxic add -t bandwidth -a rate=$BANDWIDTH_LIMIT_KBPS -d $PROXY_NAME


echo "Toxiproxy is now limiting upload bandwidth to $BANDWIDTH_LIMIT_KBPS Kilobytes/secs."
echo "Send requests to http://127.0.0.1:$TOXIPROXY_PORT instead of $FLASK_PORT."
