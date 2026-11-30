# parse_fit.py output

Parser output JSON contains:
- `summary`: sport, moving_time_s, elapsed_time_s, distance_m, avg/max HR, avg/max pace (min/km), avg_cadence, avg_power, total_calories, total_ascent
- `time_in_zone`: seconds + % per HR zone (Z0-Z5), computed directly from every HR record
- `laps`: per-lap time, distance, HR, pace, cadence, power, ascent
- `series`: downsampled time series (`t` seconds, `hr`, `pace`, `cad`, `pwr`, `alt`, `dist`) — use `--step N` to control density (default 8 records; use small step for interval analysis)

Sports for `--sport`: `Laufen`, `Radfahren`, `Gehen`, `Funktionelles Krafttraining`. Use it to pick the right activity when several sessions exist on one day.
