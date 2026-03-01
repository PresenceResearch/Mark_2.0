#!/bin/bash
echo "Switching Mark 2.0 from Dropbox to Local..."

# Stop current bot
launchctl stop com.markmanthy.m2 2>/dev/null
pkill -f "m2 run" 2>/dev/null
sleep 2

# Backup Dropbox version
cd "/Users/markmanthy/Library/CloudStorage/Dropbox"
mv "Marks Claw" "Marks Claw.backup.$(date +%Y%m%d)"

# Create symlink from Dropbox to local
ln -s ~/Code/mark2 "/Users/markmanthy/Library/CloudStorage/Dropbox/Marks Claw"

# Reinstall from local
cd ~/Code/mark2
source .venv/bin/activate
pip install -e . --force-reinstall

# Start bot
launchctl start com.markmanthy.m2

echo "✅ Switched to local! Bot restarted."
echo "Dropbox backup: ~/Dropbox/Marks Claw.backup.$(date +%Y%m%d)"
