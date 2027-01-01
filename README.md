# DAYFRAME CORE (Termux + proot Debian)

## Install (inside Debian)
    apt update && apt install -y python3 python3-venv tzdata unzip
    unzip dayframe.zip -d ~ && cd ~/dayframe
    python3 -m venv .venv && . .venv/bin/activate
    pip install -r requirements.txt
    python setup.py
    python test_core.py

## Run
    python main.py serve   # API + scheduler
    python main.py         # CLI

Data, key, log and daily backups live in ~/.dayframe

## Start on boot (run on the TERMUX side, not in Debian)
Install Termux:Boot and Termux:API (app and `pkg install termux-api`), then
create ~/.termux/boot/dayframe and chmod +x it:

    #!/data/data/com.termux/files/usr/bin/sh
    termux-wake-lock
    proot-distro login debian -- sh -c 'cd ~/dayframe && exec .venv/bin/python main.py serve'

Set Termux battery use to Unrestricted. Android (and MIUI especially) can still
kill it; reminders missed while dead fire on the next start.

## API
Send `X-API-Key` (from ~/.dayframe/config.json) on everything except /health.

    GET /health /time /weather[?refresh=true] /weather/forecast?hours=24
    GET|POST /tasks    GET|PATCH|DELETE /tasks/{id}
    GET|POST /memories GET|PATCH|DELETE /memories/{id}   GET /memories/search?q=
    GET /agent/context?q=   GET /agent/activity
    POST /agent/tools/{name}   JSON body = tool arguments

Tool names are in dayframe/tools.py. Deletes through tools need confirm=true;
any holder of the key can delete through REST.

## LAN
Set "allow_lan": true in config.json. The key is still required, but traffic is
plain HTTP: trusted Wi-Fi only, never port-forward it.

## Not yet built
Gemini client (point its function calling at /agent/tools).

## Phone bridge (POST /agent/tools/{name})
- "What's the weather?" -> get_weather
- "What do I need to finish?" -> list_tasks (includes overdue and undated)
- "Remember ..." -> save_memory with user_stated=true. Convert "tomorrow" to a date first (get_current_date).
- "Remind me ..." -> create_task with an ISO due_at
- Start of call -> get_daily_context (uses cached weather, so it stays fast offline)
- The server cannot ring the phone; the bridge would have to poll get_overdue_tasks.
- Bridge on another machine: set allow_lan.

## Grandstream bridge (inside Debian)
    apt install -y python3-websockets
    mkdir -p ~/.dayframe && nano ~/.dayframe/gemini_key    # paste key, save
    python3 main.py serve &
    PHONE_IP=<phone's IP> python3 phone.py

GRP2601W web page, Account 1: Account Active = Yes, SIP Server = <Android IP>:5060,
SIP User ID = 100, preferred codec PCMU, SRTP disabled, NAT traversal off.
Then dial 1. Only PHONE_IP is accepted; there is no SIP password, so trusted LAN only.

## Reminder calls, search, voice editing
A due task rings the Grandstream (up to 3 tries, 5 minutes apart, within 2 hours of due).
Gemini can use Google Search, and can edit or delete tasks and memories after you say yes.

## Auto-start
    echo "<GRANDSTREAM_IP>" > ~/.dayframe/phone_ip     # Debian: the Grandstream's IP
    sh /root/dayframe/run.sh                    # Debian: runs server + bridge
    sh install-boot.sh                          # TERMUX side, needs Termux:Boot

## License
Copyright (C) 2027 Harshit Bery

This program is free software under the GNU General Public License, version 3 only. See LICENSE. It comes without any warranty.
