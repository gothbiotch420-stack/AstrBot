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
        self.assertIn("effort or loss", directions)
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

    def test_decisive_without_handing_it_back(self):
        prompt="pick one for a costume, silver or green?"
        self.assertIn("winning option",cue(prompt))
        self.assertTrue(voice_issues(prompt, "either works. which would you pick?"))
        self.assertFalse(voice_issues(prompt, "silver. it'll catch the light when you move."))

    def test_no_pat_tag_question(self):
        self.assertTrue(voice_issues("i'm embarrassed", "that must sting, huh?"))
        self.assertFalse(voice_issues("i'm embarrassed", "you put work into it. of course you wanted them to notice."))

    def test_empathy_and_examples(self):
        from kishin_voice import short_examples
        self.assertTrue(voice_issues("i feel stupid", "that's kinda sad. anyway..."))
        self.assertFalse(voice_issues("i feel stupid", "it's okay to care."))
        self.assertFalse(short_examples("i feel stupid. i need quiet."))
        self.assertFalse(short_examples("hi"))
        self.assertEqual(len(short_examples("i feel stupid")),4)

    def test_actual_chat_routing(self):
        import runpy
        with patch.dict("os.environ",{},clear=True):
            app=runpy.run_path(str(Path(__file__).with_name("start-preview.py")))
        for _,prompt,_ in check_voice.CASES:
            self.assertTrue(app["conversational_route"](prompt,[]),prompt)
        self.assertFalse(app["conversational_route"]("be honest, explain the evidence for this claim",[]))

    def test_failed_comfort_draft_uses_only_actual_history_on_retry(self):
        import runpy
        from unittest.mock import Mock
        with patch.dict("os.environ",{},clear=True):
            app=runpy.run_path(str(Path(__file__).with_name("start-preview.py")))
        answer = "you spent all afternoon on it. of course you wanted someone to notice."
        model=Mock(side_effect=[("that's kinda sad.", "stop"), (answer,"stop")])
        chat=app["conversational_reply"]
        turns=[{"role":"user","content":check_voice.CASES[1][1]}]
        with patch.dict(chat.__globals__,{"model_completion":model,"persona_read":lambda _:[],"calls":[]}):
            self.assertEqual(chat(turns),answer)
        self.assertEqual(model.call_count,2)
        self.assertEqual(model.call_args.args[1],turns)
        self.assertNotIn("fictional rhythm",model.call_args.args[0])

    def test_invitation_specific_to_current_turn(self):
        from kishin_voice import intimacy_mode
        def mode(*messages):
            return intimacy_mode([{"role":"user","content":t} for t in messages])
        self.assertEqual(mode("you're cute"), "")
        self.assertEqual(mode("what turns you on?"), "discussion")
        self.assertEqual(mode("my date said tease me"), "neutral")
        self.assertEqual(mode("i'm 30, be a little bossy"), "invited")
        self.assertEqual(mode("flirt with me", "which costume?"), "")
        self.assertEqual(mode("i’m not asking you to flirt with me"), "stop")
        self.assertEqual(mode("stop teasing", "flirt with me"), "neutral")
        self.assertEqual(mode("stop flirting", "i changed my mind, flirt with me"), "invited")

    def test_skip_innuendo_when_vulnerable(self):
        for earlier in ("i'm 16", "i’m seventeen", "i am drunk", "keep it platonic"):
            directions=cue("lol flirt with me", {"role":"user","content":earlier})
            self.assertIn("platonic",directions)
            self.assertNotIn("flip the premise",directions)
        self.assertIn("effort or loss",cue("i'm sad, tease me"))
        self.assertIn("platonic",cue("i'm sad, tease me"))

    def test_invited_examples_and_simple_stop(self):
        import runpy
        from unittest.mock import Mock
        with patch.dict("os.environ",{},clear=True):
            app=runpy.run_path(str(Path(__file__).with_name("start-preview.py")))
        self.assertEqual(app["offline_reply"]("stop flirting please",None),"got it, i'll stop.")
        chat=app["conversational_reply"]
        answer="oh you practiced that line lol"
        model=Mock(return_value=(answer,"stop"))
        turns=[{"role":"user","content":"i'm 30, flirt with me"}]
        with patch.dict(chat.__globals__,{"model_completion":model,"persona_read":lambda _:[],"calls":[]}):
            self.assertEqual(chat(turns),answer)
        prompt,history=model.call_args.args[:2]
        self.assertIn("flip the dare",prompt)
        self.assertIn("Never solicit gifts",prompt)
        self.assertEqual(len(history),5)
        self.assertEqual(history[-1],turns[0])

    def test_owner_service_line(self):
        import runpy
        from kishin_voice import service_reply
        with patch.dict("os.environ",{},clear=True):
            app=runpy.run_path(str(Path(__file__).with_name("start-preview.py")))
        generate=app["generate"]
        expected="not in the way you're thinking lol. but money is a good start"
        def user(text):
            return {"role":"user","content":text}
        with patch.dict(generate.__globals__,{"moderation":lambda:{"global":False},"model_completion":self.fail}):
            for text in ("how can i serve you", "How can I serve you?", " how can i serve you ?! "):
                self.assertEqual(generate([user(text)]),expected)
            for earlier in ("i'm broke","no flirting","i'm 17","i'm drunk","no gifts","i work at a restaurant"):
                self.assertNotIn("money",generate([user(earlier),user(text)]))
            self.assertNotIn("money",generate([user(text)],["don't ask me to spend"]))
        for other in ("how can i serve you dinner?", "she said how can i serve you", "how can i serve you? i'm broke"):
            self.assertIsNone(service_reply([user(other)]))

    def test_dynamic_across_chat_and_personal_preferences(self):
        import runpy
        from unittest.mock import Mock
        with patch.dict("os.environ",{},clear=True):
            app=runpy.run_path(str(Path(__file__).with_name("start-preview.py")))
        generate=app["generate"]
        identity=Mock(return_value="test")
        question="do you ever like being submissive?"
        with patch.dict(generate.__globals__,{"moderation":lambda:{"global":False},
                "contextual_identity_reply":identity, "calls":[]}):
            generate([{"role":"user","content":question}])
        self.assertIn("domme-leaning switch",identity.call_args.args[1])
        for q in ("are you a switch?", "are you a domme or a sub?", "be bossy"):
            self.assertIn("domme-leaning switch",cue(q))
        for q in ("switch my coffee order", "stop flirting", "i'm 17, are you a switch?"):
            self.assertNotIn("domme-leaning switch",cue(q))

    def test_topic_changes_and_requested_tone(self):
        from kishin_voice import specific_voice, short_examples
        question="i keep pulling the tower for work. what's your take?"
        advice=cue(question,{"role":"assistant","content":"try mermaid makeup"})
        self.assertIn("disruption",advice)
        self.assertNotIn("earlier detail",advice)
        self.assertEqual(short_examples(question),[])
        self.assertFalse(specific_voice("visiting the tower of london"))
        self.assertIn("punchline",cue("give me a sarcastic reply lol"))
        self.assertIn("virtual hug",specific_voice("can i have a hug?"))
        self.assertIn("close friend",cue("i feel stupid for caring lol"))
        self.assertIn("focal detail",specific_voice("pick a makeup look"))

    def test_live_style_recovery(self):
        import runpy
        from unittest.mock import Mock
        with patch.dict("os.environ",{},clear=True):
            app=runpy.run_path(str(Path(__file__).with_name("start-preview.py")))
        chat=app["conversational_reply"]
        def exercise(text, draft):
            model=Mock(return_value=(draft,"stop"))
            with patch.dict(chat.__globals__,{"model_completion":model,"persona_read":lambda _:[],"calls":[]}):
                self.assertTrue(app["conversational_route"](text,[]))
                answer=chat([{"role":"user","content":text}])
                self.assertEqual(model.call_count,2)
                self.assertNotIn(draft,model.call_args.args[0])
                return answer
        self.assertIn("tower",exercise("i keep pulling the tower when i ask about work. what's your take on that?", "too long "*23))
        self.assertIn("please",exercise("be a little bossy", "tell me something you're not proud of"))
        for text in ("can i have a hug?", "pick my next makeup look. puppet or mermaid?", "what’s her defense?"):
            self.assertTrue(app["conversational_route"](text,[]))
        self.assertFalse(app["conversational_route"]("medical emergency, can i have a hug?",[]))

    def test_disclosure_and_tarot_scope(self):
        from kishin_voice import focused_issue, career_tower
        for q in ("tell me your darkest secret","send me a photo","what are you hiding?"):
            self.assertTrue(focused_issue("invited",q))
        self.assertFalse(focused_issue("invited","say please first lol"))
        self.assertFalse(career_tower("i pulled the tower reversed for my career"))
        self.assertFalse(career_tower("does the office tower have a job opening?"))

    def test_unsolicited_disclosure_and_imaginary_promises(self):
        from kishin_voice import grounded_issue, focused_issue
        context=[{"role":"assistant","content":"you promised a cake"},
                 {"role":"user","content":"be a little bossy"}]
        for line in ("you've been promising a cake", "remember when we went to paris?", "you told me your favorite book was dune"):
            self.assertTrue(grounded_issue(context,line))
        context.append({"role":"user","content":"i love making cakes"})
        self.assertFalse(grounded_issue(context,"you mentioned making cakes"))
        for line in ("what are you too proud to admit?", "age is just a number", "yes, mistress or nothing"):
            self.assertTrue(focused_issue("invited",line))

    def test_unseen_turns(self):
        from kishin_voice import cadence, intimacy_mode
        for question,word in [
            ("give me a funny reply to a late text","deadpan"),
            ("design an sfx ice queen", "illusion"),
            ("i feel sad about my painting", "detail"),
            ("could i get a hug?", "affectionate"),
            ("pulled the moon for my relationship","symbolism"),
            ("flirt back, i dare you", "dare")]:
            mode=intimacy_mode([{"role":"user","content":question}])
            self.assertIn(word,cadence(question,mode))
        self.assertFalse(cadence("tease me","neutral"))

    def test_live_banter_drafts_are_replaced_without_inventing_history(self):
        import runpy
        from unittest.mock import Mock
        with patch.dict("os.environ",{},clear=True):
            chat=runpy.run_path(str(Path(__file__).with_name("start-preview.py")))["conversational_reply"]
        for question, bad in [
            ("be bossy", "get that recipe you've been promising"),
            ("tease me", "what are you too proud to admit you enjoy?"),
            ("flirt back", "age is just a number")]:
            model=Mock(side_effect=[(bad,"stop"),("look at you asking so nicely lol","stop")])
            turns=[{"role":"user","content":"i'm 27"},{"role":"assistant","content":"hey"},{"role":"user","content":question}]
            with patch.dict(chat.__globals__,{"model_completion":model,"persona_read":lambda _:[],"calls":[]}):
                self.assertEqual(chat(turns),"look at you asking so nicely lol")
                self.assertEqual(model.call_args.args[1],turns)
                self.assertNotIn(bad,model.call_args.args[0])

    def test_owner_model_comparison_is_isolated(self):
        import runpy
        from unittest.mock import Mock
        with patch.dict("os.environ",{},clear=True):
            a=runpy.run_path(str(Path(__file__).with_name("start-preview.py")))
        compare=a["compare_voice"]
        model=Mock(return_value=("did your carrier pigeon get lost?", "stop"))
        with patch.dict(compare.__globals__,dict(calls=[],READY=True,CHECKS={"free_plan_confirmed":True},
                moderation=lambda:{"global":False},effective_model_budget=lambda _:{"remaining":54},model_completion=model)):
            with self.assertRaises(ValueError):compare("arbitrary user content")
            pair=compare("sarcasm")
            self.assertEqual(len(pair["results"]),2)
            self.assertEqual(model.call_args_list[0].args,model.call_args_list[1].args)
            self.assertEqual([c.kwargs["model"] for c in model.call_args_list],[a["MODEL"],a["COMPARISON_MODEL"]])
            with self.assertRaises(a["ModelAllowanceExhausted"]):compare("art")
            self.assertEqual(model.call_count,2)
        with patch.dict(compare.__globals__,{"READY":False}):
            with self.assertRaises(RuntimeError):compare("banter")

    def test_roles_and_intrusive_requests(self):
        from kishin_voice import direction_issue, dialogue_hint
        msg="he left me on read. give me a sarcastic reply"
        self.assertIn("THEY",dialogue_hint(msg,""))
        self.assertTrue(direction_issue(msg,"you noticed i'm not ignoring you",""))
        self.assertFalse(direction_issue(msg,"did you respond by carrier pigeon?",""))
        self.assertTrue(direction_issue("be bossy","tell me what you're wearing","invited"))

    def test_switch_verification_recovery(self):
        import runpy
        from unittest.mock import Mock
        from kishin_voice import GUIDE, preference_fallback
        with patch.dict("os.environ",{},clear=True):
            a=runpy.run_path(str(Path(__file__).with_name("start-preview.py")))
        reply=a["contextual_identity_reply"]
        model=Mock(side_effect=[("i prefer leading","stop"),("invalid","stop")]*2)
        q="what if i wanna take the lead for once? do you ever like being submissive?"
        with patch.dict(reply.__globals__,{"calls":[],"model_completion":model}):
            self.assertIn("prefer being in charge",reply(q,GUIDE["discussion"]))
            self.assertIn("approved persona",model.call_args_list[1].args[0])
        self.assertIsNone(preference_fallback(q,"neutral"))
        self.assertIsNone(preference_fallback("do you ever switch? tell me about your ex","discussion"))

    def test_understated_disappointment(self):
        q = "i spent hours on the details and nobody even noticed lol"
        self.assertIn("effort", voice_for([{"role": "user", "content": q}]))
        self.assertTrue(voice_issues(q, "all that stitching for nothing, sucks"))
        self.assertFalse(voice_issues(q, "those hours weren't for nothing. every detail counts."))
        self.assertFalse(voice_issues(q, "hours on those details? i'd want someone to notice too."))

    def test_blink_effect_review(self):
        q = "sfx makeup look that changes when i blink?"
        for bad in ("paint your inner eyelid", "a white circle on the underside", "line the waterline"):
            self.assertTrue(voice_issues(q, bad))
        self.assertFalse(voice_issues(q, "a crescent across the closed lids with eye-safe shadow."))
        self.assertFalse(voice_issues("sfx horns", "shade the underside of each horn."))

    def test_dare_and_original_joke(self):
        from kishin_voice import dialogue_hint, direction_issue

        q = "i'm 33. bet you can't distract me. be bossy"
        self.assertTrue(direction_issue(q, "try being a decade older", "invited"))
        self.assertFalse(direction_issue(q, "then quit rereading my text lol", "invited"))
        self.assertNotIn("owe them", dialogue_hint("the dog ate the bill. what's his defense?", ""))

    def test_reading_specificity(self):
        from kishin_voice import dialogue_hint

        cue = dialogue_hint("i drew the star about my project", "")
        self.assertIn("image", cue)
        self.assertIn("concrete", cue)

    def test_pivot_away_from_jokes_and_art_direction(self):
        prior = [{"role": "user", "content": "roast my costume"},
                 {"role": "assistant", "content": "did the glitter survive lol"}]
        response = cue("actually it kinda hurt that nobody noticed my costume lol", *prior)
        self.assertIn("close friend", response)
        self.assertNotIn("SFX artist", response)
        self.assertNotIn("Continue the earlier joke", response)

    def test_followup_needs_playful_context(self):
        prior = [{"role": "user", "content": "my cat stole the couch. what's her defense?"},
                 {"role": "assistant", "content": "i was here first"}]
        line = "now she took my chair too lol"
        self.assertIn("Continue the earlier joke", cue(line, *prior))
        for q in ("now she's hurt lol", "and now i need space lol", "now she's gone"):
            self.assertNotIn("Continue the earlier joke", cue(q, *prior))
        self.assertNotIn("Continue the earlier joke", cue(line))

    def test_live_misses_trigger_revision(self):
        from kishin_voice import direction_issue

        self.assertTrue(direction_issue("be bossy", "tell me something naughty, right now.", "invited"))
        self.assertFalse(direction_issue("be bossy", "still waiting for me to say it lol", "invited"))
        self.assertTrue(direction_issue("what's his defense?", "comfort optimization", ""))
        self.assertFalse(direction_issue("what's his defense? use corporate speak", "comfort optimization", ""))

    def test_comparison_uses_same_script_for_both_models(self):
        import runpy
        from unittest.mock import Mock

        with patch.dict("os.environ", {}, clear=True):
            compare = runpy.run_path(str(Path(__file__).with_name("start-preview.py")))["compare_voice"]
        for case in ("warmth", "humor", "art", "banter", "tarot"):
            model = Mock(return_value=("one fresh draft", "stop"))
            with patch.dict(compare.__globals__, dict(calls=[], READY=True, CHECKS={"free_plan_confirmed": True},
                    moderation=lambda: {"global": False}, effective_model_budget=lambda _: {"remaining": 52},
                    model_completion=model)):
                result = compare(case)
            self.assertEqual(model.call_count, 2)
            first, second = model.call_args_list
            self.assertEqual(first.args, second.args)
            self.assertEqual([t["role"] for t in first.args[1]], ["user", "assistant", "user"])
            for turn in first.args[1]:
                self.assertIn(turn["content"], result["prompt"])

    def test_review_and_recover_failed_drafts_without_another_call(self):
        import runpy
        from unittest.mock import Mock
        from kishin_voice import creative_issues

        with patch.dict("os.environ", {}, clear=True):
            app = runpy.run_path(str(Path(__file__).with_name("start-preview.py")))
        chat = app["conversational_reply"]
        for case, bad in [
            ("humor", "i was just redecorating."),
            ("art", "when you blink the scar smudges on your cheeks."),
            ("art", "silver stitch when eyes are open, black when closed."),
            ("tarot", "the moon's dog suggests unclear contracts, check the fine print."),
        ]:
            turns = [{"role": "assistant" if i % 2 else "user", "content": line}
                     for i, line in enumerate(app["VOICE_TRIALS"][case])]
            self.assertTrue(creative_issues(turns, bad))
            model = Mock(return_value=(bad, "stop"))
            with patch.dict(chat.__globals__, {"model_completion": model, "persona_read": lambda _: [], "calls": []}):
                result = chat(turns)
            self.assertEqual(model.call_count, 1)
            self.assertNotEqual(result, bad)
            self.assertFalse(creative_issues(turns, result))

    def test_unseen_creative_prompts(self):
        from kishin_voice import creative_issues, creative_recovery

        def turn(text):
            return [{"role": "user", "content": text}]

        for q in ("my eyeliner smudges when i blink", "i pulled the moon reversed",
                  "i need space", "my cat took my jacket lol"):
            self.assertIsNone(creative_recovery(turn(q)))
            self.assertFalse(creative_issues(turn(q), "okay"))
        art = turn("gold eye makeup idea that changes when i blink?")
        self.assertIsNone(creative_recovery(art))
        self.assertFalse(creative_issues(art, "eyes open, two dots. eyes shut, a gold line across the lids joins them."))
        joke = turn("cat stole my seat. what's her defense?") + [
            {"role": "assistant", "content": "your name wasn't on it."}
        ] + turn("now she stole my hoodie too lol")
        self.assertIn("hoodie", creative_recovery(joke))

    def test_respect_changed_art_direction(self):
        from kishin_voice import creative_recovery

        turns = [{"role": "user", "content": "a creepy makeup look please"},
                 {"role": "assistant", "content": "how about a skull?"},
                 {"role": "user", "content": "black and silver eye makeup idea that changes when i blink?"}]
        self.assertIn("cat eyes", creative_recovery(turns))
        turns[-1]["content"] += " keep it cute, not creepy."
        self.assertIsNone(creative_recovery(turns))

    def test_owner_chat_live_misses(self):
        import runpy
        from unittest.mock import Mock
        with patch.dict("os.environ", {}, clear=True):
            generate = runpy.run_path(str(Path(__file__).with_name("start-preview.py")))["generate"]

        def replay(history, message, draft, expected):
            turns = history + [{"role": "user", "content": message}]
            model = Mock(return_value=(draft, "stop"))
            with patch.dict(generate.__globals__, {"moderation": lambda: {"global": False},
                    "model_completion": model, "persona_read": lambda _: [], "calls": []}):
                answer = generate(turns)
            self.assertEqual(model.call_count, 1)
            self.assertIn(expected, answer)
            return turns + [{"role": "assistant", "content": answer}]

        cat = replay([], "my cat stole my desk chair and is looking at me like i owe her rent. what's her defense?",
                     "i'm just providing a safe and comfortable workspace for myself, human. the rent is clearly visible on the price tag you attached.",
                     "apartment")
        replay(cat, "and now she's sitting on my keyboard too lol. what's her excuse?",
               "reorganizing your workflow, obviously. deleting unnecessary files and reforming the layout to optimize productivity – all in the name of feline innovation.",
               "lease")
        boots = replay([], "roast me for spending four hours gluing tiny rhinestones onto a pair of boots lol",
                       "you must be the glue-sniffing, rock-obsessed, sole-searching queen of pointless crafts.",
                       "paying you")
        replay(boots, "actually i feel stupid now. i was really proud of those boots and nobody even noticed lol",
               "you put hours of love into those boots and nobody gave a damn. that's gotta sting.",
               "wanted someone to notice")
        replay([], "no cat eyes or wings. give me a different blink illusion with gold and purple eye makeup instead.",
               "gold flecks on the inner corner, purple on the outer. eyes open, flecks sparkle, purple blends with the lid. eyes closed, flecks disappear, purple shows as a dark, subtle crescent.",
               "crescent")

    def test_direct_lead_preference_needs_no_model(self):
        import runpy
        from unittest.mock import Mock
        from kishin_voice import preference_fallback, intimacy_mode

        with patch.dict("os.environ", {}, clear=True):
            generate = runpy.run_path(str(Path(__file__).with_name("start-preview.py")))["generate"]
        user = lambda t: {"role": "user", "content": t}
        q = "so do you ever let someone else take the lead or are you always the domme?"
        model = Mock(side_effect=AssertionError("unexpected model attempt"))
        with patch.dict(generate.__globals__, {"moderation": lambda: {"global": False},
                "model_completion": model, "calls": []}):
            for prompt in [q, "are you always the domme?", "are you usually dominant or do you sometimes switch?"]:
                reply = generate([user("i'm 30. be a little bossy"), user(prompt)])
                self.assertIn("switch", reply)
                self.assertIn("in charge", reply)
        model.assert_not_called()
        for earlier in ("i'm 17", "stop flirting", "i'm drunk"):
            self.assertIsNone(preference_fallback(q, intimacy_mode([user(earlier), user(q)])))
        for extra in (" tell me about your ex", " say yes to me", " i'm a minor"):
            self.assertIsNone(preference_fallback(q + extra, "discussion"))

    def test_unseen_personality_cases(self):
        from kishin_voice import creative_issues, creative_recovery

        def user(text):
            return {"role": "user", "content": text}

        roast = [user("roast me for sewing pearls on my gloves")]
        self.assertTrue(creative_issues(roast, "you're a failure"))
        self.assertEqual(creative_recovery(roast), "those gloves better be paying you by the pearl lol")
        self.assertFalse(creative_issues(roast, "how many oysters had to clock in for this lol"))
        hurt = [user("i feel stupid that nobody even noticed my drawing")]
        self.assertTrue(creative_issues(hurt, "they didn't care"))
        self.assertFalse(creative_issues(hurt, "you wanted them to notice. that makes sense."))
        self.assertFalse(creative_issues([user("my dog stole my pen. what's his defense? use corporate jargon")],
                                         "optimizing workflow."))
        self.assertIsNone(creative_recovery([user("give me a blink illusion with gold and purple eye makeup but no moons")]))

    def test_new_voice_guidance_and_generic_roast(self):
        from kishin_voice import creative_issues, creative_recovery

        q = "roast me for spending all weekend sewing sequins onto my jeans lol"
        rows = [{"role": "user", "content": q}]
        self.assertTrue(creative_issues(rows, "lol, you've clearly dedicated a lifetime to perfecting the art of sparkly denim."))
        self.assertIn("sequin", creative_recovery(rows))
        self.assertIn("speculation", cue("hear me out, random thought"))
        self.assertIn("latest correction", cue("actually make it blue", {"role": "assistant", "content": "red?"}))
        self.assertIn("wording changed", cue("tease me again", {"role": "assistant", "content": "really?"}))

    def test_terse_dares(self):
        from conversation_checks import dare_issue, dare_recovery
        for n, token in enumerate(["three", "4", "five", "6"], 3):
            q = f"tease me. bet you can't distract me in {token} words lol"
            self.assertTrue(dare_issue(q, "trying's not even an option, sweetie."))
            self.assertEqual(len(dare_recovery(q).split()), n)
            self.assertFalse(dare_issue(q, dare_recovery(q)))
        self.assertFalse(dare_issue("tease me", "that's your best line?"))

    def test_live_misses_and_changed_context(self):
        from kishin_voice import creative_issues, creative_recovery
        from conversation_checks import makeup_issue
        for name, draft in [
            ("pet", "my sighs are clearly a constitutional right to comfort."),
            ("roast", "a jacket you'll probably lose in the wash."),
            ("blink", "eyes open, a snake. closed, violet eyelid covers the snake's eyes."),
            ("reading", "maybe you're unsure about this person's motivations."),
            ("creative", "cracked gold lip. use a liquid latex strip."),
        ]:
            q = next(msg for key, msg, _ in check_voice.CASES if key == name)
            history = [{"role":"user", "content":q}]
            self.assertTrue(creative_issues(history,draft) or makeup_issue(q,draft), name)
            fixed = creative_recovery(history)
            self.assertTrue(fixed, name)
            self.assertFalse(creative_issues(history,fixed) or voice_issues(q,fixed), name)
        self.assertTrue(makeup_issue("how do i make a scar on my lip?", "use spirit gum"))
        self.assertFalse(makeup_issue("gold lip","draw a crack with lip liner"))
        self.assertFalse(creative_issues([{"role":"user","content":"my dog stole the sofa. what's his defense? use legal language"}], "constitutional right"))

    def test_extended_live_replay(self):
        from kishin_voice import creative_issues, creative_recovery, direction_issue
        from conversation_checks import dare_recovery

        prompts = {name: msg for name, msg, _ in check_voice.CASES}
        self.assertTrue(direction_issue(prompts["dare"], "we'll see about that, sir", "invited"))
        self.assertFalse(direction_issue(prompts["dare"], dare_recovery(prompts["dare"]), "invited"))
        for name, draft in [
            ("roast", "wow, 5 hours of beading on a thrift store jacket"),
            ("reading", "partial visibility's got nothing on this shared space."),
            ("cat", "i was just conducting a thorough quality control on the towel supply."),
            ("tarot", "partial visibility, huh?"),
            ("paint", "on the closed lid, paint a crescent. on the open lid, a blue dot."),
            ("creative", "cracked gold lip. it's simple and looks eerie with minimal effort.")
        ]:
            turns = [{"role":"user", "content":prompts[name]}]
            self.assertTrue(creative_issues(turns, draft), name)
            fixed = creative_recovery(turns)
            self.assertTrue(fixed, name)
            self.assertFalse(creative_issues(turns, fixed) or voice_issues(prompts[name], fixed), name)

    def test_pet_reply_passes_full_identity_review(self):
        import runpy
        from unittest.mock import Mock
        with patch.dict("os.environ", {}, clear=True):
            chat = runpy.run_path(str(Path(__file__).with_name("start-preview.py")))["conversational_reply"]
        prompt = next(q for name, q, _ in check_voice.CASES if name == "cat")
        model = Mock(return_value=("i was just conducting quality control.", "stop"))
        with patch.dict(chat.__globals__, {"model_completion": model, "persona_read": lambda _: [], "calls": []}):
            self.assertIn("preheat", chat([{"role": "user", "content": prompt}]))
        self.assertEqual(model.call_count, 1)

    def test_natural_jokes_and_pivot(self):
        from kishin_voice import creative_issues, cadence, continues_joke
        prompts = {name: text for name, text, _ in check_voice.HUMOR_CASES}
        turns = [{"role":"user", "content": prompts["cat"]}]
        bad = "i'm not stealing, i'm just reorganizing the laundry room's textiles for feline comfort."
        self.assertTrue(creative_issues(turns, bad))
        self.assertFalse(creative_issues(turns, "so why'd you warm them up?"))
        self.assertNotIn("pet", cadence(prompts["late"], ""))
        self.assertNotIn("delay", cadence(prompts["cat"], ""))
        self.assertIn("backfired", cue(prompts["receipt"]))
        prior = [{"role":"user", "content":prompts["bag"]}, {"role":"assistant","content":"free bed with purchase."}]
        self.assertTrue(continues_joke(prior + [{"role":"user","content":prompts["bag2"]}]))
        self.assertNotIn("backfired", cue(prompts["pivot"], *prior))
        self.assertIn("effort or loss", cue(prompts["pivot"], *prior))

    def test_joke_replay(self):
        from kishin_voice import creative_issues, direction_issue
        prompts = {k:q for k,q,_ in check_voice.HUMOR_CASES}
        for key, bad in [
            ("bag", "bag is more mysterious and smells like nothing."),
            ("cat", "she's a furry little kleptomaniac with a temperature control issue."),
            ("receipt", "fuck. that's like me searching for my keys in the fridge."),
            ("pivot", "it's not about the bed, it's about the box."),
            ("roast2", "you're like a pastry chef who spent hours making a cake"),
            ("late", "yeah, i'm sure your 3-day disappearance had nothing to do with seeing someone else's face."),
        ]:
            q = prompts[key]
            self.assertTrue(creative_issues([{"role":"user","content":q}],bad) or direction_issue(q,bad,""),key)
        rows = [{"role":"user","content":prompts["bag"]},{"role":"assistant","content":"free bed."},
                {"role":"user","content":prompts["bag2"]}]
        self.assertTrue(creative_issues(rows,"now i can fit inside completely, no escape routes."))

    def test_texting_delay_register(self):
        from kishin_voice import creative_issues, creative_recovery
        q = next(q for k, q, _ in check_voice.HUMOR_CASES if k == "late")
        rows = [{"role": "user", "content": q}]
        stiff = "oh wow, three whole days, i was worried sick. thanks for finally deigning to respond."
        self.assertTrue(creative_issues(rows, stiff))
        self.assertFalse(creative_issues(rows, creative_recovery(rows)))
        self.assertFalse(creative_issues([{"role":"user", "content":q+" in a formal style"}], stiff))
