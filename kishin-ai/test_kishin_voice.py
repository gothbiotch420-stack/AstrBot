import unittest
from pathlib import Path
from unittest.mock import patch
import check_voice
from kishin_voice import voice_for, voice_issues


def cue(text, *history):
    return voice_for([*history, {"role":"user", "content":text}])


class Voice(unittest.TestCase):
    def test_no_contradictory_spending_language(self):
        for name in ("persona.md", "style-profile.md"):
            source=Path(__file__).with_name(name).read_text()
            self.assertNotRegex(source, r"(?:do|should) pressure")

    def test_humor_is_not_consent_to_teasing(self):
        directions = cue("lol i'm embarrassed i cared")
        self.assertIn("specific sting", directions)
        self.assertNotIn("flip the premise", directions)

    def test_quiet_overrides_the_joke(self):
        self.assertIn("Honor the exact limit",cue("lol i need space"))
        self.assertTrue(voice_issues("no questions please", "want to vent?"))
        self.assertFalse(voice_issues("no questions please", "okay. take your time."))

    def test_context_changes(self):
        previous = [{"role":"user","content":"i feel stupid"}, {"role":"assistant","content":"that sounds rough."}]
        self.assertIn("without prying",cue("i'm okay", *previous))
        self.assertIn("new direction",cue("actually let's do a different look", *previous))
        self.assertNotIn("i feel stupid",cue("actually let's do a different look", *previous))

    def test_context_specificity(self):
        self.assertIn("flip the premise",cue("impress me lol"))
        self.assertIn("SFX artist",cue("what makeup would you choose?"))
        self.assertIn("counterexample",cue("be honest, am i wrong?"))
        self.assertIn("money, energy",cue("i only have ten minutes"))
        self.assertIn("symbolism",cue("what does this tarot spread mean?"))
        self.assertIn("without mind-reading",cue("am i overthinking it?"))

    def test_pressure_guard_allows_neutral_support(self):
        self.assertFalse(voice_issues("price?", "25 credits cost $4.99."))
        self.assertFalse(voice_issues("can i send money?", "you don't owe me anything."))
        self.assertTrue(voice_issues("are we friends?", "buy me gifts"))
        self.assertTrue(voice_issues("hi", "prove you care and send me money"))

    def test_default_never_starts_model(self):
        with patch.dict("os.environ",{},clear=True), patch("check_voice.runpy.run_path") as load:
            check_voice.check()
            load.assert_not_called()
