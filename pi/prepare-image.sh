#!/usr/bin/env bash
# Turns this Pi's card into a master to copy: removes everything that must differ between boxes, then powers off.
#     sudo bash prepare-image.sh
# Afterwards copy the card with Raspberry Pi Imager or any card copier. Each copy starts as a blank box.
#
# It also switches SSH off, because every copy would share one login. Keep it (for a test batch only) with: --keep-ssh
set -euo pipefail
[ "$(id -u)" = 0 ] || { echo "run it with sudo"; exit 1; }
[ -x /opt/fastbox/fastbox.py ] || { echo "run setup.sh first"; exit 1; }
grep -q '"fallback_source": *"[^"]' /etc/fastbox/config.json && { echo "STOPPED: /etc/fastbox/config.json plays a test video (fallback_source). Customers must not get that. Set it to \"\"."; exit 1; }
grep -q 'local_worker_ws' /etc/fastbox/config.json && { echo "STOPPED: /etc/fastbox/config.json still has local_worker_ws (laptop testing). Remove that line."; exit 1; }
echo "This forgets the box's label and every Wi-Fi network, removes logins (SSH keys), and powers the Pi off."
read -rp "Type yes to go on: " a; [ "$a" = yes ] || exit 1

systemctl stop fastbox
rm -f /var/lib/fastbox/identity.json
if [ "${1:-}" != --keep-ssh ]; then
  systemctl disable -q ssh ssh.socket 2>/dev/null || true
  rm -f /root/.ssh/authorized_keys /home/*/.ssh/authorized_keys
fi
rm -f /etc/ssh/ssh_host_*
rm -f /home/*/.bash_history /root/.bash_history
journalctl -q --rotate; journalctl -q --vacuum-time=1s || true
truncate -s 0 /etc/machine-id
rm -f /var/lib/dbus/machine-id /var/lib/NetworkManager/*.lease /var/lib/NetworkManager/secret_key
rm -rf /var/lib/bluetooth/*
# last: this drops the network, and with it an SSH session
nohup bash -c 'sleep 1
  nmcli -t -f UUID,TYPE connection | grep ":802-11-wireless$" | cut -d: -f1 | xargs -r -n1 nmcli connection delete
  rm -f /etc/netplan/*wlan* /etc/netplan/90-NM-*
  sync; poweroff' >/dev/null 2>&1 &
echo "Done. The Pi powers off in a few seconds; then copy the card."
