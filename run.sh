#!/bin/sh
# Inside Debian: runs server and phone bridge, restarting either if it stops.
cd "$(dirname "$0")"
export PHONE_IP="$(cat ~/.dayframe/phone_ip)"
keep() { while true; do python3 "$@"; sleep 5; done; }
keep main.py serve &
keep phone.py &
wait
