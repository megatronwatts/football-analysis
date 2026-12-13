#!/usr/bin/env bash
# Wi-Fi helper for Raspberry Pi OS Bookworm (NetworkManager). Run it over VNC / SSH / keyboard.
#   bash pi/wifi.sh list                 scan for networks
#   bash pi/wifi.sh connect "MyWifi"     asks for the password (not shown, not saved in shell history)
#   bash pi/wifi.sh status               show connection + internet check
#   bash pi/wifi.sh forget "MyWifi"      remove a saved network
set -euo pipefail

cmd="${1:-status}"

case "$cmd" in
  list)
    sudo nmcli device wifi rescan >/dev/null 2>&1 || true
    nmcli -f SSID,SIGNAL,SECURITY device wifi list
    ;;
  connect)
    ssid="${2:?usage: wifi.sh connect \"SSID\" [password]}"
    pass="${3:-}"
    if [ -z "$pass" ]; then
      read -rsp "Password for $ssid (leave empty for an open network): " pass
      echo
    fi
    if [ -n "$pass" ]; then
      sudo nmcli device wifi connect "$ssid" password "$pass"
    else
      sudo nmcli device wifi connect "$ssid"
    fi
    echo "Connected. NetworkManager saves it and reconnects automatically on boot."
    ;;
  forget)
    sudo nmcli connection delete "${2:?usage: wifi.sh forget \"SSID\"}"
    ;;
  status)
    nmcli -f DEVICE,TYPE,STATE,CONNECTION device status
    if curl -fsS --max-time 5 -o /dev/null https://rest.runpod.io; then
      echo "Internet: OK"
    else
      echo "Internet: NOT reachable"
    fi
    ;;
  *)
    echo "usage: wifi.sh {list|connect SSID [password]|forget SSID|status}"
    exit 1
    ;;
esac
