#!/usr/bin/env python3
"""Short-Form Studio v2 — what a Higgsfield plan costs, before anything is generated.

  hf_estimate.py plan.json --needs-quotes     # which (model, resolution, seconds) still need a live quote
  hf_estimate.py plan.json                    # itemised table, total, balance, and cheaper options if short
  hf_estimate.py plan.json --json             # the same, machine-readable (for the storyboard)

plan.json:
  {"balance": 43.16,                                   # from the Higgsfield balance tool
   "items": [{"kind": "broll",  "short": 1, "model": "seedance-2.5", "resolution": "480p", "seconds": 4, "count": 2},
             {"kind": "mograph","short": 1, "model": "seedance-2.5", "resolution": "480p", "seconds": 4, "count": 1},
             {"kind": "sfx",    "short": 1, "model": "mirelo-sfx", "seconds": 1, "count": 3}],
   "quotes": {"seedance-2.5|480p|4": 12, "mirelo-sfx||1": 0.25}}   # credits for ONE clip, from get_cost:true

How to get quotes: for each key --needs-quotes prints, call generate_video / generate_audio with that model,
resolution and duration plus `get_cost: true` (free, generates nothing) and put the credits in "quotes".
Quotes depend on model, resolution and length, not the prompt (spike T2), so one quote covers every clip like it.
A line without a quote is priced from hf_prices.json and the whole total is labelled an estimate.
"""
import argparse, json, sys
from copy import deepcopy
from pathlib import Path

PRICES = json.loads((Path(__file__).with_name("hf_prices.json")).read_text())
KIND_LABEL = {"broll": "B-roll", "mograph": "Motion graphics", "sfx": "Sound effects"}


def key(it) -> str:
    return f"{it['model']}|{it.get('resolution', '')}|{it.get('seconds', PRICES['models'].get(it['model'], {}).get('base_seconds', 0)):g}"


def list_price(it):
    m = PRICES["models"].get(it["model"])
    if not m:
        return None
    base = m["per_clip"].get(it.get("resolution", ""))
    if base is None:
        return None
    secs = max(float(it.get("seconds", m["base_seconds"])), m["min_seconds"])
    return round(base * secs / m["base_seconds"], 4)


def price(plan) -> dict:
    quotes = plan.get("quotes", {})
    lines, total, estimated, unknown = [], 0.0, [], []
    for it in plan["items"]:
        if not it.get("count"):
            continue
        k = key(it)
        unit, src = (quotes[k], "quote") if k in quotes else (list_price(it), "estimate")
        if unit is None:
            unknown.append(k)
            continue
        if src == "estimate":
            estimated.append(k)
        sub = round(unit * it["count"], 4)
        total += sub
        lines.append({**it, "unit": unit, "subtotal": sub, "source": src})
    bal = plan.get("balance")
    return {"lines": lines, "total": round(total, 2), "balance": bal,
            "after": None if bal is None else round(bal - total, 2),
            "fits": None if bal is None else total <= bal + 1e-9,
            "exact": not estimated and not unknown, "estimated_keys": sorted(set(estimated)),
            "unknown_keys": sorted(set(unknown))}


def alternatives(plan):
    """Cheaper versions of the plan: [(description, plan)]."""
    items = plan["items"]
    out = []
    if any(i["kind"] == "mograph" and i.get("count") for i in items):
        p = deepcopy(plan); p["items"] = [i for i in p["items"] if i["kind"] != "mograph"]
        out.append(("Make the motion graphics on this computer instead (free)", p))
    if any(i["kind"] == "sfx" and i.get("count") for i in items):
        p = deepcopy(plan); p["items"] = [i for i in p["items"] if i["kind"] != "sfx"]
        out.append(("Leave out the sound effects", p))
    order = PRICES["resolution_order"]
    vids = [i for i in items if i["kind"] in ("broll", "mograph") and i.get("resolution") in order]
    if vids:
        p = deepcopy(plan); changed = False
        for i in p["items"]:
            r = i.get("resolution")
            if i["kind"] in ("broll", "mograph") and r in order and order.index(r) > 0:
                lower = [x for x in order[:order.index(r)] if x in PRICES["models"].get(i["model"], {}).get("per_clip", {})]
                if lower:
                    i["resolution"] = lower[-1]; changed = True
        if changed:
            out.append(("Use a lower resolution for the generated clips", p))
    broll = [i for i in items if i["kind"] == "broll" and i.get("count")]
    if broll and plan.get("balance") is not None:
        n_total = sum(i["count"] for i in broll)
        bases = [("", plan)]
        if out:   # also: everything cheaper at once (only B-roll from Higgsfield, at its lowest resolution)
            cheapest = deepcopy(plan)
            cheapest["items"] = [i for i in cheapest["items"] if i["kind"] == "broll"]
            for i in cheapest["items"]:
                have = PRICES["models"].get(i["model"], {}).get("per_clip", {})
                i["resolution"] = next((r for r in order if r in have), i.get("resolution"))
            # name only what really changes from the plan
            what = []
            if any(i["kind"] == "mograph" and i.get("count") for i in items):
                what.append("graphics on this computer")
            if any(i["kind"] == "sfx" and i.get("count") for i in items):
                what.append("no sound effects")
            if any(a.get("resolution") != b.get("resolution") for a, b in
                   zip(cheapest["items"], [i for i in items if i["kind"] == "broll"])):
                what.append("lowest resolution")
            if what:
                bases.append((f" ({', '.join(what)})", cheapest))
        for note, base in bases:
            for n in range(n_total - 1, 0, -1):          # most B-roll that still fits
                p = deepcopy(base); left = n
                for i in p["items"]:
                    if i["kind"] == "broll":
                        i["count"] = min(i["count"], left); left -= i["count"]
                if price(p)["fits"]:
                    out.append((f"Fewer B-roll moments: {n} instead of {n_total}{note}", p))
                    break
    return out


def suggestions(plan):
    res = []
    for desc, p in alternatives(plan):
        r = price(p)
        res.append({"option": desc, "total": r["total"], "fits": r["fits"]})
    return sorted(res, key=lambda s: (not s["fits"], s["total"]))   # options that fit first, cheapest first


def fmt(n):
    return f"{n:g}"


def report(plan) -> dict:
    r = price(plan)
    if r["fits"] is False:
        r["suggestions"] = suggestions(plan)
    return r


def text(r) -> str:
    out = []
    for l in r["lines"]:
        m = PRICES["models"].get(l["model"], {}).get("label", l["model"])
        what = f"{KIND_LABEL.get(l['kind'], l['kind'])}{' (short ' + str(l['short']) + ')' if l.get('short') else ''}"
        res = f" {l['resolution']}" if l.get("resolution") else ""
        out.append(f"  {what}: {l['count']} × {m}{res}, {fmt(float(l.get('seconds', 0)))} s — "
                   f"{fmt(l['unit'])} each = {fmt(l['subtotal'])}{'' if l['source'] == 'quote' else ' (estimate)'}")
    label = "Total" if r["exact"] else "Estimated total"
    out.append(f"{label}: {fmt(r['total'])} credits")
    if r["balance"] is not None:
        out.append(f"Your balance: {fmt(r['balance'])} → {fmt(r['after'])} left after" if r["fits"] else
                   f"Your balance: {fmt(r['balance'])} — that's {fmt(-r['after'])} short")
    if not r["exact"]:
        out.append(f"This is an estimate from Higgsfield's prices on {PRICES['checked']}, not a live quote.")
    if r["unknown_keys"]:
        out.append(f"No price known for: {', '.join(r['unknown_keys'])} — get a quote first.")
    for s in r.get("suggestions", []):
        out.append(f"  Option: {s['option']} → {fmt(s['total'])} credits{' (fits)' if s['fits'] else ' (still short)'}")
    return "\n".join(out)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("plan")
    ap.add_argument("--needs-quotes", action="store_true")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    plan = json.loads(Path(a.plan).read_text())
    if a.needs_quotes:
        have = plan.get("quotes", {})
        todo = sorted({key(i) for i in plan["items"] if i.get("count")} - set(have))
        print(json.dumps([dict(zip(("model", "resolution", "seconds"), k.split("|"))) | {
            "key": k, "hf_id": PRICES["models"].get(k.split("|")[0], {}).get("hf_id")} for k in todo], indent=1))
        return
    r = report(plan)
    print(json.dumps(r, indent=1) if a.json else text(r))


if __name__ == "__main__":
    sys.exit(main())
