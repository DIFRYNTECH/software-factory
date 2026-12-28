"""Stop the dev server listening on one of the factory's own ports.

Usage: stop-port <port>

Refuses ports outside the range in config.json, so an agent can't stop
something that belongs to the user.
"""

import json
import os
import signal
import subprocess
import sys
from pathlib import Path

PORTS = json.loads((Path(__file__).resolve().parents[1] / "config.json").read_text())["ports"]


def listeners(port):
    if os.name == "nt":
        out = subprocess.run(["netstat", "-ano", "-p", "TCP"], capture_output=True, text=True, errors="replace").stdout
        out += subprocess.run(["netstat", "-ano", "-p", "TCPv6"], capture_output=True, text=True, errors="replace").stdout
        rows = [line.split() for line in out.splitlines()]
        # Match on the foreign address: the state column is translated on non-English Windows.
        return {int(r[-1]) for r in rows if len(r) >= 5 and r[0] == "TCP"
                and r[1].endswith(f":{port}") and r[2] in {"0.0.0.0:0", "[::]:0"}}
    out = subprocess.run(["lsof", f"-tiTCP:{port}", "-sTCP:LISTEN"], capture_output=True, text=True).stdout
    return {int(pid) for pid in out.split()}


def main(argv):
    if len(argv) != 1 or not argv[0].isdigit():
        sys.exit("usage: stop-port <port>")
    port = int(argv[0])
    if not PORTS["base"] <= port < PORTS["base"] + 1000 * PORTS["step"]:
        sys.exit(f"stop-port: {port} isn't a factory port (base {PORTS['base']})")
    pids = listeners(port)
    for pid in pids:
        if os.name == "nt":
            subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True)
        else:
            os.kill(pid, signal.SIGTERM)
    print(f"port {port}: " + (f"stopped {', '.join(map(str, pids))}" if pids else "nothing listening"))


main(sys.argv[1:])
