#!/usr/bin/env python3
"""Short-Form Studio: short clip spec -> 10_WORK/motion/editorial.json for editorial_light.py.

  editorial_light_spec.py <clip project> <spec.json> [--icons <folder of PNGs>]

spec.json: {"face_y": 0.446, "head_y": 690, "icons": "<folder>", "lines": [ ... ]}
  face_y = the eyes as a fraction of frame height; head_y = top of the hair in px (look at a frame).
"lines" holds every spoken word once, in order, as one of:
  "text"                       a caption, placed automatically (above the head / beside it / chest).
                               *words* = accent colour; "! LINE ONE | LINE TWO" = key phrase that glides in
  ["h", "words"]               spoken but not captioned (stutters, fillers)
  ["p", ["line", "=key", "%WORD"], until]   big words: "=" accent italic behind the speaker,
                               "%" difference blend behind the speaker (one per short)
  ["g", {graphic}, until]      a graphic; the lines after it are still captioned. Types:
        {"type":"glass","title":"..","rows":[["the *ideal* life","spoken phrase","big"]]}
        {"type":"bubbles","rows":[["..","spoken phrase"]]}
        {"type":"stack","items":[["TITLE","spoken phrase","icon name"],["Item","spoken phrase"]],"hero":3}  (split screen)
  until = a phrase said later, "+seconds", or "end"
Icons are NOT shipped: use the client's own licensed PNGs.
"""
import json,re,sys
from pathlib import Path
N=lambda x:re.sub(r"[^a-z0-9]","",x.lower().replace("’","'"))
def build(proj,segs,face=0.446,head=690,icons=None):
  EM=str(Path(icons or 'icons').expanduser().resolve())+'/'
  D=json.load(open(proj+'/10_WORK/words_cut.json')); W=D['words'] if isinstance(D,dict) else D
  def find(ph,a):
    t=[N(x) for x in ph.split()]
    for i in range(a,len(W)-len(t)+1):
      if [N(W[i+j]['word']) for j in range(len(t))]==t: return i
    raise SystemExit(f'phrase not found after word {a}: {ph}')
  k=0; caps=[]; beats=[]
  def toks(s): return [t for t in re.sub(r'[*!|]',' ',s).split() if N(t)]
  def eat(s):
    nonlocal k; i0=k
    for t in toks(s):
      if k>=len(W) or N(t)!=N(W[k]['word']): raise SystemExit(f'word {k}: wrote {t!r}, he says {W[k]["word"] if k<len(W) else None!r} (in {s!r})')
      k+=1
    return i0
  T=lambda i:round(W[i]['start'],3) if i<len(W) else W[-1]['end']+.3
  for s in segs:
    if isinstance(s,str): i=eat(s); caps.append({'t':s,'i':i,'n':k})
    elif s[0]=='h':                       # spoken but not captioned (stutters, filler words)
      i=eat(s[1]); caps.append({'t':s[1],'i':i,'n':k,'hide':True,'filler':True})
    elif s[0]=='p':
      L=[]; i0=k
      for ln in s[1]:
        key=ln[0] if ln[0] in '=%' else ''; txt=ln.lstrip('=%'); it=[]
        for t in txt.split(): 
          j=k
          if N(t): eat(t)
          it.append({'text':t.rstrip(',') ,'at':T(j)})
        o={'items':it,'size':360 if key else 120}
        if key=='=': o.update(cls='serif acc2',key=1,behind=True)
        if key=='%': o.update(key=1,behind=True,diff=True,sy=1.35,size=300)
        L.append(o)
      caps.append({'t':' '.join(x.lstrip('=%') for x in s[1]),'i':i0,'n':k,'hide':True})
      u=s[2] if len(s)>2 else '+0.8'
      e=W[k-1]['end']+float(u[1:]) if u[0]=='+' else T(find(u,k)) if u!='end' else W[-1]['end']+.3
      beats.append({'type':'poster','start':T(i0),'e':e,'end':'end' if u=='end' else None,'lines':L,**(s[3] if len(s)>3 else {})})
    else:
      g=dict(s[1]); a=T(k); u=s[2]
      for key in('rows','items'):
        if key in g:
          c=k;o=[]
          for x in g[key]:
            j=find(x[1],c); c=j; o.append([x[0],T(j)]+[EM+y+'.png' if key=='items' else y for y in x[2:]])
          g[key]=o
      if g.pop('late',0): a=g.get('rows',g.get('items'))[0][1]
      e=W[-1]['end']+.3 if u=='end' else a+float(u[1:]) if u[0]=='+' else T(find(u,k))
      beats.append({**g,'start':a,'e':e,'end':'end' if u=='end' else None})
  if k!=len(W): raise SystemExit(f'stopped at word {k}: {" ".join(w["word"] for w in W[k:k+6])}')
  split=lambda b:b['type']=='stack'
  for b,n in zip(beats,beats[1:]+[None]):
    if n: b['e']=min(b['e'],n['start']-(.28 if split(n) and not split(b) else 0))
    if b.get('end')!='end': b['end']=f"+{b['e']-b['start']:.3f}"
  full=[(b['start']-.05,b['e']) for b in beats if not split(b)]
  spl=[(b['start']-.3,b['e']) for b in beats if split(b)]
  pos=0; out=[]; fresh=True
  for c,n in zip(caps,caps[1:]+[None]):
    a=T(c['i']); e=T(n['i']) if n else 99
    if c.get('hide'): out.append({'t':c['t'],'hide':True}); fresh=fresh or not c.get('filler'); continue
    em=c['t'].startswith('!'); hit=any(a<y-.06 and min(e,W[c['n']-1]['end']+.35)>x+.06 for x,y in full); ins=any(a<y and e>x for x,y in spl)
    if fresh: pos+=1
    fresh=W[c['n']-1]['word'][-1] in '.?!'
    if hit: o={'t':c['t'],'y':1180,'size':100} if em else c['t']
    elif ins and a>min(x for x,y in spl if a<y and e>x): o=c['t']
    else:
      m=pos%3
      if em: o={'t':c['t'],'y':470,'size':124}
      elif m==0: o={'t':c['t'],'y':1160,'size':80}
      elif m==1: o={'t':c['t'],'y':470,'size':96}
      else: o={'t':c['t'],'y':560,'size':92,'x':84,'align':'left'}
    out.append(o)
  for b in beats: b.pop('e')
  json.dump({'face_y':face,'head_y':head,'caption_lines':out,'beats':beats},open(proj+'/10_WORK/motion/editorial.json','w'),indent=1,ensure_ascii=False)


def main():
  import argparse
  ap=argparse.ArgumentParser(description=__doc__,formatter_class=argparse.RawDescriptionHelpFormatter)
  ap.add_argument('project'); ap.add_argument('spec',type=Path); ap.add_argument('--icons')
  a=ap.parse_args(); s=json.loads(a.spec.read_text()); p=Path(a.project).resolve()
  (p/'10_WORK'/'motion').mkdir(parents=True,exist_ok=True)
  build(str(p),s['lines'],s.get('face_y',.446),s.get('head_y',690),a.icons or s.get('icons'))
  print(json.dumps({'spec':str(p/'10_WORK'/'motion'/'editorial.json')}))

if __name__=='__main__': main()
