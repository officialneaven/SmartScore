"""Render the implementation checkpoint from its canonical Markdown source."""
from pathlib import Path
import argparse
import markdown

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'docs/plan/architect/continuation-2026-11-25.md'


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args()
    body = markdown.markdown(SOURCE.read_text(encoding='utf-8'), extensions=['tables', 'fenced_code'])
    output = '<!doctype html><html lang="vi"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>ScoreLocal implementation checkpoint</title><style>body{font:16px/1.6 system-ui;max-width:1100px;margin:auto;padding:24px;color:#182432}table{border-collapse:collapse;width:100%;display:block;overflow:auto}td,th{border:1px solid #ccd2d9;padding:8px;text-align:left}pre{overflow:auto;background:#eef1f5;padding:16px}h2{padding-top:24px}</style><body>' + body + '</body></html>\n'
    destination = SOURCE.with_suffix('.html')
    if args.check:
        if not destination.exists() or destination.read_text(encoding='utf-8') != output:
            raise SystemExit('Plan HTML is stale. Run python tools/render_plan.py')
    else:
        destination.write_text(output, encoding='utf-8')


if __name__ == '__main__':
    main()
