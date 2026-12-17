# The Training Status widget

A small widget that answers three questions each morning: **am I ready**, **what's next**, and
**what do I need**. `build_widget_data.py` writes everything it draws into one file,
`data/widget/data.json`. The widget itself is built from that file, so anyone can draw it their way.

## See it now

```bash
cd widget && python3 -m http.server 8000
```

Open <http://localhost:8000/preview.html>. It shows `data.sample.json` (made-up numbers). Copy your
own `data/widget/data.json` next to it to see yours; that copy is git-ignored.

## On your iPhone, with Claude

In the Claude app, ask for a Home Screen widget and give it the contract below, for example:

> Build a widget with my Garmin data. I want to see my current state, my next session and my
> current needs. Its data comes from a data.json with this shape: (paste the contract).
> Refresh it every morning from my Mac.

Claude builds the widget as an artifact. The morning refresh then publishes only `data.json` to it:
see [`refresh_prompt.template.txt`](refresh_prompt.template.txt) and step 4 of
[`docs/SETUP.md`](../docs/SETUP.md).

## The data contract

```jsonc
{
  "at": "2026-01-15T07:31:02Z",      // when it was built, UTC
  "basis": "Night of Jan 15",        // which night the readings are from
  "asOf": "2026-01-15",
  "state": {
    "hrv": 63, "hrvLow": 50, "hrvHigh": 70,  // last night's HRV and Garmin's balanced range
    "rhr": 52, "rhrBase": 53,                // resting HR and its 28-day median
    "sleep": 7.1, "sleepGoal": 7.5,          // hours
    "vo2": 0
  },
  "needs": [                          // at most 3, most pressing first
    { "icon": "bed", "title": "Sleep 7.5 h", "why": "7-day avg 6.9 h" }
  ],
  "trend": [ { "x": "Last 4 wk", "y": 16 } ],   // training hours per 28 days, 3 blocks
  "hard": 10,                         // % of HR-zone minutes in Z4-5, last 28 days
  "plan": [                           // from data/plan.json
    { "date": "2026-01-15", "kind": "run", "title": "Easy run", "mins": 40, "zone": "Z2" }
  ]
}
```

Readiness rule used by the preview: **Go easy** when HRV is below the balanced range or resting
HR is 5+ bpm above its median, otherwise **Ready**. Change the rules in `build_widget_data.py`
(the "needs" section) and your goals in `data/config.json`.

`plan.kind` is one of `run`, `bike`, `swim`, `erg`, `water`, `gym`, `rest`. Keep texts short:
titles about 13 characters, "why" lines about 15.

## Files

- `data.sample.json`: made-up example output
- `plan.sample.json`: a made-up two-week plan; copy it to `data/plan.json` and make it yours
- `preview.html`: a browser preview of the widget
- `refresh_prompt.template.txt`: the prompt for a daily Claude scheduled task
