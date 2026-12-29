# Quick start guide

This guide is for those who want to quickly install use the GameDay local hosted web app without any extra features

## Requirements

- **Python 3.11 or newer** (it uses `tomllib`). Check with `python3 --version`.
- An internet connection (for ESPN's public scoreboard API; no key needed).
- The packages in `requirements.txt`: `requests`, `icalendar`, `recurring-ical-events`, `caldav`, `rich`, `python-dotenv`, plus `fastapi`, `uvicorn` and `tomlkit` for the web page.
- **Optional, for iCloud:** an Apple app-specific password.

## Setup

Run this in your terminal/command prompt from inside this folder:

```bash
pip install -r requirements.txt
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