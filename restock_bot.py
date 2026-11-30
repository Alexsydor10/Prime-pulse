#!/usr/bin/env python3
"""Jellycat restock watcher. Stdlib only. Run it on your own machine.

Config comes from environment variables (see .env.example):
  PRODUCT_URL            page to watch (default: Albee Bee, US store)
  CHECK_INTERVAL_MIN     minutes between checks (default 10; keep it polite)
  ALERT_PHONE            your number in E.164 form, e.g. +19145551234
  TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN, TWILIO_FROM   enables SMS via Twilio
  NTFY_TOPIC             optional free push alert via ntfy.sh (no number needed)
  IN_STOCK_REGEX / OUT_OF_STOCK_REGEX   override the detection text if needed

It alerts only on the change from "not in stock" to "in stock", and warns you
(once) if the site starts blocking the checker instead of sending false alerts.
"""
import base64
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request
import urllib.error

URL = os.environ.get("PRODUCT_URL", "https://us.jellycat.com/albee-bee/")
INTERVAL = max(5, float(os.environ.get("CHECK_INTERVAL_MIN", "10"))) * 60
STATE_FILE = os.environ.get("STATE_FILE", ".restock_state.json")

IN_RE = re.compile(
    os.environ.get("IN_STOCK_REGEX", r"add to (bag|cart|basket)"), re.I)
OUT_RE = re.compile(
    os.environ.get(
        "OUT_OF_STOCK_REGEX",
        r"out of stock|sold out|notify me|email me when|currently unavailable"),
    re.I)
BLOCK_RE = re.compile(r"just a moment|cf-chl|challenge-platform|access denied", re.I)

HEADERS = {
    "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/124.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml",
    "Accept-Language": "en-US,en;q=0.9",
}


def fetch(url):
    req = urllib.request.Request(url, headers=HEADERS)
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")


def classify(status, html):
    """Return 'in_stock', 'out_of_stock', 'blocked' or 'unknown'."""
    if status in (403, 429, 503) or BLOCK_RE.search(html[:6000]):
        return "blocked"
    if status != 200:
        return "unknown"
    # Structured data first: schema.org availability is the most reliable signal.
    avail = re.findall(r'"availability"\s*:\s*"[^"]*?/?(InStock|OutOfStock|SoldOut|'
                       r'PreOrder|BackOrder|LimitedAvailability)"', html, re.I)
    if avail:
        a = [x.lower() for x in avail]
        if any(x in ("instock", "limitedavailability") for x in a):
            return "in_stock"
        return "out_of_stock"
    if OUT_RE.search(html):
        return "out_of_stock"
    if IN_RE.search(html):
        return "in_stock"
    return "unknown"


def load_state():
    try:
        with open(STATE_FILE) as f:
            return json.load(f)
    except Exception:
        return {}


def save_state(s):
    with open(STATE_FILE, "w") as f:
        json.dump(s, f)


def post(url, data, headers=None):
    body = urllib.parse.urlencode(data).encode() if isinstance(data, dict) else data
    req = urllib.request.Request(url, data=body, headers=headers or {})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.status


def notify(msg):
    print(f"[{time.strftime('%H:%M:%S')}] ALERT: {msg}", flush=True)
    sid = os.environ.get("TWILIO_ACCOUNT_SID")
    tok = os.environ.get("TWILIO_AUTH_TOKEN")
    frm = os.environ.get("TWILIO_FROM")
    to = os.environ.get("ALERT_PHONE")
    if sid and tok and frm and to:
        auth = base64.b64encode(f"{sid}:{tok}".encode()).decode()
        try:
            post(f"https://api.twilio.com/2010-04-01/Accounts/{sid}/Messages.json",
                 {"To": to, "From": frm, "Body": msg},
                 {"Authorization": f"Basic {auth}"})
        except Exception as e:
            print(f"SMS failed: {e}", file=sys.stderr)
    topic = os.environ.get("NTFY_TOPIC")
    if topic:
        try:
            post(f"https://ntfy.sh/{topic}", msg.encode(), {"Title": "Jellycat"})
        except Exception as e:
            print(f"ntfy failed: {e}", file=sys.stderr)


def check_once():
    state = load_state()
    try:
        status, html = fetch(URL)
        result = classify(status, html)
    except Exception as e:
        print(f"fetch error: {e}", file=sys.stderr)
        return
    prev = state.get("last")
    print(f"[{time.strftime('%H:%M:%S')}] {result} (HTTP {status})", flush=True)

    if result == "in_stock" and prev != "in_stock":
        notify(f"Albee Bee looks back in stock! {URL}")
    elif result in ("blocked", "unknown") and state.get("warned") != result:
        notify(f"Restock bot can't read the page ({result}, HTTP {status}). "
               f"Detection may need adjusting.")
        state["warned"] = result
    if result in ("in_stock", "out_of_stock"):
        state["warned"] = None
        state["last"] = result
    save_state(state)


if __name__ == "__main__":
    if "--once" in sys.argv:
        check_once()
    else:
        print(f"Watching {URL} every {INTERVAL/60:g} min. Ctrl+C to stop.")
        while True:
            check_once()
            time.sleep(INTERVAL)
