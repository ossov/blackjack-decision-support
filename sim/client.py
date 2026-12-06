"""Send the Engine's commands to the running simulator. Only ever pointed at the simulator,
never at a real table.

    from sim.client import send_command
    send_command(result.command)          # result.command from the Engine, e.g. a MoveResult
"""
from __future__ import annotations

import json
import urllib.error
import urllib.request

SIM_URL = "http://127.0.0.1:8765"


def send_command(command: dict, url: str = SIM_URL) -> dict:
    """POST one command to the simulator and return its new state.
    Raises ValueError when the simulator refuses it (for example a move out of turn)."""
    req = urllib.request.Request(f"{url}/api/command", data=json.dumps(command).encode(),
                                 headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=5) as resp:
            return json.loads(resp.read())
    except urllib.error.HTTPError as e:
        raise ValueError(json.loads(e.read()).get("error", str(e))) from None
