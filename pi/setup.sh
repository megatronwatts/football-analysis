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
# First-time Wi-Fi setup: when the box has no network for ~45 s it opens its own hotspot "FastBox-<last 4 of the
# box id>" (password = the pairing code on the label) with a setup page. Needs root to control NetworkManager.
sudo mkdir -p /etc/NetworkManager/dnsmasq-shared.d
# every name resolves to the box while the hotspot is up, so a phone's sign-in prompt opens the setup page
echo "address=/#/10.42.0.1" | sudo tee /etc/NetworkManager/dnsmasq-shared.d/fastbox-portal.conf >/dev/null
sudo tee /etc/systemd/system/football-portal.service >/dev/null <<UNIT
[Unit]
Description=FastBox Wi-Fi setup portal
After=NetworkManager.service
Wants=NetworkManager.service

[Service]
WorkingDirectory=$(pwd)
ExecStart=$(pwd)/.venv/bin/python portal.py run
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
UNIT
sudo systemctl daemon-reload
sudo systemctl enable football-stream.service football-portal.service
echo "Edit pi/config.json: backend_url (your API's https URL), device_id and device_secret (from the box's label)."
echo "Then: sudo systemctl start football-portal football-stream"
