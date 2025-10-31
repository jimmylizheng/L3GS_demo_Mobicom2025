#!/bin/bash

# Check if toxiproxy-cli is installed
if ! command -v ./toxiproxy-cli.exe &> /dev/null
then
    echo "Error: toxiproxy-cli is not installed. Install it first."
    exit 1
fi

# Step 1: Delete the proxy
./toxiproxy-server.exe

echo "Started Proxy server"
