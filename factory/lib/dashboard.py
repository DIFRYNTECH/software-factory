"""Serve the dashboard, on this machine only. Usage: dashboard [port]"""

import functools
import http.server
import sys
from pathlib import Path

port = int(sys.argv[1]) if len(sys.argv) > 1 else 8000
handler = functools.partial(http.server.SimpleHTTPRequestHandler,
                            directory=str(Path(__file__).resolve().parents[1]))
print(f"http://localhost:{port}/dashboard.html (Ctrl+C to stop)", flush=True)
try:
    http.server.ThreadingHTTPServer(("127.0.0.1", port), handler).serve_forever()
except KeyboardInterrupt:
    pass
