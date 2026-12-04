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
    assert spoken == ["Hit. 16 against 10."] and s.chosen == [("hit", "voice", 7)]


def test_when_voice_cannot_tell_the_move_the_session_shows_the_buttons():
    s = FakeSession()
    v, _ = link(["uh what", "banana"], s)
    v(ADVICE, "turn", frozenset({"hit", "stand"}), 3)
    v.wait()
    assert s.chosen == [] and s.failed == [(3, ("uh what", "banana"))]


def test_a_new_turn_is_skipped_while_one_is_still_running():
    s = FakeSession()
    started = []
    v = VoiceLink(speak=lambda t: None, listen=lambda: started.append(1) or "stand", log=lambda r: None)
    v.attach(s)
    v._busy.acquire()                     # a turn is in progress
    v(ADVICE, "turn", frozenset({"hit", "stand"}), 1)
    v._busy.release()
    v.wait()
    assert started == [] and s.chosen == []
