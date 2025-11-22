#!/bin/bash
cd "/home/arthur/Documents/projet ai"

# Kill any existing Flask process on port 5000
if lsof -ti :5000 > /dev/null 2>&1; then
    echo "Stopping existing Flask server..."
    kill -9 $(lsof -ti :5000) 2>/dev/null
    sleep 1
fi

# Activate virtual environment and start Flask
source .venv/bin/activate
echo "Starting Flask server..."
flask run

