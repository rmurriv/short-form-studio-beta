"""Optional brand overlays: source-based opening headline, logo, and ending CTA."""
from pathlib import Path
import json,subprocess
from _util import run as ff,resolve_path,ffprobe_duration
VERSION='1.0.0'
def stamp(t):
 c=round(t*100);return f'{c//360000}:{c//6000%60:02d}:{c//100%60:02d}.{c%100:02d}'
def safe(text):
 return str(text).replace('\\','').replace('{','').replace('}','').replace('\n',r'\N')
def run(work_dir,config,inputs,inputs_meta,project,manifest,out_path):
 prior=inputs[list(inputs)[-1]];duration=ffprobe_duration(prior)
 probe=json.loads(subprocess.check_output(['ffprobe','-v','error','-select_streams','v:0','-show_entries','stream=width,height','-of','json',prior]))['streams'][0]
 w,h=probe['width'],probe['height'];scale=w/1080
 ass=out_path.with_suffix('.ass')
 header='''[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 2
[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Headline,Helvetica Neue,66,&H00FFFFFF,&H00FFFFFF,&H20000000,&H20000000,-1,0,0,0,100,100,-3,0,3,20,0,5,60,220,0,1
Style: CTA,Helvetica Neue,47,&H00FFFFFF,&H00FFFFFF,&H20000000,&H20000000,-1,0,0,0,100,100,-2,0,3,16,0,5,60,220,0,1
[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
'''
 events=[]
 for style,text,start,end in [('Headline',config.get('headline'),0,min(duration,float(config.get('headline_seconds',3.2)))),('CTA',config.get('cta'),max(0,duration-float(config.get('cta_seconds',3.0))),duration)]:
  if text:
   y=int(config.get('headline_y' if style=='Headline' else 'cta_y',1340));events.append(f'Dialogue: 0,{stamp(start)},{stamp(end)},{style},,0,0,0,,{{\\an5\\pos(470,{y})}}{safe(text)}')
 ass.write_text(header+'\n'.join(events)+'\n')
 filt=f"subtitles='{ass}':fontsdir='/System/Library/Fonts'"
 args=['ffmpeg','-y','-hide_banner','-loglevel','error','-i',prior]
 if config.get('logo'):
  logo=resolve_path(config['logo'],project);args+=['-i',str(logo)]
  size=round(float(config.get('logo_size',100))*scale);x=round(80*scale);y=round(230*scale)
  fc=f'[1:v]scale={size}:{size}:flags=lanczos,format=rgba[l];[0:v][l]overlay={x}:{y}:eof_action=repeat,{filt}[v]'
 else:fc=f'[0:v]{filt}[v]'
 args+=['-filter_complex',fc,'-map','[v]','-map','0:a:0','-c:v','h264_videotoolbox','-b:v','20M','-pix_fmt','yuv420p','-tag:v','avc1','-c:a','copy','-movflags','+faststart',str(out_path)]
 ff(args)
 meta=dict(inputs_meta.get(list(inputs)[-1],{}));meta.update({'headline':config.get('headline'),'cta':config.get('cta'),'logo':config.get('logo'),'overlay_ass':str(ass)})
 return {'out':str(out_path),'meta':meta}
