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
_NUMBER = re.compile(r"(?<![\w.])([+-]?)(\d+(?:\.\d+)?)")
_WORDS = {w: n for n, w in enumerate(
    "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen "
    "sixteen seventeen eighteen nineteen twenty".split())}
_WORDS["twenty-one"] = 21
_HAND = re.compile(r"(\w+) against (\w+)")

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


def _numbers(text: str) -> list[tuple[str, float]]:
    """(sign, value) for every number written in digits or as a word ("eleven", "+2", "$10")."""
    found = [(sign, float(n)) for sign, n in _NUMBER.findall(text)]
    found += [("", float(_WORDS[w])) for w in re.findall(r"[a-z]+(?:-[a-z]+)?", text.lower()) if w in _WORDS]
    return found


def _facts_ok(text: str, rec: dict) -> bool:
    """Every number in the sentence is one the Engine gave (a "+3" never passes for a "-3"), and a
    move sentence names the hand and the dealer's card, so the model cannot invent the reason."""
    given = _numbers(rec["reason"]) + ([("", float(rec["amount"]))] if rec.get("amount") is not None else [])
    for sign, value in _numbers(text):
        if not any(v == value and (not sign or not s or s == sign) for s, v in given):
            return False
    hand = _HAND.search(rec["reason"]) if rec["kind"] == "move" else None
    if hand:
        said = [v for _, v in _numbers_in_order(text)]
        for part in hand.groups():
            if part.isdigit() and float(part) not in said:
                return False
        mine, dealer = hand.groups()
        if mine.isdigit() and dealer.isdigit() and mine != dealer:
            if said.index(float(dealer)) < said.index(float(mine)):
                return False              # "10 against 16" for 16 against 10: hand and dealer swapped
    return True


def _numbers_in_order(text: str) -> list[tuple[str, float]]:
    """Like _numbers, but in the order they are written (digits and words together)."""
    found = [(m.start(), m.group(1), float(m.group(2))) for m in _NUMBER.finditer(text)]
    found += [(m.start(), "", float(_WORDS[m.group(0)]))
              for m in re.finditer(r"[a-z]+(?:-[a-z]+)?", text.lower()) if m.group(0) in _WORDS]
    return [(sign, value) for _, sign, value in sorted(found)]


def check_sentence(text: str, rec: dict) -> bool:
    """True when the sentence starts with the Engine's answer, says nothing that contradicts it and
    uses only the Engine's facts."""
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
    if any(re.search(rf"\b{_STEMS.get(o, o)}", text.lower()) for o in others):
        return False
    if rec["kind"] == "insurance" and "insurance" not in text.lower():
        return False                      # "Yes, take the hand..." is not about insurance
    if action == "no" and _takes_insurance(text):
        return False                      # "No, take insurance..." contradicts itself
    return _facts_ok(text, rec)


def _takes_insurance(text: str) -> bool:
    """True when the sentence tells the player to take it: a "take" with no "not", "don't",
    "never" or "skip" in the three words before it."""
    words = re.findall(r"[a-z']+", text.lower())
    negations = {"not", "don't", "dont", "never", "skip"}       # a leading "No," is the answer, not a negation
    return any(w == "take" and not negations & set(words[max(0, i - 3):i]) for i, w in enumerate(words))


def clean_sentence(raw: str) -> str:
    first = next((line for line in raw.strip().splitlines() if line.strip()), "")
    return first.strip().strip('"“”\'').strip()


def prompt_for(rec: dict) -> str:
    action = _action(rec)
    if rec["kind"] == "insurance":
        return _insurance_prompt(rec, action)
    detail = _money(rec["amount"]) if rec["kind"] == "bet" else action
    return ("You explain blackjack advice to a player in one short spoken sentence (under 20 words). "
            f"The decision is already made: {detail}. Its reason: \"{rec['reason']}\". "
            f"Start the sentence with the word \"{action.capitalize()}\". "
            "Use only the facts in the reason, with no other numbers, and say the hand as written. "
            "Do not suggest or mention any other move, and do not promise the player will win. "
            "Reply with the sentence only.")


INSURANCE_EXAMPLES = {
    "no": "No insurance, the count is below +3, so the side bet does not pay.",
    "yes": "Yes, take insurance, the count is at +3 or more, so the side bet pays.",
}


def _insurance_prompt(rec: dict, action: str) -> str:
    """An insurance reason has no hand in it, and asked to "say the hand" the model invented the
    player's cards (5 of 24 sentences passed the check). This prompt says what insurance is, forbids
    the cards and shows one example: 24 of 24 passed."""
    decision = "take insurance" if action == "yes" else "do not take insurance"
    return ("You explain blackjack advice to a player in one short spoken sentence (under 20 words). "
            "The dealer shows an ace and offers insurance, a side bet that pays if the dealer has blackjack. "
            f"The decision is already made: {decision}. Its reason: \"{rec['reason']}\". "
            f"Start the sentence with the word \"{action.capitalize()}\" and say the word insurance. "
            "Give the count and the +3 rule from the reason. Do not mention the player's cards, hand or total, "
            "use no other numbers, and do not mention any other move. "
            f"Write it like this example, with the real count: \"{INSURANCE_EXAMPLES[action]}\" "
            "Reply with the sentence only.")


MODEL_KINDS = ("move", "insurance")      # the model words these; a bet keeps the template sentence


def ask_model(rec: dict, writer: Writer) -> tuple[Advice | None, str | None, str | None]:
    """The model's sentence for this advice: (Advice, text, None) when it passes the check,
    (None, text, "check") when the check rejects it, (None, None, error) when the model failed."""
    try:
        text = clean_sentence(writer(prompt_for(rec)))
    except Exception as error:
        return None, None, f"{type(error).__name__}: {error}"
    if not check_sentence(text, rec):
        return None, text, "check"
    return Advice(_action(rec), text, "llm"), text, None


def explain(rec: dict, writer: Writer | None = None) -> Advice:
    if writer is not None:
        advice, _, _ = ask_model(rec, writer)
        if advice is not None:
            return advice
    return Advice(_action(rec), template_sentence(rec), "template")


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
    """What Voice says: the model's sentence when the model worded the advice (it passed the move
    check), otherwise the move only."""
    if advice.source == "llm":
        return advice.text
    return SPOKEN.get(advice.action, advice.text)
