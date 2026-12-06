"""The results tables: accuracy and timing for one App session, measured against the simulator.

    python -m bjds.app.results                          # the newest session log in logs/
    python -m bjds.app.results logs/app-20261206-151258.jsonl
    python -m bjds.app.results LOG --sim sim/history/....jsonl --out results.md

The simulator's history (sim/history/, found by time if not given) holds the true cards. Each round
the App saw is matched to the simulator's round that started nearest in time, and the cards the App
read are compared with the cards dealt (10, J, Q and K are one rank, as on the bubbles):
    correct   - a card the App read that was dealt
    wrong     - a card the App read that was not dealt
    uncertain - a card the App could not confirm and left out of the count
    missed    - a dealt card the App did not report at all
The App's own tables (frame time, advice, choices, Voice) come from its session log alone, so they
are given for a real table too. The tables are printed and saved as Markdown in logs/.
"""
from __future__ import annotations

import argparse
import json
import statistics
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TENS = {"10", "J", "Q", "K", "T"}
MATCH_WINDOW = 30.0     # seconds: the App logs a round when betting opens, the simulator when bets close
                        # (about 15-22 s later)
EARLY = 5.0             # the simulator's round may be logged up to this long before the App's


def load(path: Path) -> list[dict]:
    return [json.loads(line) for line in Path(path).read_text().splitlines() if line.strip()]


def _time(e: dict) -> float:
    return float(e.get("t", e.get("time", 0.0)))


def _rank(card: str) -> str:
    return "T" if card in TENS else card


def _sim_rounds(sim: list[dict]) -> list[tuple[float, int]]:
    return [(_time(e), e["round"]) for e in sim if e["event"] == "round_start"]


def _matched_rounds(app: list[dict], sim: list[dict]) -> list[tuple[dict, dict]]:
    """(App round_start, simulator round_start) pairs. The App sees betting open before the simulator
    logs bets closed, so each App round goes with the next simulator round not already taken (rounds
    can start under 10 s apart, so "nearest in time" could pick the round before)."""
    starts = sorted((e for e in sim if e["event"] == "round_start"), key=_time)
    taken: set[int] = set()
    pairs = []
    for a in sorted((e for e in app if e["event"] == "round_start"), key=_time):
        t = _time(a)
        nxt = next((i for i, s in enumerate(starts)
                    if i not in taken and t - EARLY <= _time(s) <= t + MATCH_WINDOW), None)
        if nxt is not None:
            taken.add(nxt)
            pairs.append((a, starts[nxt]))
    return pairs


def compare_cards(app: list[dict], sim: list[dict]) -> list[dict]:
    """Cards the simulator dealt after the App's last log line are left out: the App had stopped
    (the simulator keeps dealing), so they were never on screen while it was reading."""
    rows = []
    stopped = max((_time(e) for e in app), default=float("inf"))
    for a, s in _matched_rounds(app, sim):
        read = [e for e in app if e["event"] == "card" and e.get("round") == a["round"]]
        dealt = Counter(_rank(e["rank"]) for e in sim if e["event"] == "card" and e.get("round") == s["round"]
                        and _time(e) <= stopped)
        uncertain = sum(1 for e in read if e.get("uncertain") or e["card"] == "?")
        sure = Counter(_rank(e["card"]) for e in read if not (e.get("uncertain") or e["card"] == "?"))
        correct = sum((sure & dealt).values())
        wrong = sum(sure.values()) - correct
        total = sum(dealt.values())
        rows.append({"round": s["round"], "dealt": total, "correct": correct, "wrong": wrong,
                     "uncertain": uncertain, "missed": max(0, total - correct - wrong - uncertain)})
    return rows


def compare_counts(app: list[dict], sim: list[dict]) -> dict:
    """The running count at each round start, as the change since the first round compared, so a
    session that joined a shoe already under way (the App starts from 0) is judged fairly."""
    pairs = [(a, s) for a, s in _matched_rounds(app, sim)
             if a.get("running_count") is not None and s.get("running_count") is not None]
    if not pairs:
        return {"rounds": 0, "matched": 0}
    a0, s0 = pairs[0][0]["running_count"], pairs[0][1]["running_count"]
    matched = sum(1 for a, s in pairs if a["running_count"] - a0 == s["running_count"] - s0)
    return {"rounds": len(pairs), "matched": matched}


def find_sim_history(app: list[dict], folder: Path) -> Path | None:
    """The simulator history whose time span overlaps the App session most."""
    times = [_time(e) for e in app if "t" in e]
    if not times:
        return None
    lo, hi = min(times), max(times)
    best, best_overlap = None, 0.0
    for path in sorted(Path(folder).glob("*.jsonl")):
        try:
            span = [_time(e) for e in load(path)]
        except (OSError, ValueError):
            continue
        if span:
            overlap = min(hi, max(span)) - max(lo, min(span))
            if overlap > best_overlap:
                best, best_overlap = path, overlap
    return best


def _pct(n: int, total: int) -> str:
    return f"{n} ({100 * n / total:.1f}%)" if total else str(n)


def _table(title: str, rows: list[tuple[str, object]]) -> str:
    lines = [f"### {title}", "", "| Measure | Result |", "|---|---|"]
    lines += [f"| {name} | {value} |" for name, value in rows]
    return "\n".join(lines) + "\n"


def session_tables(app: list[dict], sim: list[dict] | None) -> str:
    parts = []
    if sim is not None:
        rounds = compare_cards(app, sim)
        total = sum(r["dealt"] for r in rounds)
        counts = compare_counts(app, sim)
        parts.append(_table("Card reading against the simulator (Recognition + Engine)", [
            ("Rounds compared", len(rounds)),
            ("Cards dealt", total),
            ("Read correctly", _pct(sum(r["correct"] for r in rounds), total)),
            ("Read wrong", _pct(sum(r["wrong"] for r in rounds), total)),
            ("Marked uncertain (not counted)", _pct(sum(r["uncertain"] for r in rounds), total)),
            ("Missed", _pct(sum(r["missed"] for r in rounds), total)),
            ("Running count matched at round start",
             f"{counts['matched']} of {counts['rounds']} ({100 * counts['matched'] / counts['rounds']:.1f}%)"
             if counts["rounds"] else "no rounds"),
        ]))

    summary = next((e for e in reversed(app) if e["event"] == "app_summary"), None)
    timing = [("Frames read", summary["frames"] if summary else "no summary (stopped without Ctrl+C)")]
    if summary:
        timing += [("Frame time, median", f"{summary['median_ms']:.1f} ms"),
                   ("Frame time, 95th percentile", f"{summary['p95_ms']:.1f} ms")]
    advice = [e for e in app if e["event"] == "app_advice"]
    keys = {e.get("token", i) for i, e in enumerate(advice)}
    worded = [e for e in advice if e.get("source") == "llm"]
    model_ms = [e["ms"] for e in worded if "ms" in e]
    rejected = sum(1 for e in app if e["event"] == "app_advice_model_rejected")
    failed = sum(1 for e in app if e["event"] == "app_advice_model_failed")
    timing += [("Advice given", len(keys)),
               ("Advice worded by the language model", f"{len({e.get('token', id(e)) for e in worded})} of {len(keys)}"),
               ("Model sentences rejected by the move check", rejected),
               ("Model errors or timeouts", failed)]
    if model_ms:
        timing.append(("Language model time, median", f"{statistics.median(model_ms):.0f} ms"))
    parts.append(_table("Speed and advice (App)", timing))

    choices = [e for e in app if e["event"] == "app_choice"]
    by = Counter(e.get("source") for e in choices)
    moves = [e for e in app if e["event"] == "move"]
    parts.append(_table("The player's choices (App and Voice)", [
        ("Choices made", len(choices)),
        ("By voice", by.get("voice", 0)),
        ("By button", by.get("button", 0)),
        ("Refused (not allowed)", sum(1 for e in choices if not e.get("accepted"))),
        ("Sent to the simulator", sum(1 for e in choices if e.get("sent"))),
        ("Voice gave up (buttons shown)", sum(1 for e in app if e["event"] == "app_voice_fallback")),
        ("Moves that followed the advice",
         f"{sum(1 for e in moves if e.get('followed_advice'))} of {len(moves)}"),
    ]))
    return "\n".join(parts)


def main(argv=None) -> None:
    p = argparse.ArgumentParser(prog="python -m bjds.app.results", description=__doc__.split("\n")[0])
    p.add_argument("log", nargs="?", type=Path, help="App session log (default: the newest in logs/)")
    p.add_argument("--sim", type=Path, help="simulator history (default: found in sim/history/ by time)")
    p.add_argument("--no-sim", action="store_true", help="App tables only (e.g. a real table)")
    p.add_argument("--out", type=Path, help="Markdown file (default logs/results-<session>.md)")
    a = p.parse_args(argv)
    log = a.log or max((f for f in (ROOT / "logs").glob("app-*.jsonl") if not f.stem.endswith("-voice")),
                       key=lambda f: f.stat().st_mtime, default=None)
    if log is None:
        raise SystemExit("No App session log in logs/: run the App first.")
    app = load(log)
    sim_path = None if a.no_sim else (a.sim or find_sim_history(app, ROOT / "sim" / "history"))
    sim = load(sim_path) if sim_path else None
    head = (f"## Results: {log.name}\n\nSimulator history: "
            f"{sim_path.name if sim_path else 'none (App tables only)'}\n\n")
    text = head + session_tables(app, sim)
    out = a.out or log.with_name(f"results-{log.stem}.md")
    out.write_text(text)
    print(text)
    print(f"Saved: {out}")


if __name__ == "__main__":
    main()
