#!/usr/bin/env bash
# Installs the FastBox software on a Raspberry Pi 5 (Raspberry Pi OS Bookworm or newer). Run once per master card:
#     bash setup.sh
# Safe to run again to update. The box starts blank: its id and secret come from the website during set-up.
# Wi-Fi country (radio rules): FASTBOX_COUNTRY=GB bash setup.sh        default NG
set -euo pipefail
cd "$(dirname "$0")"
SRC=$(pwd)
[ "$(id -u)" = 0 ] || exec sudo FASTBOX_COUNTRY="${FASTBOX_COUNTRY:-NG}" bash "$SRC/setup.sh"

echo "== system packages"
apt-get update -q
apt-get install -y -q python3-venv python3-dbus python3-gi python3-cryptography bluez network-manager dnsmasq-base rfkill openssh-client

echo "== files"
id fastbox >/dev/null 2>&1 || useradd --system --no-create-home --shell /usr/sbin/nologin --groups video fastbox
install -d -m 755 /opt/fastbox /etc/fastbox
install -m 644 stream.py portal.py ble.py update.py guard.py VERSION requirements.txt /opt/fastbox/
install -m 755 fastbox.py /opt/fastbox/
sed -i 's/\r$//' /opt/fastbox/*.py /opt/fastbox/requirements.txt /opt/fastbox/VERSION
# what this copy brings replaces any half-tried update from the website
rm -rf /var/lib/fastbox/pending.json /var/lib/fastbox/previous /var/lib/fastbox/update_note.json
# the public half of the key that updates are signed with (site/tools/make_release.py keygen); without it the box takes no updates
if [ -f release_signers ]; then install -m 644 release_signers /etc/fastbox/release_signers; sed -i 's/\r$//' /etc/fastbox/release_signers
else echo "   (no release_signers file: this box cannot be updated from the website)"; fi
ln -sf /opt/fastbox/fastbox.py /usr/local/bin/fastbox
[ -f /etc/fastbox/config.json ] || install -m 644 config.example.json /etc/fastbox/config.json
[ -d /opt/fastbox/.venv ] || python3 -m venv /opt/fastbox/.venv
# wheels/ (from make_wheelhouse.py) is used when it is there, else the internet
/opt/fastbox/.venv/bin/pip install -q $([ -d wheels ] && echo --no-index --find-links wheels) -r /opt/fastbox/requirements.txt

echo "== radio"
command -v raspi-config >/dev/null && raspi-config nonint do_wifi_country "${FASTBOX_COUNTRY:-NG}" || true
rfkill unblock wifi bluetooth || true
systemctl enable -q --now bluetooth NetworkManager
# While the hotspot is up every name resolves to the box, so a phone's sign-in prompt opens the setup page
install -d /etc/NetworkManager/dnsmasq-shared.d
echo "address=/#/10.42.0.1" > /etc/NetworkManager/dnsmasq-shared.d/fastbox-portal.conf

echo "== service"
for old in football-stream football-portal; do
  systemctl disable -q --now $old 2>/dev/null || true
  rm -f /etc/systemd/system/$old.service
done
cat > /etc/systemd/system/fastbox.service <<'UNIT'
[Unit]
Description=FastBox (Bluetooth set-up, Wi-Fi, streaming)
After=dbus.service bluetooth.service NetworkManager.service
Wants=bluetooth.service NetworkManager.service
StartLimitIntervalSec=0

[Service]
# a copied card has no SSH host keys of its own yet
ExecStartPre=-/usr/bin/ssh-keygen -A
# goes back to the old software when an update does not start
ExecStartPre=-/usr/bin/python3 /opt/fastbox/guard.py
ExecStart=/usr/bin/python3 -u /opt/fastbox/fastbox.py run
Restart=always
RestartSec=3
StateDirectory=fastbox
StateDirectoryMode=0700
RuntimeDirectory=fastbox
RuntimeDirectoryMode=0755
NoNewPrivileges=yes
ProtectHome=yes
PrivateTmp=yes

[Install]
WantedBy=multi-user.target
UNIT
systemctl daemon-reload
systemctl enable -q fastbox
systemctl restart fastbox
sleep 4
systemctl is-active --quiet fastbox || { journalctl -u fastbox -n 30 --no-pager; echo "FAILED: the service is not running"; exit 1; }
echo
fastbox status || true
echo "INSTALLED. The box runs by itself from now on, also after a power cut."
echo "To make a master card for more boxes: sudo bash prepare-image.sh"
