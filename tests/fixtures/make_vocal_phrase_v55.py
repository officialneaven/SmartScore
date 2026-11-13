import numpy as np
from pathlib import Path
import audio_io
sr=16000; rng=np.random.default_rng(7)
HZ={'A3':220.0,'C4':261.63,'D4':293.66,'E4':329.63,'G4':392.0,'F4':349.23,'B3':246.94,'D3':146.83}
def env(n, a=0.02, d=0.12):
    e=np.ones(n); ai=max(1,int(n*a)); e[:ai]=np.linspace(0,1,ai); di=max(1,int(n*d)); e[-di:]=np.linspace(1,0,di)**1.5; return e
def tone(f,dur,amp=0.3,vib=0.0,vibd=0.0):
    n=int(sr*dur); t=np.arange(n)/sr
    ph=2*np.pi*f*t + (vibd*np.sin(2*np.pi*vib*t) if vib else 0)
    return amp*np.sin(ph)*env(n)
def glide(f0,f1,dur,amp=0.3):
    n=int(sr*dur); f=np.linspace(f0,f1,n)
    return amp*np.sin(2*np.pi*np.cumsum(f)/sr)*env(n)
def rest(d): return np.zeros(int(sr*d),dtype=np.float64)

parts=[]
truth=[]
# [Verse] line 1
line1=[('A3',0.45,0),('A3',0.35,0),('C4',0.5,0),('D4',0.45,0),('E4',0.7,1)]
# [Chorus] — slide into G4, vibrato on the last note
line2=[('E4',0.4,0),('D4',0.4,0),('C4',0.45,0),('C4',0.4,0),('A3',0.8,0)]
with open('/tmp/truth.txt','w') as fh:
    t=0.0
    for name,dur,vib in line1:
        if name=='REST':
            parts.append(rest(dur)); t+=dur; continue
        parts.append(tone(HZ[name],dur,vib=5.6 if vib else 0,vibd=0.55 if vib else 0))
        truth.append((round(t,3),round(t+dur,3),name)); fh.write(f"{t:.3f} {t+dur:.3f} {name}\n"); t+=dur
    parts.append(rest(0.55)); t+=0.55
    # slide E4 -> G4 over 0.55 s, then hold G4
    parts.append(glide(HZ['E4'],HZ['G4'],0.55)); fh.write(f"{t:.3f} {t+0.55:.3f} SLIDE E4>G4\n"); truth.append((round(t,3),round(t+0.55,3),'SLIDE')); t+=0.55
    for name,dur,vib in line2:
        parts.append(tone(HZ[name],dur,vib=5.6 if vib else 0,vibd=0.55 if vib else 0))
        truth.append((round(t,3),round(t+dur,3),name)); fh.write(f"{t:.3f} {t+dur:.3f} {name}\n"); t+=dur
        parts.append(rest(0.06)); t+=0.06
y=np.concatenate(parts)
y=(y+0.0018*rng.standard_normal(len(y))).astype(np.float32)
audio_io.save_wav('tests/fixtures/vocal-phrase-v55.wav', y, sr)
print('dur', round(len(y)/sr,2),'truth',len(truth))
