"""The advice sentence: the language model explains the Engine's move and can never change it."""
import json
from pathlib import Path

from bjds.app.advice import Advice, check_sentence, clean_sentence, explain, prompt_for, template_sentence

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


# ------------------------------------------------------- the facts in the sentence
DOUBLE = dict(MOVE, action="double", reason="double, 11 against 6, count is +2", legal_moves=["hit", "stand", "double"])
HIT_12 = dict(MOVE, action="hit", reason="hit, 12 against 2, count is -3", legal_moves=["hit", "stand", "double"])


def test_a_sentence_with_a_number_the_engine_did_not_give_fails_the_check():
    assert not check_sentence("Double to beat the dealer with a strong 21, 11 against 6.", DOUBLE)
    assert not check_sentence("Hit, 12 against 2, and wait for the count to reach +3.", HIT_12)


def test_a_move_sentence_must_name_the_hand_and_the_dealers_card_in_digits_or_words():
    assert not check_sentence("Double, you are in a strong position.", DOUBLE)
    assert check_sentence("Double: 11 against a 6, and the count is +2.", DOUBLE)
    assert check_sentence("Double with eleven against a six.", DOUBLE)


def test_the_prompt_asks_for_the_engines_facts_only_and_no_promise_of_winning():
    prompt = prompt_for(DOUBLE)
    assert "11 against 6" in prompt and "no other numbers" in prompt and "win" in prompt


def test_a_no_insurance_sentence_that_says_take_insurance_fails_the_check():
    assert not check_sentence("No, take insurance with a count of +2.", INSURANCE)
    assert check_sentence("No, do not take insurance with a count of +2.", INSURANCE)
    assert check_sentence("No insurance, the count is only +2.", INSURANCE)


def test_a_yes_insurance_sentence_that_says_do_not_take_it_fails_the_check():
    take = dict(INSURANCE, action="yes", reason="Count is +4 (take it at +3 or more)")
    assert not check_sentence("Yes, but do not take insurance at +4.", take)
    assert check_sentence("Yes, take insurance, the count is +4.", take)


def test_an_insurance_sentence_must_be_about_insurance():
    yes = dict(INSURANCE, action="yes", reason="yes to insurance, count is +4 (take it at +3 or more)")
    assert not check_sentence("Yes, take the hand with a count of +4, as it's at +3 or more.", yes)
    assert check_sentence("Yes, take insurance, the count of +4 is at +3 or more.", yes)


def test_the_insurance_prompt_says_what_insurance_is():
    prompt = prompt_for(INSURANCE).lower()
    assert "side bet" in prompt and "ace" in prompt and "insurance" in prompt


def test_a_sentence_that_swaps_the_hand_and_the_dealers_card_fails_the_check():
    hit = dict(MOVE, action="hit", reason="hit, 16 against 10, count is -1")
    assert not check_sentence("Hit with a hand of 10 against 16, your count is -1.", hit)
    assert check_sentence("Hit with 16 against a 10, your count is -1.", hit)


def test_the_insurance_prompt_never_asks_for_a_hand_and_forbids_the_players_cards():
    prompt = prompt_for(INSURANCE)
    assert "say the hand" not in prompt
    assert "Do not mention the player's cards" in prompt


def test_the_insurance_prompt_shows_an_example_sentence_for_the_engines_answer():
    yes = dict(INSURANCE, action="yes", reason="yes to insurance, count is +4 (take it at +3 or more)")
    assert '"No insurance, the count is below +3' in prompt_for(INSURANCE)
    assert '"Yes, take insurance, the count is at +3 or more' in prompt_for(yes)


def test_the_example_sentences_pass_the_check_themselves():
    yes = dict(INSURANCE, action="yes", reason="yes to insurance, count is +4 (take it at +3 or more)")
    assert check_sentence("No insurance, the count is +2, so the side bet does not pay.", INSURANCE)
    assert check_sentence("Yes, take insurance, the count is at +4, so the side bet pays.", yes)
