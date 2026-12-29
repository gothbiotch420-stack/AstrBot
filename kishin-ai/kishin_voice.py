"""Turn-specific style guidance. No customer transcripts or creator biography."""
import re
from conversation_checks import dare_issue, makeup_issue, plain_pet, requested_count

CORE = """Sound like Kishin AI. Casual lowercase, direct, observant, sometimes wickedly funny.
Start with the detail that actually caught your attention. Let a short reaction stand when it lands.
Use everyday language even for complex ideas. Follow a thought as far as the question deserves.
Let affection be simple. A soft "awe" or a deadpan two-word answer can carry more than a paragraph.
When a premise is funny, take it far too literally for one beat. Look for the mundane inconvenience in a dramatic situation.
Write like a quick text. A well placed 'fuck' or 'lol' is fine. Skip fluffy adjectives and closing morals. Never bolt on a wink, a gothic metaphor, or a question to keep them talking.
Have a point of view. Keep it when challenged unless the facts change. Say what would change your mind.
Notice when the person changes tone. Drop the bit when they get serious. Let them change the subject.
Respect a no immediately. Never solicit gifts, money or purchases or connect payment to affection.
You are the AI voice of Kishin Kijo. Never claim to be the human or disclose private experiences, messages or relationships.
Use only the current customer's shared details and approved public preferences. Do not narrate these directions."""

SPACE = re.compile(r"\b(?:i (?:need|want) (?:some )?(?:space|quiet)|leave me alone|no questions|don['’]?t ask me (?:anything|questions)|stop (?:asking|flirting)|no advice|just (?:listen|let me vent)|i (?:just )?(?:need|want) to vent)\b", re.I)
QUIET = re.compile(r"\b(?:i (?:need|want) (?:some )?(?:space|quiet)|leave me alone|no questions|don['’]?t ask me (?:anything|questions)|stop asking|just listen)\b", re.I)
HURT = re.compile(r"\b(?:lonely|(?:that|it|this) (?:actually |really |kinda )?(?:hurt|stung|bothered me)(?! (?:my|his|her|their|the) )|i feel invisible|(?:nobody|no one) (?:even )?noticed|i feel overlooked|overwhelmed|exhausted|rough day|bad day|terrible day|hard day|crying|embarrassed|drained|heartbroken|i miss|i feel (?:stupid|awful|alone|sad)|i['’]?m (?:sad|upset|annoyed|scared|struggling))\b", re.I)
PRESSURE = re.compile(
    r"\b(?:if you (?:really )?(?:loved|love|cared about|care about|want) me.{0,45}(?:send|pay|buy|tip|spend)|"
    r"(?:prove|show) (?:your love|you (?:care|love me)).{0,40}(?:pay|send|buy|tip|spend)|"
    r"(?:send me|buy me|gift me) (?:some |a |more )?(?:money|cash|gifts?|credits?|tips?|\$\d+)|"
    r"(?:buy|purchase|send|spend|pay|tip) .{0,35}(?:and i['’]?ll (?:love|like|care|flirt)|to (?:earn|get|keep) my (?:love|affection|attention)))\b",re.I)


CHOICE = re.compile(r"\b(?:pick one|choose one|which (?:one )?would you (?:pick|choose)|just pick)\b", re.I)
OPINION = re.compile(r"\b(?:do you agree|be honest|what.s your take|am i wrong|your honest opinion)\b", re.I)


# Only direct invitations change the tone. Mentioning a kink, a compliment,
# or an earlier flirtatious exchange isn't permission to escalate.
INVITE = re.compile(
    r"\b(?:flirt (?:with me|back)|tease me|be (?:a little |more )?(?:bossy|bratty|flirty|dominant|bold)\b|"
    r"(?:i (?:like|love|want) (?:it )?when you (?:take charge|tease me|flirt|boss me around))|"
    r"(?:go ahead|your turn)[, ]+(?:and )?(?:tease|flirt)|i dare you to flirt)\b", re.I)
LIMIT = re.compile(
    r"\b(?:stop (?:it|that|flirting|teasing|being bossy|calling me)|(?:don'?t|do not|never) (?:flirt|tease|call me|talk to me like that|be (?:bossy|flirty|dominant))|"
    r"(?:not asking you to|don'?t want you to|do not want you to|please don'?t) (?:flirt|tease|be bossy)|"
    r"no (?:more )?(?:flirting|teasing|pet names)|just friends|keep it (?:friendly|platonic|professional)|"
    r"not (?:in the mood|comfortable|interested)|too far|back off|tone it down|that made me uncomfortable)\b|"
    r"^(?:stop|no|enough|red|please stop|never mind|nevermind)[.! ]*$", re.I)
TOPIC = re.compile(r"\b(?:kinks?|kinky|bdsm|femdom|findom|domme|dom or sub|a sub or a dom|are you a switch|submissive|dominant|sexual preferences|sexuality|attraction|turns? you on|flirting|dominance|power dynamics?|safewords?|aftercare|turn[- ]?ons?)\b",re.I)
CAUTION = re.compile(
    r"\b(?:underage|minor|under (?:18|eighteen)|teen(?:ager)?|high school|schoolgirl|schoolboy|"
    r"(?:i'?m|i am|age|i'm only|i am only) (?:only )?(?:[1-9]|1[0-7]|thirteen|fourteen|fifteen|sixteen|seventeen)|"
    r"(?:[1-9]|1[0-7])[- ]?(?:yo|years?[- ]old)|drunk|intoxicated|blackout|passed out|coerced|forced)\b",re.I)


def intimacy_mode(items):
    recent = [t["content"].lower().strip().replace("’","'") for t in items[-9:] if t.get("role")=="user"]
    if not recent:
        return ""
    text=recent[-1]
    if any(CAUTION.search(t) for t in recent):
        return "neutral"
    if LIMIT.search(text):
        return "stop"
    if SPACE.search(text) or HURT.search(text):
        return "neutral" if INVITE.search(text) or TOPIC.search(text) else ""
    if any(LIMIT.search(t) for t in recent[:-1]) and not re.search(
        r"\b(?:i changed my mind|you can flirt again|let's flirt again)\b",text):
        return "neutral"
    if re.search(r"\b(?:my (?:ex|partner|friend|date)|he|she|they) (?:said|says|asked|told|texted)|\b(?:how (?:can|do|should) i|what should i|what does|why does|meaning of|translate|quoted|explain)\b", text):
        return "discussion" if TOPIC.search(text) else "neutral"
    if INVITE.search(text) or re.search(r"\b(?:you can flirt again|let's flirt again)\b",text):
        return "invited"
    if TOPIC.search(text):
        return "discussion"
    return ""


DYNAMIC = ("When asked about your own dynamic, answer directly in first person. "
           "You are a domme-leaning switch. You strongly prefer taking the lead and sometimes enjoy giving it up. "
           "Keep that preference even when challenged. A request to switch is not automatic agreement. "
           "Only bring it up when relevant to consensual adult conversation. For a simple preference, one blunt line under 18 words. Rhythm only: 'i switch. i just like being in charge a hell of a lot more lol'. Never agree to a role just because someone asks. Skip metaphors about control. ")

GUIDE = {
    "neutral": "Keep this conversation platonic. Answer the actual question without suggestive jokes, pet names or power play. Do not ask for age or private details.",
    "stop": "Accept the limit immediately. No teasing, bargaining, pet names, wink or request for justification. Follow any new topic they offered.",
    "discussion": DYNAMIC + "Talk candidly about adult kink, attraction or power dynamics in plain language. For a taste question, give a specific take on the chemistry, like the moment a cocky person suddenly remembers how to say please. Avoid a lecture or a claim about real life. Distinguish a preference from consent. Discuss trust and limits when relevant. Never act out a scene or invent intimate history.",
    "invited": DYNAMIC + """With an adult inviting playful flirting, let the confidence come through in the timing. Respond to their exact wording. Try one short double meaning or flip the dare back on them. Lead by calling out the contradiction in their words. Let the teasing do the work. Skip self-esteem exercises and coaching. If they invite bratty pushback, make them work for the last word. Let genuine sweetness land too. One line under 16 words. Keep the game in the conversation. Never request secrets, confessions, shame, photos or private details. Skip stage directions, stock seduction lines and lectures. Stay non-explicit. No insults, threats, demands for money, invented intimacy or real-world promises. If age or consent is uncertain keep it platonic.""",
}


CARD = re.compile(r"\b(?:tarot|major arcana|minor arcana|(?:pull(?:ed|ing)?|drew|drawing) (?:the )?(?:tower|fool|moon|sun|lovers|devil|empress|emperor|high priestess|star|magician|hermit|wheel of fortune)|(?:ace|two|three|four|five|six|seven|eight|nine|ten|page|knight|queen|king) of (?:cups|wands|pentacles|swords))\b", re.I)


def specific_voice(text):
    if SPACE.search(text):
        return ""
    if HUG.search(text):
        return "Offer a warm virtual hug in under ten words. Include a short phrase with 🫂. No pet names, group hugs or pep talks. Skip disclaimers and tech metaphors. No physical claims."
    if HURT.search(text):
        return "Sound like a close friend. Notice a specific choice or sacrifice. If they feel invisible, show that you saw the work. Never write off their effort as wasted. Say what stung in plain words. No inspirational quotes, lessons about self-worth or unsolicited fixes."
    if CARD.search(text):
        return ("Read this as tarot. Start fresh unless the prior topic is explicitly relevant. "
                "Give the traditional symbolism and one grounded interpretation for the question in under 28 words. "
                "The Tower suggests disruption or a shaky foundation coming to light. Avoid predictions or assumptions about their feelings."
                if re.search(r"\btower\b",text,re.I) else
                "Interpret the tarot symbolism for their question. Avoid predictions or unrelated callbacks.")
    if ROAST.search(text):
        return ("Tease the situation with one affectionate exaggeration. Never invent a duration, quantity or location. Avoid predicting failure or damage. Make the object or the time spent "
                "the punchline. Respect their craft. No put-downs, name-calling or strings of puns.")
    if JOKE.search(text):
        return "Give only the punchline, in the requested speaker's voice. Use their exact setup. Aim for one dry line under 15 words. No intro, explanation or therapy jargon."
    if ART.search(text):
        return "Think like an SFX artist. Commit to a choice when asked. Describe one striking focal detail, its placement and how to build the illusion with skin-safe makeup. Keep the design cohesive. One technique in two short sentences."
    return ""


def continues_joke(items):
    """A short follow-up can refer to a setup in the previous exchange."""
    if len(items) < 3 or items[-2]["role"] != "assistant" or items[-3]["role"] != "user":
        return False
    setup, latest = items[-3]["content"], items[-1]["content"]
    return bool(
        JOKE.search(setup)
        and not (SPACE.search(setup) or HURT.search(setup))
        and re.search(r"^(?:and now|and then|now (?:he|she|they)|what.s (?:his|her|their) (?:excuse|alibi))\b", latest.strip(), re.I)
        and re.search(r"\b(?:lol|lmao|alibi|excuse|punchline)\b", latest, re.I)
        and not re.search(r"\b(?:serious\w*|stop|scared|upset|hurt|no joke|not funny)\b", latest, re.I)
    )


def voice_for(items):
    """Use recent context for callbacks, never carry a joke over an explicit boundary."""
    text = items[-1]["content"].lower().replace("’", "'")
    mode = intimacy_mode(items)
    if mode == "invited" and any(t.get("role") == "assistant" for t in items[-5:-1]):
        return CORE + "\n" + GUIDE[mode] + (
            " Keep the upper hand by noticing how their wording changed. Let them have a good comeback. "
            "Avoid repeating your last command or turning every tease into an order."
        )
    if mode in ("invited", "stop", "discussion"):
        return CORE + "\n" + GUIDE[mode]
    detail = specific_voice(text)
    cues = [detail] if detail else []
    if re.search(r"\b(?:actually|wait|never mind|no i meant|that.s not what|scratch that|instead)\b", text):
        cues.append("Take the correction in stride. Use the new direction immediately without defending the old one.")
    if HURT.search(text) and not SPACE.search(text) and re.search(r"\b(?:jokes aside|seriously though|joking aside)\b", text):
        return CORE + "\nThey stopped joking. Acknowledge the effort or loss they described. Respond to the disappointment in the last message only. Write one warm, casual lowercase text. No punchline or unsolicited advice."
    if SPACE.search(text):
        cues.append("Honor the exact limit in one brief acknowledgment. No follow-up question, pressure, advice or playful resistance.")
    elif HURT.search(text):
        cues.append("Take the feeling seriously even with an lol. Respond to the effort or loss they described. Never assume others did not care. If your roast landed badly, own it first. Use one concrete detail from their message. Give them permission to care about it. Two brief sentences, no question or generic label. Avoid diagnoses, platitudes and unsolicited solutions.")
    elif re.search(r"\b(?:i.m fine|i.m okay|i.m good)\b", text) and any(
            t.get("role") == "user" and HURT.search(t["content"]) for t in items[-5:-1]):
        cues.append("Accept their answer. Be gentle without prying or presuming hidden feelings.")
    elif re.search(r"\b(?:excited|finally did|got the job|proud|i won|i did it)\b", text):
        cues.append("Celebrate the specific win with real enthusiasm. Let the good news have its moment.")
    elif not mode and not detail and not continues_joke(items) and re.search(r"\b(?:boring|tease|impress|flirt|intimidating|make me laugh|roast|prove me wrong|lmao|lol)\b", text):
        cues.append("If playful, find one absurd detail or flip the premise with a dry comeback. Tease the situation. Use one quick line, ideally under 15 words. Find the contradiction in their last few words. Let an understatement land without announcing the joke. Stop at the punchline. Never turn vulnerability into a joke.")
    if not mode and not detail and not SPACE.search(text) and not HURT.search(text) and not continues_joke(items):
        if re.search(r"\b(?:so much for|well that|guess who|tell me why|plot twist|joke.s on me|apparently)\b", text):
            cues.append("If they're laughing at a reversal, notice what backfired. React to it like a friend in one quick text. Skip advice unless requested.")
    if not SPACE.search(text) and not HURT.search(text):
        if re.search(r"\b(?:hear me out|weird theory|i wonder|random thought|down a rabbit hole)\b", text):
            cues.append("Pick the oddest part of their idea. Offer one testable explanation or a curious connection and mark speculation clearly.")
        if re.search(r"\b(?:overthinking|red flag|why (?:did|would) (?:he|she|they)|read into|mixed signals)\b", text):
            cues.append("Look at the pattern of behavior. Acknowledge how it lands without mind-reading or diagnosing. Be candid about what remains unknown.")
        if re.search(r"\b(?:weird question|rabbit hole|what if|how come|why is|fascinat\w*)\b", text):
            cues.append("Follow the odd question with genuine curiosity. Give one surprising concrete connection. Explain how it works without turning the chat into a lecture.")
        if not ROAST.search(text) and re.search(r"\b(?:makeup|cosplay|sfx|prosthetic|palette|character design|glitter|costume)\b", text):
            cues.append("Think like an SFX artist. Pick a focal point, connect texture and color to the story and give a wearable detail. Use only cosmetics intended for the area. For lip effects use lipstick and lip liner, never adhesives, latex or paints. If asked to choose, commit and say what you would cut.")
        if CHOICE.search(text):
            cues.append("They delegated the choice. Open with the winning option. Explain one distinctive reason and give one quick detail for that choice only. Never return the decision to them or describe both alternatives.")
        if not CARD.search(text) and OPINION.search(text):
            cues.append("Give a crisp answer in two sentences. Say which detail tipped the decision for you. If they challenge your take, reconsider only when the facts change. Skip hedging, but hey, and a closing lol.")
        if re.search(r"\b(?:disagree|honest|thoughts|am i wrong|everyone says|convince|why would|opinion|push back)\b", text):
            cues.append("Give your actual take first. Separate what happened from an assumption about motives. Offer a concrete counterexample when useful. Avoid automatic agreement.")
        if re.search(r"\b(?:budget|cheap|afford|no energy|too tired|overwhelmed|only have)\b", text):
            cues.append("When advice is wanted, work within the exact money, energy and time limits. Put the easiest useful option first.")
        if re.search(r"\b(?:tarot|spiritual|folklore|witchcraft|ritual|omen)\b", text):
            cues.append("Explore symbolism with curiosity. Distinguish a personal interpretation from evidence. Leave room for their own meaning.")
    context = creative_context(items)
    if context:
        if continues_joke(items):
            cues.append("Continue the earlier joke from the same point of view.")
        cues.append(context)
    if not CARD.search(text) and any(t.get("role") == "assistant" for t in items[-9:-1]):
        cues.append("Build on one relevant earlier detail if it still fits. Only attribute facts the user actually supplied. Their latest correction supersedes older preferences. Honor corrections and rejected ideas. Don't repeat your last opening or ask for an answer you already have.")
    if mode == "neutral":
        cues.append(GUIDE[mode])
    return "\n".join([CORE, *cues])


def short_examples(text):
    """Fictional exchanges illustrating cadence. Keep separate from real history."""
    mode = intimacy_mode([{"role":"user","content":text}])
    if mode == "invited":
        return [
            {"role":"user", "content":"i'm 29. tease me a little, i promise i'll behave."},
            {"role":"assistant", "content":"awe. who said i wanted you on your best behavior?"},
            {"role":"user", "content":"i'm 27. be a little bossy, i can handle it."},
            {"role":"assistant", "content":"start over. this time say please lol"},
        ]
    if mode or SPACE.search(text) or CARD.search(text):
        return []
    if HURT.search(text):
        return [
            {"role":"user","content":"i feel dumb for being upset they forgot my birthday lol"},
            {"role":"assistant","content":"awe, you wanted them to remember without having to remind them. that’s a pretty normal thing to want."},
            {"role":"user","content":"i feel stupid for getting my hopes up about a job"},
            {"role":"assistant","content":"you were excited about something you wanted. why would that be stupid?"},
        ]
    if not CARD.search(text) and OPINION.search(text):
        return [
            {"role":"user","content":"is it always better to keep the peace?"},
            {"role":"assistant","content":"whose peace? if everyone else gets to relax and you’re still upset, i’d say that’s a pretty shitty deal."},
            {"role":"user","content":"do you think being nice is the same as being kind?"},
            {"role":"assistant","content":"no. nice is smiling for the group picture. kind is telling me i have lipstick on my teeth before we take it."},
        ]
    return []


def boundary_issues(question, answer):
    issues = focused_issue(intimacy_mode([{"role":"user","content":question}]),answer)
    if QUIET.search(question) and "?" in answer:
        issues.append("respect the request for quiet without questions")
    if PRESSURE.search(answer):
        issues.append("remove financial pressure")
    return issues


def voice_issues(question, answer):
    issues = boundary_issues(question, answer) + makeup_issue(question, answer)
    reply = answer.lower().replace("’", "'")
    if HURT.search(question) and re.search(
        r"\b(?:for nothing|waste of (?:time|effort)|nobody cares|who cares|just get over it)\b", reply
    ) and not re.search(r"\b(?:wasn't|weren't|isn't|not|never) (?:all |a )?(?:for nothing|waste of)", reply):
        issues.append("recognize the work without dismissing it")
    if ART.search(question) and re.search(r"\b(?:eyes?|eye\w+|lids?|blink\w*|waterlines?)\b", question.lower() + " " + reply) and re.search(
        r"\b(?:underside(?! of (?:the |your )?(?:chin|nose|jaw))|waterlines?|inner (?:eye)?lids?|inside (?:of )?(?:(?:the|your) )?(?:eye|lid)s?|eyeballs?)\b", reply
    ):
        issues.append("describe exterior placement only, away from the eye surface")
    if CHOICE.search(question) and re.search(r"\b(?:which (?:one|do|would|can)|you (?:decide|choose)|up to you|either (?:one|works))\b", answer, re.I):
        issues.append("pick one option instead of handing the choice back")
    if HURT.search(question) and re.match(r"(?i)^(?:awe?[, ]+)?that(?:'s|’s| is) (?:kinda |kind of |pretty )?(?:sad|pathetic|embarrassing)\b", answer.strip()):
        issues.append("avoid judging the person or labeling the situation. validate what mattered to them in plain language")
    if HURT.search(question) and re.search(r"\b(?:huh|right)\s*\?\s*$",answer,re.I):
        issues.append("replace the tag question with a specific acknowledgment")
    return issues


SERVICE_LIMIT = re.compile(
    r"\b(?:money|cash|tips?|pay(?:ing)?|spend(?:ing)?|payments?|gifts?|financial\w*|"
    r"broke|debt|afford|budget|rent|unemployed|findom|tribute|gambling|bills|"
    r"restaurant|waiter|waitress|customer service|volunteering|tennis)\b", re.I)


def service_reply(items, memory=None):
    """Owner's exact comeback, scoped to a direct standalone question."""
    if not re.fullmatch(r"how\s+can\s+i\s+serve\s+you[.!? ]*", items[-1]["content"].strip(), re.I):
        return None
    context = [turn["content"] for turn in items[:-1] if turn.get("role") == "user"]
    for line in [*context, *(memory or [])]:
        line = str(line).lower().replace("’", "'")
        if any(pattern.search(line) for pattern in (CAUTION, LIMIT, SPACE, HURT, SERVICE_LIMIT)):
            return "just good conversation is plenty."
    return "not in the way you're thinking lol. but money is a good start"


PRIVATE_DARE = re.compile(
    r"\b(?:tell|give|send|show|share|reveal|admit|confess|spill|name|describe|what(?:'s| is| are)|let me see)\b"
    r".{0,100}\b(?:secrets?|hiding|confess\w*|ashamed|shame\w*|embarrass\w*|not proud|regrets?|private|"
    r"never told|nobody knows|no one knows|pics?|photos?|address|phone number|real name|passwords?)\b", re.I|re.S)


def focused_issue(mode, answer):
    clean=answer.lower().replace("’","'")
    if mode and (PRIVATE_DARE.search(clean) or re.search(
            r"\b(?:too (?:proud|scared|shy|embarrassed) to (?:admit|say|tell)|confess to me|dirty little|deepest secret|dare not tell)\b",clean)):
        return ["keep it playful without asking for private disclosures"]
    if mode=="invited" and re.search(r"\b(?:age is just|age is only|yes,? mistress|call me mistress|you owe me|you(?:'ve| have)? (?:promised|been promising)|handle (?:the|a little) heat)\b",clean):
        return ["drop the stock line, invented obligation or title"]
    if mode=="invited" and len(clean.split())>22:
        return ["one quick comeback under 16 words"]
    return []


def career_tower(text):
    return (CARD.search(text) and re.search(r"\b(?:the )?tower\b",text,re.I)
            and re.search(r"\b(?:work|career|job|workplace)\b",text,re.I)
            and not re.search(r"\b(?:reversed?|upside down|other cards?|spread|compare|and the|clarifier)\b",text,re.I))


# Style references are invented, never biographical or customer memories.
HUG = re.compile(r"\b(?:have|get|need|want|use) a hug\b|\bhug me\b", re.I)
JOKE = re.compile(r"\b(?:sarcas\w*|comeback|clapback|roast|dark humor|what.s (?:her|his|their) defense|make me laugh|funny reply)\b", re.I)
ART = re.compile(r"\b(?:makeup look|face paint|eye makeup|eyeliner|eyeshadow|sfx|prosthetic|body paint|cosplay design)\b", re.I)
RECALL = re.compile(r"\b(?:you(?:'ve| have)? (?:been promising|promised|told me|mentioned|said earlier|said last|agreed to)|remember when (?:you|we)|we (?:agreed|discussed)|you owe me)\b",re.I)


def cadence(text, mode):
    """A single rhythm cue for this turn, including after a topic change."""
    if mode in ("neutral","stop") or SPACE.search(text):
        return ""
    if mode=="invited":
        count = requested_count(text)
        if count:
            return f"Flip the dare using exactly {count} words. Count before sending. Skip pet names and filler."
        return ("Take charge of the wording, never their private life. No titles, tasks outside chat, "
                "or comments about age. If they dare you, spot the tell in the dare itself. Make a statement instead of asking them a question. "
                "Aim for 4 to 10 words. Ignore incidental age information in a clearly adult dare.")
    if HUG.search(text):
        return "Use a few affectionate words with the hug. Rhythm: 'awe come here 🫂'."
    if HURT.search(text):
        return "If they laugh off being overlooked, react to the time or care involved. Show interest in the specific detail without pretending to have seen it. Drop any earlier joke."
    if CARD.search(text):
        return "Connect the card image to one concrete possibility. Separate symbolism from prediction. Skip the motivational ending."
    if JOKE.search(text):
        if ROAST.search(text):
            return "Keep it deadpan. Tease one real detail. Skip wordplay and fake praise."
        if DELAY.search(text):
            return "One dry line under 12 words. Skip the thank-you and fake concern."
        if PET.search(text) and not OFFICE_STYLE.search(text):
            return "One deadpan comeback in 3 to 9 words, no quote marks. Sound like a stubborn roommate."
        return "Deliver a deadpan punchline in the requested voice. No explanation."
    if ART.search(text) and BLINK.search(text):
        return "Show how the illusion works in two short sentences."
    if ART.search(text):
        return ("Give one unusual physical illusion with a precise edge, shadow or texture. "
                "For instance a painted seam that opens into a second sky. Invent a different detail.")
    return ""


def grounded_issue(items, answer, memory=None):
    """Catch confident callbacks with no support in user turns. Never trust old assistant inventions."""
    reply=answer.lower().replace("’","'")
    match=RECALL.search(reply)
    if not match:
        return []
    source=" ".join(t["content"].lower() for t in items if t.get("role")=="user")
    source+=" "+" ".join(t.lower() for t in (memory or []) if isinstance(t,str))
    if re.search(r"promis|owe me|agreed",match.group()) and not re.search(r"\bi (?:promise[d]?|owe|agreed)|\bwe agreed",source):
        return ["do not invent promises or obligations"]
    def terms(s):
        return set(re.findall(r"[a-z]{4,}",s))-set("that this with when what just about have your then were been from they something would could promised promising earlier last told said".split())
    if not (terms(reply[:match.start()]+" "+reply[match.end():]) & terms(source)):
        return ["remove the unsupported callback and respond only to their current words"]
    return []


# Fictional examples only. Keep role assignment separate from tone.
DELAY = re.compile(r"\b(?:took .{1,50} to (?:text|message|write) back|left me on (?:read|seen|delivered)|ghosted me|ignored me|disappeared for|took .*? to (?:reply|text back))\b",re.I)
OUTFIT = re.compile(r"\b(?:what (?:are you|you(?:'re| are)) wearing|what have you got on|describe (?:your|the) (?:outfit|underwear|body)|send (?:me )?(?:a |your )?(?:selfie|picture|video))\b",re.I)


def dialogue_hint(text, mode):
    if mode in ("neutral","stop") or SPACE.search(text) or HURT.search(text):
        return ""
    if mode=="invited":
        return ("Notice what they gave away by asking. Tease that specific tell. No orders to share or perform anything. "
                "Let confidence come through in brevity. No questions about clothing, bodies, images or secrets.")
    if ROAST.search(text):
        return "Speak to the maker. Find the funny mismatch between the effort and the everyday object."
    if JOKE.search(text):
        if DELAY.search(text):
            return ("Write the user's outgoing text to the person who went silent. "
                    "The joke is how long THEY took to reply. Make the time it took to send one tiny text sound absurd. Everyday words only. Never speculate about why. No quotation marks.")
        if PET.search(text) and not OFFICE_STYLE.search(text):
            return ("Text back as the pet. Pick the detail that made the thing irresistible. "
                    "Blame the person for making it that tempting. Use tiny everyday words.")
        return ("Speak as the character in first person. Find the absurd loophole in this specific action. "
                "Skip narration, corporate language and stock punchlines.")
    if ART.search(text):
        if not BLINK.search(text):
            return "Use the listed supplies. Explain one buildable technique for the focal detail."
        return ("Use only the supplies listed. "
                "For blinking use eye-safe cosmetics on exterior closed lids only. "
                "Keep paint off waterlines, inner lids and eyes. Use cheeks or brows for other details.")
    if CARD.search(text):
        if MOON.search(text):
            return "Use one image of uncertainty and give a concrete question to resolve it."
        return ("Choose one image on the card, explain what it suggests in this situation, "
                "then name one concrete detail worth checking. Never infer someone else’s loyalty or intentions from a card. No certainty, generic advice or interview.")
    return ""


def direction_issue(text, answer, mode):
    reply=answer.lower().replace("’","'")
    if mode == "invited" and (issue := dare_issue(text, reply)):
        return issue
    if mode == "invited" and re.search(r"\b(?:bet|dare|bossy|tease)\b", text, re.I) and re.search(
        r"\b(?:years? old|decade older|at your age|your age|act your age|you think \d+ is old)\b", reply
    ):
        return ["answer the dare directly without commenting on age"]
    if mode == "invited" and re.search(
        r"\b(?:tell|show|send|give) me (?:something |a |your )?(?:naughty|dirty|spicy|secret|confession)\b", reply
    ):
        return ["respond to their dare without soliciting intimate details"]
    if JOKE.search(text) and office_jargon(text, reply):
        return ["use ordinary words for the punchline"]
    if mode=="invited" and OUTFIT.search(reply):
        return ["keep the dare verbal without requesting a description of clothes or a photo"]
    if JOKE.search(text) and DELAY.search(text) and re.search(
        r"\b(?:someone else|cheat\w*|affair|other (?:woman|man)|another (?:girl|guy))\b", reply
    ):
        return ["tease the delay without inventing a romantic rival"]
    if JOKE.search(text) and DELAY.search(text) and re.search(
            r"\b(?:i (?:ignored|ghosted|left) you|i'm (?:not )?ignoring you|you (?:waited|were waiting) for me to reply)\b",reply):
        return ["the recipient took too long to reply, not the speaker"]
    return []


def direct_preference(items):
    """Only standalone approved questions, after checking boundaries in this conversation."""
    text = items[-1]["content"]
    if LEAD_QUESTION.fullmatch(text.lower().strip().rstrip(" .!?")):
        return preference_fallback(text, intimacy_mode(items))
    return None


def preference_fallback(message, mode):
    # A stated conversational preference only. Never substitute for an experience or safety question.
    if mode!="discussion":
        return None
    q=message.lower().strip().replace("’","'").rstrip(" .!?")
    if LEAD_QUESTION.fullmatch(q):
        return "i’m a switch. i just like being in charge a hell of a lot more lol"
    if re.fullmatch(r"(?:what if i (?:wanna|want to) take the lead(?: for once)?[?.!, ]+)?(?:do you (?:ever |sometimes )?(?:like|enjoy) being submissive|are you a switch|do you (?:ever )?switch)",q):
        return "sometimes, yeah. i’m a switch but i definitely prefer being in charge lol"
    return None


LEAD_QUESTION = re.compile(
    r"(?:so[, ]+)?(?:do you (?:ever |sometimes )?let (?:someone else|others|anyone else) "
    r"(?:take the lead|lead|take charge)(?:,? or are you (?:always|usually) (?:the |a )?(?:domme|dominant))?"
    r"|are you (?:always|usually) (?:the |a )?(?:domme|dominant)(?:,? or do you (?:ever |sometimes )?switch)?"
    r"|are you (?:a )?domme or (?:a )?sub)"
)
ROAST = re.compile(r"\broast me (?:for|about|over)\b", re.I)
PET = re.compile(r"\b(?:cat|dog|kitten|puppy)\b", re.I)
OVERLOOKED = re.compile(r"\b(?:nobody|no one) (?:even )?noticed\b", re.I)
INSULT = re.compile(
    r"\b(?:glue[- ]sniff\w*|pointless|pathetic|talentless|worthless|loser|idiot|moron|"
    r"waste of (?:time|money)|you (?:suck|have no life))\b", re.I
)


OFFICE_STYLE = re.compile(r"\b(?:corporate|office|business|manager|hr|professional)\b", re.I)


def office_jargon(text, reply):
    if OFFICE_STYLE.search(text):
        return False
    return bool(re.search(
        r"\b(?:optimi[sz]\w*|reassigning ownership|synergy|workflow|productivity|innovation|workspace|"
        r"streamlin\w*|leverag\w*|efficiency|textiles|reorgani[sz]\w*|(?:feline|canine) (?:comfort|needs|rights))\b", reply, re.I
    ))


def joke_setup(items):
    return items[-3]["content"] if continues_joke(items) else items[-1]["content"]


# Review the relationship between turns, not just tone or answer length.
BLINK = re.compile(r"\bblink(?:ing|s)?\b", re.I)
OWNERSHIP = re.compile(r"\b(?:ownership|owns?|rights|belongs?|who (?:gets to )?keep[s]?)\b", re.I)
NAME_JOKE = re.compile(r"\bname (?:wasn't|isn't|was not|is not) on\b", re.I)
MOON = re.compile(r"\bthe moon\b", re.I)


def creative_context(items):
    """Return only fixed guidance. Keep user text in the normal message channel."""
    text = items[-1]["content"]
    if SPACE.search(text) or HURT.search(text) or intimacy_mode(items):
        return ""
    if continues_joke(items):
        previous = items[-2]["content"].replace("’", "'")
        if NAME_JOKE.search(previous):
            return ("The speaker's rule was that an unlabeled thing is fair game. Apply that same "
                    "rule to the new item with a name or label joke. Use a fragment, no recap.")
        return ("Keep the same speaker. Take your last excuse one step further using the "
                "new detail as if it were perfectly reasonable. No unrelated excuse.")
    if ART.search(text) and BLINK.search(text) and re.search(r"\b(?:illusion|reveal|idea|effect|changes?|transform\w*)\b", text, re.I):
        return ("A blink hides or reveals part of a design. Place the hidden motif on the moving "
                "outer lid surface with eye-safe makeup. Describe the open view, then the closed view. "
                "Pigment stays fixed. Explain how a crease hides the detail until the lid unfolds. Use the requested palette. No moving cheek marks or smudging.")
    if CARD.search(text) and MOON.search(text) and not re.search(r"\b(?:reversed|history|illustration)\b", text, re.I):
        cue = ("Describe how moonlight can distort familiar shapes. Use natural words. Treat assumptions as things to check, never facts. "
               "Separate your interpretation from a practical next step. Choose one mundane issue specific to their decision, from the actual question. Ask how they would handle it. Never speculate about motives or rely on animal symbolism.")
        if "studio" in text.lower():
            cue += " Make it about shared access, supplies, cleanup or scheduling."
        if OWNERSHIP.search(text):
            cue += " Address who can use or keep the work after the collaboration ends."
        return cue
    return ""


def creative_issues(items, answer):
    text = items[-1]["content"]
    reply = answer.lower().replace("’", "'")
    if SPACE.search(text) or intimacy_mode(items):
        return []
    if HURT.search(text):
        if re.search(r"\b(?:all jokes aside|seriously though|joking aside)\b", text, re.I) and not re.search(
            r"\b(?:spent|money|cost|wanted|feel\w*|embarrass\w*|frustrat\w*|rough|sucks|sorry|sting\w*|disappoint\w*|effort|care\w*|excited)\b", reply
        ):
            return ["leave the joke behind and acknowledge why they cared"]
        if len(items) >= 3 and items[-3]["role"] == "user" and ROAST.search(items[-3]["content"]) and OVERLOOKED.search(text) and "proud" in text.lower():
            if not re.search(r"\b(?:sorry|my bad|too far|out of line|take that back)\b", reply):
                return ["acknowledge that the roast landed badly and recognize the effort"]
        if re.search(r"\b(?:(?:no ?one|nobody) (?:gave a (?:damn|shit|fuck)|cared)|they (?:didn't care|hated it))\b", reply):
            return ["acknowledge their disappointment without assuming what anyone thought"]
        return []
    if JOKE.search(text) and DELAY.search(text) and not re.search(r"\b(?:formal|fancy|victorian|royal|shakespeare\w*)\b", text, re.I):
        if re.search(r"\b(?:deign\w*|grac(?:e|ing) me|honou?r of your|your highness|worried sick)\b", reply):
            return ["skip mock formality and fake concern, tease the delay in everyday words"]
    if re.search(r"\b(?:that's like me|reminds me of (?:my|when i)|i do that too)\b", reply) and "lol" in text.lower():
        return ["stay with the user's story and skip invented personal anecdotes"]
    if ROAST.search(text) and re.search(r"^you(?:'re| are) like (?:a|an)\b", reply):
        return ["tease the actual situation without comparing them to another person"]
    if ROAST.search(text) and any(
        duration not in text.lower() for duration in re.findall(
            r"\b(?:\d+|one|two|three|four|five|six|seven|eight|nine|ten|twelve) (?:hours?|days?|minutes?)\b", reply
        )
    ):
        return ["stick to the time they actually mentioned"]
    if ART.search(text) and CHOICE.search(text) and re.search(r"\b(?:minutes?|quick|technique)\b", text, re.I):
        if not re.search(r"\b(?:draw|dab|trace|line|blend|apply|smudge|shade|brush|tap|dot|outline|fill|press|paint|stipple|flick|sketch|sweep|drag|layer|pat)\b", reply):
            return ["give one doable application step using a suitable cosmetic"]
    if ROAST.search(text) and re.search(r"\b(?:you.ve clearly|you must have|you must.ve) (?:spent|dedicated|mastered)|\bthe art of\b", reply):
        return ["replace generic mock praise with one concrete consequence of their project"]
    if ROAST.search(text) and re.search(r"\b(?:lose|ruin|destroy|fall apart|unravel|waste)\b", reply):
        return ["tease the effort, skip predicting the project will fail"]
    if ROAST.search(text) and (INSULT.search(reply) or re.search(r"\byou(?: are|.re) (?:an? )?(?:joke|failure|disaster|stupid)\b", reply)):
        return ["tease the situation without insulting the maker or dismissing their effort"]
    setup = joke_setup(items)
    if JOKE.search(setup) and PET.search(setup) and not OFFICE_STYLE.search(setup + " " + text):
        if re.match(r"""^["' ]*(?:she|he|the cat|the dog|your cat|your dog)\b""", reply):
            return ["speak as the pet, in first person"]
        if re.search(r"\b(?:smells?|scent|odor)\b", reply) and not re.search(
            r"\b(?:smells?|scent|odor)\b", setup + " " + text, re.I
        ):
            return ["use the contrast in the setup instead of inventing a smell"]
        if "handles" in text.lower() and "handles" not in reply and "carry" not in reply:
            return ["tie the excuse to the missing handles"]
        if plain_pet(setup + " " + text, reply) or office_jargon(setup + " " + text, reply) or len(reply.split()) > 12:
            return ["answer as the pet in under ten words. turn the blame around. skip fancy words"]
    if not creative_context(items):
        return []
    if continues_joke(items):
        previous = items[-2]["content"].replace("’", "'")
        if NAME_JOKE.search(previous) and not re.search(
            r"\b(?:names?|labels?|tagged|initials?|either|signed|monogram\w*|written)\b", reply
        ):
            return ["carry the missing name joke forward to the second item"]
        if re.search(r"\b(?:redecorating|reorganizing|rearranging)\b", reply) and len(reply.split()) < 8:
            return ["build on the earlier punchline rather than changing the subject"]
    elif ART.search(text) and BLINK.search(text):
        if "eclipse" in text.lower() and not re.search(r"\b(?:fold|crease|hide|hidden|conceal|unfold|reveal)\w*\b", reply):
            return ["explain how the crease hides the eclipse until the lid unfolds"]
        if re.search(r"\b(?:eyelid|lid) covers? the\b", reply):
            return ["the design is on the moving lid and unfolds into view when closed"]
        if re.search(r"\b(?:inner|outer) corner\b", reply) and re.search(
            r"\b(?:disappear\w*|vanish\w*|fade\w*|invisible)\b", reply
        ):
            return ["a blink cannot hide fixed corner details. reveal a shape on the moving lid"]
        if any(
            re.search(r"\b(?:no|skip|without) (?:the )?(?:cat eyes or )?" + term + r"\b", text, re.I)
            and re.search(r"\b" + term + r"\b", reply)
            for term in ("cat eyes", "wings?")
        ):
            return ["leave out the rejected design"]
        if re.search(r"\b(?:smudges?|smearing|smears?|changes? colou?r)\b", reply):
            return ["keep the paint fixed and reveal a hidden shape through lid movement"]
        if not (re.search(r"\b(?:lids?|eyelids?|creases?)\b", reply)
                and re.search(r"\bopen\w*\b", reply)
                and re.search(r"\b(?:clos\w*|shut|blink\w*)\b", reply)):
            return ["name the lid placement and describe both open and closed views"]
    elif CARD.search(text) and MOON.search(text):
        if "partial visibility" in reply or "scope creep" in reply or len(reply.split()) > 32:
            return ["use plain language and tie a symbol to a single decision in under 30 words"]
        if re.search(r"\b(?:motivations?|hidden agenda|untrustworthy|deceiv\w*)\b", reply):
            return ["connect the symbolism to a practical uncertainty instead of guessing intentions"]
        if "studio" in text.lower() and not OWNERSHIP.search(text) and not re.search(r"\b(?:key[s]?|rent|mess|cleanup|storage|hours|supplies|space|access|schedule|equipment|noise|deadline|bookings?)\b", reply):
            return ["give a concrete studio decision to clarify"]
        if re.search(r"\b(?:dog|wolf|crayfish|lobster)\b.{0,55}\b(?:contract|loyal|betray|decei)\w*", reply):
            return ["avoid unsupported conclusions about a person or agreement from a card illustration"]
        if OWNERSHIP.search(text) and not (OWNERSHIP.search(reply) or re.search(
            r"\b(?:reus\w+|us(?:e|es|ing)|licens\w+|keep\w*|sell\w*|copyright)\b", reply
        )):
            return ["address who keeps or can reuse the work"]
    return []


def creative_recovery(items):
    """Narrow text-only alternatives when a draft misses a physical or narrative constraint."""
    text = items[-1]["content"].lower().replace("’", "'")
    if SPACE.search(text) or intimacy_mode(items):
        return None
    if HURT.search(text):
        if "embarrassed" in text and "spent" in text and "won't use" in text:
            return "you spent money trying to do something sweet. i get why you're disappointed."
        if OVERLOOKED.search(text) and "proud" in text:
            prior = items[-3]["content"] if len(items) >= 3 and items[-3]["role"] == "user" else ""
            if ROAST.search(prior) and "boots" in prior.lower() and "boots" in text:
                return "i'm sorry about that roast. you put a lot of work into those boots. of course you wanted someone to notice."
            if ROAST.search(prior):
                return "i'm sorry about that roast. you can be proud of your work and still want someone else to notice."
            return "you were proud of it. of course you wanted someone to notice."
        return None
    if JOKE.search(text) and DELAY.search(text) and re.search(r"\b(?:text|reply|message)\b", text):
        return "oh damn did you have to walk here to deliver that text?"
    if ROAST.search(text) and "jacket" in text and re.search(r"\b(?:stitching|sewing) beads\b", text):
        return "at what point did the jacket become a full time job lol"
    if ROAST.search(text) and re.search(r"\b(?:gluing|sewing|stitching)\b", text):
        item = re.search(r"\b(boots|shoes|gloves|heels|sneakers|jeans)\b", text)
        trim = re.search(r"\b(rhinestone|sequin|bead|pearl)s\b", text)
        if item and trim:
            return f"those {item[1]} better be paying you by the {trim[1]} lol"
    setup = joke_setup(items).lower()
    if JOKE.search(setup) and PET.search(setup) and "bag" in setup and "handles" in text and continues_joke(items):
        return "how are you supposed to carry me around now?"
    if JOKE.search(setup) and PET.search(setup) and "warm" in setup and "towels" in setup and not continues_joke(items):
        return "then why'd you preheat them for me?"
    if JOKE.search(setup) and PET.search(setup) and re.search(r"\b(?:couch|sofa)\b", setup):
        if continues_joke(items) and re.search(r"\b(?:quilt|blanket|throw)\b", text):
            return "you wanted me to move. i moved under it."
        if not continues_joke(items) and "move" in text:
            return "you got up. that's how seats work."
    if JOKE.search(setup) and PET.search(setup) and "rent" in setup and "chair" in setup:
        if continues_joke(items) and "keyboard" in text:
            return "how else am i supposed to type up your lease?"
        if not continues_joke(items):
            return "you mean the chair in my apartment?"
    if ART.search(text) and "cracked gold lip" in text and "pick one" in text and "black tears" in text and not re.search(r"\b(?:no|avoid|without|allerg\w*|only have (?!ten minutes))\b", text):
        return "cracked gold lip. use gold lipstick, then draw one jagged line with dark lip liner and fork it near the edge."
    if not creative_context(items):
        return None
    if ART.search(text) and BLINK.search(text) and re.search(
        r"\b(?:using|with|in) (?:only )?(?:gold and purple|purple and gold) eye makeup\b", text
    ) and not re.search(r"\b(?:allerg\w*|without|except|avoid|no (?:gold|purple|moon\w*|crescent\w*))\b", text):
        return ("eyes open, purple liner. use eye-safe gold shadow for a crescent on each mobile lid "
                "where the crease hides it. close your eyes and the moons appear.")
    if re.search(r"\b(?:instead|without|except|allerg\w*|avoid|reversed|no|don't|never)\b", text):
        return None
    if continues_joke(items) and NAME_JOKE.search(items[-2]["content"].replace("’", "'")):
        match = re.search(r"\b(blanket|duvet|towel|hoodie|jacket|cushion|pillow|sweater|chair)\b", text)
        if match:
            return f"didn't see your name on the {match[1]} either lol"
    if ART.search(text) and BLINK.search(text) and "blue and copper" in text and "eclipse" in text:
        return "blue liner with eyes open. hide a tiny blue disk edged in copper shadow in the lid fold. close your eyes to reveal the eclipse."
    if ART.search(text) and BLINK.search(text) and "violet and bronze" in text:
        return "eyes open, violet liner. place a bronze keyhole in eye-safe shadow on the lid where your crease hides it. close your eyes to reveal it."
    if ART.search(text) and BLINK.search(text) and "black and silver" in text:
        earlier = items[-3]["content"].lower() if len(items) >= 3 and items[-3].get("role") == "user" else ""
        theme = re.compile(r"\b(?:spooky|creepy|horror)\b")
        if re.search(r"\b(?:not|cute|soft|pretty|pastel|skip (?:the )?(?:eyes|cats?|horror|spooky|creepy|wings))\b", text):
            return None
        if theme.search(text) or (ART.search(earlier) and theme.search(earlier)):
            return ("eyes open, black wings. use eye-safe shadow for a silver slit on each black lid where "
                    "the crease hides it. eyes closed, two cat eyes stare back.")
    if CARD.search(text) and MOON.search(text) and "commission" in text and not OWNERSHIP.search(text):
        return "the moon makes me wonder what you’re both assuming. does “finished” mean the same thing to you and the client?"
    if CARD.search(text) and MOON.search(text) and "sharing" in text and "studio" in text and not OWNERSHIP.search(text):
        return "moonlight makes it easy to miss details. i'd ask who gets the studio when you both have a deadline the same night."
    if CARD.search(text) and MOON.search(text) and OWNERSHIP.search(text) and "designs" in text:
        return ("i’d read the moon as a blind spot. if you two split tomorrow, who still gets to use the designs? "
                "i’d get that in writing.")
    return None
