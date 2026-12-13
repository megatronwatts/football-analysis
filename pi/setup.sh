#!/usr/bin/env bash
# One-time setup on the Pi 5. Installs from pi/wheels (offline) if present, else from the internet.
set -euo pipefail
cd "$(dirname "$0")"

python3 -m venv .venv
if [ -d wheels ]; then
  .venv/bin/pip install --no-index --find-links wheels -r requirements.txt
else
  .venv/bin/pip install -r requirements.txt
fi

[ -f config.json ] || cp config.example.json config.json

# Auto-start on boot
sudo tee /etc/systemd/system/football-stream.service >/dev/null <<UNIT
[Unit]
Description=Football HDMI streamer
After=network-online.target
Wants=network-online.target

[Service]
User=$USER
WorkingDirectory=$(pwd)
ExecStart=$(pwd)/.venv/bin/python stream.py
Restart=always
RestartSec=3

[Install]
WantedBy=multi-user.target
UNIT
sudo systemctl daemon-reload
sudo systemctl enable football-stream.service
echo "Edit pi/config.json (backend_url, device_token), then: sudo systemctl start football-stream"
