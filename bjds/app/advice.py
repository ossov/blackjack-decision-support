"""The advice sentence (App -> Voice, contracts/advice.example.json).

A local language model may turn the Engine's move and reason into one friendlier sentence, but
it only explains: the sentence must start with the Engine's move and name no other move, or the
fixed template sentence is used instead. The model never chooses or changes the move.
"""
from __future__ import annotations

import json
import re
import urllib.request
from dataclasses import asdict, dataclass
from typing import Callable

MOVES = ("hit", "stand", "double", "split", "surrender")
_STEMS = {"hit": r"hit", "stand": r"stand", "double": r"doubl", "split": r"split", "surrender": r"surrender"}
_MONEY = re.compile(r"\$\s?(\d+(?:\.\d+)?)")

Writer = Callable[[str], str]


@dataclass(frozen=True)
class Advice:
    action: str            # the Engine's move ("hit"), "bet", or "yes"/"no" for insurance
    text: str
    source: str            # "llm" or "template"

    def to_dict(self) -> dict:
        return asdict(self)


def _action(rec: dict) -> str:
    return "bet" if rec["kind"] == "bet" else rec["action"]


def _money(x: float) -> str:
    return f"${x:g}"


def _rest_of_reason(rec: dict) -> str:
    """The Engine's reason without its leading move ("stand, 16 against 10" -> "16 against 10")."""
    rest = rec["reason"].split(",", 1)[1].strip() if "," in rec["reason"] else ""
    return rest[:1].upper() + rest[1:] if rec["kind"] != "move" else rest


def template_sentence(rec: dict) -> str:
    if rec["kind"] == "bet":
        head = f"Bet {_money(rec['amount'])}."
    elif rec["kind"] == "insurance":
        head = "Yes, take insurance." if rec["action"] == "yes" else "No insurance."
    else:
        head = rec["action"].capitalize() + "."
    rest = _rest_of_reason(rec)
    return f"{head} {rest}." if rest else head


def check_sentence(text: str, rec: dict) -> bool:
    """True when the sentence starts with the Engine's answer and says nothing that contradicts it."""
    words = re.findall(r"[a-z]+", text.lower())
    if not words:
        return False
    action = _action(rec)
    if words[0] != action:
        return False
    if rec["kind"] == "bet":
        amounts = [float(a) for a in _MONEY.findall(text)]
        return bool(amounts) and all(a == float(rec["amount"]) for a in amounts)
    others = [m for m in MOVES if m != action]
    if rec["kind"] == "insurance":
        others += ["no" if action == "yes" else "yes"]
    return not any(re.search(rf"\b{_STEMS.get(o, o)}", text.lower()) for o in others)


def clean_sentence(raw: str) -> str:
    first = next((line for line in raw.strip().splitlines() if line.strip()), "")
    return first.strip().strip('"“”\'').strip()


def prompt_for(rec: dict) -> str:
    action = _action(rec)
    detail = _money(rec["amount"]) if rec["kind"] == "bet" else action
    return ("You explain blackjack advice to a player in one short spoken sentence (under 20 words). "
            f"The decision is already made: {detail}. Its reason: \"{rec['reason']}\". "
            f"Start the sentence with the word \"{action.capitalize()}\". "
            "Do not suggest or mention any other move. Reply with the sentence only.")


def explain(rec: dict, writer: Writer | None = None) -> Advice:
    action = _action(rec)
    if writer is not None:
        try:
            text = clean_sentence(writer(prompt_for(rec)))
            if check_sentence(text, rec):
                return Advice(action, text, "llm")
        except Exception:
            pass
    return Advice(action, template_sentence(rec), "template")


class OllamaWriter:
    """Asks a local Ollama model for the sentence. Local only: the address is the Mac itself."""

    def __init__(self, model: str, url: str = "http://127.0.0.1:11434", timeout: float = 4.0):
        self.model, self.url, self.timeout = model, url.rstrip("/"), timeout

    def __call__(self, prompt: str) -> str:
        body = json.dumps({"model": self.model, "prompt": prompt, "stream": False, "think": False, "keep_alive": "30m",
                           "options": {"temperature": 0.3, "num_predict": 40}}).encode()
        req = urllib.request.Request(f"{self.url}/api/generate", data=body,
                                     headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=self.timeout) as r:
            return json.loads(r.read())["response"]

    def available(self) -> bool:
        try:
            with urllib.request.urlopen(f"{self.url}/api/tags", timeout=1.5) as r:
                names = {m["name"] for m in json.loads(r.read()).get("models", [])}
            return self.model in names or f"{self.model}:latest" in names
        except Exception:
            return False


SPOKEN = {"hit": "Hit.", "stand": "Stand.", "double": "Double.", "split": "Split.",
          "yes": "Take insurance.", "no": "No insurance."}


def spoken_words(advice: Advice) -> str:
    """What Voice says: the move only, nothing about the count (the overlay shows the reason)."""
    return SPOKEN.get(advice.action, advice.text)
