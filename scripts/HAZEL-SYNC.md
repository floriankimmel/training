# Import on arrival (Hazel)

A Hazel rule on the HealthFit iCloud folder starts `scripts/hazel-import.sh` for every new `.fit`.
It runs `scripts/auto-import.sh`: import into DuckDB, `git pull` of the athlete repo (feedback, metrics),
`verify`, then the dashboard mirror (`make deploy`). A burst of files becomes one run.

Feedback that is pushed **after** the file arrived reaches the mirror with the next run (next file or
the daily sync, [PAPERCLIP-SYNC.md](PAPERCLIP-SYNC.md)).

## Setup

1. Hazel needs Full Disk Access (System Settings → Privacy & Security).
2. Hazel → add folder: the path printed by `db/.venv/bin/python -m training config data.fit_dir`
   (in the file dialog press ⇧⌘G and paste it).
3. New rule "Training import", **all** conditions:
   - Extension · is · `fit`
   - Date Added · is in the last · 1 day (else Hazel runs for every old file once)
4. Action: Run shell script → embedded script, shell `/bin/bash`:

   ```
   /bin/bash "<repo>/scripts/hazel-import.sh" "$1"
   ```

## Check

- `tail -f db/auto-import.log`: `hazel[<pid>]: <file>`, then `import_fit`, `git pull`, `deploy ok`.
- Failed step → macOS notification "Training import failed".
- Manual run: `bash scripts/hazel-import.sh`.
