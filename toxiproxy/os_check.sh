#!/bin/sh

OS_TYPE=$(uname)

if [ "$OS_TYPE" = "Darwin" ]; then
    echo "Running on macOS"
elif [ "$OS_TYPE" = "Linux" ]; then
    echo "Running on Linux"
elif [ "$(expr substr $(uname -s) 1 5)" = "MINGW" ] || [ "$(expr substr $(uname -s) 1 5)" = "MSYS" ]; then
    echo "Running on Windows (Git Bash or MSYS)"
else
    echo "Unknown OS: $OS_TYPE"
fi
