from __future__ import annotations
import importlib.util, json, os, platform, shutil, subprocess, sys
from pathlib import Path
ROOT=Path(__file__).resolve().parent
MODEL='model_bs_roformer_ep_317_sdr_12.9755.ckpt'

def cmd_out(cmd):
    try:
        return subprocess.check_output(cmd, stderr=subprocess.STDOUT, text=True, timeout=30).strip()
    except Exception as e:
        return str(e)

def mod(name): return importlib.util.find_spec(name) is not None

def main():
    system=platform.system()
    mac=platform.mac_ver()[0] if system=='Darwin' else ''
    arch=platform.machine()
    checks={
      'python': sys.version.split()[0],
      'platform': platform.platform(),
      'system': system,
      'macOS': mac,
      'arch': arch,
      'ffmpeg': bool(shutil.which('ffmpeg')),
      'ffprobe': bool(shutil.which('ffprobe')),
      'audio_separator_cli': bool(shutil.which('audio-separator')),
      'rmvpe_cli': bool(shutil.which('rmvpe-onnx')),
      'rmvpe_python': mod('rmvpe_onnx'),
      'torch_python': mod('torch'),
      'onnxruntime_python': mod('onnxruntime'),
      # --- V5.5: the melody engine runs without any of the above ----------
      'yin_backend': True,
      'sheetsage_deps': mod('torch') and mod('transformers'),
      'whisper_deps': mod('transformers'),
    }
    issues=[]
    if not checks['ffmpeg'] or not checks['ffprobe']:
        issues.append('FFmpeg/ffprobe missing')
    # V5.5: the separator is only needed for full mixes — a pre-separated
    # vocal stem goes straight to the melody engine — so it is a capability
    # note, not a blocker. The same applies to RMVPE: YIN is always available.
    if not checks['audio_separator_cli']:
        checks['separator_note'] = 'mix separation unavailable; use a vocal stem'
    if not checks['rmvpe_python']:
        checks['pitch_note'] = 'rmvpe-onnx missing; melody uses the numpy YIN backend'
    if not checks['sheetsage_deps']:
        checks['sheetsage_note'] = 'chords/structure off; see setup_optional_models.py'
    if not checks['whisper_deps']:
        checks['whisper_note'] = 'automatic lyrics off; paste lyrics or see setup_optional_models.py'
    if system=='Darwin' and arch=='arm64' and mac:
        try:
            major=int(mac.split('.')[0])
            if major < 14:
                issues.append('Apple Silicon acceleration stack expects macOS 14 Sonoma or newer')
        except Exception: pass
    if checks['audio_separator_cli']:
        checks['audio_separator_env']=cmd_out(['audio-separator','--env_info'])[-5000:]
    if checks['onnxruntime_python']:
        try:
            import onnxruntime as ort
            checks['onnx_providers']=ort.get_available_providers()
        except Exception as e: checks['onnx_error']=repr(e)
    if checks['torch_python']:
        try:
            import torch
            checks['torch_version']=torch.__version__
            if system=='Darwin':
                checks['mps_available']=bool(getattr(torch.backends,'mps',None) and torch.backends.mps.is_available())
            elif system=='Windows':
                checks['cuda_available']=bool(torch.cuda.is_available())
                if checks['cuda_available']:
                    checks['cuda_version']=torch.version.cuda
                    checks['gpu_name']=torch.cuda.get_device_name(0)
        except Exception as e: checks['torch_error']=repr(e)
    result={'ready':not issues,'issues':issues,'checks':checks}
    print(json.dumps(result,ensure_ascii=False,indent=2))
    (ROOT/'logs'/'engine_diagnostic.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    return 0 if result['ready'] else 2
if __name__=='__main__': raise SystemExit(main())
