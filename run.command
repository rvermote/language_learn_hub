#!/usr/bin/env bash
# run.sh

set -e

cd "$(dirname "$0")"

# 1. Check if .env exists
if [ ! -f ".env" ]; then
    echo "Error: .env file not found."
    echo "Please create a .env file with necessary env variables."
    exit 1
fi

# 2. Set up the Python virtual environment
if [ ! -d "venv" ]; then
    echo "Creating virtual environment..."
    python3 -m venv venv
fi

echo "Activating virtual environment..."
source venv/bin/activate

# 3. Install/update dependencies
echo "Installing dependencies..."
pip install -r requirements.txt -q --no-cache-dir --no-binary :all:

# 4. Run the Python script
echo "Starting Korean Immersion Radio..."
python main.py