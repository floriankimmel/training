"""Rule engine for the lint rules in training/rules.toml + athlete/rules.toml (the format is documented there).

    training rules                         check the latest week plan and the living docs
    training rules --week WW-YYYY          check another week
    training rules slots 2026-12-22 Schwelle   days of that week the Einheit can move to without a new finding

A new rule is a TOML table. Code is only needed for a new rule *type* (CHECKS).
"""
from __future__ import annotations

import argparse
import copy
import re
import tomllib
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date, timedelta
from functools import lru_cache
from pathlib import Path

from . import intensity, plan
from .config import _merge
from .repo import ENGINE, ROOT

DEFAULTS = Path(__file__).with_name("rules.toml")
LEVELS = ("error", "warn", "off")
_ISO = re.compile(r"\d{4}-\d{2}-\d{2}")
_KEYS = {
    "gap": ({"a", "b", "offsets"}, set()),
    "count": ({"of"}, {"min", "max"}),
    "einheit": ({"of"}, {"minutes", "body"}),
    "text": ({"files"}, {"must", "must_not", "max_lines", "line", "max_chars", "max_age_days"}),
}


@dataclass(frozen=True)
class Hit:
    rule: str
    level: str      # error | warn
    text: str


@dataclass(frozen=True)
class Item:
    day: date
    allow: str      # day body, searched for lint-allow markers
    e: plan.Einheit


# ------------------------------------------------------------------ config

class RuleError(ValueError):
    pass


def validate(cfg: dict) -> dict:
    """A typo in a rule must fail loudly, never switch the rule off."""
    names = set(cfg.get("select", {}))
    for name, s in cfg.get("select", {}).items():
        if bad := set(s) - {"kind", "title", "tag", "zone"}:
            raise RuleError(f"select.{name}: unknown key {sorted(bad)}")
        if not re.fullmatch(r"Z[1-5]", s.get("zone", "Z1")):
            raise RuleError(f"select.{name}: zone must be Z1..Z5")
    for rid, r in cfg.get("rule", {}).items():
        if r.get("level") not in LEVELS:
            raise RuleError(f"rule.{rid}: level must be one of {'|'.join(LEVELS)}")
        if r.get("type") not in _KEYS:
            raise RuleError(f"rule.{rid}: type must be one of {'|'.join(_KEYS)}")
        need, optional = _KEYS[r["type"]]
        keys = set(r) - {"level", "type", "msg"}
        if need - keys or keys - need - optional or (optional and not keys & optional):
            raise RuleError(f"rule.{rid}: type {r['type']} takes {sorted(need)} + {sorted(optional)}, got {sorted(keys)}")
        for ref in (n for k in ("a", "b", "of") if k in r for n in _names(r[k])):
            if ref not in names:
                raise RuleError(f'rule.{rid}: unknown select "{ref}"')
        for k in ("must", "must_not", "line", "body"):
            try:
                re.compile(r.get(k, ""))
            except re.error as err:
                raise RuleError(f"rule.{rid}: {k} is no valid regex: {err}") from err
    return cfg


@lru_cache
def load(root: Path = ROOT) -> dict:
    cfg = tomllib.loads(DEFAULTS.read_text(encoding="utf-8"))
    own = root / "rules.toml"
    try:
        if own.is_file():
            over = tomllib.loads(own.read_text(encoding="utf-8"))
            for table in set(over) - {"select", "rule"}:
                if bad := set(over[table]) - set(cfg.get(table, {})):
                    raise RuleError(f"{own.name}: [{table}] has unknown key {sorted(bad)}")
            cfg = _merge(cfg, over)
    except tomllib.TOMLDecodeError as err:
        raise RuleError(f"{own.name}: {err}") from err
    return validate(cfg)


def _names(v: str | list[str]) -> list[str]:
    return [v] if isinstance(v, str) else v


# ------------------------------------------------------------------ matching

def items(weeks: list[plan.Week]) -> list[Item]:
    return [Item(date.fromisoformat(d.date), d.body, e) for w in weeks if not w.legacy for d in w.days
            for e in d.einheiten if e.kind and not e.title.startswith("~~")]


def pick(cfg: dict, names: str | list[str], its: list[Item]) -> list[Item]:
    sel = [cfg["select"][n] for n in _names(names)]
    return [i for i in its if any(
        ("kind" not in s or i.e.kind in s["kind"]) and ("tag" not in s or i.e.strength_tag == s["tag"])
        and _title_or_zone(s, i.e) for s in sel)]


def _title_or_zone(s: dict, e: plan.Einheit) -> bool:
    if "title" not in s and "zone" not in s:
        return True
    return bool("title" in s and re.search(s["title"], e.title)
                or "zone" in s and e.kind in ("run", "bike") and intensity.reaches(e, s["zone"]))


def allowed(rid: str, *its: Item) -> bool:
    return any(re.search(rf"lint-allow: {re.escape(rid)}\b(?!-)", i.allow) for i in its)


# ------------------------------------------------------------------ rule types: (rule id, rule, cfg, items, week) -> texts

def _gap(rid, r, cfg, its, week) -> Iterator[str]:
    seen = set()
    for a in pick(cfg, r["a"], its):
        for b in pick(cfg, r["b"], its):
            pair = frozenset((id(a.e), id(b.e)))
            if len(pair) < 2 or pair in seen or (a.day - b.day).days not in r["offsets"] or allowed(rid, a, b):
                continue
            seen.add(pair)
            if week.monday <= max(a.day, b.day):    # last week's pairs were judged last week
                yield f'{a.day:%a %d.%m.} "{a.e.title}" / {b.day:%a %d.%m.} "{b.e.title}"'


def _count(rid, r, cfg, its, week) -> Iterator[str]:
    got = [i for i in pick(cfg, r["of"], its) if i.day >= week.monday and not allowed(rid, i)]
    if len(got) > r.get("max", len(got)) or len(got) < r.get("min", 0):
        yield f"{len(got)}x {'/'.join(_names(r['of']))}"


def _einheit(rid, r, cfg, its, week) -> Iterator[str]:
    for i in pick(cfg, r["of"], its):
        if i.day < week.monday or allowed(rid, i):
            continue
        lo, hi = r.get("minutes", (0, 10_000))
        if "minutes" in r and i.e.minutes is not None and not lo <= i.e.minutes <= hi:
            yield f'{i.day:%a %d.%m.} "{i.e.title}": {i.e.minutes} min, erlaubt {lo}–{hi}'
        if "body" in r and not re.search(r["body"], i.e.body, re.M):
            yield f'{i.day:%a %d.%m.} "{i.e.title}"'


PLAN_CHECKS = {"gap": _gap, "count": _count, "einheit": _einheit}


def _text(r: dict, md: str, today: date) -> Iterator[str]:
    if "must" in r and not re.search(r["must"], md, re.M):
        yield f"fehlt: {r['must']}"
    if "must_not" in r and (m := re.search(r["must_not"], md, re.M)):
        yield f'Zeile {md.count(chr(10), 0, m.start()) + 1}: "{m.group(0)[:60]}"'
    if (n := len(md.splitlines())) > r.get("max_lines", n):
        yield f"{n} Zeilen, max. {r['max_lines']}"
    if not {"max_chars", "max_age_days"} & set(r):
        return
    line = next((ln for ln in md.splitlines() if re.search(r.get("line", ""), ln)), None)
    if line is None:
        if "max_age_days" in r:
            yield f"keine Zeile mit {r.get('line', '')}"
        return
    if len(line) > r.get("max_chars", len(line)):
        yield f"{len(line)} Zeichen, max. {r['max_chars']}"
    if "max_age_days" in r:
        d = _ISO.search(line)
        age = (today - date.fromisoformat(d.group())).days if d else None
        if age is None or age > r["max_age_days"]:
            yield f"{age} Tage alt, max. {r['max_age_days']}" if d else "kein ISO-Datum"


# ------------------------------------------------------------------ interface

@dataclass(frozen=True)
class _Scope:
    monday: date


def check_plan(weeks: list[plan.Week], cfg: dict) -> list[Hit]:
    """Findings for the last of `weeks`; the week before it only provides the Sunday→Monday neighbours."""
    if not weeks or weeks[-1].legacy:
        return []
    monday = plan.week_monday(weeks[-1].year, weeks[-1].week)
    its = [i for i in items(weeks[-2:]) if i.day >= monday - timedelta(days=7)]
    return [Hit(rid, r["level"], t) for rid, r in cfg["rule"].items() if r["level"] != "off" and r["type"] in PLAN_CHECKS
            for t in PLAN_CHECKS[r["type"]](rid, r, cfg, its, _Scope(monday))]


def check_text(cfg: dict, root: Path = ROOT, today: date | None = None) -> list[Hit]:
    out = []
    for rid, r in cfg["rule"].items():
        if r["level"] == "off" or r["type"] != "text":
            continue
        for f in r["files"]:
            base, rel = (ENGINE, f.removeprefix("engine:")) if f.startswith("engine:") else (root, f)
            glob = "*" in rel
            for p in sorted(base.glob(rel)) if glob else [base / rel]:
                if p.is_file():
                    out += [Hit(rid, r["level"], f"{p.relative_to(base) if glob else p.name}: {t}")
                            for t in _text(r, p.read_text(encoding="utf-8"), today or date.today())]
    return out


def line(h: Hit, cfg: dict) -> str:
    return f"[{h.rule}] {h.text} — {cfg['rule'][h.rule].get('msg', '')}".removesuffix(" — ")


def slots(weeks: list[plan.Week], cfg: dict, day: str, title: str, earliest: date) -> list[tuple[str, list[Hit]]]:
    """Days the Einheit can move to (same week, from `earliest`), fewest new findings first, then nearest."""
    week = weeks[-1]
    src = week.day(day)
    idx = next((i for i, e in enumerate(src.einheiten) if title.lower() in e.title.lower()), None) if src else None
    if idx is None:
        raise RuleError(f'no Einheit "{title}" on {day}')
    base = {(h.rule, h.text) for h in check_plan(weeks, cfg)}
    out = []
    monday = plan.week_monday(week.year, week.week)
    for n in range(7):
        target = monday + timedelta(days=n)
        if target < earliest or target.isoformat() == day:
            continue
        w = copy.deepcopy(week)
        e = w.day(day).einheiten.pop(idx)
        # a missed Einheit may already be struck through in the plan
        e.title = e.title.strip("~")
        dst = w.day(target.isoformat())
        if dst is None:
            dst = plan.Day(date=target.isoformat(), weekday=plan.WEEKDAYS[n], body="")
            w.days.append(dst)
        dst.einheiten.append(e)
        new = [h for h in check_plan([*weeks[:-1], w], cfg) if (h.rule, h.text) not in base]
        out.append((target.isoformat(), new))
    src_day = date.fromisoformat(day)
    return sorted(out, key=lambda s: (sum(h.level == "error" for h in s[1]), len(s[1]),
                                      abs((date.fromisoformat(s[0]) - src_day).days)))


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(prog="training rules", description="Check the rules in rules.toml")
    ap.add_argument("--week", help="WW-YYYY (default: latest plan)")
    sub = ap.add_subparsers(dest="cmd")
    s = sub.add_parser("slots", help="days a missed or moved Einheit fits")
    s.add_argument("day", help="YYYY-MM-DD the Einheit is planned on")
    s.add_argument("title", help="part of its title")
    a = ap.parse_args(argv)
    try:
        cfg = load()
        if a.cmd == "slots":
            y, k, _ = date.fromisoformat(a.day).isocalendar()
        elif a.week:
            k, y = (int(x) for x in a.week.split("-"))
        else:
            y, k = plan.latest_week() or (0, 0)
        known = [w for w in plan.list_weeks() if w <= (y, k)][-2:]
        if not known or known[-1] != (y, k):
            print(f"no plan file for W{k:02d} {y}")
            return 2
        weeks = [plan.load_week(*w) for w in known]
        if a.cmd == "slots":
            for day, hits in slots(weeks, cfg, a.day, a.title, date.today()):
                print(f"{day} {plan.WEEKDAYS[date.fromisoformat(day).weekday()][:3]}  "
                      + ("OK" if not hits else "; ".join(f"{h.level.upper()} {line(h, cfg)}" for h in hits)))
            return 0
    except RuleError as err:
        print(f"rules: {err}")
        return 2
    hits = check_plan(weeks, cfg) + check_text(cfg)
    for h in hits:
        print(f"{h.level.upper():<5} {line(h, cfg)}")
    if not hits:
        print(f"OK: {sum(r['level'] != 'off' for r in cfg['rule'].values())} rules")
    return 1 if any(h.level == "error" for h in hits) else 0
