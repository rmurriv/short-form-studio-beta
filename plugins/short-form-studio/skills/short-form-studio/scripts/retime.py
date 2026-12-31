#!/usr/bin/env python3
"""retime.py <project> <cut.mp4> (Apple Silicon only: uses mlx-whisper): put every word of 10_WORK/words_cut.json on its real sound in the cut video.
Median of 4 Whisper passes at different speeds, then start moved past silence, then words that swallowed a pause."""
import sys,json,re,subprocess,difflib,numpy as np,librosa,mlx_whisper,tempfile,os
if len(sys.argv)!=3 or sys.argv[1] in('-h','--help'): sys.exit(__doc__)
P,V=sys.argv[1:3]; wf=P+'/10_WORK/words_cut.json'; D=json.load(open(wf)); W=D['words'] if isinstance(D,dict) else D
REPO='mlx-community/whisper-large-v3-turbo'; N=lambda x:re.sub(r'[^a-z0-9]','',x.lower()); tmp=tempfile.mkdtemp(); runs=[]; texts=[]
for k in (1.0,.75,.6,.5):
  f=f'{tmp}/{k}.wav'; subprocess.run(['ffmpeg','-v','error','-y','-i',V,'-vn','-ac','1','-ar','16000','-af',f'atempo={k}',f],check=True)
  r=mlx_whisper.transcribe(f,path_or_hf_repo=REPO,word_timestamps=True,language='en',condition_on_previous_text=False)
  ws=[w for s in r['segments'] for w in s['words']]; texts.append(ws); m={}
  for a,b,n in difflib.SequenceMatcher(None,[N(w['word']) for w in W],[N(w['word']) for w in ws],autojunk=False).get_matching_blocks():
    for j in range(n): m[a+j]=ws[b+j]['start']*k
  runs.append(m)
print('NOT HEARD in normal-speed pass:',[(i,w['word']) for i,w in enumerate(W) if i not in runs[0]])
miss=[N(w['word']) for w in texts[0]]; print('HEARD:',' '.join(w['word'].strip() for w in texts[0]))
y,sr=librosa.load(f'{tmp}/1.0.wav',sr=16000); db=20*np.log10(librosa.feature.rms(y=y,frame_length=320,hop_length=80)[0]+1e-7); pk=np.percentile(db,95)
base=[]
for i,w in enumerate(W):
  c=[m[i] for m in runs if i in m]; c=[x for x in c if abs(x-w['start'])<.45]+[w['start']]; s=float(np.median(c)); base.append(max(s,w['start']-.06))
for i in range(1,len(W)): base[i]=max(base[i],base[i-1]+.03)
VOW=re.compile(r'^(ex|ac|ob|ap|op|at|ed|oc|ec|ag|ad|up)'); out=[];prev=-1
for i,w in enumerate(W):
  s=base[i]; nx=base[i+1] if i+1<len(W) else w['end']; n=s; thr=pk-25
  lo,hi=max(0,int((s-.03)*200)),int(min(s+.45,max(nx-.05,s+.05))*200); q=[k for k in range(lo,hi) if db[k]<thr]
  g=[]
  for k in q:
    if g and k==g[-1][1]+1: g[-1][1]=k
    else: g.append([k,k])
  for a,b in g:
    if b-a>=4 and a/200<=n+.06 and not (VOW.match(N(w['word'])) and a/200>s+.02): n=max(n,(b+1)/200)
  # swallowed pause
  a,b=int(n*200)+8,int(nx*200)-6; k=a
  while k<b and not VOW.match(N(w['word'])):
    if db[k]<pk-27:
      j=k
      while j<b and db[j]<pk-27: j+=1
      if j-k>=12 and j<b:
        t=j/200; seg=y[int((t-.04)*sr):int((t+1.3)*sr)]
        r=mlx_whisper.transcribe(np.concatenate([np.zeros(8000),seg,np.zeros(8000)]).astype(np.float32),path_or_hf_repo=REPO,language='en')['text']
        pre=mlx_whisper.transcribe(np.concatenate([np.zeros(8000),y[int(max(0,n-1.2)*sr):int(k/200*sr)],np.zeros(8000)]).astype(np.float32),path_or_hf_repo=REPO,language='en')['text']
        if N(w['word']) in [N(x) for x in r.split()[:2]] and N(w['word']) not in [N(x) for x in pre.split()[-1:]]:
          print(f'  swallowed pause: {i} {w["word"]} {n:.2f} -> {t:.2f}'); n=t
      k=j
    k+=1
  n=max(n,prev+.03); prev=n; out.append(round(n,3))
big=[(i,w['word'],w['start'],o) for i,(w,o) in enumerate(zip(W,out)) if abs(w['start']-o)>.15]; print('moved >0.15s:',big)
for w,o in zip(W,out): w['start']=o
for a,b in zip(W,W[1:]): a['end']=round(min(max(a['end'],a['start']+.05),b['start']),3)
W[-1]['end']=max(W[-1]['end'],W[-1]['start']+.15)
json.dump(D,open(wf,'w'),indent=1)
