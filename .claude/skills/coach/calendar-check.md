# Weekend evening check (coach step 4)

Calendar.app calendars from `athlete/config.toml` → `calendar.weekend_check`
(`db/.venv/bin/python -m training config calendar.weekend_check`; empty → skip). Query Sat+Sun evenings of the planned week.
Long run Sunday by default, Saturday if Sunday evening is occupied; **both occupied → warn the user**, don't silently default.
Skip silently if `osascript` is unavailable.

```bash
osascript <<'EOF'
set d1 to (current date)
set year of d1 to 2026
set month of d1 to September  -- AppleScript constant, not number
set day of d1 to 12           -- Saturday of planned week
set hours of d1 to 0
set minutes of d1 to 0
set seconds of d1 to 0
set d2 to d1 + (2 * days)
set out to ""
tell application "Calendar"
  repeat with calName in {"<Kalender 1>", "<Kalender 2>"}  -- from config calendar.weekend_check
    tell calendar calName
      repeat with e in (every event whose start date ≥ d1 and start date < d2)
        set out to out & calName & ": " & (summary of e) & " | " & (start date of e as string) & linefeed
      end repeat
    end tell
  end repeat
end tell
return out
EOF
```
