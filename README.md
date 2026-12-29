# Game day

Welcome to Game day! An app that finds time in your calendar to watch sports. Use it in the terminal or as a web page in your browser (locally run).

I made this app because I use my calendar app a lot and felt that notifications on my phone from other apps (e.g. BleacherReport, REAL, NBA App etc.) did not do enough in terms of providing details of WHERE I can watch the game live rather than just when, and WHEN the replays are broadcasted. This app solves that issue and I use it myself, so now I want to share it with the world.

It downloads schedules and TV channels from ESPN for the **NBA, NFL, college football, men's college basketball and NBL**, the **big soccer leagues** (Premier League, LaLiga, Serie A, Bundesliga, Ligue 1, Champions League, MLS, A-League) and the **tennis Grand Slams**. You can add any other league ESPN covers, such as AFL, NRL, NHL, the Big Bash, F1 or UFC, with one search (see [Choosing sports](#choosing-sports)). It then reads your calendar (an `.ics` file or URL, or iCloud), and decides for each game:

| Verdict | Meaning |
|---|---|
| **LIVE** | You're free for the whole game while it's on. |
| **REPLAY** | It clashes, but it's on a replay service you have (ESPN or Prime Video), and you're free later. Shows when to watch it. |
| **NO GAP** | A replay exists, but you have no free gap long enough within `max_wait_hours`. |
| **CLASH** | It clashes and there's no replay route. |
| **TBD** | The start time hasn't been announced yet. |

## Requirements

- **Python 3.11 or newer** (it uses `tomllib`). Check with `python3 --version`.
- An internet connection (for ESPN's public scoreboard API; no key needed).
- The packages in `requirements.txt`: `requests`, `icalendar`, `recurring-ical-events`, `caldav`, `rich`, `python-dotenv`, plus `fastapi`, `uvicorn` and `tomlkit` for the web page.
- **Optional, for iCloud:** an Apple app-specific password.

## Setup

Run these from inside this folder:

```bash
python3 -m venv .venv
```

```bash
source .venv/bin/activate
```

```bash
pip install -r requirements.txt
```

Activate the venv again (`source .venv/bin/activate`) in every new terminal before running the app. If you set the app up before the web page existed, run the `pip install` line again to get its packages.

## Run it

Try it first with the sample calendar in `examples/`:

```bash
python watch.py --demo
```

Then with your own calendar, set up as described below:

```bash
python watch.py
```

Or open it as a web page (see [Using it in your browser](#using-it-in-your-browser)):

```bash
python serve.py
```

For a step-by-step example, see [Example: planning a week](#example-planning-a-week).

### Options

| Flag | What it does | Example |
|---|---|---|
| `--demo` | Use `examples/sample_calendar.ics` instead of your calendar | `--demo` |
| `--days N` | Plan N days ahead (default: `days_ahead` in config) | `--days 3` |
| `--leagues LIST` | Only these leagues (keys from `--list-leagues`), even ones switched off in config | `--leagues nba,epl,atp` |
| `--hide LIST` | Hide verdicts: `live`, `replay`, `clash`, `no_slot`, `tbd` | `--hide clash,tbd` |
| `--ics PATH_OR_URL` | Read busy times from this `.ics` file, `https://` or `webcal://` link | `--ics ~/Downloads/Home.ics` |
| `--export FILE` | Also save the LIVE and REPLAY slots as an `.ics` file you can double-click into Calendar | `--export plan.ics` |
| `--config PATH` | Use a different config file | `--config other.toml` |
| `--list-calendars` | Print your iCloud calendar names and exit | |
| `--list-leagues` | Print every league you can use, and whether it's on | |
| `--find-league NAME` | Search ESPN for a league and print the lines to add it to `config.toml` | `--find-league afl` |
| `--help` | Show all of the above | |

```bash
python watch.py --demo --days 3 --leagues nba,nbl --hide clash --export plan.ics
```

## Example: planning a week

Say you live in Melbourne, follow the **Boston Celtics** and **Melbourne United**, and pay for ESPN and Prime Video. Your usual week is the one in `examples/sample_calendar.ics`:

| When | Event |
|---|---|
| Weekdays, 9:00am–5:30pm | Work |
| Tuesday and Thursday, 6:30–7:30am | Gym |
| Wednesday, 7:00–9:30pm | Dinner with friends |
| Saturday, 9:00–11:30am | Footy training |
| Sunday, 12:00–3:00pm | Family lunch |

The output below is from a real run on Monday 21 December 2026. Yours will show whichever games are on when you run it.

### 1. Install it

Follow [Setup](#setup), then check it starts:

```bash
python watch.py --help
```

### 2. Tell it who you follow

Open `config.toml` and add your teams to their leagues. The abbreviation (`"BOS"`), nickname (`"Celtics"`) or full name all work:

```toml
[leagues.nba]
enabled = true
teams = ["Celtics"]

[leagues.nbl]
enabled = true
teams = ["Melbourne United"]
```

Favourites are always shown, whatever the league's `include` rule, and they get first pick of your free time. While you're in there, check `timezone` and `[watch_window]`, the hours you're happy to be watching. The defaults are 6:00am–11:30pm on weekdays and 7:00am–11:59pm on weekends.

### 3. Try your settings on the sample week

Before connecting your own calendar, run it against the sample week. Here it's basketball only, for the next seven days, with games you can't watch at all hidden:

```bash
python watch.py --demo --leagues nba,nbl --days 7 --hide clash
```

Some of the rows it printed:

```text
14 calendar events
┏━━━━━━━━━━━━┳━━━━━━━━┳━━━━━━━━━━━━━━━━━━┳━━━━━━━━━━━━━━━━━━┳━━━━━━━━━━━━━━━━━━━┳━━━━━━━━━━━━━━━━━━┓
┃ Start      ┃ League ┃ Game             ┃ On               ┃ Plan              ┃ Why              ┃
┡━━━━━━━━━━━━╇━━━━━━━━╇━━━━━━━━━━━━━━━━━━╇━━━━━━━━━━━━━━━━━━╇━━━━━━━━━━━━━━━━━━━╇━━━━━━━━━━━━━━━━━━┩
│ Mon 21 Dec │        │                  │                  │                   │                  │
│ 7:30pm     │ NBL    │ Adelaide 36ers @ │ ESPN, 9Now       │ LIVE (replay on   │                  │
│            │        │ Tasmania         │ (assumed)        │ ESPN too)         │                  │
│            │        │ JackJumpers      │                  │                   │                  │
├────────────┼────────┼──────────────────┼──────────────────┼───────────────────┼──────────────────┤
│ Wed 23 Dec │        │                  │                  │                   │                  │
│ 8:00pm     │ NBL    │ ★ Cairns Taipans │ ESPN, 9Now       │ REPLAY Thu 24 Dec │ clashes with     │
│            │        │ @ Melbourne      │ (assumed)        │ 9:15pm on ESPN    │ Dinner with      │
│            │        │ United           │                  │                   │ friends          │
├────────────┼────────┼──────────────────┼──────────────────┼───────────────────┼──────────────────┤
│ Thu 24 Dec │        │                  │                  │                   │                  │
│ 2:00pm     │ NBA    │ Denver Nuggets @ │ Prime Video,     │ NO GAP            │ clashes with     │
│            │        │ Los Angeles      │ Spectrum Sports  │                   │ Work; no free    │
│            │        │ Lakers           │ Net, Spectrum    │                   │ gap for the      │
│            │        │                  │ Sports Net +     │                   │ replay           │
├────────────┼────────┼──────────────────┼──────────────────┼───────────────────┼──────────────────┤
│ Sat 26 Dec │        │                  │                  │                   │                  │
│ 6:30am     │ NBA    │ ★ Miami Heat @   │ ABC, ESPN        │ REPLAY Sat 26 Dec │ clashes with     │
│            │        │ Boston Celtics   │                  │ 5:00pm on ESPN    │ Saturday footy   │
│            │        │                  │                  │                   │ training         │
│ 12:00pm    │ NBA    │ Oklahoma City    │ ABC, ESPN        │ LIVE (replay on   │                  │
│            │        │ Thunder @        │                  │ ESPN too)         │                  │
│            │        │ Minnesota        │                  │                   │                  │
│            │        │ Timberwolves     │                  │                   │                  │
│ 2:30pm     │ NBA    │ Denver Nuggets @ │ ABC, ESPN        │ LIVE (replay on   │                  │
│            │        │ Golden State     │                  │ ESPN too)         │                  │
│            │        │ Warriors         │                  │                   │                  │
└────────────┴────────┴──────────────────┴──────────────────┴───────────────────┴──────────────────┘
LIVE: 7  REPLAY: 9  CLASH: 7  NO GAP: 1  (7 hidden)
```

### 4. Read the plan

- **Mon 7:30pm, Adelaide @ Tasmania: LIVE.** You're free all evening, so watch it as it happens. "Replay on ESPN too" means you can still catch up later if your plans change.
- **★ Wed 8:00pm, Cairns @ Melbourne United: REPLAY Thu 9:15pm.** The ★ marks a favourite. It clashes with dinner, so the app found the first free gap long enough for the replay: 100 minutes, from the NBL's `replay_minutes`.
- **"ESPN, 9Now (assumed)".** ESPN's data lists no channels for NBL games, so the app uses the league's `assume_broadcasts` from `config.toml`.
- **Thu 2:00pm, Nuggets @ Lakers: NO GAP.** Prime Video has it, but you have no free two-hour gap before the replay deadline (`max_wait_hours`, 48 hours after the game ends).
- **★ Sat 6:30am, Heat @ Celtics: REPLAY Sat 5:00pm.** It runs into footy training. The replay isn't straight after training because you can watch the 12:00pm and 2:30pm games live, and live games are always placed before replays. 5:00pm is the first two-hour gap left.
- **"(7 hidden)"** counts the CLASH rows that `--hide clash` left out. Run it without `--hide` to see them, each with the reason.

If a row looks wrong, it's usually a setting: widen `[watch_window]`, add a channel to `[replay.services]`, or raise `max_wait_hours`.

### 5. Put the plan in your calendar

```bash
python watch.py --demo --leagues nba,nbl --days 7 --hide clash --export plan.ics
```

After the table it prints `Saved 16 watch slots to plan.ics.`: one for every LIVE and REPLAY game (`--hide` only changes the table). Double-click `plan.ics` to add them to Calendar.app. They're marked "Free", so the app won't treat them as busy the next time it runs.

### 6. Switch to your real calendar

Once the plan looks right, drop `--demo` and connect your own calendar ([details below](#using-your-own-calendar)). For iCloud, copy the login template, then put your Apple Account email and an app-specific password in `.env`:

```bash
cp .env.example .env
```

Check it can log in, and see your calendar names:

```bash
python watch.py --list-calendars
```

Then in `config.toml`, read from iCloud and choose the calendars that matter:

```toml
[calendar]
source = "icloud"
calendars = ["Home", "Work"]
```

Now the same plan uses your real week:

```bash
python watch.py --leagues nba,nbl --days 7 --hide clash
```

### 7. Make it a habit

Each morning, check the next two days and show only what you can actually watch:

```bash
python watch.py --days 2 --hide clash,no_slot,tbd
```

Before a weekend, plan the NBL and save the slots to your calendar:

```bash
python watch.py --leagues nbl --days 3 --export weekend.ics
```

## Using it in your browser

```bash
python serve.py
```

This starts a small web server on your computer and opens `http://127.0.0.1:8000` in your browser. The terminal prints `gameday is running at http://127.0.0.1:8000`; leave it open while you use the page, and press **Ctrl+C** there to stop it.

On the page you can:

- **See your plan**, grouped by day. Each game shows its channels and a coloured LIVE, REPLAY, NO GAP, CLASH or TBD label. Replays are listed on the day and at the time you'd watch them, with the original game time underneath, so the list reads as your actual viewing schedule. Games that started today stay on their day too, marked **In progress** or **Finished** with where their replay is; they have no tick box, since the replay row is the one to add.
- **Filter it** with the buttons above the list (e.g. click *Clash* to hide clashes). The page remembers your filters.
- **Pick how far ahead** to plan, and tick **Sample calendar** to try it on `examples/sample_calendar.ics`.
- **Link your own calendar** in the *Your calendar* box: paste a secret `.ics` link from Google, Outlook or iCloud (see [Using your own calendar](#using-your-own-calendar) for where to find it) and click **Link**. **Disconnect** goes back to the calendar in `config.toml`.
- **Switch sports on and off**, and click the **▾ arrow** on a sport to set the teams or players you follow and which other games to show.
- **Add a sport**: search ESPN (e.g. `afl`, `big bash`), then click **Add**.
- **Switch between light and dark** with the sun/moon button; it remembers your choice and otherwise follows your system.
- **Pick which games go in your calendar** with the tick box on each game. LIVE and REPLAY games start ticked; tick any other game too, including clashes, if you just want it in your calendar. **Tick all shown** and **Untick all shown** work on the games your filters show, and the page remembers your ticks.
- **Add N to calendar** downloads the ticked games as an `.ics` file. Double-click it to add them to Calendar. LIVE and REPLAY games use their watch slot, CLASH and NO GAP games use the live game time (the reason is in the event's notes), and TBD games become all-day events on their day.

Changes in the sidebar are saved to `config.toml` straight away. The comments and layout in the file are kept, so you can still edit it by hand. Settings the page doesn't show (time zone, watch hours, replay services, calendar) are still set in `config.toml`; click **Refresh** after changing them.

| Flag | What it does |
|---|---|
| `--port N` | Use another port if 8000 is taken, e.g. `--port 8080` |
| `--no-browser` | Don't open a browser tab |
| `--config PATH` | Use a different config file |

The server only accepts connections from this computer (`127.0.0.1`), so nobody else on your network can see it or change your settings.

### The API behind it

The page gets everything from a small JSON API that you can call yourself. While the server is running, `http://127.0.0.1:8000/api/docs` lists every endpoint and lets you try them in the browser.

| Request | Returns or does |
|---|---|
| `GET /api/plan?days=7&demo=false` | The plan: each game with its verdict, plus counts and warnings |
| `GET /api/plan.ics?days=7` | The same plan as a calendar file (LIVE and REPLAY slots only) |
| `POST /api/plan.ics` | A calendar file of just the games you pick, e.g. `{"days": 7, "ids": ["nba-401585123"]}`. Game ids come from `GET /api/plan` |
| `GET /api/leagues` | Every league, whether it's on, its teams and `include` rule |
| `PATCH /api/leagues/{key}` | Change `enabled`, `teams` or `include`, e.g. `{"enabled": true}` |
| `GET /api/search?q=afl` | Search ESPN for leagues |
| `POST /api/leagues` | Add a league from a search result |
| `DELETE /api/leagues/{key}` | Remove a league you added (built-in ones can only be switched off) |
| `GET /api/calendar` | Whether a calendar link is set, and its host |
| `POST /api/calendar` | Link a secret `.ics` URL (checked before it's saved) |
| `DELETE /api/calendar` | Remove the linked calendar |

The linked calendar URL is saved to `calendar.local.toml`, which is gitignored so your secret link never ends up in a shared repository.

## Choosing sports

```bash
python watch.py --list-leagues
```

shows every league the app knows, and which are switched on. The first five are on; the rest are in `config.toml` with `enabled = false`. Set `enabled = true` to keep one on, or try it once with `--leagues`:

```bash
python watch.py --demo --leagues epl,aleague --days 7
```

### Built in

| Key | League | Key | League |
|---|---|---|---|
| `nba` | NBA | `epl` | English Premier League |
| `nfl` | NFL | `laliga` | LaLiga |
| `cfb` | College football (FBS) | `seriea` | Serie A |
| `ncaab` | Men's college basketball (Division I) | `bundesliga` | Bundesliga |
| `nbl` | NBL | `ligue1` | Ligue 1 |
| `atp` | Tennis Grand Slams, men's singles | `ucl` | UEFA Champions League |
| `wta` | Tennis Grand Slams, women's singles | `mls` | MLS |
| | | `aleague` | A-League Men |

For soccer, put club names in `teams`, e.g. `teams = ["Arsenal", "Melbourne Victory"]`.

### Tennis

The `atp` and `wta` leagues list one row per match, e.g. `(1) Carlos Alcaraz v (4) Novak Djokovic`, with the tournament and round underneath. The numbers in brackets are seeds. Settings in `[leagues.atp]` / `[leagues.wta]`:

| Key | Default | Meaning |
|---|---|---|
| `teams` | `[]` | Player names to follow, e.g. `["de Minaur", "Alcaraz"]`. Their matches are always shown. |
| `include` | `"ranked_matchup"` | `ranked_matchup` = seed v seed (mostly round 3 onwards), `ranked` = any seed playing, `all` = every match |
| `majors_only` | `true` | Only the four Grand Slams. `false` adds every ATP/WTA tournament ESPN covers. |
| `draws` | men's or women's singles | Any of `mens-singles`, `womens-singles`, `mens-doubles`, `womens-doubles`, `mixed-doubles` |
| `rounds` | `[]` (all) | e.g. `["Quarterfinal", "Semifinal", "Final"]` |
| `qualifying` | `false` | Also show qualifying rounds |

Tennis draws fill in round by round, so a match only appears once both players have won their previous match. Run the app daily during a Slam to pick up the next round. Outside a Slam (most of the year) the tennis leagues show nothing unless you set `majors_only = false`.

### Adding any league on ESPN

The app can plan anything that ESPN has a scoreboard for, for example:

```bash
python watch.py --find-league afl
```

```
                                                 ESPN leagues
┏━━━━━━━━━━━━━━━━━━━━━━━┳━━━━━━━━━━━━━━━━━━━━━┳━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┳━━━━━━━━┳━━━━━━━━━━━━━━━━━━━━┓
┃ League                ┃ Sport               ┃ ESPN path                      ┃ Format ┃ Use it             ┃
┡━━━━━━━━━━━━━━━━━━━━━━━╇━━━━━━━━━━━━━━━━━━━━━╇━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━╇━━━━━━━━╇━━━━━━━━━━━━━━━━━━━━┩
│ AFL                   │ australian-football │ australian-football/afl        │ teams  │ add to config.toml │
│ Arena Football League │ football            │ football/arena-football-league │ teams  │ add to config.toml │
└───────────────────────┴─────────────────────┴────────────────────────────────┴────────┴────────────────────┘

To add AFL, paste this at the end of config.toml:

[leagues.afl]
espn = "australian-football/afl"
name = "AFL"
include = "all"
duration_minutes = 170

Then try it: python watch.py --leagues afl --demo
```

Paste the block into `config.toml`, add your `teams` if you like, and it works like any built-in league. It also shows up in `--list-leagues`. If the first result isn't the one you want, copy the *ESPN path* of the right row into `espn = "..."`.

Leagues found this way (searches run 21 Dec 2026):

| Search | Gives |
|---|---|
| `afl` | `australian-football/afl` |
| `nrl` | `rugby-league/3` (NRL) |
| `big bash` | `cricket/8044` (BBL) |
| `nhl` | `hockey/nhl` |
| `formula 1` | `racing/f1` |
| `ufc` | `mma/ufc` |

The `format` line tells the app how ESPN lays out that sport:

| `format` | For | Each row is |
|---|---|---|
| `teams` (default) | Anything with a home and away side: basketball, football, soccer, cricket, AFL, rugby, hockey, baseball | One game |
| `tennis` | `tennis/atp`, `tennis/wta` | One match (settings above) |
| `events` | Sports without two sides: F1, UFC, golf | One event, e.g. a fight card or Grand Prix weekend. For F1, `sessions = ["Race"]` (or `["Qual", "Race"]`) gives one row per session instead. |

`--find-league` fills in `format` for you. Golf only has tournament dates on ESPN, not tee times, so golf rows show as **TBD**.

### About the channels

The **On** column is ESPN's list of channels, and those are **US** broadcasters (ESPN, ESPN+, Peacock, Paramount+…). Some leagues list none at all, such as the BBL and many Premier League games. If you watch elsewhere, set `assume_broadcasts` for that league (as the NBL does) and add the names to `[replay.services]` so replays can be planned.

## Using your own calendar

### Option 1: a secret calendar link (recommended, works with Google, Outlook and iCloud)

Google, Outlook and iCloud can each give you a read-only `.ics` link to one of your calendars. This is the simplest way in — no password, and it works the same for all three. Find your link:

- **Google Calendar:** Settings → *Settings for my calendars* → pick a calendar → *Integrate calendar* → copy the **Secret address in iCal format**. (Keep it secret — anyone with it can read that calendar.)
- **Outlook / Microsoft 365:** Settings → *Calendar* → *Shared calendars* → *Publish a calendar* → publish one → copy the **ICS** link.
- **iCloud:** in Calendar.app, right-click a calendar → *Share Calendar* → tick *Public Calendar* → copy the `webcal://` link. (iCloud's link is public to anyone who has it, so it's less private than Google's secret URL.)

Then either:

- **In the web page:** paste it into the *Your calendar* box and click **Link**. It's checked, then saved to `calendar.local.toml` (gitignored). The terminal app uses it too.
- **In the terminal:** `python watch.py --ics "PASTE_THE_LINK"`, or set `ics_path` to it in `config.toml` with `source = "ics"`.

You can also export a one-off file instead of a live link: in Calendar.app choose File → Export → Export…, then `python watch.py --ics path/to/Calendar.ics`.

### Option 2: iCloud directly (CalDAV)

1. Create an app-specific password at **account.apple.com → Sign-In and Security → App-Specific Passwords**.
2. Copy `.env.example` to `.env` and fill in your Apple Account email and that password. `.env` is in `.gitignore`; never put these values anywhere else.
   ```bash
   cp .env.example .env
   ```
3. Check the login works and see your calendar names:
   ```bash
   python watch.py --list-calendars
   ```
4. In `config.toml`, set `source = "icloud"` under `[calendar]`, and optionally `calendars = ["Home", "Work"]` to read only some of them.

## Configuration (`config.toml`)

| Key | Meaning |
|---|---|
| `timezone` | Your IANA time zone, e.g. `Australia/Melbourne` |
| `days_ahead` | Default number of days to plan |
| `[calendar]` `source` | `"ics"` or `"icloud"` |
| `[calendar]` `ics_path` | File path (relative to this folder), `https://` or `webcal://` URL |
| `[calendar]` `calendars` | iCloud calendar names to read; `[]` reads them all |
| `[calendar]` `ignore_all_day` / `ignore_free` | Skip all-day events, and events marked "Show As: Free" |
| `[calendar]` `buffer_minutes` | Free time kept either side of every calendar event |
| `[watch_window]` `weekday` / `weekend` | `["HH:MM", "HH:MM"]`: the hours you're willing to watch. A closing time before the opening time runs past midnight. |
| `[replay]` `available_after_minutes` | How soon after a game ends its replay is available |
| `[replay]` `max_wait_hours` | Latest a replay can start, counted from the end of the game |
| `[replay]` `lookback_hours` | Also plan replays for games that finished this recently |
| `[replay.services]` | Your replay services, each mapped to the channel names (as ESPN writes them) that count as it |
| `[leagues.X]` `enabled` | Fetch this league or not |
| `[leagues.X]` `teams` | Favourites: abbreviation (`"BOS"`), nickname (`"Celtics"`) or full name. Always shown and planned first. |
| `[leagues.X]` `include` | Which other games to show: `all`, `national` (national TV only), `ranked` (either team in the top 25, or a seeded tennis player), `ranked_matchup` (both), `favourites` |
| `[leagues.X]` `duration_minutes` / `replay_minutes` | Typical length live, and as a replay |
| `[leagues.X]` `assume_broadcasts` | Channels to assume when ESPN lists none (the NBL: ESPN and Nine/9Now for 2026–27) |
| `[leagues.X]` `espn` | For a league that isn't built in: its ESPN path, e.g. `"australian-football/afl"` (from `--find-league`) |
| `[leagues.X]` `name` | Short name for the League column |
| `[leagues.X]` `format` | `teams`, `tennis` or `events` (see [Choosing sports](#choosing-sports)) |
| `[leagues.X]` `params` | Extra query parameters for ESPN, e.g. `{ groups = "80" }` |
| `[leagues.X]` `majors_only` / `draws` / `rounds` / `qualifying` | Tennis only (see [Tennis](#tennis)) |
| `[leagues.X]` `sessions` | `events` format only: which sessions get their own row, e.g. `["Race"]` |

## How it decides

1. Builds your watch windows for each day, then removes every calendar event (plus the buffer) to get free slots.
2. Fetches every enabled league for every day in range, four requests at a time, retrying server errors. Each answer is kept in `.cache/` for 10 minutes, so running the app again soon after (or clicking around the web page) doesn't ask ESPN again. Tennis tournaments are split into matches, and F1/UFC events into rows, at this step.
3. Goes through the games: favourites first, then national-TV games, then by start time. A game that fits completely inside a free slot is **LIVE**, and that time is taken.
4. Only after every live game is placed, it gives each remaining game on one of your replay services the earliest free gap after its replay is available (starting on a quarter hour). That's a **REPLAY**, or **NO GAP** if nothing fits.

## Project layout

```
watch.py                     terminal app entry point
serve.py                     web page entry point
config.toml                  your settings
.env.example                 iCloud login template (copy to .env)
examples/sample_calendar.ics a sample week for --demo
gameday/
  cli.py                     command-line flags and terminal output
  planning.py                reading config and running each step in order (used by both the terminal and the web page)
  web.py                     the web server and its JSON API (FastAPI)
  settings.py                saving changes from the web page to config.toml (tomlkit)
  static/                    the web page: index.html, style.css, app.js
  sports.py                  ESPN API: leagues, fetching in parallel, JSON to Game objects, league search
  calendar_source.py         .ics files/URLs and iCloud CalDAV to busy blocks
  scheduler.py               watch windows, free time, and the LIVE/REPLAY planner
  filters.py                 favourites, include rules, replay-service matching
  report.py                  the terminal table and .ics export
  timeutils.py               UTC parsing, time zones, rounding
  models.py                  Game, Broadcast, BusyBlock, TimeSlot, Plan, Verdict
```

## Notes

- ESPN's API is public but undocumented, so it can change without warning. If a league stops returning games, check its URL in `sports.py` against espn.com.
- **"ESPN refused requests … (403 Forbidden)"** means ESPN's servers are blocking this computer for a while, because they received a lot of requests from it in a short time. Every league and every day is a separate request (about 10 per league for a week), so many leagues and many page reloads add up quickly. Wait a few minutes and try again. When a league is refused, the app stops asking for it straight away instead of sending more. Answers are cached for 10 minutes, so retrying doesn't repeat the requests that worked. To make it less likely, keep only the leagues you watch switched on.
- `--find-league` uses ESPN's site search. For some words (e.g. `rugby`) that search fails part-way through its results, so the app asks again for fewer results. A more specific search (e.g. `rugby world cup`) usually finds more.
- Times in the table are in your configured time zone. Exported `.ics` events are written in UTC and marked "Free", so they don't block themselves the next time you run the app.
