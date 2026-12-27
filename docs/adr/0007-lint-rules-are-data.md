# Lint rules are data

Simple coach and doc rules live in `training/rules.toml`. `athlete/rules.toml` overrides or extends them per key. `training/rules.py` evaluates them with four generic rule types: `gap`, `count`, `einheit` and `text`. The LLM proposes a plan, the rules check it.

Before, spacing rules existed only as prose in the coach skill, so nothing noticed a break. A replay found legs on the day before the long run in W46 and W47. Doc rules existed twice, in `scripts/lint.sh` and in the dashboard, and their zone patterns had drifted apart.

## Considered Options

- **More checks in Python:** rejected. Every rule needs code, a test and a release of the public engine, also when it is personal.
- **Expressions in the config (CEL, eval, SQL):** rejected. More powerful, but the config becomes code again and typos are hard to report.
- **Move everything to rules:** rejected. Checks that parse a format or read other systems (`@workout`, strength pointer, travel days, DuckDB, schedule) stay in `training/lint.py`.

## Consequences

- A typo in a rule is an error, never a silently disabled rule.
- Thresholds of the session analysis and the body checks sit in the same files (`[session]`, `[body]`), without bpm values: HR limits come from the `@workout` line and `zones.md`.
- A new rule *type* still needs code in `rules.py`.
- `training rules slots` reuses the same rules to rank the days a missed Einheit can move to, without an LLM.
- A select matches by title or by the HR target of the `@workout` line (`zone`), so a hard session with a new name is not missed.
- `training plangate` reads its readiness, baseline and build-plan settings from `[plangate]`. The baseline week is picked from `injuries.md` and the build plan; a manual one needs a marker with a reason in the plan.
