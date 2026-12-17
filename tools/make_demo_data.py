#!/usr/bin/env python3
"""Write 90 days of made-up Garmin data into data/raw/, shaped like garmin_pull.py's output.

Use it to try baseline_stats.py and build_widget_data.py before you have a key,
or to test changes. Every number is random (fixed seed): it is nobody's data.

Usage: python3 tools/make_demo_data.py [folder]   (default: ./demo-data)
Then:  GARMIN_DATA_DIR=demo-data python3 baseline_stats.py
"""
import datetime as dt
import json
import os
import random
import sys

DAYS = 90
OFFSET_H = 0  # demo time zone: UTC


def main():
    out = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else "demo-data")
    raw = os.path.join(out, "raw")
    rng = random.Random(42)
    end = dt.date.today()
    start = end - dt.timedelta(days=DAYS - 1)

    def save(endpoint, name, data):
        os.makedirs(os.path.join(raw, endpoint), exist_ok=True)
        with open(os.path.join(raw, endpoint, name + ".json"), "w") as f:
            json.dump(data, f)

    def ms(t):
        return int(t.replace(tzinfo=dt.timezone.utc).timestamp() * 1000)

    sleeps, hrvs, maxmet, acts = [], [], [], []
    for i in range(DAYS):
        d = start + dt.timedelta(days=i)
        ds = d.isoformat()
        midnight = dt.datetime.combine(d, dt.time())
        onset = midnight - dt.timedelta(minutes=rng.randint(-30, 70))
        wake = midnight + dt.timedelta(hours=7, minutes=rng.randint(-50, 40))
        secs = int((wake - onset).total_seconds()) - rng.randint(600, 2400)
        sleeps.append({
            "calendarDate": ds, "sleepTimeSeconds": secs, "napTimeSeconds": 0,
            "sleepStartTimestampGMT": ms(onset), "sleepEndTimestampGMT": ms(wake),
            "sleepStartTimestampLocal": ms(onset) + OFFSET_H * 3600000,
            "sleepEndTimestampLocal": ms(wake) + OFFSET_H * 3600000,
            "deepSleepSeconds": int(secs * 0.18), "remSleepSeconds": int(secs * 0.22),
            "lightSleepSeconds": int(secs * 0.55), "awakeSleepSeconds": int(secs * 0.05),
            "sleepScores": {"overall": {"value": rng.randint(60, 90)}}})
        hrv = rng.randint(50, 75)
        hrvs.append({"calendarDate": ds, "lastNightAvg": hrv, "weeklyAvg": 62,
                     "status": "BALANCED" if hrv >= 50 else "UNBALANCED",
                     "baseline": {"lowUpper": 50, "balancedLow": 50, "balancedUpper": 70}})
        save("usersummary", ds, {
            "restingHeartRate": rng.randint(48, 58), "averageStressLevel": rng.randint(20, 40),
            "bodyBatteryHighestValue": rng.randint(70, 100), "bodyBatteryLowestValue": rng.randint(10, 35),
            "bodyBatteryChargedValue": rng.randint(40, 70), "bodyBatteryDrainedValue": rng.randint(40, 70),
            "totalSteps": rng.randint(4000, 14000), "moderateIntensityMinutes": rng.randint(0, 40),
            "vigorousIntensityMinutes": rng.randint(0, 30), "activeKilocalories": rng.randint(300, 900)})
        save("heartrate", ds, {"heartRateValues": [
            [ms(midnight + dt.timedelta(minutes=2 * k)), rng.randint(50, 110)] for k in range(720)]})
        if i % 7 == 0:
            maxmet.append({"generic": {"calendarDate": ds, "vo2MaxPreciseValue": 48 + i / 30}})
        if rng.random() < 0.6:
            begin = midnight + dt.timedelta(hours=rng.choice([7, 12, 18]))
            mins = rng.choice([30, 45, 60, 75])
            kind = rng.choice(["running", "cycling", "indoor_rowing", "strength_training"])
            z = [mins * f for f in (0.3, 0.45, 0.15, 0.07, 0.03)]
            acts.append({
                "activityId": 1000 + i, "activityType": {"typeKey": kind},
                "startTimeLocal": begin.strftime("%Y-%m-%d %H:%M:%S"), "beginTimestamp": ms(begin),
                "duration": mins * 60, "elapsedDuration": mins * 60,
                "distance": 0 if kind == "strength_training" else mins * 160,
                "averageHR": 0 if rng.random() < 0.1 else rng.randint(115, 150),
                "maxHR": rng.randint(155, 180), "aerobicTrainingEffect": 2.8,
                "anaerobicTrainingEffect": 0.6, "trainingEffectLabel": "AEROBIC_BASE",
                "activityTrainingLoad": mins * 1.2,
                **{f"hrTimeInZone_{k + 1}": z[k] * 60 for k in range(5)}})

    for k in range(0, DAYS, 28):
        a, b = start + dt.timedelta(days=k), min(start + dt.timedelta(days=k + 27), end)
        name = f"{a}_{b}"
        save("sleep", name, [s for s in sleeps if a.isoformat() <= s["calendarDate"] <= b.isoformat()])
        save("hrv", name, {"hrvSummaries": [h for h in hrvs if a.isoformat() <= h["calendarDate"] <= b.isoformat()]})
        save("maxmet", name, [m for m in maxmet if a.isoformat() <= m["generic"]["calendarDate"] <= b.isoformat()])
    save("activities", "offset_0000", acts)
    save("fitnessage", end.isoformat(), {"fitnessAge": 30, "chronologicalAge": 35})
    print(f"demo data for {start} to {end} written to {raw}")


if __name__ == "__main__":
    main()
