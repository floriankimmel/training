# Data source details (feedback skill)

- **Ignore Komoot `.fit` files** — only use HealthFit exports. Skip any file whose name/source is Komoot (e.g. contains `komoot`); it duplicates the session with lower-quality data (no HR zones from device). `parse_fit.py` already filters these out of `--list` and parsing.
- **HR source not detectable from FIT** — athlete wears a Polar Verity Sense (optical forearm band) paired to the Apple Watch over BLE. The Watch aggregates HR and exports as its own stream, so the FIT `device_info` shows only the Watch (no separate sensor entry). You **cannot** tell Watch-wrist vs Verity Sense from the file. Assume Verity Sense unless the HR data shows wrist-optical artifacts (cadence-lock, lag, spikes on cold/sweaty starts).
- **NO Tredict / Strava / Runalyze** — everything comes from local FIT files + local training markdown.
