"""The page reports where its table (the video area) is on screen, so the App can capture exactly
that area wherever the browser window is. Simulator only."""
import json
import threading
import urllib.request
from http.server import ThreadingHTTPServer

from sim.server import Sim, make_handler, parse_args


def serve(sim):
    server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(sim))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, f"http://127.0.0.1:{server.server_address[1]}"


def call(url, body=None):
    req = urllib.request.Request(url, data=None if body is None else json.dumps(body).encode(),
                                 method="GET" if body is None else "POST")
    with urllib.request.urlopen(req, timeout=5) as r:
        return json.loads(r.read())


def test_before_the_page_reports_its_position_there_is_no_view(tmp_path):
    server, url = serve(Sim(parse_args(["--seed", "1", "--history", str(tmp_path / "h.jsonl")])))
    try:
        assert call(url + "/api/view") == {"view": None}
    finally:
        server.shutdown()


def test_the_page_reports_where_its_table_is_on_screen(tmp_path):
    server, url = serve(Sim(parse_args(["--seed", "1", "--history", str(tmp_path / "h.jsonl")])))
    view = {"left": 148, "top": 118, "width": 1690, "height": 910, "visible": True, "zoom": 1}
    try:
        call(url + "/api/view", view)
        assert call(url + "/api/view") == {"view": view}
    finally:
        server.shutdown()


def test_the_table_page_sends_its_screen_position(tmp_path):
    from test_sim_page import get
    _, _, body = get(Sim(parse_args(["--seed", "1", "--history", str(tmp_path / "h.jsonl")])), "/table.js")
    assert '"/api/view"' in body and "screenX" in body and "getBoundingClientRect" in body
