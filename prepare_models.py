from __future__ import annotations
import os, platform, subprocess, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
MODEL = 'model_bs_roformer_ep_317_sdr_12.9755.ckpt'
SEP = ROOT / 'models' / 'separator'
SEP.mkdir(parents=True, exist_ok=True)

IS_WIN = platform.system() == 'Windows'

def win_path(p: Path) -> str:
    return str(p).replace('\\', '/') if IS_WIN else str(p)

def run(cmd: list[str], description: str = '', max_retries: int = 2) -> bool:
    '''Run command with retries and clear output.'''
    cmd_str = ' '.join(str(c) for c in cmd)
    print(f'[MODEL PREP] {description or cmd_str}', flush=True)
    
    for attempt in range(1, max_retries + 1):
        if attempt > 1:
            print(f'[MODEL PREP] Retry {attempt}/{max_retries}...', flush=True)
            time.sleep(2)
        
        try:
            result = subprocess.run(
                cmd,
                check=True,
                capture_output=True,
                text=True,
                timeout=300  # 5 min timeout for downloads
            )
            if result.stdout:
                # Show last 20 lines of output
                lines = result.stdout.strip().split('\n')
                for line in lines[-20:]:
                    print(f'  {line}')
            return True
        except subprocess.TimeoutExpired:
            print(f'  TIMEOUT after 300s')
        except subprocess.CalledProcessError as e:
            print(f'  FAILED (exit {e.returncode})')
            if e.stdout:
                for line in e.stdout.strip().split('\n')[-10:]:
                    print(f'  stdout: {line}')
            if e.stderr:
                for line in e.stderr.strip().split('\n')[-10:]:
                    print(f'  stderr: {line}')
        except Exception as e:
            print(f'  ERROR: {e}')
    
    return False

def main():
    print('=' * 60)
    print(' ScoreLocal Model Preparation')
    print('=' * 60)
    print(f'Model dir: {win_path(SEP)}')
    print(f'Platform: {platform.platform()}')
    print()
    
    # 1. Download RMVPE model
    print('[1/2] Downloading RMVPE ONNX model...')
    if not run(
        ['rmvpe-onnx', 'download'],
        'rmvpe-onnx download',
        max_retries=3
    ):
        print('[FAIL] RMVPE download failed after retries')
        sys.exit(1)
    print('[OK] RMVPE model ready')
    print()
    
    # 2. Download BS-RoFormer model via audio-separator
    print('[2/2] Downloading BS-RoFormer separator model...')
    print(f'       Model: {MODEL}')
    print(f'       Dir:   {win_path(SEP)}')
    
    if not run(
        [
            'audio-separator',
            '--model_filename', MODEL,
            '--model_file_dir', win_path(SEP),
            '--download_model_only'
        ],
        'audio-separator download BS-RoFormer',
        max_retries=3
    ):
        print('[FAIL] BS-RoFormer download failed after retries')
        sys.exit(1)
    
    print('[OK] BS-RoFormer model ready')
    print()
    print('=' * 60)
    print(' All models prepared successfully!')
    print('=' * 60)

if __name__ == '__main__':
    main()

