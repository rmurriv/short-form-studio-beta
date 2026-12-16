"""Short-Form Studio — carry the owner's training between their computer and Claude cloud sessions.

Used through training.py (connect | disconnect | start | sync | conflicts | keep). OFF unless the owner connects a
"notes store": a separate PRIVATE git repository of their own. Nothing here ships any personal data, and a computer
that never connected a store does nothing.

Two roles:
  main   the owner's own computer. It holds the real training log, rules and profiles, and publishes the parts the
         owner chose to share to <store>/main/. Only this role writes main/.
  cloud  a temporary cloud machine. At the start it copies main/ in; every note is then saved at once to its own
         file, <store>/from-cloud/<machine>.json, committed and pushed. Machines never write each other's files, so
         git has nothing to conflict on.

Merging. Log entries are added once and never removed. Everything that can be edited (a learned rule, a
decision on a pattern, one field of a profile, one recorded taste) is compared three ways: what the cloud machine
started from, what it has now, and what the main computer has now. Changed on one side only: that side is used.
Changed differently on both: nothing is overwritten, it is listed as a conflict until the owner picks (`keep`).
"""
import contextlib, hashlib, json, os, re, shutil, subprocess, tarfile, tempfile, time, uuid
from datetime import datetime, timezone
from pathlib import Path

MARKER = ".sfs-notes-store.json"
RULE_ID = re.compile(r"\[([0-9a-f]{6}), (\d{4}-\d\d-\d\d)\]\s*$")
SHARES = ("training", "profiles", "notes", "sounds")
README = """# Short-Form Studio notes (private)

The owner's training log, learned rules and any client profiles they chose to share, so Claude cloud sessions can
use them and send new notes back. **Keep this repository private.** Written by `training.py sync`; don't edit by hand.

- `main/` — published by the owner's computer
- `from-cloud/` — notes made in cloud sessions, one file per cloud machine
"""


class SyncError(Exception):
    pass


# ---------- this computer's files (T = the training module, passed in so both share one config and folder) ----------

def profiles_dir() -> Path:
    return Path(os.environ.get("SFS_PROFILES") or Path.home() / ".short-form-studio" / "profiles")


def sfx_dir() -> Path:
    return Path(os.environ.get("SFS_LIBRARY") or Path.home() / ".short-form-studio" / "library") / "sfx"


def notes_dir(T) -> Path:
    return T.root() / "notes"


def read_json(p, default=None):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return default


def write_json(p, data):
    p = Path(p); p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(p.name + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(p)


def flatten(d, prefix=""):
    out = {}
    for k, v in d.items():
        if isinstance(v, dict) and v:
            out.update(flatten(v, f"{prefix}{k}\t"))
        else:
            out[prefix + k] = v
    return out


def set_leaf(d, dotted, value):
    *parents, last = dotted.split("\t")
    for k in parents:
        if not isinstance(d.get(k), dict):
            d[k] = {}
        d = d[k]
    if value is None:
        d.pop(last, None)
    else:
        d[last] = value


def rule_key(line):
    m = RULE_ID.search(line)
    return f"rule/{m.group(1)}" if m else "rule/" + line[2:].strip()


def collect(T, training_dir, profiles_path, only=None):
    """Every editable item in a folder pair, as {key: value}."""
    items = {}
    rl = Path(training_dir) / "rules-learned.md"
    if rl.exists():
        for line in rl.read_text(encoding="utf-8").splitlines():
            if line.startswith("- "):
                items[rule_key(line)] = line
    dec = Path(training_dir) / "decisions.jsonl"
    if dec.exists():
        for line in dec.read_text(encoding="utf-8").splitlines():
            if line.strip():
                row = json.loads(line)
                items[f"decision/{row['pattern']}"] = row
    if Path(profiles_path).is_dir():
        for f in sorted(Path(profiles_path).glob("*.json")):
            taste = f.name.endswith(".taste.json")
            name = f.name[:-len(".taste.json" if taste else ".json")]
            if only is not None and name not in only:
                continue
            data = read_json(f, {})
            if taste:
                for d in data.get("decisions", []):
                    items[f"taste/{name}/{d['id']}"] = {**d, "_client": data.get("client", name)}
            else:
                for k, v in flatten(data).items():
                    if k not in ("_updated", "_version"):
                        items[f"profile/{name}/{k}"] = v
    return items


def same(key, a, b):
    if a is None or b is None:
        return a is b
    if key.startswith("rule/"):                          # the same wording accepted on another day is the same rule
        return RULE_ID.sub("", a).strip() == RULE_ID.sub("", b).strip()
    if key.startswith("decision/"):
        return (a["decision"], a.get("rule", "")) == (b["decision"], b.get("rule", ""))
    return a == b


def apply_item(T, key, value):
    """Write one item on this computer. None removes it."""
    kind, rest = key.split("/", 1)
    if kind == "rule":
        p = T.root() / "rules-learned.md"
        lines = p.read_text(encoding="utf-8").splitlines() if p.exists() else T.RULES_HEADER.rstrip("\n").splitlines() + [""]
        at = next((i for i, l in enumerate(lines) if l.startswith("- ") and rule_key(l) == key), None)
        if value is None:
            if at is not None:
                lines.pop(at)
        elif at is not None:
            lines[at] = value
        else:
            lines.append(value)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("\n".join(lines) + "\n", encoding="utf-8")
    elif kind == "decision":
        if value is not None:
            T.append("decisions.jsonl", value)
            T.add_to_backlog(value)
    elif kind == "taste":
        name, did = rest.split("/", 1)
        p = profiles_dir() / f"{name}.taste.json"
        data = read_json(p, {"client": (value or {}).get("_client", name), "decisions": []})
        data["decisions"] = [d for d in data["decisions"] if d["id"] != did]
        if value is not None:
            data["decisions"].append({k: v for k, v in value.items() if k != "_client"})
            data["decisions"].sort(key=lambda d: d.get("date", ""))
        write_json(p, data)
    elif kind == "profile":
        name, leaf = rest.split("/", 1)
        p = profiles_dir() / f"{name}.json"
        data = read_json(p, {"_version": 1})
        set_leaf(data, leaf, value)
        data["_updated"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
        write_json(p, data)


# ---------- merging ----------

def note_key(e):
    """A note is known by its whole content: ids alone repeat when one quote was logged several times in a second."""
    return hashlib.sha1(json.dumps(e, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def add_log(T, rows):
    have = {note_key(e) for e in T.read_jsonl("log.jsonl")}
    new = []
    for r in rows:
        if note_key(r) not in have:
            have.add(note_key(r)); new.append(r)
    for r in new:
        T.append("log.jsonl", r)
    return len(new)


def merge_in(T, states, handled, choose=None):
    """Bring cloud machines' notes into this computer. `handled` = {machine: {key: the cloud value already dealt
    with}}. `choose` = {(machine, key): "mac" | "cloud"} for conflicts the owner decided. Returns a report."""
    report = {"notes_added": 0, "changes_applied": 0, "conflicts": []}
    choose = choose or {}
    for st in sorted(states, key=lambda s: s["started"]):
        report["notes_added"] += add_log(T, st["log"])
        done = handled.setdefault(st["machine"], {})
        undecided = set()                                 # patterns decided differently: their rule waits too
        for key, ch in sorted(st["items"].items(), key=lambda kv: not kv[0].startswith("decision/")):
            cloud = ch["now"]
            seen = done[key]["value"] if key in done else ch["base"]
            if same(key, cloud, seen) and key in done:
                continue
            local = collect(T, T.root(), profiles_dir()).get(key)
            pid = key.split("/", 1)[1]
            pick = choose.get((st["machine"], key))
            if key.startswith("rule/"):
                pick = pick or choose.get((st["machine"], f"decision/{pid}"))
            if pid in undecided and not pick:
                report["conflicts"].append({"machine": st["machine"], "item": key, "mac": local, "cloud": cloud})
                continue
            if same(key, local, cloud) or pick == "mac":
                pass
            elif same(key, local, seen) or pick == "cloud":
                apply_item(T, key, cloud); report["changes_applied"] += 1
            elif key.endswith("/_approved_shorts") and all(isinstance(v, int) for v in (local, cloud, seen or 0)):
                apply_item(T, key, local + cloud - (seen or 0)); report["changes_applied"] += 1   # a count: add both
            else:
                report["conflicts"].append({"machine": st["machine"], "item": key, "mac": local, "cloud": cloud})
                if key.startswith("decision/"):
                    undecided.add(pid)
                continue
            done[key] = {"value": cloud}
            write_json(T.root() / "sync-handled.json", handled)
    return report


# ---------- git ----------

def git(store, *args, check=True, timeout=120):
    r = subprocess.run(["git", "-C", str(store), *args], capture_output=True, text=True, timeout=timeout,
                       env={**os.environ, "GIT_TERMINAL_PROMPT": "0"})
    if check and r.returncode:
        raise SyncError(f"git {args[0]} failed: {(r.stderr or r.stdout).strip()[-400:]}")
    return r


def has_remote(store):
    return bool(git(store, "remote", check=False).stdout.strip())


def fetch(store):
    """True when the online copy was read. Offline is not an error: the sync then works from what is here."""
    if not has_remote(store):
        return False
    try:
        return git(store, "fetch", "-q", "--prune", "origin", "+refs/heads/*:refs/remotes/origin/*", check=False).returncode == 0
    except subprocess.TimeoutExpired:
        return False


def refs(store):
    out = git(store, "for-each-ref", "--format=%(refname)", "refs/remotes/origin", check=False).stdout.split()
    return [r for r in out if not r.endswith("/HEAD")]


def cloud_states(store):
    """Each cloud machine's newest file, looked for in the working folder and on every online branch."""
    found, bad = {}, []

    def take(text, where):
        try:
            st = json.loads(text)
            st["machine"], st["seq"], st["started"], st["log"], st["items"]
        except (ValueError, KeyError, TypeError):
            bad.append(where); return
        if st["machine"] not in found or st["seq"] > found[st["machine"]]["seq"]:
            found[st["machine"]] = st
    d = Path(store) / "from-cloud"
    for f in sorted(d.glob("*.json")) if d.is_dir() else []:
        take(f.read_text(encoding="utf-8"), str(f.name))
    for ref in refs(store):
        for name in git(store, "ls-tree", "--name-only", ref, "from-cloud/", check=False).stdout.split():
            take(git(store, "show", f"{ref}:{name}").stdout, f"{ref}:{name}")
    return list(found.values()), bad


def commit_push(store, paths, message):
    """Commit only `paths`; push the current branch. Returns "saved online" | "saved here only" | "nothing new"."""
    git(store, "add", "-A", "--", *paths)
    if git(store, "diff", "--cached", "--quiet", "--", *paths, check=False).returncode:
        who = [] if git(store, "config", "user.email", check=False).stdout.strip() else \
            ["-c", "user.name=Short-Form Studio", "-c", "user.email=noreply@localhost"]
        git(store, *who, "commit", "-q", "-m", message, "--", *paths)
    if not has_remote(store):
        return "saved here only"
    branch = git(store, "symbolic-ref", "-q", "--short", "HEAD", check=False).stdout.strip() or "claude/training-notes"
    ahead = git(store, "rev-list", "--count", f"origin/{branch}..HEAD", check=False)
    if ahead.returncode == 0 and ahead.stdout.strip() == "0":
        return "nothing new"
    for wait in (0, 2, 5):
        time.sleep(wait)
        try:
            if git(store, "push", "-q", "-u", "origin", f"HEAD:{branch}", check=False).returncode == 0:
                return "saved online"
        except subprocess.TimeoutExpired:
            pass
    return "saved here only"


@contextlib.contextmanager
def lock(T):
    p = T.root() / "sync.lock"
    p.parent.mkdir(parents=True, exist_ok=True)
    for _ in range(60):
        try:
            p.mkdir(); break
        except FileExistsError:
            if time.time() - p.stat().st_mtime > 600:
                with contextlib.suppress(OSError):
                    p.rmdir()
            time.sleep(1)
    else:
        raise SyncError("another sync is still running")
    try:
        yield
    finally:
        with contextlib.suppress(OSError):
            p.rmdir()


# ---------- the main computer ----------

def check_store(store):
    store = Path(store).expanduser().resolve()
    if git(store, "rev-parse", "--show-toplevel", check=False).returncode if store.is_dir() else True:
        raise SyncError(f"{store} isn't a git folder. Clone the private notes repository there first.")
    top = Path(git(store, "rev-parse", "--show-toplevel").stdout.strip()).resolve()
    if top != store:
        raise SyncError(f"Use the top folder of the notes repository ({top}).")
    if (store / "plugins").exists() or (store / ".claude-plugin").exists():
        raise SyncError("That's a plugin repository. Notes need a separate private repository, so they can never ship.")
    url = git(store, "remote", "get-url", "origin", check=False).stdout.strip()
    if "github.com" in url and shutil.which("gh"):
        slug = re.sub(r"\.git$", "", re.split(r"github\.com[:/]", url)[-1])
        r = subprocess.run(["gh", "repo", "view", slug, "--json", "visibility", "-q", ".visibility"],
                           capture_output=True, text=True)
        if r.returncode == 0 and r.stdout.strip() != "PRIVATE":
            raise SyncError(f"{slug} isn't private. Make it private before any notes go in.")
    return store


def connect(T, store, share, profiles, notes):
    store = check_store(store)
    share = [s for s in (share or "training").split(",") if s]
    unknown = [s for s in share if s not in SHARES]
    if unknown:
        raise SyncError(f"--share takes {', '.join(SHARES)} (got {', '.join(unknown)})")
    if "profiles" in share and not profiles:
        raise SyncError("Name the profiles to share: --profiles client-one,client-two")
    files = [str(Path(n).expanduser().resolve()) for n in notes or []]
    missing = [f for f in files if not Path(f).is_file()]
    if missing:
        raise SyncError(f"Not found: {', '.join(missing)}")
    cfg = T.config()
    cfg.update(role="main", store=str(store), share=sorted(set(share) | {"training"}),
               profiles=[p for p in (profiles or "").split(",") if p], notes=files)
    T.save_config(cfg)
    return cfg


def publish(T, cfg, handled):
    store = Path(cfg["store"]); main = store / "main"
    if main.exists():
        shutil.rmtree(main)                               # rebuilt each time, so un-sharing something removes it
    (main / "training").mkdir(parents=True)
    for n in ("log.jsonl", "decisions.jsonl", "rules-learned.md"):
        if (T.root() / n).exists():
            shutil.copyfile(T.root() / n, main / "training" / n)
    if "profiles" in cfg["share"]:
        for name in cfg["profiles"]:
            for suffix in (".json", ".taste.json"):
                src = profiles_dir() / f"{name}{suffix}"
                if src.exists():
                    (main / "profiles").mkdir(exist_ok=True)
                    shutil.copyfile(src, main / "profiles" / src.name)
    if "notes" in cfg["share"]:
        for f in cfg["notes"]:
            if Path(f).exists():
                (main / "notes").mkdir(exist_ok=True)
                shutil.copyfile(f, main / "notes" / Path(f).name)
    if "sounds" in cfg["share"] and sfx_dir().is_dir():
        shutil.copytree(sfx_dir(), main / "sounds", ignore=shutil.ignore_patterns(".*"))
    write_json(main / "handled.json", handled)
    write_json(store / MARKER, {"kind": "short-form-studio-notes", "version": 1})
    (store / "README.md").write_text(README, encoding="utf-8")


def sync_main(T, choose=None):
    cfg = T.config(); store = Path(cfg["store"])
    check_store(store)
    online = fetch(store)
    branch = git(store, "symbolic-ref", "--short", "HEAD").stdout.strip()
    if f"refs/remotes/origin/{branch}" in refs(store):
        if git(store, "rev-parse", "-q", "--verify", "HEAD", check=False).returncode:
            git(store, "reset", "-q", "--hard", f"origin/{branch}")
        else:
            git(store, "merge", "-q", "--no-edit", f"origin/{branch}")
    handled = read_json(T.root() / "sync-handled.json", {})
    states, bad = cloud_states(store)
    report = merge_in(T, states, handled, choose)
    publish(T, cfg, handled)
    report["store"] = commit_push(store, ["main", MARKER, "README.md"], "Notes from the main computer")
    report.update(online=online, unreadable=bad)
    return report


# ---------- a cloud machine ----------

def find_store():
    """The notes repository this cloud session was opened on. Only ever looked for on a Claude cloud machine."""
    if os.environ.get("SFS_NOTES_STORE"):
        return Path(os.environ["SFS_NOTES_STORE"])
    if os.environ.get("CLAUDE_CODE_REMOTE") != "true":
        return None
    here = Path(os.environ.get("CLAUDE_PROJECT_DIR") or Path.cwd()).resolve()
    places = [here, *here.parents]
    places += [d for d in sorted(here.parent.iterdir()) if d.is_dir()] if here.parent != here else []
    return next((p for p in places if (p / MARKER).is_file()), None)


def start_cloud(T, store):
    store = Path(store).resolve()
    if not (store / MARKER).is_file():
        raise SyncError(f"{store} isn't a Short-Form Studio notes repository.")
    online = fetch(store)
    # The Mac publishes to the default branch; this session's branch may have been cut before its last sync, so the
    # published notes are read from there. They are unpacked outside the repository: this session must not change main/.
    main = store / "main"
    head = git(store, "symbolic-ref", "--short", "refs/remotes/origin/HEAD", check=False).stdout.strip()
    src = next((r for r in (head, "origin/main", "origin/master")
                if r and git(store, "cat-file", "-e", f"{r}:main/handled.json", check=False).returncode == 0), None)
    if src:
        tmp = Path(tempfile.mkdtemp(prefix="sfs_notes_"))
        git(store, "archive", "-o", str(tmp / "main.tar"), src, "main")
        with tarfile.open(tmp / "main.tar") as t:
            t.extractall(tmp, filter="data")
        main = tmp / "main"
    # Anything already on this machine (notes made before the store was found) is kept and counts as new.
    before = T.read_jsonl("log.jsonl")
    for n in ("decisions.jsonl", "rules-learned.md"):
        if (main / "training" / n).exists():
            T.root().mkdir(parents=True, exist_ok=True)
            shutil.copyfile(main / "training" / n, T.root() / n)
    logf = main / "training" / "log.jsonl"
    published = [json.loads(l) for l in logf.read_text(encoding="utf-8").splitlines() if l.strip()] if logf.exists() else []
    add_log(T, published)
    for sub, dst in (("profiles", profiles_dir()), ("notes", notes_dir(T)), ("sounds", sfx_dir())):
        if (main / sub).is_dir():
            shutil.copytree(main / sub, dst, dirs_exist_ok=True)
    now = datetime.now(timezone.utc)
    T.save_config({"role": "cloud", "store": str(store), "started": now.isoformat(timespec="seconds"),
                   "machine": f"cloud-{now:%Y%m%dT%H%M%S}-{uuid.uuid4().hex[:6]}"})
    # Notes from earlier cloud sessions the Mac hasn't picked up yet.
    states, bad = cloud_states(store)
    report = merge_in(T, states, read_json(main / "handled.json", {}))
    mine = {note_key(e) for e in before}
    write_json(T.root() / "sync-base.json", {
        "log": [note_key(e) for e in T.read_jsonl("log.jsonl") if note_key(e) not in mine],
        "items": collect(T, T.root(), profiles_dir())})
    return {"role": "cloud", "online": online, "rules": len(T.learned_rules()), "notes_known": len(T.read_jsonl("log.jsonl")),
            "waiting_for_mac": len(report["conflicts"]), "unreadable": bad}


def save_cloud(T):
    """Write this machine's new notes to its own file and push it. Called after every note."""
    cfg = T.config(); store = Path(cfg["store"])
    base = read_json(T.root() / "sync-base.json", {"log": [], "items": {}})
    now = collect(T, T.root(), profiles_dir())
    items = {k: {"base": base["items"].get(k), "now": now.get(k)} for k in sorted(set(base["items"]) | set(now))
             if not same(k, base["items"].get(k), now.get(k))}
    known = set(base["log"])
    log = [e for e in T.read_jsonl("log.jsonl") if note_key(e) not in known]
    if not log and not items:
        return {"role": "cloud", "store": "nothing new"}
    rel = f"from-cloud/{cfg['machine']}.json"
    old = read_json(store / rel, {})
    if old.get("log") != log or old.get("items") != items:
        write_json(store / rel, {"machine": cfg["machine"], "started": cfg["started"], "seq": old.get("seq", 0) + 1,
                                 "log": log, "items": items})
    return {"role": "cloud", "notes": len(log), "changes": len(items),
            "store": commit_push(store, [rel], "Notes from a cloud session")}


def after_change(T):
    """Cloud machines save after every note; the main computer syncs at the start of a session or when asked."""
    if T.config().get("role") != "cloud":
        return None
    try:
        with lock(T):
            return save_cloud(T)["store"]
    except (SyncError, OSError, subprocess.SubprocessError) as e:
        return f"NOT SAVED ONLINE: {e}"
