"""Khmer / English text for the bot (ADR-006, steps 2-5).

The user picks a language with the /start buttons or /language, then a mode
(DSE Course or Senior Help) with the mode buttons or /mode. Handlers keep both
in context.chat_data["lang"] and ["mode"] (private chats only, so one chat = one user).
Strings are HTML-ready: "<" and ">" in examples are already escaped.

Only the first-contact messages are translated in this step (help, about, usage
hints, language messages). Project cards and other replies follow later.
"""

from __future__ import annotations

LANGUAGES = ("km", "en")  # button order: Khmer first
DEFAULT = "en"
LANGUAGE_NAMES = {"km": "ភាសាខ្មែរ", "en": "English"}

CHOOSE_LANGUAGE = "សូមជ្រើសរើសភាសា / Please choose a language:"

TEXT = {
    "help": {
        "en": (
            "<b>RUPP Senior Project Knowledge Base</b>\n"
            "Search past senior projects and the seniors who built them.\n\n"
            "/search &lt;topic&gt; — find projects (or just type a topic)\n"
            "/senior &lt;name&gt; — open a senior's portfolio\n"
            "/year &lt;yyyy&gt; — browse projects of one year\n"
            "/mode — switch service (DSE Course / Senior Help)\n"
            "/language — change the language\n"
            "/about — what this bot is\n"
            "/help — this message"
        ),
        "km": (
            "<b>មូលដ្ឋានចំណេះដឹងគម្រោងបញ្ចប់ការសិក្សា RUPP</b>\n"
            "ស្វែងរកគម្រោងបញ្ចប់ការសិក្សាពីមុន និងនិស្សិតដែលបានធ្វើគម្រោងទាំងនោះ។\n\n"
            "/search &lt;ប្រធានបទ&gt; — ស្វែងរកគម្រោង (ឬវាយប្រធានបទតែម្តង)\n"
            "/senior &lt;ឈ្មោះ&gt; — បើកប្រវត្តិរូបរបស់និស្សិត\n"
            "/year &lt;ឆ្នាំ&gt; — មើលគម្រោងតាមឆ្នាំ\n"
            "/mode — ប្តូរសេវា (វគ្គសិក្សា DSE / ជំនួយពីនិស្សិតជាន់មុន)\n"
            "/language — ប្តូរភាសា\n"
            "/about — អំពីបូតនេះ\n"
            "/help — សារនេះ"
        ),
    },
    "about": {
        "en": (
            "This bot searches permission-cleared RUPP senior projects. Answers quote the "
            "project documents with page citations. Contact details appear only when a "
            "senior agreed to share them."
        ),
        "km": (
            "បូតនេះស្វែងរកគម្រោងបញ្ចប់ការសិក្សារបស់ RUPP ដែលបានទទួលការអនុញ្ញាត។ "
            "ចម្លើយដកស្រង់ពីឯកសារគម្រោង ដោយមានលេខទំព័រយោង។ "
            "ព័ត៌មានទំនាក់ទំនងបង្ហាញតែនៅពេលនិស្សិតយល់ព្រមចែករំលែកប៉ុណ្ណោះ។"
        ),
    },
    "search_usage": {
        "en": "Usage: /search &lt;topic&gt;, for example /search khmer ocr",
        "km": "របៀបប្រើ៖ /search &lt;ប្រធានបទ&gt; ឧទាហរណ៍ /search khmer ocr",
    },
    "senior_usage": {
        "en": "Usage: /senior &lt;name&gt;, for example /senior Sok Dara",
        "km": "របៀបប្រើ៖ /senior &lt;ឈ្មោះ&gt; ឧទាហរណ៍ /senior Sok Dara",
    },
    "year_usage": {
        "en": "Usage: /year &lt;yyyy&gt;, for example /year 2024",
        "km": "របៀបប្រើ៖ /year &lt;ឆ្នាំ&gt; ឧទាហរណ៍ /year 2024",
    },
    "language_set": {
        "en": "Language set to English.",
        "km": "បានកំណត់ភាសាជាភាសាខ្មែរ។",
    },
    # Step 3: the two modes (ADR-006).
    "choose_mode": {
        "en": "Choose a service:",
        "km": "សូមជ្រើសរើសសេវា៖",
    },
    "mode_dse": {
        "en": "DSE Course",
        "km": "វគ្គសិក្សា DSE",
    },
    "mode_senior": {
        "en": "Senior Help",
        "km": "ជំនួយពីនិស្សិតជាន់មុន",
    },
    "dse_intro": {
        "en": (
            "<b>DSE Course</b>\n"
            "Ask about DSE courses, credits, semesters, grading, or admission.\n"
            "/mode — switch service · /language — change the language"
        ),
        "km": (
            "<b>វគ្គសិក្សា DSE</b>\n"
            "សួរអំពីមុខវិជ្ជា ក្រេឌីត ឆមាស ការដាក់ពិន្ទុ ឬការចុះឈ្មោះចូលរៀន DSE។\n"
            "/mode — ប្តូរសេវា · /language — ប្តូរភាសា"
        ),
    },
    # Step 5: DSE Course answers.
    "dse_no_answer": {
        "en": (
            "No DSE source covers this question. Try a course name, a year and "
            "semester, grading, or admission."
        ),
        "km": (
            "មិនមានប្រភព DSE ណាមួយឆ្លើយសំណួរនេះទេ។ សូមសាកល្បងឈ្មោះមុខវិជ្ជា "
            "ឆ្នាំ និងឆមាស ការដាក់ពិន្ទុ ឬការចុះឈ្មោះចូលរៀន។"
        ),
    },
    "dse_passages": {
        "en": "Here is what the DSE sources say:",
        "km": "នេះជាអ្វីដែលប្រភព DSE បានបញ្ជាក់៖",
    },
    "dse_sources": {
        "en": "Sources",
        "km": "ប្រភព",
    },
}

MODES = ("dse", "senior")  # button order
DEFAULT_MODE = "senior"  # V2.0 behaviour until a user picks a mode


def text(key: str, lang: str | None) -> str:
    """The string for `key` in `lang`; English when the language is unknown."""
    variants = TEXT[key]
    return variants.get(lang or DEFAULT) or variants[DEFAULT]
