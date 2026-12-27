# Weekend evening check (coach step 4)

```bash
training weekend --week WW-YYYY
```

Reads the Calendar.app calendars from `calendar.weekend_check` (`athlete/config.toml`), recurring events included. Busy = a timed event in
`calendar.evening` (default 17:00–22:00).

- `OK:` → long run on the named day.
- `WARN: beide Abende belegt` → ask the athlete, don't silently default.
- `SKIP:` → no calendar configured or no access: plan Sunday and say the check did not run.
