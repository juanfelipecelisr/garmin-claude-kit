#!/usr/bin/env python3
"""Build widget/data.json, the small summary a "Training Status" widget draws.

Standard library only. Run after garmin_pull.py and baseline_stats.py: it reads
daily.csv and activities.csv from the data folder (GARMIN_DATA_DIR, or ./data),
your goals from config.json and your plan from plan.json (both in the data folder,
copied from config.example.json and widget/plan.sample.json), and writes
<data folder>/widget/data.json. It holds no key and makes no network call.

Usage: python3 build_widget_data.py
"""
import csv
import datetime as dt
import json
import os
import statistics as st

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.abspath(os.environ.get("GARMIN_DATA_DIR") or os.path.join(HERE, "data"))
OUT = os.path.join(DATA, "widget")
DEFAULTS = {               # override any of these in <data folder>/config.json
    "sleep_goal_h": 7.5,
    "weekly_hours_goal": 5,
    "hard_max_pct": 20,    # most of your HR-zone minutes in Z4-5 you want
    "ignore_types": ["walking"],
}


def rows(name):
    with open(os.path.join(DATA, name)) as f:
        return list(csv.DictReader(f))


def num(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def read_json(name, fallback):
    path = os.path.join(DATA, name)
    if not os.path.exists(path):
        return fallback
    with open(path) as f:
        return json.load(f)


def main():
    cfg = {**DEFAULTS, **read_json("config.json", {})}
    sleep_goal = cfg["sleep_goal_h"]
    today = dt.date.today()
    daily = [r for r in rows("daily.csv") if dt.date.fromisoformat(r["date"]) <= today]
    acts = [r for r in rows("activities.csv") if r["type"] not in cfg["ignore_types"]]

    # last night: the newest wake-up date with HRV or sleep
    night = next((r for r in reversed(daily) if num(r["hrv_night"]) or num(r["sleep_h"])), None)
    if night is None:
        raise SystemExit("no night with data in daily.csv")
    last28 = [r for r in daily if (today - dt.date.fromisoformat(r["date"])).days < 28]
    rhrs = [num(r["resting_hr"]) for r in last28 if num(r["resting_hr"])]
    sleeps7 = [num(r["sleep_h"]) for r in daily[-7:] if num(r["sleep_h"])]
    nd = dt.date.fromisoformat(night["date"])
    # your own baselines: Garmin's HRV "balanced" range and your 28-day median resting HR
    state = {
        "hrv": num(night["hrv_night"]) or num(night["hrv_7d_avg"]) or 0,
        "hrvLow": int(num(night["hrv_balanced_low"]) or 0),
        "hrvHigh": int(num(night["hrv_balanced_high"]) or 0),
        "rhr": num(night["resting_hr"]) or (st.median(rhrs) if rhrs else 0),
        "rhrBase": round(st.median(rhrs)) if rhrs else 0,
        "sleep": num(night["sleep_h"]) or 0,
        "sleepGoal": sleep_goal,
        "vo2": 0,
    }

    # training: hours per 28 days (3 blocks) and Z4-5 share of the last 28 days
    def window(a, b):
        return [r for r in acts if a <= dt.date.fromisoformat(r["date"]) <= b]
    trend = []
    for i in (2, 1, 0):
        b = today - dt.timedelta(days=28 * i)
        a = b - dt.timedelta(days=27)
        h = sum(num(r["duration_min"]) or 0 for r in window(a, b)) / 60
        label = a.strftime("%b") if a.month == b.month else a.strftime("%b") + "–" + b.strftime("%b")
        trend.append({"x": label if i else "Last 4 wk", "y": round(h)})
    recent = window(today - dt.timedelta(days=27), today)
    z = [sum(num(r[f"z{k}_min"]) or 0 for r in recent) for k in range(1, 6)]
    hard = round(100 * (z[3] + z[4]) / sum(z)) if sum(z) else 0
    no_hr = sum(1 for r in window(today - dt.timedelta(days=13), today) if not num(r["avg_hr"]))

    # needs, most pressing first; texts stay short (the widget has ~15 letters)
    needs = []
    if state["hrvLow"] and state["hrv"] and state["hrv"] < state["hrvLow"]:
        needs.append({"icon": "heartbeat", "title": "Recover today", "why": "HRV below range"})
    if state["rhrBase"] and state["rhr"] >= state["rhrBase"] + 5:
        needs.append({"icon": "heartbeat", "title": "Recover today", "why": "Rest HR is up"})
    avg_sleep = st.mean(sleeps7) if sleeps7 else None
    if avg_sleep is not None and avg_sleep < sleep_goal:
        needs.append({"icon": "bed", "title": f"Sleep {sleep_goal:g} h", "why": f"7-day avg {avg_sleep:.1f} h"})
    if trend[-1]["y"] < cfg["weekly_hours_goal"] * 4:
        needs.append({"icon": "heartbeat", "title": "Easy volume", "why": f"{trend[-1]['y']} h in 4 wk"})
    if hard > cfg["hard_max_pct"]:
        needs.append({"icon": "lightning", "title": "Fewer hard min", "why": f"Z4–5 {hard}%"})
    if no_hr:
        needs.append({"icon": "info", "title": "Record HR", "why": f"{no_hr} with no HR"})
    seen, top = set(), []
    for n in needs:
        if n["title"] not in seen:
            seen.add(n["title"])
            top.append(n)

    plan = read_json("plan.json", {"sessions": []})["sessions"]
    data = {
        "at": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "basis": "Night of " + nd.strftime("%b %d").replace(" 0", " "),
        "asOf": night["date"],
        "state": state,
        "needs": top[:3],
        "trend": trend,
        "hard": hard,
        "plan": plan[:40],
    }
    os.umask(0o077)
    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, "data.json"), "w") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    print(json.dumps({k: data[k] for k in ("at", "basis", "state", "needs", "trend", "hard")},
                     ensure_ascii=False))


if __name__ == "__main__":
    main()
