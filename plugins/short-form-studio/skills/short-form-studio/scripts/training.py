#!/usr/bin/env python3
"""Short-Form Studio — the owner's training log: feedback given while using the plugin, kept so it can be
reviewed, turned into rules now, and folded into the next version. OFF unless switched on (client installs
collect nothing). Not model training, and nothing leaves this computer unless the owner connects their own private
notes repository (below), which is how Claude cloud sessions learn the rules and send new notes back.

  training.py on [--repo <short-form-studio folder>]   # start collecting on this computer (--repo: where the
                                                        # V3 backlog goes, <repo>/docs/v3-backlog.md)
  training.py off | status
  training.py log --stage <storyboard|draft|final|captions|graphics> --verdict <approve|change|remove|add|bug>
                  --area <captions|pacing|graphics|broll|framing|picks|ending|sound|grade|other>
                  --said "<the owner's exact words>" [--rule "<one-line rule it implies>"] [--topic <slug>]
                  [--direction <more|less|bigger|smaller|faster|slower|earlier|later|on|off>]
                  [--change <setting>=<before>-><after> …] [--shown <file shown>] [--video "<source>"]
                  [--short <id>] [--client "<name>"]
  training.py summary [--since YYYY-MM-DD] [--json]     # patterns + proposed V3 changes (writes SUMMARY-<date>.md)
  training.py promote <pattern id> [--rule "<wording>"] [--backlog-only]   # accept: V3 backlog + rules learned
  training.py reject  <pattern id> [--why "<reason>"]   # stop proposing it
  training.py rules                                      # the rules learned (prints nothing when there are none)

Cloud sessions (references/cloud_session.md; the merging rules are in training_sync.py):
  training.py connect --store <clone of the owner's PRIVATE notes repo> [--share training,profiles,notes,sounds]
                      [--profiles <client-slug>,…] [--note <file> …]    # main computer, once
  training.py start                                      # start of every session: gets the latest notes. Silent no-op
                                                        # ({"training": "off"}) for everyone who never connected
  training.py sync                                       # main computer: bring cloud notes in, publish. Cloud: save now
  training.py conflicts                                  # changed differently in both places, waiting for the owner
  training.py keep <item> mac|cloud                      # settle one (item as printed by conflicts)
  training.py disconnect                                 # stop sharing (the notes repository itself is left as it is)

Where (SFS_TRAINING_DIR moves it): ~/.short-form-studio/training/
  enabled          the opt-in switch (holds the --repo path, if given)
  log.jsonl        one line per review: date, plugin version, video, short, stage, verdict, words, settings
  decisions.jsonl  promoted / rejected patterns
  rules-learned.md accepted rules; SKILL.md reads them at the start of every run
  v3-backlog.md    accepted changes for the next version (unless `on --repo` points it into the repo's docs/)

`log` records nothing when collecting is off (prints {"training": "off"}, exit 0), so SKILL.md can always call it.
A pattern = the same area + topic. It is proposed when said 2+ times, or once with always/never; "conflict" when
asked both ways. Proposal kind: a new default value (when settings changed — the median of the "after" values),
a code change (verdict bug), else a new rule.
"""
import argparse, hashlib, json, os, re, statistics, sys
from collections import defaultdict
from datetime import date, datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
STAGES = ("storyboard", "draft", "final", "captions", "graphics")
VERDICTS = ("approve", "change", "remove", "add", "bug")
AREAS = ("captions", "pacing", "graphics", "broll", "framing", "picks", "ending", "sound", "grade", "other")
OPPOSITE = {"more": "less", "bigger": "smaller", "faster": "slower", "earlier": "later", "on": "off"}
OPPOSITE.update({v: k for k, v in list(OPPOSITE.items())})
STRONG = re.compile(r"\b(always|never|every time|don'?t ever|must)\b", re.I)


RULES_HEADER = ("# Rules learned from the owner's feedback\n\nApply these as the recommended answers and "
                "defaults on every run. The user's own answers still win.\n\n")


def root() -> Path:
    return Path(os.environ.get("SFS_TRAINING_DIR") or Path.home() / ".short-form-studio" / "training")


def enabled() -> bool:
    return (root() / "enabled").exists()


def config() -> dict:
    p = root() / "enabled"
    try:
        return json.loads(p.read_text() or "{}") if p.exists() else {}
    except ValueError:
        return {}


def save_config(cfg):
    root().mkdir(parents=True, exist_ok=True)
    (root() / "enabled").write_text(json.dumps(cfg))


def sync_module():
    if str(HERE) not in sys.path:
        sys.path.insert(0, str(HERE))
    import training_sync
    return training_sync


def saved(result):
    """Add {"store": …} to a command's output on a cloud machine, where every note is saved online at once."""
    if config().get("role") == "cloud":
        result["store"] = sync_module().after_change(sys.modules[__name__])
    return result


def plugin_version() -> str:
    try:
        return json.loads((HERE.parents[2] / ".claude-plugin" / "plugin.json").read_text())["version"]
    except (OSError, ValueError, KeyError):
        return "unknown"


def read_jsonl(name):
    p = root() / name
    return [json.loads(l) for l in p.read_text().splitlines() if l.strip()] if p.exists() else []


def append(name, row):
    root().mkdir(parents=True, exist_ok=True)
    with open(root() / name, "a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")


def slug(s, n=40):
    return re.sub(r"[^a-z0-9]+", "-", (s or "").lower()).strip("-")[:n]


def num(v):
    try:
        return float(v) if "." in v else int(v)
    except (TypeError, ValueError):
        return v


def parse_change(s):
    m = re.match(r"^\s*([\w.\-]+)\s*=\s*(.*?)\s*->\s*(.*?)\s*$", s)
    if not m:
        sys.exit(f"--change must look like setting=before->after (got: {s})")
    return {"setting": m.group(1), "before": num(m.group(2)), "after": num(m.group(3))}


def topic_of(e):
    if e.get("topic"):
        return e["topic"]
    if e.get("changes"):
        return slug(e["changes"][0]["setting"])
    return slug(" ".join((e.get("rule") or e.get("said") or "").split()[:5]))


def direction_of(e):
    if e.get("direction"):
        return e["direction"]
    for c in e.get("changes", []):
        if isinstance(c["before"], (int, float)) and isinstance(c["after"], (int, float)) and c["before"] != c["after"]:
            return "more" if c["after"] > c["before"] else "less"
    return None


def pattern_id(area, topic):
    return hashlib.sha1(f"{area}|{topic}".encode()).hexdigest()[:6]


# ---------- commands ----------

def cmd_on(a):
    root().mkdir(parents=True, exist_ok=True)
    cfg = config()
    if a.repo:
        cfg["repo"] = str(Path(a.repo).expanduser().resolve())
    (root() / "enabled").write_text(json.dumps(cfg))
    print(json.dumps({"training": "on", "folder": str(root()), "backlog": str(backlog_path())}))


def cmd_off(a):
    (root() / "enabled").unlink(missing_ok=True)
    print(json.dumps({"training": "off", "folder": str(root()), "kept": "the log and rules stay; on turns it back on"}))


def cmd_status(a):
    print(json.dumps({"training": "on" if enabled() else "off", "folder": str(root()), "entries": len(read_jsonl("log.jsonl")),
                      "rules_learned": len(learned_rules()), "backlog": str(backlog_path())}))


def cmd_log(a):
    if not enabled():
        print(json.dumps({"training": "off"}))
        return 0
    if a.stage not in STAGES or a.verdict not in VERDICTS or a.area not in AREAS:
        sys.exit(f"--stage {STAGES} · --verdict {VERDICTS} · --area {AREAS}")
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    e = {"id": hashlib.sha1(f"{now}{a.said}{a.short}{a.stage}{a.area}{a.topic}{a.rule}".encode()).hexdigest()[:8], "at": now,
         "version": plugin_version(), "video": a.video, "short": a.short, "client": a.client, "stage": a.stage,
         "verdict": a.verdict, "area": a.area, "said": a.said, "rule": a.rule or "", "topic": slug(a.topic) if a.topic else "",
         "direction": a.direction or "", "changes": [parse_change(c) for c in a.change or []],
         "shown": str(Path(a.shown).expanduser().resolve()) if a.shown else None}
    e["topic"] = topic_of(e)
    taken, n = {x["id"] for x in read_jsonl("log.jsonl")}, 0
    while e["id"] in taken:              # the same words logged twice in one second
        n += 1
        e["id"] = hashlib.sha1(f"{now}{a.said}{a.topic}{a.rule}{n}".encode()).hexdigest()[:8]
    append("log.jsonl", e)
    print(json.dumps(saved({"logged": e["id"], "pattern": pattern_id(e["area"], e["topic"])})))


def patterns(entries):
    decided = {d["pattern"]: d for d in read_jsonl("decisions.jsonl")}
    groups = defaultdict(list)
    for e in sorted(entries, key=lambda e: e["at"]):     # notes merged in from the cloud can arrive out of order
        if e["verdict"] != "approve":
            groups[(e["area"], e["topic"])].append(e)
    out = []
    for (area, topic), es in groups.items():
        pid = pattern_id(area, topic)
        dirs = {d for d in (direction_of(e) for e in es) if d}
        conflict = any(OPPOSITE.get(d) in dirs for d in dirs)
        strong = any(STRONG.search(e["said"] or "") for e in es)
        bug = any(e["verdict"] == "bug" for e in es)
        status = "conflict" if conflict else "propose" if len(es) >= 2 or strong or bug else "watch"
        afters = defaultdict(list)
        befores = defaultdict(list)
        for e in es:
            for c in e["changes"]:
                afters[c["setting"]].append(c["after"]); befores[c["setting"]].append(c["before"])
        rule = next((e["rule"] for e in reversed(es) if e["rule"]), "")
        if bug:
            rule = rule or es[-1]["said"]
            kind, change = "code change", f"Fix: {rule}"
        elif afters:
            setting, vals = max(afters.items(), key=lambda kv: len(kv[1]))
            nums = [v for v in vals if isinstance(v, (int, float))]
            new = statistics.median(nums) if nums else max(set(vals), key=vals.count)
            if nums:
                new = round(new) if all(isinstance(v, int) for v in nums) else round(new, 2)
            old = max(set(befores[setting]), key=befores[setting].count)
            kind, change = "new default", f"{setting}: {old} -> {new}"
            rule = rule or f"Set {setting} to {new} (was {old})"
        else:
            rule = rule or es[-1]["said"]
            kind, change = "new rule", rule
        label = f"{area} · {topic.replace('-', ' ')}" + (f" · {sorted(dirs)[0]}" if len(dirs) == 1 else "")
        out.append({"id": pid, "status": decided.get(pid, {}).get("decision") or status, "label": label, "times": len(es),
                    "kind": kind, "proposal": change, "rule": rule, "area": area, "topic": topic,
                    "said": [e["said"] for e in es],
                    "evidence": [{"entry": e["id"], "date": e["at"][:10], "version": e["version"], "video": e["video"],
                                  "short": e["short"], "stage": e["stage"], "shown": e["shown"]} for e in es]})
    order = {"propose": 0, "conflict": 1, "watch": 2, "promoted": 3, "rejected": 4}
    return sorted(out, key=lambda p: (order.get(p["status"], 9), -p["times"], p["label"]))


def first_time_approvals(entries):
    """Per stage: how many reviews were approved with no change asked — what already works."""
    by = defaultdict(lambda: [0, 0])
    for e in entries:
        by[e["stage"]][1] += 1
        by[e["stage"]][0] += e["verdict"] == "approve"
    return {s: {"approved": v[0], "reviews": v[1]} for s, v in by.items()}


def cmd_summary(a):
    entries = [e for e in read_jsonl("log.jsonl") if not a.since or e["at"][:10] >= a.since]
    ps, ok = patterns(entries), first_time_approvals(entries)
    if a.json:
        print(json.dumps({"entries": len(entries), "patterns": ps, "approvals": ok}, indent=1))
        return
    lines = [f"# Training summary — {date.today()}", "",
             f"{len(entries)} reviews logged. To accept a proposal: `training.py promote <id>`; to drop it: "
             "`training.py reject <id>`.", "",
             "**propose** = asked 2+ times (or with always/never, or a bug) · **conflict** = asked both ways, decide which · "
             "**watch** = asked once so far", ""]
    if ok:
        lines += ["## By review point", ""]
        lines += [f"- {s}: {v['approved']} approved as is, {v['reviews'] - v['approved']} changes asked"
                  for s, v in sorted(ok.items())] + [""]
    lines += ["## Patterns", ""]
    for p in ps:
        lines += [f"### [{p['status']}] {p['label']} ×{p['times']}  (id `{p['id']}`)",
                  f"- Proposed V3 change ({p['kind']}): **{p['proposal']}**"]
        lines += [f"- \"{s}\"" for s in p["said"]]
        lines += [f"- evidence: {ev['date']} v{ev['version']} · {ev['video'] or '?'} · short {ev['short'] or '?'} · "
                  f"{ev['stage']}" + (f" · {ev['shown']}" if ev["shown"] else "") + f" (entry {ev['entry']})"
                  for ev in p["evidence"]]
        lines.append("")
    if not ps:
        lines.append("Nothing to propose yet.")
    text = "\n".join(lines)
    root().mkdir(parents=True, exist_ok=True)
    out = root() / f"SUMMARY-{date.today()}.md"
    out.write_text(text, encoding="utf-8")
    print(text)
    print(f"\n(saved: {out})")


def backlog_path() -> Path:
    repo = config().get("repo")
    return Path(repo) / "docs" / "v3-backlog.md" if repo else root() / "v3-backlog.md"


def add_to_backlog(row):
    """Write an accepted change to the V3 list once. Also used for changes accepted in a cloud session."""
    bl = backlog_path()
    if not row.get("backlog") or (bl.exists() and f"pattern `{row['pattern']}`" in bl.read_text(encoding="utf-8")):
        return bl
    bl.parent.mkdir(parents=True, exist_ok=True)
    if not bl.exists():
        bl.write_text("# V3 backlog — from the owner's training log\n\nEach item was accepted with "
                      "`training.py promote`. Evidence = training log entry ids.\n\n", encoding="utf-8")
    with open(bl, "a", encoding="utf-8") as f:
        f.write(row["backlog"])
    return bl


def learned_rules():
    p = root() / "rules-learned.md"
    return [l for l in p.read_text(encoding="utf-8").splitlines() if l.startswith("- ")] if p.exists() else []


def find(pid):
    for p in patterns(read_jsonl("log.jsonl")):
        if p["id"] == pid:
            return p
    sys.exit(f"No pattern {pid}. Run `training.py summary` for the ids.")


def cmd_promote(a):
    p = find(a.id)
    if p["status"] == "promoted":
        sys.exit(f"Pattern {p['id']} is already promoted (see {backlog_path()}).")
    rule = a.rule or p["rule"]
    today = str(date.today())
    ev = ", ".join(f"{e['entry']} ({e['video'] or '?'} short {e['short'] or '?'}, {e['stage']})" for e in p["evidence"])
    row = {"pattern": p["id"], "decision": "promoted", "rule": rule, "at": today,
           "backlog": f"- [ ] **{p['kind']}** — {p['proposal']}  \n  Rule: {rule} · {p['label']} ×{p['times']} · "
                      f"accepted {today} · pattern `{p['id']}`  \n  Evidence: {ev}\n"}
    bl = add_to_backlog(row)
    applied = False
    if not a.backlog_only and p["kind"] != "code change":
        rl = root() / "rules-learned.md"
        if not rl.exists():
            rl.write_text(RULES_HEADER, encoding="utf-8")
        with open(rl, "a", encoding="utf-8") as f:
            extra = p["kind"] == "new default" and p["proposal"].split(":")[0] not in rule
            f.write(f"- {p['area']}: {rule}" + (f" ({p['proposal']})" if extra else "")
                    + f" [{p['id']}, {today}]\n")
        applied = True
    append("decisions.jsonl", row)
    print(json.dumps(saved({"promoted": p["id"], "backlog": str(bl), "applies_now": applied})))


def cmd_reject(a):
    p = find(a.id)
    append("decisions.jsonl", {"pattern": p["id"], "decision": "rejected", "why": a.why or "", "at": str(date.today())})
    print(json.dumps(saved({"rejected": p["id"]})))


def cmd_rules(a):
    rules = learned_rules()
    if rules:
        print("\n".join(rules))


def readable(conflicts):
    return [{**c, "item": c["item"].replace("\t", ".")} for c in conflicts]


def cmd_sync(a):
    """connect, disconnect, start, sync, conflicts and keep: see training_sync.py."""
    S, T = sync_module(), sys.modules[__name__]
    cfg = config(); role = cfg.get("role")
    try:
        if a.cmd == "disconnect":
            save_config({k: v for k, v in cfg.items() if k == "repo"})
            out = {"connected": False, "left_as_is": cfg.get("store")}
        elif a.cmd == "connect":
            if role == "cloud":
                raise S.SyncError("connect is for the owner's own computer, not a cloud session.")
            if not enabled():
                raise S.SyncError("The training log is off on this computer. Switch it on first: training.py on")
            cfg = S.connect(T, a.store, a.share, a.profiles, a.note)
            out = {"connected": cfg["store"], "share": cfg["share"], "profiles": cfg["profiles"], "notes": cfg["notes"],
                   "next": "training.py sync uploads exactly this"}
        elif not role:
            store = S.find_store() if a.cmd == "start" else None
            if not store:
                print(json.dumps({"training": "on" if enabled() else "off", "connected": False}))
                return 0
            with S.lock(T):
                out = S.start_cloud(T, store)
        else:
            with S.lock(T):
                if role == "cloud":
                    out = S.save_cloud(T)
                else:
                    choose = {}
                    if a.cmd == "keep":
                        hits = [c for c in S.sync_main(T)["conflicts"] if c["item"].replace("\t", ".") == a.item]
                        if not hits:
                            raise S.SyncError(f"No conflict called {a.item}. Run training.py conflicts for the list.")
                        choose = {(c["machine"], c["item"]): a.side for c in hits}
                    out = S.sync_main(T, choose)
                    out["conflicts"] = readable(out["conflicts"])
                    if a.cmd == "conflicts":
                        out = out["conflicts"]
    except (S.SyncError, OSError, ValueError) as e:
        print(json.dumps({"error": str(e)}))
        return 1
    print(json.dumps(out, ensure_ascii=False, indent=1))
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("on"); p.add_argument("--repo")
    sub.add_parser("off"); sub.add_parser("status"); sub.add_parser("rules")
    p = sub.add_parser("log")
    for k in ("stage", "verdict", "area", "said"):
        p.add_argument(f"--{k}", required=True)
    for k in ("rule", "topic", "direction", "shown", "video", "short", "client"):
        p.add_argument(f"--{k}")
    p.add_argument("--change", action="append")
    p = sub.add_parser("summary"); p.add_argument("--since"); p.add_argument("--json", action="store_true")
    p = sub.add_parser("promote"); p.add_argument("id"); p.add_argument("--rule"); p.add_argument("--backlog-only", action="store_true")
    p = sub.add_parser("reject"); p.add_argument("id"); p.add_argument("--why")
    p = sub.add_parser("connect"); p.add_argument("--store", required=True); p.add_argument("--share")
    p.add_argument("--profiles"); p.add_argument("--note", action="append")
    for k in ("disconnect", "start", "sync", "conflicts"):
        sub.add_parser(k)
    p = sub.add_parser("keep"); p.add_argument("item"); p.add_argument("side", choices=["mac", "cloud"])
    a = ap.parse_args()
    if a.cmd in ("connect", "disconnect", "start", "sync", "conflicts", "keep"):
        return cmd_sync(a)
    return {"on": cmd_on, "off": cmd_off, "status": cmd_status, "log": cmd_log, "summary": cmd_summary,
            "promote": cmd_promote, "reject": cmd_reject, "rules": cmd_rules}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
