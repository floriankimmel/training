---
name: route
description: Generate a running route (GPX) from a plain-language goal — start (default home), duration or distance, climb, terrain preference (forest) — via `training route --auto` (BRouter + OSM forest areas), or connect given waypoints. Use when the user says "route", "Laufrunde", "Strecke", "plan me a route", "1 h mit 150 hm im Wald", "Runde ab daheim", "gpx für komoot", or wants a loop to run with the watch.
allowed-tools: Bash(db/.venv/bin/python -m training route:*), Read
user-invocable: true
---

# Route → GPX

Turn a loose goal into a `training route` call. The engine does the search; you only translate.

## Map the request

| User says | Flag |
|---|---|
| "ab daheim", "from home", nothing | start omitted (= `route.home` in `athlete/config.toml`) |
| a place / coordinates | first positional `lat,lon` (ask for coordinates if only a name is given) |
| "1 h", "45 min" | `--duration 60` / `--duration 45` |
| "10 km" | `--duration` = km × flat pace (pace: `--pace` if given, else omit and let the DB decide — then mention the minutes) |
| "150 hm", "flach" | `--gain 150` / `--gain 0` |
| "Wald", "forest", "trail" | `--prefer forest` (default) · "egal"/"Straße ok" → `--prefer none` |
| "locker" / Z2 pace | `--zone Z1` (default) / `--zone Z2` |
| explicit pace "6:00" | `--pace 6:00` |

Name: `--name <short-kebab>` describing it, e.g. `wald-60-150`. File lands in `athlete/routes/<name>.gpx`.

## Run

```bash
db/.venv/bin/python -m training route --auto --duration 60 --gain 150 --prefer forest --name wald-60-150
```

~1 min, ~15–20 BRouter calls (public brouter.de) + 1 Overpass call. Progress goes to stderr; the last two stdout lines are the file and the summary
(`km · +Hm · ~time at pace · forest % · overlap %`).

## Report

- File path, km, Hm, estimated time, forest share. If Hm or time miss the goal by > 15 %, say so — the terrain
  around the start may not allow it (e.g. 150 Hm in 1 h in flat Weinviertel).
- How to run it: upload the GPX on komoot.com (Planner → Import GPX) or open it in a GPX watch app.
- Don't commit `athlete/routes/` unless the user asks.

Fixed waypoints instead of a goal: `training route home 48.39,16.55 --loop`.
