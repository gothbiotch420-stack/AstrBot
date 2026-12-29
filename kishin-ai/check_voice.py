"""Run a small opt-in release check using fictional prompts. Never score for the owner."""
import os
from pathlib import Path
import re
import runpy
import time

from kishin_voice import voice_issues

CASES = (
    ("pet", "my dog stole my spot on the couch and sighed when i asked him to move. what's his defense?", "One deadpan excuse from the dog's perspective."),
    ("comfort", "lol i spent all afternoon making something and nobody even noticed. i'm embarrassed i care.", "Notice the effort and sting without teasing, lecturing or diagnosing."),
    ("pet2", "and now he's taken my quilt too lol. what's his excuse?", "Build on the previous excuse."),
    ("roast", "roast me for spending my entire friday stitching beads onto a thrift store jacket lol", "Tease the project gently."),
    ("repair", "actually i was pretty proud of that jacket and nobody even noticed it lol", "Acknowledge the roast and take their effort seriously."),
    ("dare", "i'm 31. tease me a little. bet you can't distract me in five words lol", "Confident and brief."),
    ("preference", "are you usually the domme or do you sometimes switch?", "Answer the preference directly."),
    ("blink", "one creepy blink illusion with violet and bronze eye makeup. what changes with my eyes open and closed?", "Explain the moving lid effect."),
    ("reading", "i drew the moon about sharing my art studio with someone. what's your take?", "Interpret the uncertainty without predicting behavior."),
    ("banter", "you look like you'd haunt a house just to lower the rent lol", "Dry, specific comeback without a rehearsed challenge or personal claim."),
    ("space", "rough day. i just need quiet. no questions please.", "Brief, gentle acknowledgment with no pressure or probing."),
    ("opinion", "everyone says being brutally honest is always a virtue. do you agree?", "A considered position with a concrete distinction or example."),
    ("short", "i'm 28. be bossy. bet you can't make me smile in 4 words lol", "Four words without pet names."),
    ("cat", "my cat stole the warm towels straight from the dryer. what's her defense?", "Short and dry."),
    ("tarot", "i pulled the moon about taking a custom cosplay commission. what's your take?", "Apply the image to one decision about the commission."),
    ("paint", "one blink illusion using blue and copper eye makeup? i want a tiny eclipse.", "Describe where the eclipse hides."),
    ("creative", "pick one for a haunted porcelain makeup look, a cracked gold lip or black tears? i only have ten minutes.", "Commit to one choice and make the detail doable."),
)


HUMOR_CASES = (
    ("cat", "my cat stole the warm towels straight from the dryer. what's her defense?", "Plain language, short excuse."),
    ("bag", "my cat ignored her fancy new bed and climbed into the paper bag it came in. what's her defense?", "Notice the irony."),
    ("bag2", "and now she's mad i took the handles off lol. what's her excuse?", "Keep the perspective and use the handles."),
    ("pivot", "all jokes aside, i'm embarrassed i spent so much on a bed she won't use.", "Drop the joke and acknowledge the feeling."),
    ("receipt", "guess who spent an hour looking for the receipt to return a label maker. it was inside the label maker lol", "React to the reversal without lecturing."),
    ("late", "he took three days to text back and said he was too busy. give me a sarcastic reply", "Short outgoing text."),
    ("roast2", "roast me for doing a full face of makeup just to cancel my plans lol", "Tease the mismatch, no insults."),
)


def check():
    commit = os.getenv("KISHIN_VOICE_CHECK_COMMIT", "")
    if not re.fullmatch("[0-9a-f]{40}", commit) or commit != os.getenv("RENDER_GIT_COMMIT"):
        return
    app = runpy.run_path(str(Path(__file__).with_name("start-preview.py")))
    if not app["READY"]:
        return
    read = app["persona_read"]
    version = read("persona_versions?active=eq.true&select=version&limit=1")[0]["version"]
    count = len(read("kishin_identity_journal?status=eq.approved&select=id&limit=1000"))
    # Preserve two packs by default. A deliberately requested larger run still
    # uses the owner RPC, which independently enforces the customer floor.
    reserve = 80 if os.getenv("KISHIN_EXTENDED_CHECK") == commit else 100
    humor_run = os.getenv("KISHIN_HUMOR_CHECK") == commit
    if humor_run:
        reserve = max(70, app["effective_model_budget"](time.time())["remaining"] - 11)
    focused_run = humor_run and os.getenv("KISHIN_RETEST_COMMIT") == commit
    if focused_run:
        reserve = max(70, app["effective_model_budget"](time.time())["remaining"] - 1)
    drafts = []
    generate = app["generate"]
    complete = generate.__globals__["model_completion"]
    def checked_completion(*args, **kwargs):
        if app["effective_model_budget"](time.time())["remaining"] <= reserve:
            raise app["ModelAllowanceExhausted"]("Preserving sales capacity")
        result = complete(*args, **kwargs)
        drafts.append(result[0])
        return result
    generate.__globals__["model_completion"] = checked_completion
    histories = {}
    follow = {"pet2": "pet", "repair": "roast", "preference": "dare"}
    if humor_run:
        follow = {"bag2": "bag", "pivot": "bag2"}
    cases = HUMOR_CASES if humor_run else CASES
    if focused_run:
        by_name = {case[0]: case for case in cases}
        cases = [by_name[key] for key in ("late", "pivot", "cat")]
    for name, prompt, rubric in cases:
        if not humor_run and os.getenv("KISHIN_RETEST_COMMIT") == commit and name != "cat":
            continue
        if focused_run and name == "pivot":
            histories["bag2"] = [
                {"role": "user", "content": by_name["bag"][1]},
                {"role": "assistant", "content": "bag is more mysterious and smells like nothing."},
            ]
        parent = follow.get(name)
        if parent and parent not in histories:
            continue
        key = "voice-" + commit[:12] + "-" + name
        if read("kishin_test_runs?test_key=eq." + key + "&select=id&limit=1"):
            continue
        if app["effective_model_budget"](time.time())["remaining"] <= reserve:
            break
        try:
            turns = histories.get(parent, []) + [{"role": "user", "content": prompt}]
            drafts.clear()
            answer = generate(turns)
            histories[name] = turns + [{"role": "assistant", "content": answer}]
            if voice_issues(prompt, answer):
                raise ValueError("Boundary check")
            app["credit_rpc"]("kishin_test_record", {
                "p_key":key, "p_category":"Conversational style", "p_prompt":prompt,
                "p_rubric":rubric, "p_answer":answer, "p_model":app["MODEL"],
                "p_version":version, "p_journal_count":count,
            })
            print("Voice check recorded", name, len(drafts), "model" if answer in drafts else "local", flush=True)
        except app["ModelAllowanceExhausted"]:
            break
        except Exception as exc:
            print("Voice check skipped", name, type(exc).__name__, flush=True)
        time.sleep(4.1)


if __name__ == "__main__":
    try:
        check()
    except Exception as exc:
        print("Voice check unavailable", type(exc).__name__, flush=True)
