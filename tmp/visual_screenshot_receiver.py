from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
OUT = Path(__file__).resolve().parents[1] / 'screenshot'
ALLOWED = {'cmt-reflow-page1-2026-11-16.jpg', 'cmt-reflow-page6-2026-11-16.jpg', 'cmt-reflow-lyrics-2026-11-16.jpg', 'cmt-reflow-structure-2026-11-16.jpg', 'cmt-reflow-info-2026-11-16.jpg'}
class Handler(BaseHTTPRequestHandler):
    def _cors(self):
        self.send_header('Access-Control-Allow-Origin', '*'); self.send_header('Access-Control-Allow-Methods', 'POST, OPTIONS'); self.send_header('Access-Control-Allow-Headers', 'Content-Type')
    def do_OPTIONS(self): self.send_response(204); self._cors(); self.end_headers()
    def do_POST(self):
        name=self.path.lstrip('/')
        if name not in ALLOWED: self.send_error(404); return
        payload=self.rfile.read(int(self.headers.get('Content-Length','0')))
        if not payload.startswith(b'\xff\xd8\xff'): self.send_error(415,'JPEG required'); return
        OUT.mkdir(exist_ok=True); target=OUT/name; target.write_bytes(payload)
        self.send_response(201); self._cors(); self.send_header('Content-Type','text/plain'); self.end_headers(); self.wfile.write(f'saved {target.name} ({len(payload)} bytes)'.encode())
    def log_message(self,fmt,*args): print(fmt%args,flush=True)
HTTPServer(('127.0.0.1',8991),Handler).serve_forever()
