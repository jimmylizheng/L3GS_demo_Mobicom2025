#!/bin/bash

if [[ "$OSTYPE" == "msys" || "$OSTYPE" == "cygwin" || "$OSTYPE" == "win32" ]]; then
    TOXIPROXY_SERVER="./toxiproxy-server.exe"
    # echo "win/Linux os"
    # echo "OS: $OSTYPE"
else
    TOXIPROXY_SERVER="toxiproxy-server"
    # echo "mac os"
    # echo "OS: $OSTYPE"
fi

# Check if toxiproxy-cli is installed
if ! command -v $TOXIPROXY_SERVER &> /dev/null
then
    echo "Error: $TOXIPROXY_SERVER is not installed. Install it first."
    exit 1
fi

echo "Starting... Proxy server"
# Step 1: Delete the proxy
$TOXIPROXY_SERVER

