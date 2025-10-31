#!/bin/bash

# Default values (can be overridden by arguments)
FLASK_PORT=5000
TOXIPROXY_PORT=5100
PROXY_NAME="flask_api"
LATENCY_MS=0
BANDWIDTH_KBPS=0

# Check if there are input parameters for latency and bandwidth
while getopts "l:b:" opt; do
  case $opt in
    l) LATENCY_MS=$OPTARG ;;
    b) BANDWIDTH_KBPS=$OPTARG ;;
    *) echo "Invalid option"; exit 1 ;;
  esac
done

if [[ "$LATENCY_MS" -gt 0 && "$BANDWIDTH_KBPS" -gt 0 ]]; then
  echo "Simulating latency of $LATENCY_MS ms and bandwidth limit of $BANDWIDTH_KBPS KB/s."
elif [[ "$LATENCY_MS" -gt 0 ]]; then
  echo "Simulating latency of $LATENCY_MS ms."
elif [[ "$BANDWIDTH_KBPS" -gt 0 ]]; then
  echo "Simulating bandwidth limit of $BANDWIDTH_KBPS KB/s."
else
  echo "No latency or bandwidth specified."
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

echo "Latency is: $LATENCY_MS"
echo "Bandwidth is: $BANDWIDTH_KBPS"
echo "PROXY_NAME is: $PROXY_NAME"

$TOXIPROXY_CLI delete $PROXY_NAME 2>/dev/null
$TOXIPROXY_CLI create --listen 127.0.0.1:$TOXIPROXY_PORT --upstream 127.0.0.1:$FLASK_PORT $PROXY_NAME

$TOXIPROXY_CLI toxic add -t latency -a latency=$LATENCY_MS -d $PROXY_NAME
$TOXIPROXY_CLI toxic add -t bandwidth -a rate=$BANDWIDTH_KBPS -d $PROXY_NAME

echo "Toxiproxy is now simulating traffic."
echo "Send requests to http://127.0.0.1:$TOXIPROXY_PORT instead of $FLASK_PORT."