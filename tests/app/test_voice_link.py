"""Voice runs on its own thread so recording never blocks the overlay; its result goes to the session."""
from bjds.app.advice import Advice
from bjds.app.voice_link import VoiceLink

ADVICE = Advice("hit", "Hit. 16 against 10.", "template")


class FakeSession:
    def __init__(self):
        self.chosen, self.failed = [], []

    def choose(self, action, source="button", amount=None, token=None):
        self.chosen.append((action, source, token))

    def voice_failed(self, token, transcripts=(), error=None):
        self.failed.append((token, transcripts))


def link(heard, session):
    spoken = []
    v = VoiceLink(speak=spoken.append, listen=lambda: heard.pop(0), log=lambda result: None)
    v.attach(session)
    return v, spoken


def test_a_move_heard_is_passed_to_the_session_with_its_token():
    s = FakeSession()
    v, spoken = link(["Hit."], s)
    v(ADVICE, "turn", frozenset({"hit", "stand"}), 7)
    v.wait()
    assert spoken == ["Hit."] and s.chosen == [("hit", "voice", 7)]      # the move only, no count


def test_when_voice_cannot_tell_the_move_the_session_shows_the_buttons():
    s = FakeSession()
    v, _ = link(["uh what", "banana"], s)
    v(ADVICE, "turn", frozenset({"hit", "stand"}), 3)
    v.wait()
    assert s.chosen == [] and s.failed == [(3, ("uh what", "banana"))]


def test_a_newer_decision_replaces_a_voice_question_still_in_progress():
    """Insurance asked, not answered, then the player's own move: the old question stops and its
    answer is dropped, and the move is read out and listened for."""
    import threading
    s = FakeSession()
    spoken, listening, release = [], threading.Event(), threading.Event()
    heard = ["stand", "stand"]

    def listen():
        if len(heard) == 2:                      # the insurance question: still listening
            listening.set()
            release.wait(5)
        return heard.pop(0)

    v = VoiceLink(speak=spoken.append, listen=listen, log=lambda r: None)
    v.attach(s)
    v(Advice("no", "No insurance.", "template"), "insurance", frozenset({"yes", "no"}), 1)
    assert listening.wait(5)
    v(Advice("stand", "Stand. 19 against A.", "template"), "turn", frozenset({"hit", "stand"}), 2)
    release.set()
    v.wait()
    assert spoken == ["No insurance.", "Stand."]          # no "Allowed commands" retry
    assert s.chosen == [("stand", "voice", 2)] and s.failed == []


def test_stopping_drops_the_question_in_progress():
    import threading
    s = FakeSession()
    spoken, listening, release = [], threading.Event(), threading.Event()

    def listen():
        listening.set()
        release.wait(5)
        return ""

    v = VoiceLink(speak=spoken.append, listen=listen, log=lambda r: None)
    v.attach(s)
    v(ADVICE, "turn", frozenset({"hit", "stand"}), 1)
    assert listening.wait(5)
    v.stop()
    release.set()
    v.wait()
    assert spoken == ["Hit."]          # no "Allowed commands" prompt afterwards
    assert s.chosen == [] and s.failed == []


def test_voice_says_only_the_move_and_nothing_about_the_count():
    from bjds.app.advice import spoken_words
    said = {a: spoken_words(Advice(a, f"{a.capitalize()}. 16 against 10, count is +2.", "template"))
            for a in ("hit", "stand", "double", "split")}
    assert said == {"hit": "Hit.", "stand": "Stand.", "double": "Double.", "split": "Split."}
    assert spoken_words(Advice("no", "No insurance. Count is -1 (take it at +3 or more).", "template")) == "No insurance."
    assert spoken_words(Advice("yes", "Yes, take insurance. Count is +4.", "template")) == "Take insurance."


def test_voice_says_the_models_sentence_when_the_model_worded_the_advice():
    from bjds.app.advice import spoken_words
    sentence = "Hit. Sixteen is weak against a ten."
    assert spoken_words(Advice("hit", sentence, "llm")) == sentence
