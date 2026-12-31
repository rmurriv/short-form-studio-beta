#!/usr/bin/env python3
"""Short-Form Studio v3 — tracked tags: labels pinned to the thing being talked about as the camera moves
(a price on each painting, a name on each product), timed on the short's own words (10_WORK/words_cut.json).

  tags.py <clip project> <tags.json> [--look glass|bare] [--client "<client>"] [--out anim.html]

Owner rule (Dec 5, 2026): when the camera shows the thing being talked about, pin the graphic to it, rather than a
big text box. Track the points first with motion/track.py (10_WORK/motion/tracks.json).

tags.json is a list of tags, or {"tags": [...], "total": {...}}:
  {"tag": "$750K",            # the text; an amount ($750K, $2.5M, 1,200 sq ft) can count up from zero
   "at": "<phrase>" | s,      # pops on 0.15 s before this phrase is spoken
   "until": "<phrase>" | s | "+N",  # leaves then ("+N" = N seconds after the "at" phrase is spoken)
   "track": "t1",             # a track name from tracks.json: the point the pointer touches
   "lead": 120,               # px between the tag and the point (default 120)
   "count_up": true}          # count from zero as it pops on (amounts only; default true for amounts)
  "total" (optional) — a running total at the top that each tag flies into as it leaves:
  {"label": "This wall", "at": "<phrase>" | s (default: with the first tag), "until": "end" | "<phrase>" | "+N",
   "y": 200, "final": {"value": "$4M", "label": "Just under", "at": "<phrase>"}}   # final: the number said aloud

Looks (--look, else the client's style kit "tag_look", else glass): glass = tinted fill, bright rim and sheen
(no backdrop blur: frames render on a transparent layer); bare = no shape, white text with a soft shadow.
--client takes the accent colour and font from the client's graphics style kit (taste.py style-save).
A tag whose shot starts between its lead-in and its word pops on with the shot (a cut just before the word).
Layout: a tag sits above its point (below it when the point is under the captions), stays 40 px inside the frame
and out of the caption band (the caption preset's height, about 56%), and its pointer line follows the point.
A tag whose window isn't covered by its track is refused; tracking lost inside the window is reported.
Writes the page (default 10_WORK/motion/anim.html, pointed to by stages.mograph.html), tags.json beside it,
and events.json (every tag on, each fly into the total, total in/final/out) for ui_sounds.py place.
Check with render_frames.py preview / draft and speakers.py check-graphics, as cloud_route.md says.
"""
import argparse, html, json, re, subprocess, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from cards import time_of, saved_style   # noqa: E402  (same phrase matching and style kit as cards)

W_, H_ = 1080, 1920
MARGIN = 40
TAG_LEAD = 0.15          # a tag pops on this long before its word
LAND = 0.5               # seconds a tag takes to fly into the total
EXIT = 0.4               # total box animates out over this long
TAG_PX = 96              # number size in a tag
TAG_H = TAG_PX + 16 + 18 + 3          # padding + rim
CAPTION_HALF = 150       # captions take about this far above and below their centre line
DEFAULT_LEAD = 120
MIN_TAG_S = 1.0          # a tag shorter than this can't be read; the total box follows the 3 s card rule
MIN_TOTAL_S = 3.0
_AMOUNT = re.compile(r"^(\D*?)(\d[\d,]*(?:\.\d+)?)(?:\s*([KMB])\b)?(.*)$", re.I)
_MULT = {"": 1, "K": 1e3, "M": 1e6, "B": 1e9}


def parse_amount(text):
    """'$750K' -> {prefix '$', value 750000, money True, ...}; None if the text isn't an amount."""
    m = _AMOUNT.match(text.strip())
    if not m:
        return None
    pre, num, unit, suf = m.group(1), m.group(2), (m.group(3) or "").upper(), m.group(4)
    dec = len(num.split(".")[1]) if "." in num else 0
    return {"prefix": pre, "value": float(num.replace(",", "")) * _MULT[unit], "unit": unit, "suffix": suf,
            "dec": dec, "money": "$" in pre and not suf.strip()}


def normalise(spec):
    return (spec, None) if isinstance(spec, list) else (spec.get("tags", []), spec.get("total"))


def _until(words, ref, said, start, end_of_short):
    if ref == "end":
        return end_of_short
    if isinstance(ref, str) and ref.startswith("+"):
        return min(said + float(ref[1:]), end_of_short)
    return min(time_of(words, ref, start), end_of_short)


def timing(words, spec, end_of_short):
    """Seconds on the short's timeline: each tag's on / leave, and the total's in / final / out."""
    tags, total = normalise(spec)
    out = []
    for g in tags:
        said = time_of(words, g["at"])
        on = max(0.0, said - TAG_LEAD) if not isinstance(g["at"], (int, float)) else float(g["at"])
        out.append({"on": on, "said": said, "leave": _until(words, g["until"], said, on, end_of_short)})
    tot = None
    if total:
        tin = (max(0.0, time_of(words, total["at"]) - TAG_LEAD) if "at" in total
               else max(0.0, out[0]["on"] - 0.07) if out else 0.0)
        said = time_of(words, total["at"]) if "at" in total else tin
        tot = {"in": tin, "out": _until(words, total.get("until", "end"), said, tin, end_of_short), "final": None}
        if total.get("final"):
            tot["final"] = max(0.0, time_of(words, total["final"]["at"], tin) - TAG_LEAD)
    return out, tot


def caption_band(proj=None, y_percent=56.0):
    """(top, bottom) px of the band the captions use."""
    try:
        m = json.loads((proj / "manifest.json").read_text())
        pre = json.loads(Path(m["stages"]["captions"]["preset"]).read_text())
        y_percent = float(pre.get("layout", {}).get("y_percent_from_top", y_percent))
    except Exception:
        pass
    c = H_ * y_percent / 100
    return c - CAPTION_HALF, c + CAPTION_HALF


def tag_width(text, px=TAG_PX):
    return int(len(text) * 0.62 * px + 60)


def place(cx, cy, lead, w, side, band, h=TAG_H):
    """Top-left of a w x h tag pinned to point (cx, cy): above it (side 'above') or below, kept MARGIN inside the
    frame and out of the caption band."""
    bx = min(max(cx - 34, MARGIN), W_ - MARGIN - w)
    if side == "above":
        by = cy - lead - h
        if by + h > band[0] and by < band[1]:
            by = band[0] - h                         # lift it clear of the captions (the pointer gets longer)
    else:
        by = cy + lead
        if by < band[1] and by + h > band[0]:
            by = band[1]
    by = min(max(by, MARGIN), H_ - MARGIN - h)
    return round(bx, 1), round(by, 1)


def layout(tag, win, track, band, until_t):
    """Keyframes [[t, box_x, box_y, point_x, point_y]] over the tag's time on screen, plus problems found."""
    pts = track["points"]
    t0, t1 = win["on"], until_t
    issues = []
    if pts[0][0] > t0 + 0.05 or pts[-1][0] < t1 - 0.05:
        issues.append(f"track {tag['track']!r} covers {pts[0][0]:.2f}-{pts[-1][0]:.2f} s but the tag is on "
                      f"{t0:.2f}-{t1:.2f} s: re-run track.py with a range covering it (or move the tag)")
    for a, b in track.get("lost", []):
        if a <= t1 and b >= t0:
            issues.append(f"track {tag['track']!r} lost tracking at {a:.2f}-{b:.2f} s while the tag is on")
    inside = [p for p in pts if t0 - 0.1 <= p[0] <= t1 + 0.1] or [min(pts, key=lambda p: abs(p[0] - t0))]
    ys = sorted(p[2] for p in inside)
    side = "below" if ys[len(ys) // 2] > (band[0] + band[1]) / 2 else "above"
    w, lead = tag_width(tag["tag"]), tag.get("lead", DEFAULT_LEAD)
    kf = [[p[0], *place(p[1], p[2], lead, w, side, band), p[1], p[2]] for p in inside]
    return kf, side, issues


def end_of(words, video=None):
    end = float(words[-1]["end"]) + 0.3
    if video and Path(video).exists():
        try:
            d = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of",
                                      "csv=p=0", str(video)], capture_output=True, text=True).stdout.strip())
            end = min(end, d)
        except (ValueError, OSError):
            pass
    return end


def events(spec, wins, tot):
    """Every moment something animates, for ui_sounds.py: kinds card_in / line_in / card_out."""
    tags, total = normalise(spec)
    ev = []
    if tot:
        ev.append({"kind": "card_in", "t": round(tot["in"], 3), "what": "total"})
        if tot["final"] is not None:
            ev.append({"kind": "line_in", "t": round(tot["final"], 3), "what": "total final"})
        ev.append({"kind": "card_out", "t": round(tot["out"] - EXIT, 3), "what": "total"})
    for k, (g, w) in enumerate(zip(tags, wins), 1):
        ev.append({"kind": "line_in", "t": round(w["on"], 3), "what": "tag", "tag": k})
        leave = w["leave"] + LAND * 0.45 if tot else w["leave"] - EXIT     # mid-flight into the total, or fading
        ev.append({"kind": "card_out", "t": round(leave, 3), "what": "tag", "tag": k})
    return sorted(ev, key=lambda e: e["t"])


CSS = r"""
:root{ --accent:#8E1F31; --font:"HelveticaNeue-Black","Helvetica Neue","Arial Black",Helvetica,Arial,sans-serif; }
*{box-sizing:border-box;margin:0;padding:0}
html,body{width:1080px;height:1920px;overflow:hidden;background:transparent}
body{font-family:var(--font);font-weight:900;-webkit-font-smoothing:antialiased;position:relative;color:#fff}
#bg{position:absolute;inset:0;width:1080px;height:1920px;object-fit:cover;display:none}
.abs{position:absolute;left:0;top:0;will-change:transform,opacity}
.eyebrow{font-family:"Helvetica Neue",Helvetica,Arial,sans-serif;font-weight:700;font-size:24px;letter-spacing:.22em;text-transform:uppercase;opacity:.92}
.num{font-weight:900;letter-spacing:-.035em;line-height:1;font-variant-numeric:tabular-nums;white-space:nowrap}
.glass .chip{background:
   linear-gradient(160deg,rgba(255,255,255,.34) 0%,rgba(255,255,255,.10) 38%,rgba(255,255,255,0) 60%,rgba(255,255,255,.10) 100%),
   rgba(14,14,20,.58);
 border:1.5px solid rgba(255,255,255,.55);
 box-shadow:inset 0 1.5px 0 rgba(255,255,255,.85),inset 0 -14px 28px rgba(255,255,255,.07),
            0 24px 60px -14px rgba(0,0,0,.55),0 2px 6px rgba(0,0,0,.18);}
.glass .num{text-shadow:0 2px 10px rgba(0,0,0,.25)}
.bare .chip{background:none;border:none;box-shadow:none}
.bare .num,.bare .eyebrow{text-shadow:0 0 2px rgba(0,0,0,.55),0 3px 10px rgba(0,0,0,.55),0 10px 40px rgba(0,0,0,.45)}
.bare .line,.bare .dotp{box-shadow:0 0 0 1.5px rgba(0,0,0,.25),0 2px 10px rgba(0,0,0,.5)}
.tag{padding:16px 30px 18px;border-radius:28px;display:none;flex-direction:column;gap:6px;transform-origin:0 100%}
.tag .num{font-size:__TAGPX__px}
.line{width:3px;background:#fff;border-radius:2px;transform-origin:50% 0}
.dotp{width:18px;height:18px;border-radius:50%;background:#fff}
.dotp::after{content:"";position:absolute;inset:-10px;border-radius:50%;border:3px solid rgba(255,255,255,.8);opacity:var(--ring,0);transform:scale(var(--rs,1))}
#ctr{padding:18px 38px 22px;border-radius:999px;display:none;align-items:center;gap:22px;transform-origin:50% 0}
#ctr .num{font-size:78px}
#ctr .eyebrow{font-size:27px;line-height:1.2;text-align:right;width:170px}
.acc{background:var(--accent);border-radius:10px;padding:0 14px 4px}
"""

JS = r"""
function bez(x1,y1,x2,y2){const cx=3*x1,bx=3*(x2-x1)-cx,ax=1-cx-bx,cy=3*y1,by=3*(y2-y1)-cy,ay=1-cy-by;
 const sx=t=>((ax*t+bx)*t+cx)*t,sy=t=>((ay*t+by)*t+cy)*t,dx=t=>(3*ax*t+2*bx)*t+cx;
 return x=>{if(x<=0)return 0;if(x>=1)return 1;let t=x;for(let i=0;i<8;i++){const d=dx(t);if(Math.abs(d)<1e-6)break;t-=(sx(t)-x)/d;}return sy(Math.min(1,Math.max(0,t)));};}
const EASE=bez(.6,0,.4,1), OUT=bez(.16,1,.3,1), BACK=t=>{const c=1.70158*1.2;return t<=0?0:t>=1?1:1+(c+1)*Math.pow(t-1,3)+c*Math.pow(t-1,2);};
const C=x=>Math.min(1,Math.max(0,x)), P=(t,a,b,f=EASE)=>f(C((t-a)/(b-a))), L=(a,b,p)=>a+(b-a)*p;
const $=id=>document.getElementById(id);
function at(kf,t){ if(t<=kf[0][0])return kf[0].slice(1); for(let i=1;i<kf.length;i++){ if(t<=kf[i][0]){
   const p=(t-kf[i-1][0])/(kf[i][0]-kf[i-1][0]); return kf[i].slice(1).map((v,j)=>L(kf[i-1][j+1],v,p)); } }
   return kf[kf.length-1].slice(1); }
function money(v,dec){ if(v<500) return '$0'; if(v<1e6) return '$'+Math.round(v/1000)+'K';
   if(v<1e9){ let s=(v/1e6).toFixed(dec); s=s.replace(/\.?0+$/,''); return '$'+s+'M'; }
   let s=(v/1e9).toFixed(dec); s=s.replace(/\.?0+$/,''); return '$'+s+'B'; }
function show(a,v){ if(a.money) return money(v,2);
   const n=v/({'':1,K:1e3,M:1e6,B:1e9}[a.unit]);
   return a.prefix+n.toLocaleString('en-US',{minimumFractionDigits:a.dec,maximumFractionDigits:a.dec})+a.unit+a.suffix; }
const D=__DATA__;
const MARGIN=__MARGIN__, LAND=__LAND__, EXIT=__EXIT__;
function setTime(t){
  const T=D.total; let CTR=null;
  if(T){
    const ctr=$('ctr'), cw=ctr.offsetWidth; CTR={x:540,y:T.y};
    const ci=P(t,T.in,T.in+.55,OUT), co=P(t,T.out-EXIT,T.out);
    ctr.style.display=(t<T.in-.01||t>T.out+.01)?'none':'flex';
    let total=0,bump=0;
    for(const g of D.tags){ const land=g.leave+LAND, p=P(t,land-.15,land+.45,OUT); total=L(total,total+g.amount.value,p);
       bump=Math.max(bump,Math.sin(Math.PI*C((t-land+.12)/.35))); }
    let val=T.amount.money?money(total,total>=1e6?3:0):show(T.amount,total), lab=T.label, fb=0, fin=0;
    if(T.final){ fin=P(t,T.final.at,T.final.at+.5,OUT);
      if(fin>0){ val=fin<1?(T.amount.money?money(L(total,T.final.amount.value,fin),2):show(T.amount,L(total,T.final.amount.value,fin))):T.final.value; }
      if(fin>0.02) lab=T.final.label;
      fb=Math.sin(Math.PI*C((t-T.final.at-.05)/.45)); }
    $('ctrv').textContent=val; $('ctrl').innerHTML=lab;
    $('ctrv').classList.toggle('acc',fin>0.5);
    const sc=L(.85,1,ci)*(1+.06*bump+.12*fb)-co*.1;
    ctr.style.opacity=(ci*(1-co)).toFixed(3);
    ctr.style.transform=`translate(${CTR.x-cw/2}px,${CTR.y+L(-40,0,ci)-co*30}px) scale(${sc})`;
    ctr.style.filter=`blur(${((1-ci)*8+co*6).toFixed(2)}px)`;
  }
  D.tags.forEach((g,k)=>{
    const el=$('t'+k), v=$('t'+k+'v'), ln=$('t'+k+'l'), d=$('t'+k+'d');
    const fly=!!T, end=fly?g.leave+LAND:g.leave;
    const vis=t>=g.on-0.01&&t<=end+0.01;
    for(const e of [el,ln,d]) e.style.display=vis?(e===el?'flex':'block'):'none';
    if(!vis) return;
    const pin=P(t,g.on,g.on+.5,BACK), cnt=g.count?P(t,g.on+.05,g.on+.6,OUT):1;
    v.textContent=g.amount&&g.count?show(g.amount,g.amount.value*cnt):g.text;
    const w=el.offsetWidth, h=el.offsetHeight;
    let [bx,by,cx,cy]=at(g.kf,Math.min(t,g.leave));
    bx=Math.min(Math.max(bx,MARGIN),1080-MARGIN-w);
    let tx=bx, ty=by, s=L(.6,1,pin), op=C(pin*1.6);
    if(fly){ const fl=P(t,g.leave,g.leave+LAND,EASE);
      tx=L(bx,CTR.x-w/2,fl); ty=L(by,CTR.y+10,fl); s=L(s,.45,fl); op*=1-P(t,g.leave+LAND*.55,g.leave+LAND); }
    else op*=1-P(t,g.leave-EXIT,g.leave);
    el.style.opacity=op.toFixed(3);
    el.style.transform=`translate(${tx}px,${ty}px) scale(${s})`;
    // pointer: from the tag's edge to the tracked point, with a pulsing dot on it
    const lp=P(t,g.on+.1,g.on+.45,OUT)*(fly?1-P(t,g.leave,g.leave+.15):1-P(t,g.leave-EXIT,g.leave));
    const ox=Math.min(Math.max(cx,bx+20),bx+w-20), oy=g.side==='above'?by+h:by;
    const dx=cx-ox, dy=cy-oy, len=Math.max(0,Math.hypot(dx,dy)-4), ang=Math.atan2(dy,dx)-Math.PI/2;
    ln.style.height=len+'px';
    ln.style.transform=`translate(${ox-1.5}px,${oy}px) rotate(${ang}rad) scaleY(${lp})`; ln.style.opacity=lp;
    d.style.transform=`translate(${cx-9}px,${cy-9}px)`; d.style.opacity=lp;
    const r=C((t-g.on-.4)/.7); d.style.setProperty('--ring',(1-r)*(r>0)); d.style.setProperty('--rs',L(.6,1.8,r));
  });
}
window.setTime=setTime; setTime(0);
"""


def build(words, spec, tracks, band, end_of_short, look="glass", theme=None):
    """-> (page html, data dict, problems list)."""
    tags, total = normalise(spec)
    wins, tot = timing(words, spec, end_of_short)
    problems, data = [], {"tags": [], "total": None}
    for k, (g, w) in enumerate(zip(tags, wins), 1):
        if g["track"] not in tracks:
            problems.append(f"tag {k}: no track named {g['track']!r} in tracks.json (run track.py)"); continue
        if w["leave"] - w["on"] < MIN_TAG_S:
            problems.append(f"tag {k} ({g['tag']}) is on for {w['leave'] - w['on']:.2f} s: at least {MIN_TAG_S:g} s")
        first = tracks[g["track"]]["points"][0][0]
        if w["on"] < first <= w["said"]:
            w["on"] = first                          # the shot starts after the lead-in: pop on with the shot
        kf, side, issues = layout(g, w, tracks[g["track"]], band, w["leave"])
        problems += [f"tag {k} ({g['tag']}): {i}" for i in issues]
        amt = parse_amount(g["tag"])
        if total and not amt:
            problems.append(f"tag {k} ({g['tag']}) isn't an amount, so it can't add to the total")
        data["tags"].append({"text": g["tag"], "amount": amt, "count": bool(amt) and g.get("count_up", True),
                             "on": round(w["on"], 3), "leave": round(w["leave"], 3), "side": side, "kf": kf})
    if total:
        if tot["out"] - tot["in"] < MIN_TOTAL_S:
            problems.append(f"the total is on for {tot['out'] - tot['in']:.2f} s: at least {MIN_TOTAL_S:g} s")
        amt = next((t["amount"] for t in data["tags"] if t["amount"]), None) or parse_amount("$0")
        fin = total.get("final")
        data["total"] = {"in": round(tot["in"], 3), "out": round(tot["out"], 3), "y": total.get("y", 200),
                         "label": html.escape(total.get("label", "Total")).replace(" ", "<br>", 1),
                         "amount": amt, "final": None}
        if fin:
            data["total"]["final"] = {"at": round(tot["final"], 3), "value": fin["value"],
                                      "amount": parse_amount(fin["value"]),
                                      "label": html.escape(fin.get("label", "")).replace(" ", "<br>", 1)}
    body = ""
    if total:
        body += '<div class="abs chip" id="ctr"><div class="eyebrow" id="ctrl"></div><div class="num" id="ctrv">$0</div></div>\n'
    for k in range(len(data["tags"])):
        body += (f'<div class="abs line" id="t{k}l"></div><div class="abs dotp" id="t{k}d"></div>'
                 f'<div class="abs chip tag" id="t{k}"><div class="num" id="t{k}v"></div></div>\n')
    css = CSS.replace("__TAGPX__", str(TAG_PX))
    for var, val in (theme or {}).items():
        if var in ("--accent", "--font"):
            css = re.sub(rf"({re.escape(var)}\s*:\s*)[^;]+;", lambda m: m.group(1) + val + ";", css, count=1)
    js = (JS.replace("__DATA__", json.dumps(data)).replace("__MARGIN__", str(MARGIN))
          .replace("__LAND__", str(LAND)).replace("__EXIT__", str(EXIT)))
    page = (f'<!DOCTYPE html><html><head><meta charset="utf-8"><style>{css}</style></head>\n'
            f'<body class="{look}"><img id="bg" src="">\n{body}<script>{js}</script></body></html>\n')
    return page, data, problems, wins, tot


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("project", type=Path)
    ap.add_argument("tags", type=Path)
    ap.add_argument("--look", choices=("glass", "bare"))
    ap.add_argument("--client", help="use this client's graphics style kit (accent, font, tag_look)")
    ap.add_argument("--out", type=Path, help="default 10_WORK/motion/anim.html")
    a = ap.parse_args(argv)
    proj = a.project.resolve()
    style = saved_style(a.client) if a.client else {}
    look = a.look or style.get("tag_look") or "glass"
    words = json.loads((proj / "10_WORK" / "words_cut.json").read_text())["words"]
    spec = json.loads(a.tags.read_text())
    tp = proj / "10_WORK" / "motion" / "tracks.json"
    if not tp.exists():
        print(json.dumps({"error": "no 10_WORK/motion/tracks.json: run motion/track.py first"})); return 2
    td = json.loads(tp.read_text())
    try:
        page, data, problems, wins, tot = build(words, spec, td.get("tracks", {}), caption_band(proj),
                                                end_of(words, td.get("video")), look, style.get("theme"))
    except ValueError as e:
        print(json.dumps({"error": str(e)})); return 2
    refuse = [p for p in problems if "lost tracking" not in p]
    if refuse:
        print(json.dumps({"error": "fix these first", "problems": problems}, indent=1)); return 2
    out = (a.out or proj / "10_WORK" / "motion" / "anim.html").resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(page)
    (out.parent / "tags.json").write_text(json.dumps(spec, indent=1))
    (out.parent / "events.json").write_text(json.dumps({"events": events(spec, wins, tot)}, indent=1))
    mp = proj / "manifest.json"
    if mp.exists():
        m = json.loads(mp.read_text())
        m.setdefault("stages", {})["mograph"] = {"html": str(out)}
        mp.write_text(json.dumps(m, indent=2))
    print(json.dumps({"html": str(out), "look": look,
                      "tags": [[t["text"], t["on"], t["leave"], t["side"]] for t in data["tags"]],
                      **({"total": [data["total"]["in"], data["total"]["out"]]} if data["total"] else {}),
                      **({"warnings": problems} if problems else {})}, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
