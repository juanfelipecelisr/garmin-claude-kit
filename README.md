# garmin-claude-kit

Pull your own Garmin Connect data with Garmin's **Personal API**, turn it into two tidy tables,
and let Claude help you read it: baselines, trends, what your sleep and training are doing,
and a small "Training Status" widget that refreshes every morning.

- **Python standard library only.** No `pip install`, no third-party Garmin library.
- **Your key stays in your macOS Keychain.** The scripts read it into memory, trade it for a
  24-hour token, and never print it or write it to disk.
- **Your data stays on your machine**, in a `data/` folder that git ignores, readable by you only.
- **A Claude skill** ([`skills/garmin-setup/SKILL.md`](skills/garmin-setup/SKILL.md)) walks a new
  user through the whole setup, step by step.

Not affiliated with Garmin. The Personal API is for your own data and personal use: don't share
your key, and don't use this to build a service for other people.

## What's here

| File | What it does |
|---|---|
| `garmin_pull.py` | Downloads the last N days (default 90) from 12 endpoints into `data/raw/` |
| `baseline_stats.py` | Builds `data/daily.csv` and `data/activities.csv`, prints baselines, trends and correlations |
| `build_widget_data.py` | Writes `data/widget/data.json`, the summary the widget draws |
| `config.example.json` | Your goals (sleep, weekly hours, share of hard minutes) |
| `widget/` | Sample data, a sample training plan, a browser preview, and the data contract |
| `tools/make_demo_data.py` | Made-up data, so you can try everything before you have a key |
| `tools/refresh.sh` | The daily refresh: pull, rebuild, write widget data |
| `docs/SETUP.md` | The full setup guide |
| `skills/garmin-setup/` | The Claude skill that guides setup |

## Quick start

Try it on made-up data first (no key needed):

```bash
python3 tools/make_demo_data.py demo-data
GARMIN_DATA_DIR=demo-data python3 baseline_stats.py
cp config.example.json demo-data/config.json && cp widget/plan.sample.json demo-data/plan.json
GARMIN_DATA_DIR=demo-data python3 build_widget_data.py
```

Then with your own data: get a key, store it, pull. All in [`docs/SETUP.md`](docs/SETUP.md):

1. [Get your Personal API key](docs/SETUP.md#1-get-your-personal-api-key) in Garmin Connect
2. [Store it in the macOS Keychain](docs/SETUP.md#2-store-the-key-in-the-macos-keychain)
3. [Run the first pull](docs/SETUP.md#3-first-pull)
4. [Set up the daily refresh](docs/SETUP.md#4-daily-refresh)
5. [Build your widget](widget/README.md)

## With Claude

Copy `skills/garmin-setup/` into your Claude skills folder (for Claude Code: `~/.claude/skills/`),
or just open this folder in Claude Code and say *"help me set up my Garmin data"*.
Once your data is pulled, ask things like:

- "What are my baselines for HRV, resting HR and sleep?"
- "Does a hard training day change my HRV the next night?"
- "How much of my training is in zones 4–5?"
- "Build me a training plan for the next 4 weeks and put it in plan.json"

Claude reads the CSVs and the printed statistics. Nothing is sent anywhere unless you ask.

## Notes on the data

- Rowing and bike sessions are often recorded twice (watch plus an imported log).
  `baseline_stats.py` merges records that overlap by at least half, keeping the one with heart rate.
- An average HR of 0 means "not recorded": those sessions have no training load.
- Sleep is filed under the date you wake up.
- A day counts as "worn" with at least 10 h of heart-rate samples outside sleep; daytime metrics
  are reported for all days and for worn days only.

## License

MIT
