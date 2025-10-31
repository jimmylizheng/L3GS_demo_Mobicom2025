#!/bin/bash

# Configuration
PROXY_NAME="flask_api"

# Check if toxiproxy-cli is installed
if ! command -v ./toxiproxy-cli.exe &> /dev/null
then
    echo "Error: toxiproxy-cli is not installed. Install it first."
    exit 1
fi

# Step 1: Delete the proxy
./toxiproxy-cli.exe delete $PROXY_NAME 2>/dev/null

echo "Deleted Toxiproxy proxy: $PROXY_NAME."
