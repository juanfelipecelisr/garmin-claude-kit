#!/usr/bin/env python3
"""Build daily.csv and activities.csv from data/raw/ and print baseline statistics.

Standard library only; run garmin_pull.py first. Reads and writes in GARMIN_DATA_DIR,
or ./data next to this script. Choices that affect the numbers are listed below;
change them to suit you.
 - Windows end on the last day with data, not on the day of the pull.
 - A day counts as "worn" when there are >= 10 h of heart-rate samples outside the
   sleep window. Daytime metrics are reported for all days and for worn days only.
 - Activities overlapping in time by >= 50% of the shorter one are one session
   recorded twice (watch + imported rower/bike log). The heart-rate record is kept;
   distance is filled in from the import.
 - Average HR 0 means "not recorded". Such sessions have no usable training load.
 - Sleep is filed under the wake-up date. Clock times use the local time zone.
"""
import csv
import datetime as dt
import glob
import json
import math
import os
import random
import statistics as st
from collections import Counter, defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.abspath(os.environ.get("GARMIN_DATA_DIR") or os.path.join(HERE, "data"))
RAW = os.path.join(DATA, "raw")
WORN_AWAKE_HOURS = 10


def load(pattern):
    out = []
    for path in sorted(glob.glob(os.path.join(RAW, pattern))):
        with open(path) as f:
            out.append((os.path.basename(path)[:-5], json.load(f)))
    return out


def day(s):
    return dt.date.fromisoformat(s)


def local(ms):
    """Garmin 'Local' epochs are wall-clock time encoded as if it were UTC."""
    return dt.datetime.fromtimestamp(ms / 1000, dt.timezone.utc).replace(tzinfo=None)


def div(x, k, nd=2):
    return None if x is None else round(x / k, nd)


# ---------- daily table ----------
def build_daily():
    summary = dict(load("usersummary/*.json"))
    sleep = {d["calendarDate"]: d for _, f in load("sleep/*.json") for d in f}
    hrv = {d["calendarDate"]: d for _, f in load("hrv/*.json") for d in f["hrvSummaries"]}
    samples = {}
    for name, f in load("heartrate/*.json"):
        samples[name] = [(t, v) for t, v in (f.get("heartRateValues") or []) if v]
    rows = []
    for date in sorted(summary):
        u, s, h = summary[date], sleep.get(date, {}), hrv.get(date, {})
        base = h.get("baseline") or {}
        r = {"date": date, "weekday": day(date).strftime("%a")}
        # wear: 2-minute samples, splitting out those inside any night's sleep window
        nights = [sleep.get((day(date) + dt.timedelta(days=k)).isoformat(), {}) for k in (0, 1)]
        windows = [(n["sleepStartTimestampGMT"], n["sleepEndTimestampGMT"])
                   for n in nights if n.get("sleepStartTimestampGMT")]
        smp = samples.get(date, [])
        awake = [t for t, _ in smp if not any(a <= t <= b for a, b in windows)]
        r["wear_h"] = round(len(smp) * 2 / 60, 1)
        r["awake_wear_h"] = round(len(awake) * 2 / 60, 1)
        r["worn"] = int(r["awake_wear_h"] >= WORN_AWAKE_HOURS)
        r["resting_hr"] = u.get("restingHeartRate")
        r["hrv_night"] = h.get("lastNightAvg")
        r["hrv_7d_avg"] = h.get("weeklyAvg")
        r["hrv_status"] = h.get("status")
        r["hrv_low_upper"] = base.get("lowUpper")
        r["hrv_balanced_low"] = base.get("balancedLow")
        r["hrv_balanced_high"] = base.get("balancedUpper")
        has = bool(s.get("sleepTimeSeconds"))
        a, b = s.get("sleepStartTimestampLocal"), s.get("sleepEndTimestampLocal")
        r["sleep_start_local"] = local(a).isoformat(" ", "minutes") if a else None
        r["sleep_end_local"] = local(b).isoformat(" ", "minutes") if b else None
        r["utc_offset_h"] = div(a - s["sleepStartTimestampGMT"], 3.6e6, 1) if a else None
        r["sleep_h"] = div(s.get("sleepTimeSeconds"), 3600) if has else None
        for k in ("deep", "rem", "light", "awake"):
            r[k + "_min"] = div(s.get(k + "SleepSeconds"), 60, 0) if has else None
        r["nap_min"] = div(s.get("napTimeSeconds"), 60, 0) if has else None
        r["sleep_score"] = ((s.get("sleepScores") or {}).get("overall") or {}).get("value")
        r["avg_stress"] = u.get("averageStressLevel")
        r["bb_high"] = u.get("bodyBatteryHighestValue")
        r["bb_low"] = u.get("bodyBatteryLowestValue")
        r["bb_charged"] = u.get("bodyBatteryChargedValue")
        r["bb_drained"] = u.get("bodyBatteryDrainedValue")
        r["steps"] = u.get("totalSteps")
        m, v = u.get("moderateIntensityMinutes"), u.get("vigorousIntensityMinutes")
        r["moderate_min"], r["vigorous_min"] = m, v
        r["intensity_min"] = None if m is None and v is None else (m or 0) + 2 * (v or 0)
        r["active_kcal"] = u.get("activeKilocalories")
        rows.append(r)
    return rows, samples


# ---------- sessions ----------
def build_sessions(samples):
    flat = sorted(x for v in samples.values() for x in v)
    recs = []
    for a in (x for _, page in load("activities/*.json") for x in page):
        start = a["beginTimestamp"] / 1000
        recs.append({"a": a, "t0": start, "t1": start + (a.get("elapsedDuration") or a["duration"]),
                     "hr": a.get("averageHR") or None})
    # longest first, so short imported pieces attach to the session that contains them
    recs.sort(key=lambda r: (r["hr"] is None, -(r["t1"] - r["t0"])))
    groups = []
    for r in recs:
        for g in groups:
            p = g[0]
            overlap = min(r["t1"], p["t1"]) - max(r["t0"], p["t0"])
            shorter = min(r["t1"] - r["t0"], p["t1"] - p["t0"])
            if overlap > 0 and overlap >= 0.5 * shorter:
                g.append(r)
                break
        else:
            groups.append([r])
    out = []
    for g in groups:
        p, a = g[0], g[0]["a"]
        dist = a.get("distance") or sum(r["a"].get("distance") or 0 for r in g[1:])
        wrist = [v for t, v in flat if p["t0"] * 1000 <= t <= p["t1"] * 1000]
        expected = (p["t1"] - p["t0"]) / 120
        covered = expected >= 2 and len(wrist) >= 0.7 * expected
        r = {"date": a["startTimeLocal"][:10], "start_local": a["startTimeLocal"][:16],
             "type": a["activityType"]["typeKey"],
             "duration_min": round(a["duration"] / 60, 1), "distance_km": round(dist / 1000, 2),
             "avg_hr": p["hr"], "max_hr": a.get("maxHR") or None,
             "wrist_24x7_avg_hr": round(st.mean(wrist)) if covered else None,
             "aerobic_te": round(a["aerobicTrainingEffect"], 1) if p["hr"] else None,
             "anaerobic_te": round(a["anaerobicTrainingEffect"], 1) if p["hr"] else None,
             "te_label": a.get("trainingEffectLabel") if p["hr"] else None,
             "training_load": round(a["activityTrainingLoad"], 1) if p["hr"] else None}
        for z in range(1, 6):
            r[f"z{z}_min"] = round((a.get(f"hrTimeInZone_{z}") or 0) / 60, 1) if p["hr"] else None
        r["records_merged"] = len(g)
        r["activity_ids"] = " ".join(str(x["a"]["activityId"]) for x in g)
        out.append(r)
    out.sort(key=lambda r: r["start_local"])
    return out, len(recs)


# ---------- statistics ----------
def desc(v):
    if not v:
        return "n=0"
    sd = st.stdev(v) if len(v) > 1 else float("nan")
    return (f"n={len(v):<3} mean={st.mean(v):8.2f} median={st.median(v):8.2f} sd={sd:7.2f} "
            f"min={min(v):g} max={max(v):g}")


def slope(points):
    """Least-squares slope per week with an approximate 95% interval."""
    if len(points) < 3:
        return float("nan"), float("nan"), float("nan")
    x, y = [p[0] / 7 for p in points], [p[1] for p in points]
    mx, my = st.mean(x), st.mean(y)
    sxx = sum((i - mx) ** 2 for i in x)
    if not sxx:
        return float("nan"), float("nan"), float("nan")
    b = sum((i - mx) * (j - my) for i, j in zip(x, y)) / sxx
    sse = sum((j - my - b * (i - mx)) ** 2 for i, j in zip(x, y))
    half = 1.99 * math.sqrt(sse / (len(x) - 2) / sxx)
    return b, b - half, b + half


def ranks(v):
    order = sorted(range(len(v)), key=v.__getitem__)
    out, i = [0.0] * len(v), 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and v[order[j + 1]] == v[order[i]]:
            j += 1
        for k in order[i:j + 1]:
            out[k] = (i + j) / 2 + 1
        i = j + 1
    return out


def pearson(x, y):
    mx, my = st.mean(x), st.mean(y)
    den = math.sqrt(sum((a - mx) ** 2 for a in x) * sum((b - my) ** 2 for b in y))
    return sum((a - mx) * (b - my) for a, b in zip(x, y)) / den if den else float("nan")


def spearman(pairs, rounds=5000):
    """Return (rho, two-sided permutation p, n)."""
    pairs = [(a, b) for a, b in pairs if a is not None and b is not None]
    if len(pairs) < 3:
        return float("nan"), float("nan"), len(pairs)
    x, y = ranks([p[0] for p in pairs]), ranks([p[1] for p in pairs])
    rho, rng, hits = pearson(x, y), random.Random(1), 0
    for _ in range(rounds):
        rng.shuffle(y)
        hits += abs(pearson(x, y)) >= abs(rho) - 1e-12
    return rho, (hits + 1) / (rounds + 1), len(pairs)


def clock(minutes):
    m = round(minutes) % 1440
    return f"{m // 60:02d}:{m % 60:02d}"


def onset(r):
    """Minutes after the midnight that starts the wake-up date (negative = before)."""
    t = dt.datetime.fromisoformat(r["sleep_start_local"])
    return (t - dt.datetime.combine(day(r["date"]), dt.time())).total_seconds() / 60


def wake(r):
    t = dt.datetime.fromisoformat(r["sleep_end_local"])
    return t.hour * 60 + t.minute


def write_csv(name, rows):
    with open(os.path.join(DATA, name), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


NIGHT = ["resting_hr", "hrv_night", "sleep_h", "deep_min", "rem_min", "light_min", "awake_min",
         "sleep_score", "bb_high", "bb_charged"]
DAYTIME = ["avg_stress", "bb_low", "bb_drained", "steps", "moderate_min", "vigorous_min",
           "intensity_min", "active_kcal"]


def _m(v, fmt):
    v = [x for x in v if x is not None]
    return format(st.mean(v), fmt) if v else "-"


def main():
    os.umask(0o077)
    daily, samples = build_daily()
    sessions, n_records = build_sessions(samples)
    write_csv("daily.csv", daily)
    write_csv("activities.csv", sessions)

    end = max(day(r["date"]) for r in daily if r["steps"] is not None)
    rows = [r for r in daily if day(r["date"]) <= end]
    first = day(rows[0]["date"])
    print(f"== COVERAGE: {rows[0]['date']} to {end} ({len(rows)} days with data; "
          f"{len(daily)} requested to {daily[-1]['date']})")
    print("missing per metric (of all requested days):", {
        k: sum(r[k] is None for r in daily) for k in NIGHT + DAYTIME})
    low = [r for r in rows if not r["worn"]]
    print(f"not-worn days (<{WORN_AWAKE_HOURS} h awake wear): {len(low)}")
    for r in low:
        print(f"   {r['date']} {r['weekday']} awake wear {r['awake_wear_h']} h, steps {r['steps']}")
    print("steps < 1000:", [(r["date"], r["steps"]) for r in rows if r["steps"] is not None and r["steps"] < 1000])
    print("UTC offsets:", Counter(r["utc_offset_h"] for r in rows))

    print("\n== METRICS")
    for k in NIGHT + DAYTIME:
        for label, only_worn in ([("all days", False)] if k in NIGHT
                                 else [("all days", False), ("worn days", True)]):
            print(f"\n{k} ({label})")
            for n in (90, 30, 7):
                v = [r[k] for r in rows if r[k] is not None and (end - day(r["date"])).days < n
                     and (r["worn"] or not only_worn)]
                print(f"  {n:>2}d {desc(v)}")
            pts = [((day(r["date"]) - first).days, r[k]) for r in rows
                   if r[k] is not None and (r["worn"] or not only_worn)]
            b, lo, hi = slope(pts)
            print(f"  trend/week {b:+.3f} (95% CI {lo:+.3f} to {hi:+.3f})")

    print("\n== HRV STATUS", Counter(r["hrv_status"] for r in rows))
    for r in (rows[0], rows[-1]):
        print(f"  {r['date']}: 7d avg {r['hrv_7d_avg']}, balanced "
              f"{r['hrv_balanced_low']}-{r['hrv_balanced_high']}, low below {r['hrv_low_upper']}")
    print("  not balanced:", [(r["date"], r["hrv_status"]) for r in rows
                              if r["hrv_status"] != "BALANCED"])

    print("\n== SLEEP TIMING (sleep onset / final wake, local clock)")
    nights = [r for r in rows if r["sleep_h"]]
    # "home" = nights in your most common time zone (travel shifts sleep timing)
    usual = Counter(r["utc_offset_h"] for r in nights).most_common(1)[0][0]
    home = [r for r in nights if r["utc_offset_h"] == usual]

    def timing(label, sel):
        if len(sel) < 2:
            print(f"  {label:28} n={len(sel)} (too few nights)")
            return
        avg = lambda k: _m([r[k] for r in sel], ".1f")
        o, w = [onset(r) for r in sel], [wake(r) for r in sel]
        print(f"  {label:28} n={len(sel):<3} onset median {clock(st.median(o))} SD {st.stdev(o):.0f} min | "
              f"wake median {clock(st.median(w))} SD {st.stdev(w):.0f} min | sleep mean "
              f"{st.mean(r['sleep_h'] for r in sel):.2f} median {st.median(r['sleep_h'] for r in sel):.2f} h | "
              f"score {avg('sleep_score')} | HRV {avg('hrv_night')} | RHR {avg('resting_hr')}")
    timing("all nights", nights)
    timing(f"usual zone (UTC{usual:+g})", home)
    for n in (30, 7):
        timing(f"last {n} d", [r for r in nights if (end - day(r["date"])).days < n])
    weekend = lambda r: day(r["date"]).weekday() >= 5
    timing("weekday (wake Mon-Fri)", [r for r in nights if not weekend(r)])
    timing("weekend (wake Sat-Sun)", [r for r in nights if weekend(r)])
    for lo, hi, label in ((-999, 0, "onset before 00:00"), (0, 60, "onset 00:00-00:59"),
                          (60, 999, "onset 01:00 or later")):
        timing(label, [r for r in nights if lo <= onset(r) < hi])
    print("  nights <6h:", sum(r["sleep_h"] < 6 for r in nights), "| <7h:",
          sum(r["sleep_h"] < 7 for r in nights), "| >=8h:", sum(r["sleep_h"] >= 8 for r in nights))
    print("  naps:", [(r["date"], r["nap_min"]) for r in nights if r["nap_min"]])

    print(f"\n== SESSIONS: {n_records} records -> {len(sessions)} sessions after merging duplicates")
    both = [s for s in sessions if s["avg_hr"] and s["wrist_24x7_avg_hr"]]
    print(f"  check: all-day HR minus session HR over {len(both)} sessions: mean "
          f"{st.mean(s['wrist_24x7_avg_hr'] - s['avg_hr'] for s in both):+.1f} bpm")

    def by_type(sel):
        groups = defaultdict(list)
        for s in sel:
            groups[s["type"]].append(s)
        for t, g in sorted(groups.items(), key=lambda kv: -sum(s["duration_min"] for s in kv[1])):
            hr = [s for s in g if s["avg_hr"]]
            nohr = [s for s in g if not s["avg_hr"] and s["wrist_24x7_avg_hr"]]
            wmean = lambda q, k: (f"{sum(s[k] * s['duration_min'] for s in q) / sum(s['duration_min'] for s in q):.0f}"
                                  if q else "-")
            print(f"    {t:18} n={len(g):<3} {sum(s['duration_min'] for s in g) / 60:6.2f} h "
                  f"{sum(s['distance_km'] for s in g):7.1f} km | HR {wmean(hr, 'avg_hr')} (n={len(hr)}) | "
                  f"no session HR: all-day HR {wmean(nohr, 'wrist_24x7_avg_hr')} (n={len(nohr)})")
        z = [sum(s[f"z{i}_min"] or 0 for s in sel) for i in range(1, 6)]
        if sum(z):
            print("    zone minutes Z1-Z5:", [round(i) for i in z], "=",
                  [f"{100 * i / sum(z):.0f}%" for i in z])
        hours = sum(s["duration_min"] for s in sel) / 60
        miss = sum(s["duration_min"] for s in sel if s["training_load"] is None) / 60
        print(f"    TOTAL {len(sel)} sessions, {hours:.2f} h, load "
              f"{sum(s['training_load'] or 0 for s in sel):.0f} ({miss:.2f} h without load)")
    print("  whole period")
    by_type(sessions)
    for i in (2, 1, 0):
        b = end - dt.timedelta(days=28 * i)
        a = b - dt.timedelta(days=27)
        print(f"  block {a} to {b}")
        by_type([s for s in sessions if a <= day(s["date"]) <= b])

    print("\n== WEEKLY (Mon-Sun)")
    weeks = defaultdict(lambda: {"d": [], "s": []})
    monday = lambda d: day(d) - dt.timedelta(days=day(d).weekday())
    for r in rows:
        weeks[monday(r["date"])]["d"].append(r)
    for s in sessions:
        weeks[monday(s["date"])]["s"].append(s)
    for w, x in sorted(weeks.items()):
        d, s = x["d"], x["s"]
        hrvs = [r["hrv_night"] for r in d if r["hrv_night"]]
        print(f"  {w} days={len(d)} worn={sum(r['worn'] for r in d)} mod={sum(r['moderate_min'] or 0 for r in d):>4} "
              f"vig={sum(r['vigorous_min'] or 0 for r in d):>4} intensity={sum(r['intensity_min'] or 0 for r in d):>4} | "
              f"sessions={len(s):>2} {sum(i['duration_min'] for i in s) / 60:5.2f} h load={sum(i['training_load'] or 0 for i in s):>4.0f} "
              f"no-load={sum(i['duration_min'] for i in s if i['training_load'] is None) / 60:.2f} h | "
              f"HRV {_m(hrvs, '.0f')} RHR {_m([r['resting_hr'] for r in d], '.1f')} sleep {_m([r['sleep_h'] for r in d], '.2f')} h")

    print("\n== VO2 MAX", [(m[s]["calendarDate"], s, m[s]["vo2MaxPreciseValue"])
                           for _, f in load("maxmet/*.json") for m in f
                           for s in ("generic", "cycling", "rowing") if m.get(s)])
    print("== FITNESS AGE", [(n, f["fitnessAge"], f["chronologicalAge"])
                             for n, f in load("fitnessage/*.json")])

    print("\n== SPEARMAN (day D -> night ending D+1; permutation p, unadjusted)")
    by = {r["date"]: r for r in rows}
    minutes, loads = defaultdict(float), defaultdict(float)
    for s in sessions:
        minutes[s["date"]] += s["duration_min"]
        loads[s["date"]] += s["training_load"] or 0
    predictors = {
        "activity minutes": lambda r: minutes[r["date"]],
        "recorded training load": lambda r: loads[r["date"]],
        "intensity minutes": lambda r: r["intensity_min"],
        "avg stress (worn days)": lambda r: r["avg_stress"] if r["worn"] else None}
    for name, f in predictors.items():
        for out in ("hrv_night", "sleep_h", "resting_hr"):
            pairs = []
            for r in rows:
                nxt = by.get((day(r["date"]) + dt.timedelta(days=1)).isoformat())
                if nxt:
                    pairs.append((f(r), nxt[out]))
            rho, p, n = spearman(pairs)
            print(f"  {name:24} -> next {out:11} rho={rho:+.2f} p={p:.4f} n={n}")
    print("  exploratory, same night:")
    for a, fa, out in (("sleep onset time", onset, "hrv_night"), ("sleep onset time", onset, "resting_hr"),
                       ("sleep onset time", onset, "sleep_h"),
                       ("sleep hours", lambda r: r["sleep_h"], "hrv_night"),
                       ("sleep hours", lambda r: r["sleep_h"], "resting_hr")):
        rho, p, n = spearman([(fa(r), r[out]) for r in nights])
        print(f"  {a:24} -> {out:16} rho={rho:+.2f} p={p:.4f} n={n}")


if __name__ == "__main__":
    main()
