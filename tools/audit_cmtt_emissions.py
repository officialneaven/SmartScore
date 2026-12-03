"""Read-only fresh CTC inference with raw emissions retained for timing audit."""
import json
import sys
from pathlib import Path
import numpy as np

ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
import ctc_service

def main():
    work=ROOT/'local_data/cmtt-timing-audit-2026-12-03';work.mkdir(exist_ok=True)
    p=json.loads((ROOT/'local_data/cmtt-audit-current.json').read_text(encoding='utf8'))
    original=ctc_service.align_words
    def capture(log_probs,centers,*args,**kwargs):
        np.savez_compressed(work/'ctc-emissions.npz',log_probs=log_probs,centers=centers)
        return original(log_probs,centers,*args,**kwargs)
    ctc_service.align_words=capture
    vocal=Path((ROOT/'local_data/batch-rerun-2026-12-02/0280e4c7-2078-418c-8713-dfd98cb17661/vocal-path.txt').read_text())
    words=[w for w in p['lyricsDocument']['syllables'] if w.get('kind')!='PLACEHOLDER']
    _,_,_,evidence=ctc_service.infer_words(vocal,p['source'],words,work,lambda f:print(round(f*100),flush=True))
    (work/'alignment.json').write_text(json.dumps(evidence,ensure_ascii=False,indent=2),encoding='utf8')
    print('Saved read-only CTC evidence',flush=True)

if __name__=='__main__':main()
