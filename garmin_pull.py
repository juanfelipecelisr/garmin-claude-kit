#!/usr/bin/env python3
"""Pull the last N days (default 90) of your Garmin Connect data into data/raw/<endpoint>/*.json.

Standard library only. Uses Garmin's Personal API (your own key, your own data).

Where the key comes from, in this order:
  1. macOS Keychain, item with service name "garmin-personal-api" (recommended), or the
     service named in the GARMIN_KEYCHAIN_SERVICE environment variable;
  2. the GARMIN_API_KEY environment variable (for Linux/Windows; avoid on shared machines).
The key and the access token are held in memory only: never printed or written to disk.

Where the data goes: the folder in GARMIN_DATA_DIR, or ./data next to this script.

Usage: python3 garmin_pull.py [days]
"""
import datetime as dt
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

BASE = "https://personal.connectapi.garmin.com"
TOKEN_PATH = "/personalapitoken-service/personal-api/personal-api-key/token"
HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.abspath(os.environ.get("GARMIN_DATA_DIR") or os.path.join(HERE, "data"))
RAW = os.path.join(DATA, "raw")
SERVICE = os.environ.get("GARMIN_KEYCHAIN_SERVICE", "garmin-personal-api")
PAUSE = 0.4   # seconds between requests: be gentle with the API
PAGE = 99     # activities per page


class NoRedirect(urllib.request.HTTPRedirectHandler):
    """Never forward the Authorization header to another address."""
    def redirect_request(self, *args, **kwargs):
        return None


OPENER = urllib.request.build_opener(NoRedirect)


def read_key():
    if shutil.which("security"):
        r = subprocess.run(["security", "find-generic-password", "-s", SERVICE, "-w"],
                           capture_output=True, text=True)
        if r.returncode == 0 and r.stdout.strip():
            return r.stdout.strip()
    key = os.environ.get("GARMIN_API_KEY", "").strip()
    if key:
        return key
    raise SystemExit(f"No Garmin API key found. Store it in the macOS Keychain under the service "
                     f"'{SERVICE}' (see docs/SETUP.md), or set GARMIN_API_KEY.")


def get_token():
    req = urllib.request.Request(BASE + TOKEN_PATH, data=b"", method="POST", headers={
        "Authorization": "ApiKey " + read_key(),
        "Accept": "*/*"})  # "application/json" gets 406: the token comes back as plain text
    try:
        with OPENER.open(req, timeout=60) as r:
            return r.read().decode().strip()
    except urllib.error.HTTPError as e:
        raise SystemExit(f"Token request refused (HTTP {e.code}). Is the key right and not expired?")


def fetch(token, path, params=None):
    """Return (status, parsed body or None). Retries 429, 5xx and network errors."""
    url = BASE + path + ("?" + urllib.parse.urlencode(params) if params else "")
    status = None
    for attempt in range(4):
        time.sleep(PAUSE)
        req = urllib.request.Request(url, headers={
            "Authorization": "Bearer " + token, "Accept": "application/json"})
        try:
            with OPENER.open(req, timeout=60) as r:
                body = r.read()
                return r.status, (json.loads(body) if body.strip() else None)
        except urllib.error.HTTPError as e:
            status = e.code
            if status != 429 and status < 500:
                return status, None
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as e:
            status = type(e).__name__
        if attempt < 3:
            time.sleep(2 ** (attempt + 1))
    return status, None


def chunks(start, end, size):
    while start <= end:
        stop = min(start + dt.timedelta(days=size - 1), end)
        yield start.isoformat(), stop.isoformat()
        start = stop + dt.timedelta(days=1)


def save(endpoint, name, data):
    folder = os.path.join(RAW, endpoint)
    os.makedirs(folder, exist_ok=True)
    with open(os.path.join(folder, name + ".json"), "w") as f:
        json.dump(data, f, indent=1)


def main():
    days = int(sys.argv[1]) if len(sys.argv) > 1 else 90
    end = dt.date.today()
    start = end - dt.timedelta(days=days - 1)
    os.umask(0o077)  # health data: readable by this user only
    token = get_token()
    log = []

    def pull(endpoint, name, path, params=None):
        status, data = fetch(token, path, params)
        n = len(data) if isinstance(data, list) else int(data is not None)
        log.append({"endpoint": endpoint, "name": name, "status": status, "items": n})
        print(f"{endpoint:16} {name:26} {status}  items={n}", flush=True)
        if data is not None:
            save(endpoint, name, data)
        return data

    # (folder, max days per request, path, dates sent as query parameters?)
    # 28-day chunks stay inside every endpoint's range limit; over the limit some
    # endpoints return an empty list instead of an error.
    ranged = [
        ("dailysummaries", 28, "/usersummary-service/v2/dailysummaries", True),
        ("sleep", 28, "/sleep-service/sleep/dailySleepSummariesByDate", True),
        ("bodybattery", 28, "/wellness-service/wellness/bodyBattery/reports/daily", True),
        ("hrv", 28, "/hrv-service/hrv/daily/{a}/{b}", False),
        ("stress", 28, "/usersummary-service/stats/stress/daily/{a}/{b}", False),
        ("steps", 28, "/usersummary-service/stats/steps/daily/{a}/{b}", False),
        ("maxmet", 28, "/metrics-service/metrics/maxmet/daily/{a}/{b}", False),
    ]
    for endpoint, size, path, as_query in ranged:
        for a, b in chunks(start, end, size):
            params = {"startDate": a, "endDate": b} if as_query else None
            pull(endpoint, f"{a}_{b}", path.format(a=a, b=b), params)

    # Per-day summary: resting HR, calories, Body Battery, steps, intensity minutes
    for i in range(days):
        d = (start + dt.timedelta(days=i)).isoformat()
        pull("usersummary", d, "/usersummary-service/usersummary/daily", {"calendarDate": d})

    # Intraday heart rate (2-minute samples), used to measure watch wear time
    for i in range(days):
        d = (start + dt.timedelta(days=i)).isoformat()
        pull("heartrate", d, "/wellness-service/wellness/dailyHeartRate", {"date": d})

    # Fitness age changes slowly: one reading a week, always including today
    for i in range(0, days, 7):
        d = (end - dt.timedelta(days=i)).isoformat()
        pull("fitnessage", d, f"/fitnessage-service/fitnessage/v2/{d}")

    pull("hrzones", "current", "/biometric-service/heartRateZones/v2",
         {"generateDefaults": "false"})

    offset = 0
    while True:
        page = pull("activities", f"offset_{offset:04d}",
                    "/activitylist-service/activities/search/activities",
                    {"start": offset, "limit": PAGE, "startDate": start.isoformat(),
                     "endDate": end.isoformat()})
        if not page or len(page) < PAGE:
            break
        offset += PAGE

    save("_meta", "last_pull", {
        "pulled_at": dt.datetime.now().astimezone().isoformat(timespec="seconds"),
        "start": start.isoformat(), "end": end.isoformat(), "requests": log})
    bad = [x for x in log if x["status"] not in (200, 204)]
    print(f"\n{len(log)} requests, {len(bad)} failed")
    for x in bad:
        print("  FAILED", x["endpoint"], x["name"], x["status"])


if __name__ == "__main__":
    main()
