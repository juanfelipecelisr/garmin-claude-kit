# Setup

About 15 minutes. You need a Garmin Connect account with a watch that syncs, a Mac
(Linux and Windows work too, see the note in step 2), and Python 3.9 or newer
(`python3 --version`; macOS asks to install the command line tools the first time).

Get the code:

```bash
git clone https://github.com/juanfelipecelisr/garmin-claude-kit.git
cd garmin-claude-kit
```

## 1. Get your Personal API key

1. Sign in to Garmin Connect on the web, and open the Personal API Key page:
   <https://connect.garmin.com/app/settings/personalApiToken>
2. Select **Create Key**, read and accept the terms, and choose how long the key lives
   (30, 90 or 180 days, or one year). Garmin emails you about a week before it expires.
3. Select **Create** and **copy the key now**: it is shown only once. Treat it like a password.
   Don't paste it into a chat, a file, a note or a repository.

You can delete the key on the same page at any time; that also cuts off every token made with it.
Garmin's docs: <https://developer.garmin.com/gc-developer-program/personal/personal-api/>

## 2. Store the key in the macOS Keychain

With the key on your clipboard, run this in Terminal:

```bash
security add-generic-password -U -a "$USER" -s garmin-personal-api -w "$(pbpaste)"
```

Then clear the clipboard (copy anything else) and check the key is there, without showing it:

```bash
security find-generic-password -s garmin-personal-api > /dev/null && echo stored
```

Why not type it at the prompt? `security ... -w` with no value asks for the password, but that
prompt cuts input at 128 characters and Garmin keys are longer. The `$(pbpaste)` form avoids it.

The first time a script reads the key, macOS may ask whether `security` may use the item.
Choose **Always Allow** so the morning refresh runs unattended.

**Linux or Windows:** there's no `security` command, so `garmin_pull.py` falls back to the
`GARMIN_API_KEY` environment variable. Set it only for the command, from a password manager
or your OS keyring, never in a file you might commit or share.

## 3. First pull

```bash
python3 garmin_pull.py 90
```

This makes about 220 requests (pauses between them keep it gentle) and takes a few minutes.
Each line shows the endpoint, the date range, the HTTP status and how many items came back,
and the last line counts failures. A few `204`s (no data that day) are normal.
Everything lands in `data/raw/`, readable by your user only.

Then build the tables and see your baselines:

```bash
python3 baseline_stats.py
```

It writes `data/daily.csv` (one row per day: resting HR, HRV, sleep stages and timing, stress,
Body Battery, steps, intensity minutes, wear time) and `data/activities.csv` (one row per session,
duplicates merged, with HR zones and training load), and prints 90/30/7-day statistics, trends
per week with 95% intervals, weekly summaries, and rank correlations such as
"training load today vs HRV tonight".

Want the data somewhere else? Set `GARMIN_DATA_DIR=/path/to/folder` for every script.

**If the token request fails:** HTTP 401 or 403 means the key is wrong, expired or deleted:
make a new one (step 1) and store it again (step 2, the `-U` updates the item).

## 4. Daily refresh

The access token lasts 24 hours, and the scripts fetch a fresh one each run, so a daily job is all
you need. `tools/refresh.sh` runs the pull, the tables and the widget data in order, and if the
pull fails it still rebuilds from the data already on disk.

First, your goals and plan (once):

```bash
cp config.example.json data/config.json
cp widget/plan.sample.json data/plan.json
```

Edit both to suit you (or ask Claude to write `data/plan.json` with you).

### Option A: launchd on your Mac (no Claude needed)

This runs every morning at 07:30 while you're logged in. Paste the whole block in Terminal from
inside the repo folder; it fills in your own paths:

```bash
cat > ~/Library/LaunchAgents/local.garmin-refresh.plist <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>local.garmin-refresh</string>
  <key>ProgramArguments</key><array><string>$PWD/tools/refresh.sh</string></array>
  <key>StartCalendarInterval</key><dict><key>Hour</key><integer>7</integer><key>Minute</key><integer>30</integer></dict>
  <key>StandardOutPath</key><string>$PWD/data/refresh.log</string>
  <key>StandardErrorPath</key><string>$PWD/data/refresh.log</string>
</dict></plist>
EOF
launchctl load ~/Library/LaunchAgents/local.garmin-refresh.plist
```

Test it now with `launchctl start local.garmin-refresh`, then read `data/refresh.log`.
To stop it: `launchctl unload ~/Library/LaunchAgents/local.garmin-refresh.plist`.

Sync your watch before the job runs (open the Garmin Connect app after waking), or the night
won't be there yet.

### Option B: a Claude scheduled task

In the Claude desktop app you can schedule a task that runs on your Mac each morning. Use the
prompt in [`widget/refresh_prompt.template.txt`](../widget/refresh_prompt.template.txt), with
your own folder and widget link filled in. Claude runs `tools/refresh.sh` and publishes the new
`data.json` to your widget. The prompt tells Claude never to read or print the key.

## 5. The widget

See [`widget/README.md`](../widget/README.md).

## Privacy checklist

- The key lives only in the Keychain (or your OS keyring). Never in the repo, a `.env`, a note or a chat.
- `data/` holds your health data and your name (inside the raw files). It's in `.gitignore`; keep it there.
- Before you push a fork, run `git status` and make sure no CSV or JSON from `data/` is staged.
- When you ask Claude about your data, it reads the files on your machine. Share results with
  others only on purpose.
