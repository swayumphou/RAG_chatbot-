"""Khmer / English text for the bot (ADR-006, steps 2-5).

The user picks a language with the /start buttons or /language, then a mode
(DSE Course or Senior Help) with the mode buttons or /mode. Handlers keep both
in context.chat_data["lang"] and ["mode"] (private chats only, so one chat = one user).
Strings are HTML-ready: "<" and ">" in examples are already escaped.

Every bot message and button is translated. Project titles, passages, names,
and Gemma's citations are not: they are quoted evidence from the documents.
"""

from __future__ import annotations

LANGUAGES = ("km", "en")  # button order: Khmer first
DEFAULT = "en"
LANGUAGE_NAMES = {"km": "ភាសាខ្មែរ", "en": "English"}

CHOOSE_LANGUAGE = "សូមជ្រើសរើសភាសា / Please choose a language:"

TEXT = {
    "help": {
        "en": (
            "🧑‍🎓 <b>Senior Help</b>\n"
            "Find past RUPP senior projects and the seniors who built them.\n\n"
            "Type a topic, a senior's name, or a question.\n"
            "👇 Or tap a question below.\n\n"
            "/senior &lt;name&gt; — a senior's portfolio\n"
            "/year &lt;yyyy&gt; — projects of one year\n"
            "/mode — switch service · /language — change language"
        ),
        "km": (
            "🧑‍🎓 <b>ជំនួយពីនិស្សិតជាន់មុន</b>\n"
            "ស្វែងរកគម្រោងបញ្ចប់ការសិក្សារបស់ RUPP និងនិស្សិតដែលបានធ្វើគម្រោងទាំងនោះ។\n\n"
            "វាយប្រធានបទ ឈ្មោះនិស្សិត ឬសំណួរ។\n"
            "👇 ឬចុចលើសំណួរខាងក្រោម។\n\n"
            "/senior &lt;ឈ្មោះ&gt; — ប្រវត្តិរូបរបស់និស្សិត\n"
            "/year &lt;ឆ្នាំ&gt; — គម្រោងតាមឆ្នាំ\n"
            "/mode — ប្តូរសេវា · /language — ប្តូរភាសា"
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
            "🎓 <b>DSE Course</b>\n"
            "Data Science and Engineering bachelor degree, RUPP.\n\n"
            "Ask about courses, credits, semesters, grading, or how to apply.\n"
            "👇 Type your question, or tap one below.\n\n"
            "/mode — switch service · /language — change language"
        ),
        "km": (
            "🎓 <b>វគ្គសិក្សា DSE</b>\n"
            "ថ្នាក់បរិញ្ញាបត្រវិទ្យាសាស្ត្រទិន្នន័យ និងវិស្វកម្ម នៅ RUPP។\n\n"
            "សួរអំពីមុខវិជ្ជា ក្រេឌីត ឆមាស ការដាក់ពិន្ទុ ឬរបៀបចុះឈ្មោះចូលរៀន។\n"
            "👇 វាយសំណួររបស់អ្នក ឬចុចលើសំណួរខាងក្រោម។\n\n"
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
            "មិនមានប្រភពណាមួយឆ្លើយសំណួរនេះទេ។ សូមសាកល្បងឈ្មោះមុខវិជ្ជា "
            "ឆ្នាំ និងឆមាស ការដាក់ពិន្ទុ ឬការចុះឈ្មោះចូលរៀន។"
        ),
    },
    "dse_translation_unavailable": {
        "en": "A verified Khmer explanation is unavailable. Please see the sources below.",
        "km": "មិនអាចផ្តល់ចម្លើយជាភាសាខ្មែរដែលបានផ្ទៀងផ្ទាត់បានទេ។ សូមមើលប្រភពខាងក្រោម។",
    },
    "dse_passages": {
        "en": "Here is what the DSE sources say:",
        "km": "នេះជាអ្វីដែលប្រភពបានបញ្ជាក់៖",
    },
    # Senior Help replies. Project titles, passages, and names stay as written
    # in the documents: they are evidence and are never translated.
    "abstain": {
        "en": (
            "No indexed project covers this question. Try a topic keyword, "
            "a senior's name, or a year filter."
        ),
        "km": (
            "មិនមានគម្រោងណាមួយដែលឆ្លើយសំណួរនេះទេ។ សូមសាកល្បងពាក្យគន្លឹះប្រធានបទ "
            "ឈ្មោះនិស្សិត ឬឆ្នាំ។"
        ),
    },
    "low_confidence": {
        "en": "(low confidence)",
        "km": "(ភាពជឿជាក់ទាប)",
    },
    "not_found": {
        "en": "No senior with that name in the indexed cohort.",
        "km": "មិនមាននិស្សិតដែលមានឈ្មោះនោះនៅក្នុងបញ្ជីទេ។",
    },
    "project_not_found": {
        "en": "No indexed project with that ID.",
        "km": "មិនមានគម្រោងដែលមានលេខសម្គាល់នោះទេ។",
    },
    "closest_names": {
        "en": "Closest names (not confirmed):",
        "km": "ឈ្មោះដែលស្រដៀងបំផុត (មិនទាន់បញ្ជាក់)៖",
    },
    "which_senior": {
        "en": "I found {count} seniors named {name}. Which one?",
        "km": "ខ្ញុំរកឃើញនិស្សិត {count} នាក់ដែលមានឈ្មោះ {name}។ តើមួយណា?",
    },
    "no_topic_match": {
        "en": "None of {name}'s indexed projects matched '{topic}'.",
        "km": "គ្មានគម្រោងណាមួយរបស់ {name} ត្រូវនឹង '{topic}' ទេ។",
    },
    "matched": {
        "en": "matched: {how}",
        "km": "ត្រូវគ្នាតាម៖ {how}",
    },
    "matched_dense": {"en": "semantic", "km": "អត្ថន័យ"},
    "matched_lexical": {"en": "keyword", "km": "ពាក្យគន្លឹះ"},
    "matched_both": {"en": "semantic + keyword", "km": "អត្ថន័យ + ពាក្យគន្លឹះ"},
    "supervisor": {
        "en": "Supervisor {id}",
        "km": "គ្រូណែនាំ {id}",
    },
    "cohort": {
        "en": "Cohort {year}",
        "km": "ជំនាន់ឆ្នាំ {year}",
    },
    "abstract": {"en": "Abstract", "km": "សេចក្តីសង្ខេប"},
    "portfolio": {"en": "Portfolio", "km": "ប្រវត្តិរូប"},
    "next": {"en": "Next ▶", "km": "បន្ទាប់ ▶"},
    "send_message": {"en": "Send a message", "km": "ផ្ញើសារ"},
    "metadata_only": {
        "en": "Metadata only: no documents of this senior are indexed yet.",
        "km": "មានតែព័ត៌មានទូទៅប៉ុណ្ណោះ៖ មិនទាន់មានឯកសាររបស់និស្សិតនេះនៅឡើយទេ។",
    },
    "projects_count": {
        "en": "Projects ({count})",
        "km": "គម្រោង ({count})",
    },
    "connect": {"en": "Connect: ", "km": "ទំនាក់ទំនង៖ "},
    "consent_denied": {
        "en": (
            "This senior has not opted in to public contact. "
            "Ask your department secretariat to forward a message."
        ),
        "km": (
            "និស្សិតនេះមិនបានយល់ព្រមឱ្យទំនាក់ទំនងជាសាធារណៈទេ។ "
            "សូមស្នើលេខាធិការដ្ឋានដេប៉ាតឺម៉ង់របស់អ្នកឱ្យបញ្ជូនសារ។"
        ),
    },
    "all_projects": {"en": "All projects", "km": "គម្រោងទាំងអស់"},
    "n_projects": {"en": "{count} projects", "km": "គម្រោង {count}"},
    "clear_all": {"en": "Clear all", "km": "លុបតម្រងទាំងអស់"},
    "rate_prompt": {
        "en": "Was this helpful?",
        "km": "តើចម្លើយនេះមានប្រយោជន៍ទេ?",
    },
    "rate_thanks": {
        "en": "Thanks for the feedback.",
        "km": "សូមអរគុណសម្រាប់មតិយោបល់។",
    },
    "expired": {
        "en": "This button has expired. Please send your search again.",
        "km": "ប៊ូតុងនេះផុតសុពលភាពហើយ។ សូមស្វែងរកម្តងទៀត។",
    },
    "relay_ask": {
        "en": "Type your message for {name}. It is sent without your Telegram name or ID.",
        "km": (
            "សូមវាយសាររបស់អ្នកសម្រាប់ {name}។ "
            "សារនេះត្រូវបានផ្ញើដោយមិនបង្ហាញឈ្មោះ ឬ ID Telegram របស់អ្នកទេ។"
        ),
    },
    "relay_sent": {
        "en": "Your message was delivered.",
        "km": "សាររបស់អ្នកត្រូវបានផ្ញើរួចហើយ។",
    },
    "relay_queued": {
        "en": "Your message is saved. The senior will see it the next time they open the bot.",
        "km": "សាររបស់អ្នកត្រូវបានរក្សាទុក។ និស្សិតនោះនឹងឃើញវានៅពេលបើកបូតលើកក្រោយ។",
    },
    "relay_refused": {
        "en": "Your message could not be sent (no consent, or too many messages this hour).",
        "km": "មិនអាចផ្ញើសាររបស់អ្នកបានទេ (គ្មានការយល់ព្រម ឬផ្ញើសារច្រើនពេកក្នុងមួយម៉ោង)។",
    },
    "reply_ask": {
        "en": "Type your reply. The student will not see your Telegram name or ID.",
        "km": "សូមវាយចម្លើយរបស់អ្នក។ និស្សិតនោះនឹងមិនឃើញឈ្មោះ ឬ ID Telegram របស់អ្នកទេ។",
    },
    "reply_sent": {
        "en": "Your reply was sent.",
        "km": "ចម្លើយរបស់អ្នកត្រូវបានផ្ញើរួចហើយ។",
    },
    "reply_failed": {
        "en": "The student is not reachable right now. Please try again later.",
        "km": "មិនអាចទាក់ទងនិស្សិតនោះបាននៅពេលនេះទេ។ សូមព្យាយាមម្តងទៀតពេលក្រោយ។",
    },
    "error_hint": {
        "en": (
            "Sorry, something went wrong. Try a topic (khmer ocr), "
            "/senior &lt;name&gt;, or /year 2024."
        ),
        "km": (
            "សូមអភ័យទោស មានបញ្ហាកើតឡើង។ សូមសាកល្បងប្រធានបទ (khmer ocr) "
            "/senior &lt;ឈ្មោះ&gt; ឬ /year 2024។"
        ),
    },
}

MODES = ("dse", "senior")  # button order
DEFAULT_MODE = "senior"  # V2.0 behaviour until a user picks a mode

# Suggested questions: buttons under the message box. A tap sends the text as
# if the user typed it (same path, one answer() call); users can still type
# their own. DSE ones are answerable from the curriculum data; Senior Help
# ones name topics only, never a real student.
SUGGESTIONS = {
    "dse": {
        "en": (
            "How many credits is Deep Learning?",
            "What courses are in year 2 semester 1?",
            "What score is an A grade?",
            "How do I apply to DSE?",
            "What jobs can DSE graduates do?",
            "How many credits is the whole DSE degree?",
        ),
        "km": (
            "តើមុខវិជ្ជា Deep Learning មានប៉ុន្មានក្រេឌីត?",
            "តើឆ្នាំទី២ ឆមាសទី១ រៀនមុខវិជ្ជាអ្វីខ្លះ?",
            "តើពិន្ទុ A ត្រូវការពិន្ទុប៉ុន្មាន?",
            "តើធ្វើដូចម្តេចដើម្បីចុះឈ្មោះចូលរៀន DSE?",
            # "(jobs)" helps retrieval: the job-prospects passage is English only.
            "តើនិស្សិតបញ្ចប់ DSE អាចធ្វើការងារ (jobs) អ្វីខ្លះ?",
            "តើថ្នាក់បរិញ្ញាបត្រ DSE មានក្រេឌីតសរុបប៉ុន្មាន?",
        ),
    },
    "senior": {
        "en": (
            "khmer ocr",
            "Who built a Khmer OCR system?",
            "What projects use machine learning?",
            "/year 2024",
        ),
        "km": (
            "khmer ocr",
            "តើនរណាបានបង្កើតប្រព័ន្ធ Khmer OCR?",
            "តើមានគម្រោងអ្វីខ្លះដែលប្រើ machine learning?",
            "/year 2024",
        ),
    },
}
# Shown inside the empty message box (Telegram allows at most 64 characters).
SUGGEST_PLACEHOLDER = {
    "en": "Tap a question or type your own…",
    "km": "ចុចលើសំណួរ ឬវាយសំណួររបស់អ្នក…",
}


def suggestions(mode: str, lang: str | None) -> tuple[str, ...]:
    """The suggested questions for a mode, in `lang` (English when unknown)."""
    by_lang = SUGGESTIONS.get(mode, SUGGESTIONS[DEFAULT_MODE])
    return by_lang.get(lang or DEFAULT) or by_lang[DEFAULT]


def text(key: str, lang: str | None) -> str:
    """The string for `key` in `lang`; English when the language is unknown."""
    variants = TEXT[key]
    return variants.get(lang or DEFAULT) or variants[DEFAULT]
