"""NuancePulse — Local-first, explainable, aspect-based sentiment analysis engine.

Designed specifically to mitigate common sentiment analyzer pitfalls:
1. Sarcasm & irony detection (structural cues + emoji/text mismatch)
2. Domain-aware polarity overrides (tech, finance, ecommerce, entertainment, healthcare)
3. Clause splitting, negation scope, double-negation & mixed-sentiment detection
4. Slang, emojis/emoticons, and multilingual/code-mixed lexicon
5. Subjectivity vs. objectivity separation (avoiding neutral/factual confusion)
6. Sub-millisecond local execution with zero cold starts & arbitrary-length chunking
7. Aspect-based sentiment breakdown (ABSA)
8. Token-level explainability spans
9. HTML/URL noise sanitization, duplicate/spam/bot filtering, and PII redaction
"""

from __future__ import annotations

import csv
import hashlib
import html
import io
import math
import re
import time
from dataclasses import dataclass, field
from typing import Any


# ---------------------------------------------------------------------------
# Lexicons & Domain Knowledge
# ---------------------------------------------------------------------------

BASE_LEXICON: dict[str, float] = {
    # Strong positive
    "excellent": 0.88, "amazing": 0.86, "outstanding": 0.90, "fantastic": 0.86,
    "wonderful": 0.84, "brilliant": 0.85, "superb": 0.88, "phenomenal": 0.92,
    "exceptional": 0.88, "perfect": 0.92, "love": 0.82, "loved": 0.82, "loving": 0.78,
    "awesome": 0.82, "delightful": 0.80, "incredible": 0.85, "phenomenally": 0.88,
    "best": 0.80, "masterpiece": 0.92, "thrilled": 0.84, "ecstatic": 0.88,
    "happy": 0.72, "happier": 0.75, "happiest": 0.85, "glad": 0.62, "pleased": 0.65,
    "great": 0.74, "good": 0.60, "nice": 0.55, "solid": 0.58, "reliable": 0.68,
    "fast": 0.56, "smooth": 0.62, "clean": 0.55, "intuitive": 0.68, "helpful": 0.65,
    "responsive": 0.62, "impressive": 0.74, "recommend": 0.72, "recommended": 0.74,
    "enjoy": 0.68, "enjoyed": 0.70, "enjoyable": 0.68, "satisfied": 0.68,
    "satisfying": 0.66, "worth": 0.58, "valuable": 0.66, "efficient": 0.64,
    "seamless": 0.76, "flawless": 0.88, "stellar": 0.84, "remarkable": 0.76,
    "comfortable": 0.60, "accurate": 0.65, "stable": 0.62, "secure": 0.62,
    "clear": 0.45, "easy": 0.56, "easier": 0.58, "convenient": 0.62,
    "affordable": 0.60, "fair": 0.45, "polite": 0.62, "friendly": 0.65,
    "resolved": 0.55, "improved": 0.58, "improvement": 0.56, "upgrade": 0.50,
    "win": 0.65, "winning": 0.68, "gem": 0.75, "refreshing": 0.62,
    "trustworthy": 0.72, "crisp": 0.55, "snappy": 0.64, "robust": 0.64,
    "better": 0.55, "favorite": 0.75, "favourite": 0.75, "praise": 0.68,
    "thank": 0.55, "thanks": 0.58, "thankful": 0.66, "grateful": 0.70,
    "bullish": 0.68, "profitable": 0.72, "surge": 0.60, "surged": 0.64,
    "growth": 0.55, "outperform": 0.70, "outperformed": 0.72, "recovery": 0.52,
    "healing": 0.64, "recovered": 0.62, "compassionate": 0.74, "attentive": 0.65,
    "gripping": 0.74, "hilarious": 0.76, "compelling": 0.70, "riveting": 0.76,

    # Mild positive / contextual
    "fine": 0.25, "okay": 0.18, "ok": 0.18, "decent": 0.42, "adequate": 0.28,
    "acceptable": 0.30, "reasonable": 0.40,

    # Strong negative
    "terrible": -0.88, "horrible": -0.88, "awful": -0.86, "worst": -0.92,
    "trash": -0.85, "garbage": -0.86, "pathetic": -0.86, "useless": -0.82,
    "broken": -0.80, "disaster": -0.88, "nightmare": -0.86, "unusable": -0.86,
    "scam": -0.94, "fraud": -0.94, "hate": -0.84, "hated": -0.84, "disgusting": -0.88,
    "appalling": -0.86, "atrocious": -0.90, "abysmal": -0.90, "dreadful": -0.84,
    "crash": -0.74, "crashed": -0.78, "crashes": -0.78, "crashing": -0.78,
    "bug": -0.58, "bugs": -0.64, "buggy": -0.74, "glitch": -0.60, "glitches": -0.64,
    "lag": -0.60, "laggy": -0.68, "slow": -0.58, "sluggish": -0.65, "freeze": -0.62,
    "froze": -0.66, "frozen": -0.60, "bad": -0.68, "poor": -0.68, "worse": -0.72,
    "disappointed": -0.72, "disappointing": -0.74, "disappointment": -0.75,
    "frustrating": -0.74, "frustrated": -0.72, "annoying": -0.65, "annoyed": -0.64,
    "fail": -0.72, "failed": -0.75, "failure": -0.78, "failing": -0.74,
    "waste": -0.76, "wasted": -0.76, "overpriced": -0.72, "expensive": -0.45,
    "ridiculous": -0.72, "unacceptable": -0.82, "rude": -0.78, "unhelpful": -0.72,
    "ignored": -0.65, "delay": -0.55, "delayed": -0.60, "late": -0.48,
    "damaged": -0.76, "defective": -0.82, "faulty": -0.78, "flawed": -0.66,
    "confusing": -0.58, "clunky": -0.62, "complicated": -0.45, "bloated": -0.58,
    "mediocre": -0.42, "underwhelming": -0.58, "boring": -0.62, "tedious": -0.60,
    "weak": -0.56, "missing": -0.48, "lacks": -0.50, "lacking": -0.54,
    "problem": -0.56, "problems": -0.60, "issue": -0.46, "issues": -0.52,
    "error": -0.56, "errors": -0.60, "sucks": -0.80, "sucked": -0.80,
    "painful": -0.70, "regret": -0.72, "sorry": -0.35, "unhappy": -0.70,
    "upset": -0.66, "angry": -0.74, "furious": -0.84, "toxic": -0.82,
    "bearish": -0.68, "loss": -0.62, "losses": -0.68, "plummeted": -0.82,
    "bankrupt": -0.90, "downturn": -0.64, "risky": -0.50, "volatile": -0.45,
    "misleading": -0.74, "spam": -0.75, "fake": -0.78, "corrupt": -0.86,
    "incompetent": -0.82, "unreliable": -0.76, "unstable": -0.70, "insecure": -0.76,
    "hard": -0.30, "difficult": -0.42, "impossible": -0.62, "never-ending": -0.45,
}

# Slang & Internet vernacular
SLANG_LEXICON: dict[str, tuple[float, str]] = {
    "fire": (0.76, "slang: praise"),
    "lit": (0.72, "slang: exciting/great"),
    "goat": (0.86, "slang: greatest of all time"),
    "goated": (0.86, "slang: greatest of all time"),
    "slaps": (0.78, "slang: remarkably good"),
    "banger": (0.78, "slang: high quality hit"),
    "clutch": (0.72, "slang: dependable in key moment"),
    "sick": (0.58, "slang: cool/impressive (context-sensitive)"),
    "dope": (0.70, "slang: cool/great"),
    "based": (0.60, "slang: admirable/authentic"),
    "legit": (0.64, "slang: genuine/good"),
    "vibe": (0.45, "slang: good atmosphere"),
    "vibes": (0.48, "slang: good atmosphere"),
    "peak": (0.65, "slang: top-tier"),
    "w": (0.55, "slang: win"),
    "bussin": (0.76, "slang: delicious/amazing"),
    "mid": (-0.48, "slang: mediocre"),
    "trashy": (-0.75, "slang: low quality"),
    "sus": (-0.52, "slang: suspicious"),
    "cringe": (-0.68, "slang: embarrassing/awkward"),
    "cringey": (-0.68, "slang: embarrassing/awkward"),
    "cap": (-0.50, "slang: lie/exaggeration"),
    "salty": (-0.48, "slang: bitter/upset"),
    "shady": (-0.70, "slang: untrustworthy"),
    "scuffed": (-0.62, "slang: broken/botched"),
    "janky": (-0.66, "slang: buggy/poorly built"),
    "wack": (-0.68, "slang: bad/unfair"),
    "l": (-0.50, "slang: loss"),
    "oof": (-0.45, "slang: unfortunate"),
    "meh": (-0.30, "slang: indifferent/unimpressed"),
    "yikes": (-0.62, "slang: alarming/bad"),
    "ghosted": (-0.68, "slang: ignored"),
    "ripoff": (-0.84, "slang: overpriced/scam"),
    "wtf": (-0.72, "slang: shock/frustration"),
    "smh": (-0.52, "slang: shaking my head"),
    "af": (0.0, "slang: intensifier"),  # handled in intensifier list too
}

# Multi-word idioms & slang phrases (checked before single tokens)
PHRASE_LEXICON: dict[str, tuple[float, str]] = {
    "no cap": (0.58, "slang phrase: genuinely/for real"),
    "not bad": (0.42, "litotes: mild positive"),
    "not terrible": (0.28, "litotes: acceptable"),
    "not awful": (0.25, "litotes: acceptable"),
    "not great": (-0.46, "understated negative"),
    "not good": (-0.58, "negated positive"),
    "could not be happier": (0.88, "idiom: strong positive"),
    "couldn't be happier": (0.88, "idiom: strong positive"),
    "could not be worse": (-0.88, "idiom: strong negative"),
    "couldn't be worse": (-0.88, "idiom: strong negative"),
    "worth every penny": (0.86, "idiom: strong value"),
    "waste of money": (-0.86, "idiom: poor value"),
    "waste of time": (-0.82, "idiom: poor experience"),
    "piece of junk": (-0.88, "idiom: defective"),
    "piece of crap": (-0.90, "idiom: defective"),
    "game changer": (0.82, "idiom: transformative positive"),
    "hands down": (0.52, "idiom: emphatic praise"),
    "fell apart": (-0.78, "idiom: broke down"),
    "blew me away": (0.84, "idiom: amazed"),
    "let me down": (-0.72, "idiom: disappointed"),
    "ripped off": (-0.85, "idiom: overcharged/scammed"),
    "rip off": (-0.85, "idiom: overcharged/scammed"),
    "red flag": (-0.76, "idiom: warning sign"),
    "thumbs up": (0.68, "idiom: approval"),
    "thumbs down": (-0.68, "idiom: disapproval"),
    "top notch": (0.84, "idiom: highest quality"),
    "on point": (0.72, "idiom: accurate/excellent"),
    "hit or miss": (-0.22, "idiom: inconsistent"),
    "so so": (-0.15, "idiom: mediocre"),
    "so-so": (-0.15, "idiom: mediocre"),
    "must buy": (0.82, "idiom: strong recommendation"),
    "stay away": (-0.84, "idiom: strong warning"),
    "do not recommend": (-0.80, "negated recommendation"),
    "don't recommend": (-0.80, "negated recommendation"),
    "never again": (-0.86, "idiom: strong rejection"),
    "just what i needed": (0.55, "contextual phrase (sarcasm candidate)"),
    "yeah right": (-0.65, "sarcasm marker"),
    "oh great": (0.35, "contextual interjection (sarcasm candidate)"),
    "thanks for nothing": (-0.85, "sarcastic rejection"),
    "good luck with that": (-0.52, "sarcastic skepticism"),
}

# Multilingual & Code-Mixed (Hinglish, Spanish, French, German, Portuguese)
MULTILINGUAL_LEXICON: dict[str, tuple[float, str, str]] = {
    # Hinglish / Hindi transliterated
    "bakwas": (-0.82, "hi-en", "nonsense/terrible"),
    "bekar": (-0.78, "hi-en", "useless/bad"),
    "bekaar": (-0.78, "hi-en", "useless/bad"),
    "ghatiya": (-0.86, "hi-en", "substandard/awful"),
    "kharab": (-0.74, "hi-en", "broken/bad"),
    "kharaab": (-0.74, "hi-en", "broken/bad"),
    "fudu": (-0.72, "hi-en", "poor/worthless"),
    "paisa": (0.0, "hi-en", "money (neutral)"),
    "vasool": (0.68, "hi-en", "worth the money"),
    "paisa vasool": (0.84, "hi-en", "great value"),
    "mast": (0.78, "hi-en", "awesome/fun"),
    "zabardast": (0.86, "hi-en", "tremendous/superb"),
    "badiya": (0.74, "hi-en", "good/nice"),
    "badhiya": (0.74, "hi-en", "good/nice"),
    "achha": (0.62, "hi-en", "good"),
    "accha": (0.62, "hi-en", "good"),
    "shandaar": (0.84, "hi-en", "magnificent"),
    "jhakaas": (0.80, "hi-en", "fantastic"),
    "bindass": (0.70, "hi-en", "carefree/cool"),
    "dhanyawad": (0.65, "hi-en", "thank you"),
    "shukriya": (0.65, "hi-en", "thank you"),
    # Spanish / Spanglish
    "excelente": (0.86, "es", "excellent"),
    "bueno": (0.62, "es", "good"),
    "buena": (0.62, "es", "good"),
    "buenisimo": (0.84, "es", "very good"),
    "genial": (0.78, "es", "great"),
    "increible": (0.84, "es", "incredible"),
    "maravilloso": (0.84, "es", "wonderful"),
    "gracias": (0.60, "es", "thanks"),
    "malo": (-0.70, "es", "bad"),
    "mala": (-0.70, "es", "bad"),
    "pesimo": (-0.88, "es", "terrible"),
    "pésimo": (-0.88, "es", "terrible"),
    "basura": (-0.86, "es", "garbage"),
    "horrendo": (-0.86, "es", "horrendous"),
    "decepcionante": (-0.74, "es", "disappointing"),
    "lento": (-0.58, "es", "slow"),
    # French
    "magnifique": (0.86, "fr", "magnificent"),
    "parfait": (0.88, "fr", "perfect"),
    "merci": (0.60, "fr", "thank you"),
    "mauvais": (-0.72, "fr", "bad"),
    "nul": (-0.82, "fr", "worthless"),
    "horrible": (-0.88, "fr", "horrible"),
    "décevant": (-0.74, "fr", "disappointing"),
    "formidable": (0.82, "fr", "wonderful"),
    # German
    "gut": (0.62, "de", "good"),
    "ausgezeichnet": (0.88, "de", "excellent"),
    "wunderbar": (0.84, "de", "wonderful"),
    "danke": (0.60, "de", "thanks"),
    "schlecht": (-0.72, "de", "bad"),
    "furchtbar": (-0.86, "de", "terrible"),
    "katastrophe": (-0.88, "de", "disaster"),
    "enttäuschend": (-0.74, "de", "disappointing"),
    # Portuguese
    "ótimo": (0.82, "pt", "great"),
    "otimo": (0.82, "pt", "great"),
    "obrigado": (0.60, "pt", "thanks"),
    "péssimo": (-0.88, "pt", "terrible"),
    "ruim": (-0.70, "pt", "bad"),
}

# Emoji & Emoticon Sentiment
EMOJI_LEXICON: dict[str, tuple[float, str]] = {
    "🔥": (0.76, "fire / hype"),
    "💯": (0.80, "100% approval"),
    "❤️": (0.82, "love"),
    "♥️": (0.80, "love"),
    "😍": (0.86, "heart eyes / adore"),
    "🤩": (0.86, "star-struck"),
    "🥳": (0.80, "celebration"),
    "🎉": (0.74, "celebration"),
    "👏": (0.70, "applause"),
    "👍": (0.68, "thumbs up"),
    "🙌": (0.76, "praise"),
    "🚀": (0.74, "bullish / takeoff"),
    "✨": (0.58, "sparkle / delight"),
    "😊": (0.68, "warm smile"),
    "😁": (0.72, "grin"),
    "😂": (0.45, "laughing (context-sensitive)"),
    "😭": (-0.35, "crying (often tragic or hyperbole)"),
    "💀": (0.15, "slang laughing / dead (context-sensitive)"),
    "🙃": (-0.48, "upside-down smile (often passive-aggressive/sarcastic)"),
    "🙄": (-0.68, "eye-roll (sarcasm/annoyance)"),
    "🤡": (-0.76, "clown (mockery/absurd)"),
    "😒": (-0.62, "unamused"),
    "😑": (-0.52, "expressionless / exasperated"),
    "😐": (-0.18, "neutral/unimpressed"),
    "😕": (-0.48, "confused/disappointed"),
    "😞": (-0.68, "disappointed"),
    "😢": (-0.72, "sad"),
    "😠": (-0.78, "angry"),
    "😡": (-0.86, "enraged"),
    "🤬": (-0.92, "cursing/furious"),
    "👎": (-0.74, "thumbs down"),
    "💔": (-0.80, "heartbreak"),
    "💩": (-0.84, "poop / trash"),
    "🗑️": (-0.80, "trash"),
    "⚠️": (-0.40, "warning"),
    "❌": (-0.56, "rejected/error"),
    "✅": (0.58, "verified/success"),
    "🌟": (0.72, "five-star"),
    "⭐": (0.65, "star"),
}

EMOTICON_LEXICON: dict[str, tuple[float, str]] = {
    ":)": (0.58, "smile emoticon"),
    ":-)": (0.58, "smile emoticon"),
    ":D": (0.75, "big grin emoticon"),
    "<3": (0.78, "heart emoticon"),
    ":(": (-0.64, "frown emoticon"),
    ":-(": (-0.64, "frown emoticon"),
    ":'(": (-0.74, "crying emoticon"),
    ":/": (-0.42, "skeptical emoticon"),
    ":-/": (-0.42, "skeptical emoticon"),
    ">:(": (-0.80, "angry emoticon"),
}

# Domain-specific polarity overrides
DOMAIN_OVERRIDES: dict[str, dict[str, tuple[float, str]]] = {
    "general": {},
    "software": {
        "unpredictable": (-0.74, "software: erratic behavior"),
        "predictable": (0.62, "software: reliable behavior"),
        "aggressive": (-0.45, "software: intrusive/pushy"),
        "lightweight": (0.72, "software: low resource usage"),
        "heavy": (-0.52, "software: resource hog"),
        "sick": (0.40, "general slang vs bug"),
        "kill": (-0.30, "software: terminate process"),
        "killed": (-0.35, "software: terminated"),
        "abort": (-0.45, "software: cancelled operation"),
        "cold": (-0.35, "software: cold start latency"),
        "bloated": (-0.78, "software: excess dependencies/RAM"),
        "simple": (0.60, "software: easy to use"),
        "opinionated": (0.20, "software: structured framework"),
        "breaking": (-0.72, "software: breaking change"),
    },
    "ecommerce": {
        "cheap": (-0.52, "ecommerce: often implies flimsy quality"),
        "affordable": (0.72, "ecommerce: good value"),
        "heavy": (-0.15, "ecommerce: sturdy vs bulky"),
        "small": (-0.25, "ecommerce: smaller than expected"),
        "tight": (-0.32, "ecommerce: sizing fit issue"),
        "cold": (-0.58, "ecommerce/food: cold delivery"),
        "unpredictable": (-0.60, "ecommerce: inconsistent quality"),
        "addictive": (0.45, "ecommerce: compelling product"),
        "return": (-0.35, "ecommerce: product return"),
        "returned": (-0.52, "ecommerce: sent item back"),
    },
    "finance": {
        "cheap": (0.58, "finance: undervalued / attractive entry"),
        "expensive": (-0.55, "finance: overvalued"),
        "aggressive": (0.35, "finance: high-growth strategy"),
        "conservative": (0.25, "finance: capital preservation"),
        "unpredictable": (-0.78, "finance: high uncertainty/volatility"),
        "volatile": (-0.65, "finance: unstable returns"),
        "steady": (0.66, "finance: consistent returns"),
        "flat": (-0.15, "finance: zero growth"),
        "short": (-0.25, "finance: short position / shortfall"),
        "long": (0.35, "finance: bullish long position"),
        "drop": (-0.65, "finance: price decline"),
        "dropped": (-0.68, "finance: price decline"),
        "rally": (0.74, "finance: market surge"),
        "crash": (-0.90, "finance: market collapse"),
    },
    "entertainment": {
        "unpredictable": (0.74, "entertainment: exciting plot twists"),
        "predictable": (-0.64, "entertainment: cliché / boring plot"),
        "dark": (0.25, "entertainment: atmospheric/gritty"),
        "twisted": (0.42, "entertainment: intriguing suspense"),
        "addictive": (0.80, "entertainment: binge-worthy"),
        "crazy": (0.52, "entertainment: wild/exciting"),
        "insane": (0.64, "entertainment: mind-blowing"),
        "tearjerker": (0.62, "entertainment: emotionally moving"),
        "slow": (-0.55, "entertainment: poor pacing"),
        "sick": (0.72, "entertainment: awesome/cool"),
        "scary": (0.25, "entertainment: effective horror"),
    },
    "healthcare": {
        "negative": (0.65, "healthcare: negative test result is good news!"),
        "positive": (-0.35, "healthcare: positive test result can mean illness"),
        "benign": (0.72, "healthcare: non-harmful"),
        "malignant": (-0.90, "healthcare: dangerous"),
        "acute": (-0.55, "healthcare: severe sudden symptom"),
        "chronic": (-0.62, "healthcare: persistent condition"),
        "stable": (0.76, "healthcare: patient stabilized"),
        "critical": (-0.82, "healthcare: serious condition"),
        "normal": (0.62, "healthcare: healthy baseline"),
        "unremarkable": (0.52, "healthcare: no abnormalities found"),
    },
}

NEGATIONS = {
    "not", "no", "never", "neither", "nor", "none", "nobody", "nothing",
    "nowhere", "hardly", "barely", "scarcely", "seldom", "rarely", "without",
    "lack", "lacking", "lacks", "cannot", "cant", "can't", "wont", "won't",
    "dont", "don't", "doesnt", "doesn't", "didnt", "didn't", "isnt", "isn't",
    "arent", "aren't", "wasnt", "wasn't", "werent", "weren't", "havent", "haven't",
    "hasnt", "hasn't", "hadnt", "hadn't", "wouldnt", "wouldn't", "shouldnt",
    "shouldn't", "couldnt", "couldn't", "mustnt", "mustn't", "ain't", "aint",
}

INTENSIFIERS: dict[str, float] = {
    "very": 1.30, "extremely": 1.50, "incredibly": 1.45, "absolutely": 1.48,
    "totally": 1.38, "completely": 1.42, "utterly": 1.48, "really": 1.28,
    "so": 1.25, "super": 1.35, "mega": 1.40, "insanely": 1.45, "ridiculously": 1.40,
    "deeply": 1.32, "truly": 1.30, "highly": 1.32, "exceptionally": 1.42,
    "unbelievably": 1.45, "genuinely": 1.25, "literally": 1.20, "af": 1.35,
    "too": 1.20, "way": 1.25,
    # Diminishers
    "slightly": 0.55, "somewhat": 0.65, "barely": 0.45, "kinda": 0.65,
    "kind": 0.70, "sort": 0.70, "mildly": 0.55, "a bit": 0.65, "little": 0.65,
    "marginally": 0.50, "moderately": 0.70, "partly": 0.65,
}

CONTRAST_CONJUNCTIONS = {"but", "however", "though", "although", "yet", "except", "whereas", "while", "despite"}

ASPECT_KEYWORDS: dict[str, set[str]] = {
    "Price & Value": {
        "price", "cost", "expensive", "cheap", "overpriced", "affordable", "value",
        "worth", "money", "penny", "fee", "fees", "subscription", "billing", "refund",
        "discount", "ripoff", "paisa", "vasool", "pricing",
    },
    "Performance & Speed": {
        "fast", "slow", "speed", "lag", "laggy", "snappy", "sluggish", "latency",
        "crash", "crashed", "crashes", "crashing", "freeze", "froze", "bug", "bugs",
        "buggy", "glitch", "glitches", "smooth", "responsive", "performance", "loading",
        "load", "timeout", "stable", "unstable", "janky", "scuffed",
    },
    "UI & Usability": {
        "ui", "ux", "design", "interface", "layout", "clean", "intuitive", "confusing",
        "clunky", "easy", "easier", "hard", "difficult", "complicated", "navigation",
        "dark", "theme", "readable", "aesthetic", "ugly", "modern", "sleek",
    },
    "Customer Support": {
        "support", "service", "staff", "agent", "representative", "team", "help",
        "helpful", "unhelpful", "rude", "polite", "friendly", "response", "reply",
        "ignored", "resolved", "ticket", "ghosted", "compassionate", "attentive",
    },
    "Quality & Reliability": {
        "quality", "reliable", "unreliable", "durable", "broken", "defective", "faulty",
        "damaged", "flawed", "flawless", "solid", "sturdy", "build", "material",
        "accurate", "trash", "garbage", "masterpiece", "consistent", "predictable",
        "unpredictable",
    },
    "Delivery & Logistics": {
        "delivery", "shipping", "shipped", "package", "arrived", "late", "delay",
        "delayed", "packaging", "courier", "tracking", "box", "fast",
    },
    "Security & Privacy": {
        "security", "secure", "insecure", "privacy", "private", "data", "leak",
        "scam", "fraud", "trust", "trustworthy", "shady", "safe", "encrypted", "spam",
    },
}

SUBJECTIVE_MARKERS = {
    "i", "me", "my", "mine", "we", "our", "think", "feel", "felt", "believe",
    "seem", "seems", "opinion", "personally", "honestly", "frankly", "love",
    "hate", "wish", "hope", "recommend", "favorite", "favourite", "amazing",
    "terrible", "awful", "best", "worst", "impressive", "disappointed",
}

OBJECTIVE_MARKERS = {
    "according", "report", "reported", "measured", "weighs", "kg", "grams", "mm",
    "cm", "percent", "%", "published", "released", "scheduled", "located",
    "contains", "consists", "version", "monday", "tuesday", "wednesday",
    "thursday", "friday", "saturday", "sunday", "january", "february", "march",
    "april", "june", "july", "august", "september", "october", "november", "december",
}

SARCASM_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\b(oh|wow|yay)\s+(great|awesome|wonderful|fantastic|perfect)\b", re.I),
     "Sarcastic interjection ('oh great / wow awesome')"),
    (re.compile(r"\b(yeah|sure),?\s*(right|totally|definitely)\b", re.I),
     "Dismissive sarcasm phrase ('yeah right')"),
    (re.compile(r"\bjust what i (always )?(needed|wanted)\b", re.I),
     "Ironic phrasing ('just what I needed')"),
    (re.compile(r"\bthanks for nothing\b", re.I),
     "Sarcastic gratitude ('thanks for nothing')"),
    (re.compile(r"\bgood luck with that\b", re.I),
     "Sarcastic skepticism ('good luck with that')"),
    (re.compile(r"\bwhat a surprise\b", re.I),
     "Ironic surprise ('what a surprise')"),
    (re.compile(r'["“](amazing|great|best|fantastic|wonderful|genius|helpful|fast)["”]', re.I),
     "Scare quotes around positive adjective"),
    (re.compile(r"\b(love|loved|loving)\s+(how|when|that)\s+.*\b(crash|crashed|broken|bug|slow|fail|failed|wait|waiting|error|lost|deleted|frozen)\b", re.I),
     "Positive verb paired with negative failure event"),
]

# PII & Noise patterns
RE_HTML_TAGS = re.compile(r"<[^>]+>")
RE_URL = re.compile(r"https?://\S+|www\.\S+", re.I)
RE_EMAIL = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
RE_PHONE = re.compile(r"(?:\+?\d{1,3}[\s.-]?)?(?:\(?\d{3}\)?[\s.-]?)\d{3}[\s.-]?\d{4}\b")
RE_CARD = re.compile(r"\b(?:\d[ -]*?){13,16}\b")
RE_IP = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")
RE_MENTION = re.compile(r"(?<!\S)@[A-Za-z0-9_]+")
RE_ELONGATED = re.compile(r"([A-Za-z])\1{2,}")
RE_WHITESPACE = re.compile(r"\s+")


# ---------------------------------------------------------------------------
# Sanitization, Noise & PII Guard
# ---------------------------------------------------------------------------

def sanitize_and_redact(
    raw_text: str,
    clean_noise: bool = True,
    redact_pii: bool = True,
) -> dict[str, Any]:
    """Strip HTML/URL noise, normalize elongated characters, and optionally redact PII."""
    text = raw_text or ""
    noise_report: list[str] = []
    pii_counts: dict[str, int] = {"emails": 0, "phones": 0, "cards": 0, "ips": 0}

    if clean_noise:
        decoded = html.unescape(text)
        if decoded != text:
            noise_report.append("Decoded HTML entities")
        text = decoded

        html_matches = RE_HTML_TAGS.findall(text)
        if html_matches:
            noise_report.append(f"Stripped {len(html_matches)} HTML tag(s)")
            text = RE_HTML_TAGS.sub(" ", text)

        url_matches = RE_URL.findall(text)
        if url_matches:
            noise_report.append(f"Removed {len(url_matches)} URL(s)")
            text = RE_URL.sub(" ", text)

    if redact_pii:
        text, n_emails = RE_EMAIL.subn("[REDACTED_EMAIL]", text)
        text, n_cards = RE_CARD.subn("[REDACTED_CARD]", text)
        text, n_phones = RE_PHONE.subn("[REDACTED_PHONE]", text)
        text, n_ips = RE_IP.subn("[REDACTED_IP]", text)
        pii_counts = {"emails": n_emails, "phones": n_phones, "cards": n_cards, "ips": n_ips}

    if clean_noise:
        mention_matches = RE_MENTION.findall(text)
        if mention_matches:
            noise_report.append(f"Normalized {len(mention_matches)} @mention(s)")
            text = RE_MENTION.sub(" ", text)

        # Collapse excessive alphabetic repeats (e.g., "amaaaazing" -> "amaazing")
        elongated_text = RE_ELONGATED.sub(lambda m: m.group(1) * 2, text)
        if elongated_text != text:
            noise_report.append("Normalized elongated characters")
            text = elongated_text

    text = RE_WHITESPACE.sub(" ", text).strip()

    return {
        "cleaned_text": text,
        "noise_actions": noise_report,
        "pii_redacted": pii_counts,
        "total_pii_redacted": sum(pii_counts.values()),
    }


def detect_spam_or_bot(raw_text: str, cleaned_text: str) -> dict[str, Any]:
    """Flag noisy web spam, promo links, or low-signal bot patterns."""
    reasons: list[str] = []
    urls = RE_URL.findall(raw_text)
    if len(urls) >= 2:
        reasons.append("Multiple external URLs")
    if re.search(r"\b(buy now|click here|free crypto|dm for promo|subscribe now|guaranteed profit|whatsapp me)\b", raw_text, re.I):
        reasons.append("Promotional / spam keywords")
    alpha_chars = [c for c in cleaned_text if c.isalpha()]
    if len(alpha_chars) >= 15:
        upper_ratio = sum(1 for c in alpha_chars if c.isupper()) / len(alpha_chars)
        if upper_ratio > 0.75:
            reasons.append("Excessive ALL-CAPS shouting")
    if len(cleaned_text.split()) >= 8:
        words = [w.lower() for w in cleaned_text.split()]
        unique_ratio = len(set(words)) / len(words)
        if unique_ratio < 0.35:
            reasons.append("Repetitive bot-like phrasing")

    return {
        "is_spam_suspected": len(reasons) > 0,
        "reasons": reasons,
    }


# ---------------------------------------------------------------------------
# Tokenization, Clause Parsing & Language Detection
# ---------------------------------------------------------------------------

TOKEN_RE = re.compile(
    r"[A-Za-zÀ-ÿ]+(?:'[A-Za-z]+)?|[\U0001F300-\U0001FAFF\u2600-\u27BF]+|:\)|:-\)|:D|<3|:\(|:-\(|:'\(|:/|:-/|>\:\(|[!?.,;\"“”]+|\d+(?:\.\d+)?%?"
)


@dataclass
class TokenSpan:
    text: str
    start: int
    end: int
    weight: float = 0.0
    tags: list[str] = field(default_factory=list)
    reason: str = ""


def _split_clauses(text: str) -> list[str]:
    """Split text into clauses along punctuation and contrast conjunctions."""
    # First split by sentence boundaries
    sentences = re.split(r"(?<=[.!?\n])\s+", text)
    clauses: list[str] = []
    contrast_split = re.compile(r"\s+(?=(?:but|however|though|although|yet|whereas)\b)|,\s+", re.I)
    for sent in sentences:
        sent = sent.strip()
        if not sent:
            continue
        parts = [p.strip() for p in contrast_split.split(sent) if p.strip()]
        clauses.extend(parts)
    return clauses or ([text] if text else [])


def _detect_languages(tokens: list[str]) -> list[str]:
    langs: set[str] = set()
    has_english = False
    for tok in tokens:
        low = tok.lower()
        if low in MULTILINGUAL_LEXICON:
            langs.add(MULTILINGUAL_LEXICON[low][1])
        elif low in BASE_LEXICON or low in SLANG_LEXICON or low in NEGATIONS:
            has_english = True
    if has_english or not langs:
        langs.add("en")
    return sorted(langs)


def _detect_sarcasm(text: str, raw_score: float, emojis_found: list[tuple[str, float]]) -> tuple[bool, float, list[str]]:
    """Detect sarcasm/irony using structural patterns and emoji-text polarity conflict."""
    cues: list[str] = []
    for pattern, desc in SARCASM_PATTERNS:
        if pattern.search(text):
            cues.append(desc)

    # Check emoji-text mismatch (e.g., positive text + eye-roll/clown/upside-down smile)
    sarcastic_emojis = [e for e, w in emojis_found if e in {"🙃", "🙄", "🤡", "😒", "😑"}]
    if sarcastic_emojis and raw_score > 0.15:
        cues.append(f"Positive wording paired with sarcastic emoji ({''.join(sarcastic_emojis)})")

    # Exaggerated exclamation with negative context
    if "!!" in text and any(w in text.lower() for w in ("crash", "broken", "delay", "wait", "error", "bug", "lost")) and raw_score > 0:
        cues.append("Exaggerated enthusiasm paired with negative incident")

    confidence = min(0.95, 0.45 * len(cues) + (0.25 if cues else 0.0))
    return (len(cues) > 0, round(confidence, 2), cues)


def _analyze_clause(
    clause_text: str,
    domain: str,
    offset_base: int = 0,
) -> dict[str, Any]:
    """Analyze a single clause with negation scope, intensifiers, phrases, and domain overrides."""
    domain_map = DOMAIN_OVERRIDES.get(domain, {})
    lower_clause = clause_text.lower()

    # Track matched character spans for phrases so we don't double-count words
    covered_ranges: list[tuple[int, int]] = []
    clause_contributions: list[dict[str, Any]] = []
    aspect_hits: dict[str, list[float]] = {}
    clause_scores: list[float] = []
    slang_hits = 0
    emoji_hits: list[tuple[str, float]] = []

    # 1. Check multi-word phrases first (longest first)
    for phrase, (p_score, p_reason) in sorted(PHRASE_LEXICON.items(), key=lambda kv: -len(kv[0])):
        for m in re.finditer(rf"(?<!\w){re.escape(phrase)}(?!\w)", lower_clause):
            start, end = m.span()
            if any(not (end <= cs or start >= ce) for cs, ce in covered_ranges):
                continue
            covered_ranges.append((start, end))
            clause_scores.append(p_score)
            clause_contributions.append({
                "text": clause_text[start:end],
                "start": offset_base + start,
                "end": offset_base + end,
                "weight": round(p_score, 3),
                "tags": ["phrase"],
                "reason": p_reason,
            })
            # Check aspect relevance for phrase words
            for word in phrase.split():
                for asp, kw_set in ASPECT_KEYWORDS.items():
                    if word in kw_set:
                        aspect_hits.setdefault(asp, []).append(p_score)

    # 2. Check Hinglish multi-word phrase "paisa vasool"
    for m in re.finditer(r"(?<!\w)paisa\s+vasool(?!\w)", lower_clause):
        start, end = m.span()
        if not any(not (end <= cs or start >= ce) for cs, ce in covered_ranges):
            covered_ranges.append((start, end))
            score = MULTILINGUAL_LEXICON["paisa vasool"][0]
            clause_scores.append(score)
            clause_contributions.append({
                "text": clause_text[start:end],
                "start": offset_base + start,
                "end": offset_base + end,
                "weight": round(score, 3),
                "tags": ["multilingual", "hi-en"],
                "reason": "Hinglish: great value for money",
            })
            aspect_hits.setdefault("Price & Value", []).append(score)

    # 3. Token-by-token evaluation with negation scope & intensifiers
    negation_active = False
    negation_ttl = 0
    pending_multiplier = 1.0
    negation_count = 0

    matches = list(TOKEN_RE.finditer(clause_text))
    for idx, m in enumerate(matches):
        tok = m.group(0)
        start, end = m.span()
        low = tok.lower()

        if any(not (end <= cs or start >= ce) for cs, ce in covered_ranges):
            continue

        # Clause punctuation resets negation scope
        if tok in {",", ";", ".", "!", "?"}:
            if tok == "!" and clause_scores:
                # Slight emphasis for exclamation
                clause_scores[-1] = max(-1.0, min(1.0, clause_scores[-1] * 1.10))
            negation_active = False
            negation_ttl = 0
            pending_multiplier = 1.0
            continue

        # Contrast word resets local negation
        if low in CONTRAST_CONJUNCTIONS:
            negation_active = False
            negation_ttl = 0
            pending_multiplier = 1.0
            continue

        # Negation tracker (handles double negation)
        if low in NEGATIONS:
            negation_count += 1
            negation_active = (negation_count % 2 == 1)
            negation_ttl = 4
            continue

        # Intensifier / diminisher
        if low in INTENSIFIERS and low != "af":
            pending_multiplier *= INTENSIFIERS[low]
            continue

        # Check trailing "af" intensifier on previous contribution
        if low == "af" and clause_scores:
            clause_scores[-1] = max(-1.0, min(1.0, clause_scores[-1] * 1.35))
            if clause_contributions:
                clause_contributions[-1]["weight"] = round(clause_scores[-1], 3)
                clause_contributions[-1]["tags"].append("intensified")
            continue

        # Determine base score & tags
        score: float | None = None
        tags: list[str] = []
        reason = ""

        # Check emojis (can contain multiple chars in one match)
        emoji_chars = [ch for ch in tok if ch in EMOJI_LEXICON]
        if emoji_chars:
            e_scores = [EMOJI_LEXICON[ch][0] for ch in emoji_chars]
            score = sum(e_scores) / len(e_scores)
            tags.append("emoji")
            reason = EMOJI_LEXICON[emoji_chars[0]][1]
            for ch in emoji_chars:
                emoji_hits.append((ch, EMOJI_LEXICON[ch][0]))
        elif tok in EMOTICON_LEXICON:
            score, reason = EMOTICON_LEXICON[tok]
            tags.append("emoticon")
            emoji_hits.append((tok, score))
        else:
            # Resolve exact token or elongated variants (e.g. "amaaaazing" -> "amazing", "goooood" -> "good")
            candidates = [low]
            if re.search(r"(.)\1{1,}", low):
                c2 = re.sub(r"(.)\1{2,}", r"\1\1", low)
                c1 = re.sub(r"(.)\1+", r"\1", low)
                for cand in (c2, c1):
                    if cand not in candidates:
                        candidates.append(cand)

            for cand in candidates:
                if cand in domain_map:
                    score, reason = domain_map[cand]
                    tags.append("domain_override")
                    break
                if cand in MULTILINGUAL_LEXICON:
                    score, lang_code, desc = MULTILINGUAL_LEXICON[cand]
                    tags.extend(["multilingual", lang_code])
                    reason = f"{lang_code}: {desc}"
                    break
                if cand in SLANG_LEXICON:
                    score, reason = SLANG_LEXICON[cand]
                    tags.append("slang")
                    slang_hits += 1
                    break
                if cand in BASE_LEXICON:
                    score = BASE_LEXICON[cand]
                    tags.append("lexicon")
                    reason = "base sentiment lexicon"
                    break

        if score is not None and score != 0.0:
            # Apply intensifier
            if pending_multiplier != 1.0:
                score *= pending_multiplier
                tags.append("intensified" if pending_multiplier > 1.0 else "diminished")
                pending_multiplier = 1.0

            # Apply negation (flip & slightly dampen, e.g., "not good" -> -0.75 * 0.6 = -0.45)
            if negation_active:
                score = -score * 0.78
                tags.append("negated")
                reason = f"negated ({reason})"
                negation_active = False
                negation_ttl = 0
                negation_count = 0

            # Slight boost for ALL-CAPS individual emphasis word (not whole sentence)
            if tok.isalpha() and len(tok) >= 3 and tok.isupper():
                score *= 1.15
                tags.append("all_caps_emphasis")

            score = max(-1.0, min(1.0, score))
            clause_scores.append(score)
            clause_contributions.append({
                "text": tok,
                "start": offset_base + start,
                "end": offset_base + end,
                "weight": round(score, 3),
                "tags": tags,
                "reason": reason,
            })

            # Associate with aspect keywords in same clause
            clause_words = {m2.group(0).lower() for m2 in matches}
            for asp, kw_set in ASPECT_KEYWORDS.items():
                if low in kw_set or (clause_words & kw_set):
                    aspect_hits.setdefault(asp, []).append(score)
        else:
            if negation_ttl > 0:
                negation_ttl -= 1
                if negation_ttl == 0:
                    negation_active = False
                    negation_count = 0
            # Reset pending multiplier if non-sentiment non-filler word intervenes far away
            if low not in {"a", "an", "the", "is", "are", "was", "were", "be", "to", "of", "and"}:
                pending_multiplier = 1.0

    # Aggregate clause score
    if clause_scores:
        # Weight stronger emotional cues slightly more than tiny neutral filler
        clause_polarity = sum(clause_scores) / math.sqrt(len(clause_scores) + 0.35)
        clause_polarity = max(-1.0, min(1.0, clause_polarity))
    else:
        clause_polarity = 0.0

    return {
        "text": clause_text,
        "score": round(clause_polarity, 4),
        "raw_scores": clause_scores,
        "contributions": clause_contributions,
        "aspect_hits": aspect_hits,
        "slang_hits": slang_hits,
        "emoji_hits": emoji_hits,
    }


def _chunk_text(text: str, max_words_per_chunk: int = 120) -> list[str]:
    """Split arbitrary-length text into semantic chunks without truncating."""
    words = text.split()
    if len(words) <= max_words_per_chunk:
        return [text]

    sentences = re.split(r"(?<=[.!?\n])\s+", text)
    chunks: list[str] = []
    current: list[str] = []
    current_wc = 0

    for sent in sentences:
        sw = len(sent.split())
        if current and current_wc + sw > max_words_per_chunk:
            chunks.append(" ".join(current))
            current = [sent]
            current_wc = sw
        else:
            current.append(sent)
            current_wc += sw

    if current:
        chunks.append(" ".join(current))
    return chunks


# ---------------------------------------------------------------------------
# Public Analysis API
# ---------------------------------------------------------------------------

def analyze_text(
    raw_text: str,
    domain: str = "general",
    clean_noise: bool = True,
    redact_pii: bool = True,
) -> dict[str, Any]:
    """Run full multi-stage sentiment analysis on a single document of any length."""
    t0 = time.perf_counter()
    domain = domain if domain in DOMAIN_OVERRIDES else "general"

    hygiene = sanitize_and_redact(raw_text, clean_noise=clean_noise, redact_pii=redact_pii)
    cleaned = hygiene["cleaned_text"]
    spam_info = detect_spam_or_bot(raw_text, cleaned)

    if not cleaned:
        return {
            "label": "Neutral",
            "polarity": 0.0,
            "confidence": 0.0,
            "subjectivity": 0.0,
            "objectivity_label": "Empty / No Signal",
            "is_mixed": False,
            "sarcasm_detected": False,
            "sarcasm_confidence": 0.0,
            "sarcasm_cues": [],
            "domain": domain,
            "languages": ["en"],
            "word_count": 0,
            "chunk_count": 0,
            "chunks": [],
            "aspects": {},
            "contributions": [],
            "cleaned_text": "",
            "hygiene": hygiene,
            "spam": spam_info,
            "latency_ms": round((time.perf_counter() - t0) * 1000, 2),
        }

    chunks = _chunk_text(cleaned, max_words_per_chunk=120)
    chunk_results: list[dict[str, Any]] = []
    all_contributions: list[dict[str, Any]] = []
    all_aspect_hits: dict[str, list[float]] = {}
    all_emoji_hits: list[tuple[str, float]] = []
    all_pos_scores: list[float] = []
    all_neg_scores: list[float] = []

    running_offset = 0
    for idx, chunk in enumerate(chunks):
        # Find exact offset of chunk in cleaned text
        found_at = cleaned.find(chunk, running_offset)
        chunk_base = found_at if found_at != -1 else running_offset

        clauses = _split_clauses(chunk)
        clause_results: list[dict[str, Any]] = []
        clause_search_from = 0

        for clause in clauses:
            c_pos = chunk.find(clause, clause_search_from)
            c_offset = chunk_base + (c_pos if c_pos != -1 else clause_search_from)
            if c_pos != -1:
                clause_search_from = c_pos + len(clause)

            res = _analyze_clause(clause, domain=domain, offset_base=c_offset)
            clause_results.append(res)
            all_contributions.extend(res["contributions"])
            all_emoji_hits.extend(res["emoji_hits"])

            for sc in res["raw_scores"]:
                if sc > 0:
                    all_pos_scores.append(sc)
                elif sc < 0:
                    all_neg_scores.append(sc)

            for asp, vals in res["aspect_hits"].items():
                all_aspect_hits.setdefault(asp, []).extend(vals)

        # Contrastive clause weighting: clauses after "but/however" carry higher emphasis
        if len(clause_results) > 1:
            weighted = []
            for ci, cr in enumerate(clause_results):
                w = 1.25 if ci == len(clause_results) - 1 and re.match(r"^(but|however|though|yet)\b", cr["text"], re.I) else 1.0
                weighted.append(cr["score"] * w)
            chunk_score = sum(weighted) / len(weighted)
        else:
            chunk_score = clause_results[0]["score"] if clause_results else 0.0

        chunk_score = max(-1.0, min(1.0, chunk_score))
        chunk_results.append({
            "index": idx + 1,
            "preview": chunk[:110] + ("..." if len(chunk) > 110 else ""),
            "word_count": len(chunk.split()),
            "polarity": round(chunk_score, 3),
        })
        if found_at != -1:
            running_offset = found_at + len(chunk)

    raw_polarity = sum(c["polarity"] for c in chunk_results) / len(chunk_results)

    # Sarcasm evaluation across entire cleaned text
    sarcasm_detected, sarcasm_conf, sarcasm_cues = _detect_sarcasm(cleaned, raw_polarity, all_emoji_hits)
    polarity = raw_polarity
    if sarcasm_detected:
        # Flip positive/neutral surface phrasing into negative sarcastic sentiment
        if polarity >= -0.05:
            polarity = -max(0.55, min(0.88, abs(polarity) + 0.45))
        else:
            polarity = max(-1.0, polarity - 0.15)

    polarity = max(-1.0, min(1.0, round(polarity, 4)))

    # Mixed sentiment detection
    pos_strength = sum(all_pos_scores)
    neg_strength = abs(sum(all_neg_scores))
    is_mixed = (not sarcasm_detected) and pos_strength >= 0.45 and neg_strength >= 0.45 and (
        min(pos_strength, neg_strength) / max(pos_strength, neg_strength) >= 0.35
    )

    # Subjectivity vs Objectivity estimation
    tokens_plain = [m.group(0) for m in TOKEN_RE.finditer(cleaned)]
    low_tokens = [t.lower() for t in tokens_plain]
    subj_hits = sum(1 for t in low_tokens if t in SUBJECTIVE_MARKERS) + len(all_contributions)
    obj_hits = sum(1 for t in low_tokens if t in OBJECTIVE_MARKERS) + sum(1 for t in low_tokens if any(ch.isdigit() for ch in t))
    total_words = max(1, len(cleaned.split()))

    subjectivity = min(1.0, max(0.0, (subj_hits * 1.15) / max(3.0, total_words * 0.45) - (obj_hits * 0.08)))
    subjectivity = round(subjectivity, 2)

    if subjectivity < 0.22 and abs(polarity) < 0.18 and not sarcasm_detected:
        objectivity_label = "Objective / Factual"
    elif subjectivity < 0.45:
        objectivity_label = "Balanced / Semi-Objective"
    else:
        objectivity_label = "Subjective / Opinionated"

    # Final categorical label
    if sarcasm_detected:
        label = "Negative (Sarcastic)"
    elif is_mixed and abs(polarity) < 0.38:
        label = "Mixed"
    elif polarity >= 0.18:
        label = "Positive"
    elif polarity <= -0.18:
        label = "Negative"
    else:
        label = "Neutral"

    # Confidence calculation
    signal_density = len(all_contributions) / max(1, total_words)
    confidence = min(0.98, max(0.35, 0.42 + abs(polarity) * 0.42 + min(0.20, signal_density * 0.6)))
    if label == "Neutral" and objectivity_label == "Objective / Factual":
        confidence = max(confidence, 0.78)
    if sarcasm_detected:
        confidence = max(confidence, sarcasm_conf)
    confidence = round(confidence, 2)

    # Aspect breakdown
    aspects: dict[str, dict[str, Any]] = {}
    for asp, vals in all_aspect_hits.items():
        if not vals:
            continue
        avg = sum(vals) / len(vals)
        if sarcasm_detected and avg > 0:
            avg = -abs(avg)
        avg = round(max(-1.0, min(1.0, avg)), 3)
        asp_label = "Positive" if avg >= 0.15 else ("Negative" if avg <= -0.15 else "Neutral")
        aspects[asp] = {
            "score": avg,
            "label": asp_label,
            "mentions": len(vals),
        }

    languages = _detect_languages(tokens_plain)
    latency_ms = round((time.perf_counter() - t0) * 1000, 2)

    return {
        "label": label,
        "polarity": polarity,
        "confidence": confidence,
        "subjectivity": subjectivity,
        "objectivity_label": objectivity_label,
        "is_mixed": is_mixed,
        "sarcasm_detected": sarcasm_detected,
        "sarcasm_confidence": sarcasm_conf,
        "sarcasm_cues": sarcasm_cues,
        "domain": domain,
        "languages": languages,
        "word_count": len(cleaned.split()),
        "chunk_count": len(chunk_results),
        "chunks": chunk_results,
        "aspects": aspects,
        "contributions": sorted(all_contributions, key=lambda c: c["start"]),
        "cleaned_text": cleaned,
        "hygiene": hygiene,
        "spam": spam_info,
        "latency_ms": latency_ms,
    }


def analyze_batch(
    texts: list[str],
    domain: str = "general",
    clean_noise: bool = True,
    redact_pii: bool = True,
    filter_spam: bool = True,
    deduplicate: bool = True,
) -> dict[str, Any]:
    """Analyze a batch of texts with deduplication, spam filtering, and aggregate aspect telemetry."""
    t0 = time.perf_counter()
    seen_hashes: set[str] = set()
    items: list[dict[str, Any]] = []
    skipped_duplicates = 0
    flagged_spam = 0
    total_pii = 0

    label_counts: dict[str, int] = {
        "Positive": 0,
        "Negative": 0,
        "Negative (Sarcastic)": 0,
        "Mixed": 0,
        "Neutral": 0,
    }
    aspect_agg: dict[str, list[float]] = {}
    polarities: list[float] = []

    for idx, raw in enumerate(texts):
        raw_str = (raw or "").strip()
        if not raw_str:
            continue

        norm_hash = hashlib.sha256(RE_WHITESPACE.sub(" ", raw_str.lower()).encode("utf-8")).hexdigest()
        if deduplicate and norm_hash in seen_hashes:
            skipped_duplicates += 1
            continue
        seen_hashes.add(norm_hash)

        result = analyze_text(raw_str, domain=domain, clean_noise=clean_noise, redact_pii=redact_pii)
        total_pii += result["hygiene"]["total_pii_redacted"]

        if result["spam"]["is_spam_suspected"]:
            flagged_spam += 1
            if filter_spam:
                items.append({
                    "row": idx + 1,
                    "filtered": True,
                    "filter_reason": ", ".join(result["spam"]["reasons"]),
                    "cleaned_text": result["cleaned_text"],
                    "label": "Filtered (Spam/Bot)",
                    "polarity": 0.0,
                    "confidence": 0.0,
                    "aspects": {},
                    "sarcasm_detected": False,
                })
                continue

        label_counts[result["label"]] = label_counts.get(result["label"], 0) + 1
        polarities.append(result["polarity"])
        for asp, adata in result["aspects"].items():
            aspect_agg.setdefault(asp, []).append(adata["score"])

        items.append({
            "row": idx + 1,
            "filtered": False,
            "filter_reason": "",
            "cleaned_text": result["cleaned_text"],
            "label": result["label"],
            "polarity": result["polarity"],
            "confidence": result["confidence"],
            "objectivity_label": result["objectivity_label"],
            "sarcasm_detected": result["sarcasm_detected"],
            "is_mixed": result["is_mixed"],
            "languages": result["languages"],
            "aspects": result["aspects"],
            "latency_ms": result["latency_ms"],
        })

    aggregate_aspects = {
        asp: {
            "avg_score": round(sum(vals) / len(vals), 3),
            "mentions": len(vals),
        }
        for asp, vals in aspect_agg.items()
    }

    avg_polarity = round(sum(polarities) / len(polarities), 3) if polarities else 0.0
    total_ms = round((time.perf_counter() - t0) * 1000, 2)

    return {
        "summary": {
            "total_submitted": len(texts),
            "analyzed_count": len(polarities),
            "skipped_duplicates": skipped_duplicates,
            "flagged_spam": flagged_spam,
            "total_pii_redacted": total_pii,
            "avg_polarity": avg_polarity,
            "label_counts": label_counts,
            "aspects": aggregate_aspects,
            "total_latency_ms": total_ms,
        },
        "items": items,
    }


def parse_uploaded_batch(filename: str, content: bytes) -> list[str]:
    """Extract text records from uploaded CSV, TSV, JSON, or plain-text files."""
    text_data = content.decode("utf-8", errors="replace")
    lower_name = (filename or "").lower()

    if lower_name.endswith(".json"):
        import json
        parsed = json.loads(text_data)
        if isinstance(parsed, list):
            out: list[str] = []
            for entry in parsed:
                if isinstance(entry, str):
                    out.append(entry)
                elif isinstance(entry, dict):
                    for key in ("text", "review", "comment", "feedback", "body", "message", "content"):
                        if key in entry and isinstance(entry[key], str):
                            out.append(entry[key])
                            break
            return out
        raise ValueError("JSON upload must be an array of strings or objects with a text/review field.")

    if lower_name.endswith(".csv") or lower_name.endswith(".tsv"):
        delimiter = "\t" if lower_name.endswith(".tsv") else ","
        reader = csv.DictReader(io.StringIO(text_data), delimiter=delimiter)
        if reader.fieldnames:
            preferred = [f for f in reader.fieldnames if f and f.lower() in {"text", "review", "comment", "feedback", "body", "message", "content"}]
            target_col = preferred[0] if preferred else reader.fieldnames[0]
            return [row[target_col] for row in reader if row.get(target_col)]

    return [line.strip() for line in text_data.splitlines() if line.strip()]
