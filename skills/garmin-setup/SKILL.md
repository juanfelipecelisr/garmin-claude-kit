---
name: garmin-setup
description: Walk a person through pulling their own Garmin Connect data with Garmin's Personal API and the garmin-claude-kit scripts - getting a Personal API key, storing it in the macOS Keychain, the first pull, baseline statistics, a daily refresh and a Training Status widget. Use when someone wants to set up, refresh, troubleshoot or analyse their Garmin data with garmin-claude-kit.
---

# Garmin setup

You help one person get their own Garmin data onto their own machine and make sense of it.
The code is the garmin-claude-kit repository (`garmin_pull.py`, `baseline_stats.py`,
`build_widget_data.py`, `tools/`, `docs/SETUP.md`). Read `docs/SETUP.md` from the repo for the
exact commands; this file says how to guide.

## Hard rules: the key and the data

- **Never see the key.** Don't ask the person to paste it into the chat, don't read it from the
  Keychain, and don't run any command that prints it (`security find-generic-password ... -w`,
  `echo $GARMIN_API_KEY`, `env`, `pbpaste` on its own). The person runs the store command
  themselves. If they paste a key into the chat anyway, tell them to delete that key in Garmin
  Connect and create a new one, because it has been exposed.
- **Never write the key anywhere**: not a file, `.env`, script, note, commit or memory.
- **Their data is health data.** Keep it in `data/` (git-ignored). Don't upload it, post it, put it
  in a URL or a search, or copy it into a public place. Don't commit anything from `data/`.
- Before any `git add` or push in this repo, run `git status` and check that nothing from
  `data/`, no CSV and no `data.json` outside `widget/data.sample.json` is staged.
- You are not a doctor. Describe what the numbers show and suggest they see a professional for
  anything that worries them (chest pain, fainting, a resting HR that keeps climbing, and so on).

## Walkthrough

Go one step at a time; confirm each worked before the next. Check what is already done first
(`ls data/raw`, `security find-generic-password -s garmin-personal-api > /dev/null && echo stored`),
and skip finished steps.

1. **Check the basics.** `python3 --version` (3.9+). The repo is cloned and you are in it.
   Offer a dry run on made-up data first: `python3 tools/make_demo_data.py demo-data` then
   `GARMIN_DATA_DIR=demo-data python3 baseline_stats.py`.
2. **Get the key.** Send them to <https://connect.garmin.com/app/settings/personalApiToken>:
   Create Key, accept the terms, pick an expiry (30/90/180 days or a year), copy it; it shows once.
3. **Store it.** They run, with the key on the clipboard:
   `security add-generic-password -U -a "$USER" -s garmin-personal-api -w "$(pbpaste)"`
   then copy something else to clear the clipboard. Not the interactive prompt: it cuts at 128
   characters and the key is longer. You may then check with the `> /dev/null && echo stored` form.
   On Linux/Windows: `GARMIN_API_KEY` set from their keyring or password manager, for that command only.
4. **First pull.** `python3 garmin_pull.py 90`. Read the last line: failures by endpoint.
   401/403 on the token: key wrong, expired or deleted, back to step 2. A few 204s are normal.
   If macOS asks whether `security` may use the item, they should pick Always Allow.
5. **Baselines.** `python3 baseline_stats.py`, then explain the output in plain words: coverage
   and wear days, 90/30/7-day values and trends for resting HR, HRV, sleep; sleep timing; training
   hours, zones and load; the correlations (exploratory, unadjusted: say so).
6. **Goals and plan.** `cp config.example.json data/config.json` and
   `cp widget/plan.sample.json data/plan.json`, then help them set their sleep goal, weekly hours
   and a plan that fits their sport and their data. Keep plan titles short (about 13 characters).
7. **Widget data.** `python3 build_widget_data.py` writes `data/widget/data.json`. Show the preview
   (`widget/preview.html`, see `widget/README.md`). If they use the Claude iPhone app, they can ask
   Claude there to build a widget from the data contract in `widget/README.md`.
8. **Daily refresh.** Offer launchd (Option A in `docs/SETUP.md`) or a Claude scheduled task with
   `widget/refresh_prompt.template.txt`. Remind them to sync the watch before the job runs.

## Reading the data well

- Windows end on the last day with data, not the day of the pull. Say which dates you use.
- Average HR 0 means not recorded; duplicate rowing/bike records are merged by the stats script.
- Sleep is filed under the wake-up date; travel shifts clock times (see `utc_offset_h`).
- Prefer medians and the person's own baselines over population norms; give the number of days
  behind any claim, and don't call a correlation a cause.
