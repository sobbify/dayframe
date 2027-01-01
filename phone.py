"""Minimal SIP endpoint for one Grandstream phone <-> Gemini Live <-> DAYFRAME."""
import asyncio, base64, json, logging, os, random, re, socket, struct, time, urllib.request
from array import array
from datetime import datetime
import websockets
from dayframe.config import CFG, HOME
from dayframe import db, tasks

PHONE = os.environ.get("PHONE_IP", "")
SIP_PORT, RTP_PORT = int(os.environ.get("SIP_PORT", 5060)), 40000
MODEL = os.environ.get("GEMINI_MODEL", "gemini-3.8-live")
URL = os.environ.get("GEMINI_WS_URL") or "wss://generativelanguage.googleapis.com/ws/google.ai.generativelanguage.v1beta.GenerativeService.BidiGenerateContent?key="
PROMPT = ("You are the user's phone assistant in Vadodara. Reply briefly, in the caller's language. "
    "Use tools for every fact about time, weather, tasks and memories. Call get_current_time before turning words like "
    "'tomorrow' into a date. If a time is ambiguous, ask. Confirm after saving. Use Google Search for news and other outside facts. "
    "Before deleting anything, name it and wait for a clear yes.")

def decl(name, desc, props=None, required=()):
    d = {"name": name, "description": desc}
    if props: d["parameters"] = {"type": "OBJECT", "properties": {k: {"type": v} for k, v in props.items()}, "required": list(required)}
    return d

TOOLS = [decl("get_current_time", "Local date and time"), decl("get_weather", "Current weather"),
    decl("get_forecast", "Hourly forecast", {"hours": "INTEGER"}), decl("get_daily_forecast", "Daily forecast", {"days": "INTEGER"}),
    decl("list_tasks", "All unfinished tasks"), decl("get_overdue_tasks", "Overdue tasks"),
    decl("create_task", "Add a task or reminder; due_at is ISO-8601", {"title": "STRING", "due_at": "STRING", "recurrence_rule": "STRING"}, ["title"]),
    decl("update_task", "Edit a task. recurrence_rule is daily, weekly or monthly", {"id": "INTEGER", "title": "STRING", "due_at": "STRING", "priority": "STRING", "recurrence_rule": "STRING"}, ["id"]),
    decl("delete_task", "Delete a task after the caller confirms", {"id": "INTEGER", "confirm": "BOOLEAN"}, ["id", "confirm"]),
    decl("update_memory", "Edit a memory", {"id": "INTEGER", "content": "STRING"}, ["id", "content"]),
    decl("delete_memory", "Delete a memory after the caller confirms", {"id": "INTEGER", "confirm": "BOOLEAN"}, ["id", "confirm"]),
    decl("get_sunrise_sunset", "Today's sunrise and sunset"),
    decl("complete_task", "Complete a task by id", {"id": "INTEGER"}, ["id"]),
    decl("save_memory", "Save a memory. user_stated=true only if the caller asked to remember it",
         {"content": "STRING", "user_stated": "BOOLEAN"}, ["content"]),
    decl("search_memory", "Search memories", {"query": "STRING"}, ["query"]),
    decl("get_daily_context", "Briefing for today")]

def tool(name, args):
    if name not in {t["name"] for t in TOOLS}: return {"success": False, "error": "Not allowed"}
    req = urllib.request.Request(f"http://127.0.0.1:{CFG['port']}/agent/tools/{name}", json.dumps(args).encode(),
        {"Content-Type": "application/json", "X-API-Key": CFG["api_key"]})
    try:
        with urllib.request.urlopen(req, timeout=10) as r: return json.load(r)
    except Exception as e: return {"success": False, "error": str(e)}

def enc(s):  # G.711 mu-law
    sign = 0x80 if s < 0 else 0
    s = min(abs(s), 32635) + 0x84
    e = s.bit_length() - 8
    return ~(sign | e << 4 | (s >> (e + 3)) & 15) & 255

def dec(u):
    u = ~u & 255
    t = (((u & 15) << 3) + 0x84) << ((u >> 4) & 7)
    return 0x84 - t if u & 128 else t - 0x84

class RTP(asyncio.DatagramProtocol):
    def __init__(self, peer):
        self.peer, self.inbox, self.out, self.rest = peer, asyncio.Queue(100), bytearray(), b""
    def connection_made(self, t): self.t = t
    def datagram_received(self, d, addr):
        if addr[0] != self.peer[0] or len(d) < 12 or d[1] & 127: return
        off = 12 + 4 * (d[0] & 15)
        if d[0] & 16: off += 4 + 4 * int.from_bytes(d[off + 2:off + 4], "big")
        if not self.inbox.full(): self.inbox.put_nowait(array("h", map(dec, d[off:])).tobytes())
    def play(self, pcm24):  # 24 kHz -> 8 kHz
        data = self.rest + pcm24
        n = len(data) - len(data) % 6
        self.rest, a = data[n:], array("h", data[:n])
        self.out += bytes(enc(sum(a[i:i + 3]) // 3) for i in range(0, len(a), 3))
    async def pace(self):
        seq, ts, ssrc = 0, 0, random.getrandbits(32)
        loop = asyncio.get_running_loop(); when = loop.time()
        while True:
            chunk = bytes(self.out[:160]).ljust(160, b"\xff"); del self.out[:160]
            self.t.sendto(struct.pack("!BBHII", 128, 0, seq, ts, ssrc) + chunk, self.peer)
            seq, ts, when = (seq + 1) & 0xffff, (ts + 160) & 0xffffffff, when + 0.02
            await asyncio.sleep(max(0, when - loop.time()))

async def talk(rtp, key, opening):
    url = URL if os.environ.get("GEMINI_WS_URL") else URL + key
    async with websockets.connect(url, max_size=None) as ws:
        await ws.send(json.dumps({"setup": {"model": "models/" + MODEL, "generationConfig": {"responseModalities": ["AUDIO"]},
            "systemInstruction": {"parts": [{"text": PROMPT}]}, "tools": [{"functionDeclarations": TOOLS}, {"googleSearch": {}}]}}))
        await ws.recv()  # setupComplete
        await ws.send(json.dumps({"realtimeInput": {"text": opening}}))
        async def up():
            while True:
                pcm = await rtp.inbox.get()
                await ws.send(json.dumps({"realtimeInput": {"audio": {"mimeType": "audio/pcm;rate=8000", "data": base64.b64encode(pcm).decode()}}}))
        async def down():
            async for raw in ws:
                m = json.loads(raw)
                c = m.get("serverContent", {})
                if c.get("interrupted"): rtp.out.clear()
                for p in c.get("modelTurn", {}).get("parts", []):
                    if "inlineData" in p: rtp.play(base64.b64decode(p["inlineData"]["data"]))
                calls = m.get("toolCall", {}).get("functionCalls", [])
                if calls:
                    res = [{"id": f.get("id"), "name": f["name"], "response": await asyncio.to_thread(tool, f["name"], f.get("args") or {})} for f in calls]
                    await ws.send(json.dumps({"toolResponse": {"functionResponses": res}}))
        jobs = [asyncio.create_task(up()), asyncio.create_task(down())]
        try: await asyncio.wait(jobs, return_when=asyncio.FIRST_COMPLETED)
        finally:
            for j in jobs: j.cancel()

def local_ip(addr):
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.connect(addr)
        return s.getsockname()[0]

def offer(me):
    return "\r\n".join(["v=0", f"o=- 1 1 IN IP4 {me}", "s=dayframe", f"c=IN IP4 {me}", "t=0 0",
        f"m=audio {RTP_PORT} RTP/AVP 0", "a=rtpmap:0 PCMU/8000", "a=ptime:20", ""])

def media(body, fallback):
    sdp = body.split("\r\n")
    ip = next((l.split()[-1] for l in sdp if l.startswith("c=")), fallback)
    m = next((l.split() for l in sdp if l.startswith("m=audio")), None)
    return ip, int(m[1]) if m and "0" in m[3:] else 0

class SIP(asyncio.DatagramProtocol):
    def __init__(self, key): self.key, self.call, self.ok, self.tasks, self.rtp = key, None, b"", [], None
    def connection_made(self, t):
        self.t, self.contact, self.ring = t, f"sip:100@{PHONE}:5060", None
        self.hello = "The call connected. Greet the caller briefly."
    def request(self, method, uri, branch, to, cseq=1, sdp=""):
        r = self.ring
        msg = [f"{method} {uri} SIP/2.0", f"Via: SIP/2.0/UDP {r['me']}:{SIP_PORT};branch={branch};rport", "Max-Forwards: 70",
               f"From: DAYFRAME <sip:dayframe@{r['me']}>;tag=df", f"To: {to}", f"Call-ID: {r['cid']}", f"CSeq: {cseq} {method}",
               f"Contact: <sip:dayframe@{r['me']}:{SIP_PORT}>"] + (["Content-Type: application/sdp"] if sdp else [])
        self.t.sendto("\r\n".join(msg + [f"Content-Length: {len(sdp)}", "", sdp]).encode(), r["addr"])
    def dial(self, hello):
        u = re.search(r"@([\d.]+)(?::(\d+))?", self.contact)
        addr = (PHONE, int(u[2] or 5060) if u else 5060)
        n = random.getrandbits(48)
        self.ring = {"cid": f"{n}@dayframe", "branch": f"z9hG4bK{n}", "addr": addr, "me": local_ip(addr), "uri": self.contact, "to": f"<{self.contact}>"}
        self.call, self.hello = self.ring["cid"], hello
        self.request("INVITE", self.contact, self.ring["branch"], self.ring["to"], sdp=offer(self.ring["me"]))
        asyncio.get_running_loop().call_later(30, self.unanswered, self.call)
    def unanswered(self, cid):
        if self.call == cid and not self.tasks:
            r = self.ring
            self.request("CANCEL", r["uri"], r["branch"], r["to"])
            self.end()
    def answered(self, lines, h, body):
        code, r = int(lines[0].split()[1]), self.ring
        if not r or h.get("call-id") != r["cid"] or "INVITE" not in h.get("cseq", "") or code < 200: return
        if code >= 300:
            self.request("ACK", r["uri"], r["branch"], h["to"])
            if self.call == r["cid"]: self.end()
            return
        c = re.search(r"<([^>]+)>", h.get("contact", ""))
        self.request("ACK", c[1] if c else r["uri"], r["branch"] + "a", h["to"])
        if self.call != r["cid"] or self.tasks: return
        seen = db.cache_get("rung")[0] or {}
        for k in getattr(self, "answer_keys", []): seen[k] = [3, time.time()]  # answered: stop ringing
        db.cache_set("rung", seen)
        self.answer_keys = []
        ip, port = media(body, r["addr"][0])
        if port: self.rtp, self.tasks = (ip, port), [asyncio.create_task(self.run())]
    async def reminders(self):
        while True:
            await asyncio.sleep(int(os.environ.get("RING_EVERY", 20)))
            try:
                if self.call: continue
                seen, now = db.cache_get("rung")[0] or {}, time.time()
                due = []
                for t in tasks.overdue():
                    k = f"{t['id']}:{t['due_at']}"
                    count, last = seen.get(k, [0, 0])
                    late = now - datetime.fromisoformat(t["due_at"]).timestamp()
                    if late < 7200 and count < 3 and now - last > 300: due.append((k, count, t))
                if due:
                    for k, count, _ in due: seen[k] = [count + 1, now]
                    db.cache_set("rung", seen)
                    self.answer_keys = [k for k, _, _ in due]
                    self.dial("This is a reminder call you placed. Tell the user it is time for: " +
                              "; ".join(f"{t['title']} (task id {t['id']})" for *_, t in due) + ". Offer to mark it done or move it.")
            except Exception: logging.exception("Reminder")
    def datagram_received(self, data, addr):
        if addr[0] != PHONE: return
        head, _, body = data.decode(errors="ignore").partition("\r\n\r\n")
        lines = head.split("\r\n")
        method = lines[0].split(" ")[0]
        h = {k.strip().lower(): v.strip() for k, _, v in (l.partition(":") for l in lines[1:])}
        if method == "SIP/2.0": self.answered(lines, h, body); return
        if method == "ACK" or not h:
            if method == "ACK" and self.rtp and not self.tasks: self.tasks = [asyncio.create_task(self.run())]
            return
        me = local_ip(addr)
        def reply(status, extra=(), sdp=""):
            out = ["SIP/2.0 " + status] + [l for l in lines[1:] if l.lower().startswith(("via:", "from:", "call-id:", "cseq:"))]
            out.append("To: " + h.get("to", "") + ("" if "tag=" in h.get("to", "") else ";tag=dayframe"))
            out += [*extra, f"Content-Length: {len(sdp)}", "", sdp]
            msg = "\r\n".join(out).encode(); self.t.sendto(msg, addr); return msg
        if method == "REGISTER":
            c = re.search(r"<(sip:[^>]+)>", h.get("contact", ""))
            if c: self.contact = c[1]
            reply("200 OK", [f"Contact: {h.get('contact', '')}", "Expires: 300"])
        elif method == "INVITE":
            cid = h.get("call-id")
            if cid == self.call: self.t.sendto(self.ok, addr); return
            if self.call: reply("486 Busy Here"); return
            ip, port = media(body, addr[0])
            if not port: reply("488 Not Acceptable Here"); return
            self.call, self.rtp = cid, (ip, port)
            self.hello = "The call connected. Greet the caller briefly."
            ans = offer(me)
            self.ok = reply("200 OK", [f"Contact: <sip:dayframe@{me}:{SIP_PORT}>", "Content-Type: application/sdp"], ans)
        else:
            reply("200 OK")
            if method in ("BYE", "CANCEL") and h.get("call-id") == self.call: self.end()
    async def run(self):
        rtp, jobs = RTP(self.rtp), []
        t = None
        try:
            t, _ = await asyncio.get_running_loop().create_datagram_endpoint(lambda: rtp, local_addr=("0.0.0.0", RTP_PORT))
            jobs = [asyncio.create_task(rtp.pace())]
            await talk(rtp, self.key, self.hello)
            logging.warning("Gemini session closed; hang up and redial")
            await asyncio.Event().wait()  # stay silent until the phone hangs up
        except asyncio.CancelledError: pass
        except Exception as e: logging.error("Call failed: %s: %s", type(e).__name__, e)
        finally:
            for j in jobs: j.cancel()
            if t: t.close()
    def end(self):
        for j in self.tasks: j.cancel()
        self.call, self.rtp, self.tasks = None, None, []

async def main():
    keyfile = HOME / "gemini_key"
    key = os.environ.get("GEMINI_API_KEY") or (keyfile.read_text().strip() if keyfile.exists() else "")
    if not key or not PHONE: raise SystemExit(f"Set PHONE_IP=<Grandstream IP> and put your Gemini key in {keyfile}")
    db.migrate()
    _, sip = await asyncio.get_running_loop().create_datagram_endpoint(lambda: SIP(key), local_addr=("0.0.0.0", SIP_PORT))
    ringer = asyncio.create_task(sip.reminders())
    print(f"Phone bridge on UDP {SIP_PORT}, accepting only {PHONE}", flush=True)
    await asyncio.Event().wait()

if __name__ == "__main__":
    logging.basicConfig(level=logging.WARNING)
    asyncio.run(main())
