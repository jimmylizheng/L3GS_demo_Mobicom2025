#!/bin/bash

# Default values (can be overridden by arguments)
FLASK_PORT=5000
TOXIPROXY_PORT=5100
PROXY_NAME="flask_api"
BANDWIDTH_KBPS=0

# Check if there are input parameters and bandwidth
while getopts "b:" opt; do
  case $opt in
    b) BANDWIDTH_KBPS=$OPTARG ;;
    *) echo "Invalid option"; exit 1 ;;
  esac
done

if [[  "$BANDWIDTH_KBPS" -gt 0 ]]; then
  echo "Simulating bandwidth limit of $BANDWIDTH_KBPS KB/s."
else
  echo "No bandwidth specified."
  exit 1
fi

# Detect OS and set correct toxiproxy-cli executable
if [[ "$OSTYPE" == "msys" || "$OSTYPE" == "cygwin" || "$OSTYPE" == "win32"  ]]; then
    TOXIPROXY_CLI="./toxiproxy/toxiproxy-cli.exe"
else
    TOXIPROXY_CLI="toxiproxy-cli"
fi

# Check if toxiproxy-cli is installed
if ! command -v $TOXIPROXY_CLI &> /dev/null
then
    echo "Error: $TOXIPROXY_CLI is not installed. Install it first."
    exit 1
fi

echo "Bandwidth is: $BANDWIDTH_KBPS"
echo "PROXY_NAME is: $PROXY_NAME"

$TOXIPROXY_CLI toxic update --toxicName="bandwidth_downstream" --attribute="rate=$BANDWIDTH_KBPS" $PROXY_NAME

echo "Toxiproxy is now simulating traffic."
echo "Send requests to http://127.0.0.1:$TOXIPROXY_PORT instead of $FLASK_PORT."