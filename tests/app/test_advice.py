"""The advice sentence: the language model explains the Engine's move and can never change it."""
import json
from pathlib import Path

from bjds.app.advice import Advice, check_sentence, clean_sentence, explain, template_sentence

CONTRACTS = Path(__file__).resolve().parents[2] / "contracts"
MOVE = json.loads((CONTRACTS / "recommendation.move.example.json").read_text())
BET = json.loads((CONTRACTS / "recommendation.bet.example.json").read_text())
INSURANCE = json.loads((CONTRACTS / "recommendation.insurance.example.json").read_text())


def test_move_template_puts_the_action_word_first():
    assert template_sentence(MOVE) == "Stand. 16 against 10, count is +1 (count changes the move)."


def test_bet_template_names_the_amount_first():
    assert template_sentence(BET) == "Bet $10. Count is 0, no edge, bet the table minimum."


def test_insurance_template_says_yes_or_no_first():
    assert template_sentence(INSURANCE) == "No insurance. Count is +2 (take it at +3 or more)."


def test_a_sentence_that_starts_with_the_move_passes_the_check():
    assert check_sentence("Stand: sixteen against a ten, and the count is high enough.", MOVE)


def test_a_sentence_that_does_not_start_with_the_move_fails_the_check():
    assert not check_sentence("With sixteen against a ten you should stand.", MOVE)


def test_a_sentence_that_also_names_another_move_fails_the_check():
    assert not check_sentence("Stand, or hit if you feel lucky.", MOVE)
    assert not check_sentence("Stand rather than hitting.", MOVE)


def test_a_bet_sentence_must_use_the_engines_amount_only():
    assert check_sentence("Bet $10, the table minimum.", BET)
    assert not check_sentence("Bet $25 this round.", BET)
    assert not check_sentence("Bet the minimum.", BET)


def test_an_insurance_sentence_must_start_with_the_engines_answer():
    assert check_sentence("No insurance this time, the count is only +2.", INSURANCE)
    assert not check_sentence("Yes, take insurance.", INSURANCE)


def test_the_writers_sentence_is_used_when_it_passes_the_check():
    advice = explain(MOVE, writer=lambda prompt: "Stand. Sixteen against a ten, and the count is high.")
    assert advice == Advice("stand", "Stand. Sixteen against a ten, and the count is high.", "llm")


def test_the_template_is_used_when_the_writer_changes_the_move():
    advice = explain(MOVE, writer=lambda prompt: "Hit. You need more than sixteen.")
    assert advice == Advice("stand", template_sentence(MOVE), "template")


def test_the_template_is_used_when_the_writer_fails():
    def broken(prompt):
        raise TimeoutError("model too slow")
    assert explain(MOVE, writer=broken).source == "template"


def test_without_a_writer_the_template_is_used():
    assert explain(MOVE) == Advice("stand", template_sentence(MOVE), "template")


def test_the_writer_is_given_the_move_and_the_reason():
    prompts = []
    explain(MOVE, writer=lambda prompt: prompts.append(prompt) or "Stand.")
    assert "stand" in prompts[0] and MOVE["reason"] in prompts[0]


def test_the_writers_quotes_and_extra_lines_are_removed():
    assert clean_sentence('"Stand. Sixteen against a ten."\nI hope that helps!') == "Stand. Sixteen against a ten."


def test_advice_has_the_contract_shape():
    example = json.loads((CONTRACTS / "advice.example.json").read_text())
    example.pop("_about")
    assert set(explain(MOVE).to_dict()) == set(example)
