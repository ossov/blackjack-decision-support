"""The table page's files. The drawing itself is checked by eye and screenshots; these check
the page is served and wired up."""
import threading
import urllib.request
from http.server import ThreadingHTTPServer

from sim.server import Sim, make_handler, parse_args


def get(sim, path):
    server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(sim))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        url = f"http://127.0.0.1:{server.server_address[1]}{path}"
        with urllib.request.urlopen(url, timeout=5) as r:
            return r.status, r.headers["Content-Type"], r.read().decode()
    finally:
        server.shutdown()


def test_page_serves_the_robot_dealer_script(tmp_path):
    sim = Sim(parse_args(["--seed", "1", "--history", str(tmp_path / "h.jsonl")]))
    status, ctype, body = get(sim, "/dealer.js")
    assert status == 200 and ctype.startswith("text/javascript")
    assert "export function buildDealer" in body and "export function updateDealer" in body


def test_table_page_uses_the_robot_dealer(tmp_path):
    sim = Sim(parse_args(["--seed", "1", "--history", str(tmp_path / "h.jsonl")]))
    _, _, body = get(sim, "/table.js")
    assert 'from "/dealer.js"' in body
    assert "buildDealer(" in body and "updateDealer(" in body
