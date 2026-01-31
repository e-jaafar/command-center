#!/bin/bash
# Command Center - Start Script

cd /home/Jaafar/Desktop/command-center

# Check if virtual environment exists
if [ ! -d "venv" ]; then
    echo "Creating virtual environment..."
    python3 -m venv venv
    source venv/bin/activate
    pip install -r requirements.txt
else
    source venv/bin/activate
fi

# Start the application
echo "Starting Command Center on http://0.0.0.0:8080"
python app.py
