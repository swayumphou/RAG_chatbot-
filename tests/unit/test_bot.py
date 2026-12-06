"""Tests for the Telegram bot: start-up, commands, ambiguity keyboard, deep links, facet chips.

Telegram is never contacted: a FakeBot records what the handlers send.
"""

import ast
import logging
from pathlib import Path
from types import SimpleNamespace

import pytest

pytest.importorskip("telegram")
pytest.importorskip("qdrant_client")
pytest.importorskip("rapidfuzz")

from telegram import ReplyKeyboardMarkup  # noqa: E402

import answer.service as service  # noqa: E402
import curriculum.service as dse  # noqa: E402
from bot import handlers, i18n, main  # noqa: E402
from bot.sender import ChatThrottle, RecentReplies  # noqa: E402
from ingestion.validate_manifest import validate_manifest  # noqa: E402
from retrieval.hybrid import RetrievedProject  # noqa: E402
from store.db import DB  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
MANIFEST = ROOT / "tests" / "fixtures" / "manifest"
TOKEN = "123456789:AAFakeTokenForTestsOnly_abcdefghijklmnop"


# ---------------------------------------------------------------- fakes


class FakeBot:
    """Records every message and chat action instead of calling Telegram."""

    def __init__(self):
        self.sent = []
        self.actions = []

    async def send_message(self, chat_id, text, **kwargs):
        self.sent.append({"chat_id": chat_id, "text": text, **kwargs})
        return SimpleNamespace(message_id=len(self.sent))

    async def send_chat_action(self, chat_id, action):
        self.actions.append(action)


class FakeQuery:
    """A pressed button."""

    def __init__(self, data):
        self.data = data
        self.edited = None

    async def answer(self):
        pass

    async def edit_message_text(self, text, **kwargs):
        self.edited = text


def update_for(text=None, button=None, chat_type="private"):
    return SimpleNamespace(
        effective_chat=SimpleNamespace(id=4200, type=chat_type),
        effective_user=SimpleNamespace(id=42),
        effective_message=SimpleNamespace(text=text),
        callback_query=FakeQuery(button) if button is not None else None,
    )


@pytest.fixture
def db(tmp_path):
    corpus = tmp_path / "corpus"
    for number in range(1, 7):
        (corpus / f"dse2024-{number:03d}").mkdir(parents=True)
    report = validate_manifest(MANIFEST / "projects.csv", MANIFEST / "seniors.csv", corpus)
    database = DB(tmp_path / "kb.sqlite3")
    with database.transaction():
        for senior in report.seniors:
            database.upsert_senior(senior)
        for project in report.projects:
            database.upsert_project(project)
            database.replace_authorship(project["project_id"], project["senior_ids"])
    yield database
    database.close()


@pytest.fixture
def context(db):
    """One chat's context: the shared bot_data plus this chat's chat_data."""
    bot_data = {
        "client": object(),  # never used: the search is faked below
        "embedder": None,
        "db": db,
        "threshold": 0.45,
        "enable_llm": False,
        "salt": "test-salt",
        "throttle": ChatThrottle(min_gap=0),
        "recent": RecentReplies(),
        "chats": {},
    }
    return SimpleNamespace(bot=FakeBot(), bot_data=bot_data, chat_data={}, args=[])


def found(project_id, title, senior_ids, score):
    return RetrievedProject(
        project_id=project_id,
        title=title,
        senior_ids=senior_ids,
        year=2024,
        program="DSE",
        supervisor_id="sup-003",
        page_number=1,
        snippet=f"Passage of {project_id}.",
        score=0.03,
        dense_score=score,
        matched_by="both",
    )


@pytest.fixture
def calls(monkeypatch):
    """Spy on the ONE answer() call per interaction; the search inside answer() is faked."""
    results = [
        found(
            "dse2024-001",
            "Khmer Handwritten Text Recognition with Tesseract",
            ("s-2024-014", "s-2024-021"),
            0.80,
        ),
        found("dse2024-004", "Khmer News Topic Classification", ("s-2024-014",), 0.60),
    ]
    monkeypatch.setattr(service, "hybrid_retrieve", lambda *args, **kwargs: list(results))
    recorded = []

    def spy(query, client, embedder, db, threshold, enable_llm, **options):
        recorded.append((query, options))
        return service.answer(query, client, embedder, db, threshold, enable_llm, **options)

    monkeypatch.setattr(handlers, "answer", spy)
    return recorded


def texts(context):
    return [message["text"] for message in context.bot.sent]


def buttons(message):
    markup = message.get("reply_markup")
    if markup is None:
        return []
    return [button for row in markup.inline_keyboard for button in row]


# ---------------------------------------------------------------- T5.1


def message_json(chat_type):
    return {
        "message_id": 1,
        "date": 0,
        "chat": {"id": 5, "type": chat_type},
        "from": {"id": 42, "is_bot": False, "first_name": "Test"},
        "text": "hello",
    }


async def test_bootstrap_private_only_and_no_token_logging(tmp_path, capsys):
    from telegram import Update
    from telegram.ext import CommandHandler

    import logging_config

    root_level = logging.getLogger().level
    files = logging_config.configure_logging(log_dir=tmp_path, secrets=[TOKEN], console=False)
    try:
        app = main.build_application(TOKEN, {"threshold": 0.45, "enable_llm": False})
        assert app.bot_data["threshold"] == 0.45  # the shared service settings
        commands = set()
        for handler in app.handlers[0]:
            if isinstance(handler, CommandHandler):
                commands |= set(handler.commands)
        assert commands == {
            "start",
            "help",
            "about",
            "search",
            "senior",
            "year",
            "language",
            "mode",
        }
        assert main.on_error in app.error_handlers

        # Private, new messages only: groups and edited messages are ignored.
        new_private = {"update_id": 1, "message": message_json("private")}
        new_group = {"update_id": 2, "message": message_json("group")}
        edited_private = {"update_id": 3, "edited_message": message_json("private")}
        private = Update.de_json(new_private, app.bot)
        group = Update.de_json(new_group, app.bot)
        edited = Update.de_json(edited_private, app.bot)
        assert handlers.PRIVATE_NEW.check_update(private)
        assert not handlers.PRIVATE_NEW.check_update(group)
        assert not handlers.PRIVATE_NEW.check_update(edited)

        # A handler exception: the user gets a short hint; the token never reaches the logs.
        bot = FakeBot()
        failing = SimpleNamespace(bot=bot, error=RuntimeError(f"boom with {TOKEN}"))
        await main.on_error(private, failing)
        assert bot.sent[0]["text"] == main.ERROR_HINT
        log_text = files.bot.read_text(encoding="utf-8")
        assert "handler failed" in log_text
        assert TOKEN not in log_text
        output = capsys.readouterr()
        assert TOKEN not in output.out + output.err
    finally:
        logging_config._clear_owned_handlers()
        logging.getLogger().setLevel(root_level)


def test_token_comes_from_the_environment(monkeypatch):
    assert main.get_token(SimpleNamespace(telegram_bot_token=TOKEN)) == TOKEN
    monkeypatch.setattr("sys.stdin.isatty", lambda: False)
    with pytest.raises(SystemExit, match="TELEGRAM_BOT_TOKEN is not set"):
        main.get_token(SimpleNamespace(telegram_bot_token=None))


def test_gemma_warm_up_runs_in_the_background(monkeypatch):
    import answer.prompts as prompts

    calls = []
    monkeypatch.setattr(prompts, "warm_up", lambda: calls.append("warm") or True)
    thread = main.start_warm_up()
    assert thread.daemon  # never keeps the process alive or blocks polling
    thread.join(timeout=5)
    assert calls == ["warm"]


# ---------------------------------------------------------------- T5.2


async def test_commands_and_plain_text_call_one_service(context, calls, db):
    # Plain text -> one topic search, "typing...", a project card, and the rating buttons.
    await handlers.on_text(update_for("khmer ocr"), context)
    assert calls == [("khmer ocr", {"language": "en"})]
    assert context.bot.actions == ["typing"]
    assert "<b>Khmer Handwritten Text Recognition with Tesseract</b>" in texts(context)[0]

    # /search is the same path as plain text.
    context.args = ["khmer", "handwriting"]
    await handlers.on_search(update_for(), context)
    assert calls[-1] == ("khmer handwriting", {"language": "en"})

    # /senior is always a name lookup; /year is a facet filter.
    context.args = ["Sok", "Dara"]
    await handlers.on_senior(update_for(), context)
    assert calls[-1] == ("Sok Dara", {"intent": "SENIOR_LOOKUP"})
    assert "<b>Sok Dara · សុខ ដារា</b>" in texts(context)[-1]
    context.args = ["2024"]
    await handlers.on_year(update_for(), context)
    assert calls[-1] == ("", {"facets": {"year": 2024}})
    assert len(calls) == 4  # exactly one service call per interaction

    # No service call for help, usage errors, or an unknown command.
    for command, args in [
        (handlers.on_start, []),
        (handlers.on_help, []),
        (handlers.on_about, []),
        (handlers.on_unknown_command, []),
        (handlers.on_senior, []),
        (handlers.on_year, ["24"]),
        (handlers.on_search, []),
    ]:
        context.args = args
        await command(update_for(), context)
    assert len(calls) == 4
    assert texts(context).count(handlers.HELP) == 2  # /help, unknown command
    assert i18n.CHOOSE_LANGUAGE in texts(context)  # plain /start asks for a language (ADR-006)
    assert handlers.SENIOR_USAGE in texts(context) and handlers.YEAR_USAGE in texts(context)

    # The same text again within 30 s: answered from memory, no second search.
    await handlers.on_text(update_for("khmer ocr"), context)
    assert len(calls) == 4


async def test_rating_updates_the_query_log_and_removes_the_buttons(context, calls, db):
    await handlers.on_text(update_for("khmer ocr"), context)
    rating = [m for m in context.bot.sent if m["text"] == "Was this helpful?"][0]
    thumbs_up = [b for b in buttons(rating) if b.text == "👍"][0]

    press = update_for(button=thumbs_up.callback_data)
    await handlers.on_callback(press, context)
    query_id = thumbs_up.callback_data.split(":")[1]
    assert db.one("SELECT rating FROM query_log WHERE query_id = ?", (query_id,))["rating"] == 1
    assert press.callback_query.edited == "Thanks for the feedback."  # buttons gone


def test_handlers_contain_no_retrieval_logic():
    tree = ast.parse((ROOT / "bot" / "handlers.py").read_text(encoding="utf-8"))
    imported = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported |= {alias.name for alias in node.names}
        elif isinstance(node, ast.ImportFrom):
            imported.add(node.module)
    for module in imported:
        assert not module.startswith(("retrieval", "ingestion", "qdrant_client", "store"))


# ---------------------------------------------------------------- ADR-006 step 2: language


async def test_start_shows_language_buttons(context, calls):
    await handlers.on_start(update_for(), context)
    message = context.bot.sent[-1]
    assert message["text"] == i18n.CHOOSE_LANGUAGE
    choices = [(b.text, b.callback_data) for b in buttons(message)]
    assert choices == [("ភាសាខ្មែរ", "lang:km"), ("English", "lang:en")]
    assert calls == []  # choosing a language never calls the answer service

    # /language shows the same buttons again.
    await handlers.on_language(update_for(), context)
    assert [b.callback_data for b in buttons(context.bot.sent[-1])] == ["lang:km", "lang:en"]


async def test_choosing_khmer_switches_the_bot_text(context, calls):
    await handlers.on_callback(update_for(button="lang:km"), context)
    assert context.chat_data["lang"] == "km"
    reply = texts(context)[-1]
    assert reply.startswith(i18n.text("language_set", "km"))
    assert i18n.text("choose_mode", "km") in reply  # step 3: then choose a mode

    # Later help, about, and usage hints come in Khmer.
    await handlers.on_help(update_for(), context)
    assert texts(context)[-1] == i18n.text("help", "km")
    await handlers.on_about(update_for(), context)
    assert texts(context)[-1] == i18n.text("about", "km")
    context.args = []
    await handlers.on_senior(update_for(), context)
    assert texts(context)[-1] == i18n.text("senior_usage", "km")

    # Switching back to English.
    await handlers.on_callback(update_for(button="lang:en"), context)
    assert context.chat_data["lang"] == "en"
    await handlers.on_help(update_for(), context)
    assert texts(context)[-1] == handlers.HELP
    assert calls == []


async def test_unknown_language_button_is_ignored(context, calls):
    await handlers.on_callback(update_for(button="lang:fr"), context)
    assert "lang" not in context.chat_data
    assert context.bot.sent == []
    assert calls == []


# ---------------------------------------------------------------- ADR-006 step 3: mode


async def test_language_button_shows_mode_buttons_in_that_language(context, calls):
    await handlers.on_callback(update_for(button="lang:km"), context)
    choices = [(b.text, b.callback_data) for b in buttons(context.bot.sent[-1])]
    assert choices == [("វគ្គសិក្សា DSE", "mode:dse"), ("ជំនួយពីនិស្សិតជាន់មុន", "mode:senior")]

    await handlers.on_callback(update_for(button="lang:en"), context)
    choices = [(b.text, b.callback_data) for b in buttons(context.bot.sent[-1])]
    assert choices == [("DSE Course", "mode:dse"), ("Senior Help", "mode:senior")]

    # /mode shows the same buttons again.
    await handlers.on_mode(update_for(), context)
    assert texts(context)[-1] == i18n.text("choose_mode", "en")
    assert [b.callback_data for b in buttons(context.bot.sent[-1])] == ["mode:dse", "mode:senior"]
    assert calls == []  # choosing a mode never calls the answer service


async def test_senior_help_mode_searches_as_before(context, calls):
    context.chat_data["lang"] = "km"
    await handlers.on_callback(update_for(button="mode:senior"), context)
    assert context.chat_data["mode"] == "senior"
    assert texts(context)[-1] == i18n.text("help", "km")

    await handlers.on_text(update_for("khmer ocr"), context)
    assert calls == [("khmer ocr", {"language": "km"})]  # one call; Gemma answers in Khmer

    # The card and the rating prompt are in Khmer; the project title is not translated.
    card = [m for m in context.bot.sent if "Khmer Handwritten Text Recognition" in m["text"]][0]
    assert "ត្រូវគ្នាតាម៖" in card["text"]
    assert "សេចក្តីសង្ខេប" in [b.text for b in buttons(card)]
    assert texts(context)[-1] == i18n.text("rate_prompt", "km")


async def test_khmer_chat_gets_khmer_senior_help_messages(context, calls, monkeypatch):
    context.chat_data["lang"] = "km"
    monkeypatch.setattr(service, "hybrid_retrieve", lambda *args, **kwargs: [])
    await handlers.on_text(update_for("rice price forecasting"), context)
    assert i18n.text("abstain", "km") in texts(context)

    await handlers.on_callback(update_for(button="pg:nothing:1"), context)
    assert texts(context)[-1] == i18n.text("expired", "km")


def fake_dse_answer(monkeypatch, outcome):
    """Replace the DSE search inside answer(); `outcome` is a DseAnswer."""
    monkeypatch.setattr(service, "answer_dse", lambda *args, **kwargs: outcome)


async def test_language_and_mode_survive_a_restart(context, db):
    # The user picks Khmer and DSE Course.
    await handlers.on_callback(update_for(button="lang:km"), context)
    await handlers.on_callback(update_for(button="mode:dse"), context)

    # Saved under the salted user hash only: no raw Telegram user or chat ID.
    rows = db.rows("SELECT * FROM chat_pref")
    assert len(rows) == 1
    assert rows[0]["user_hash"] == handlers.relay.user_hash(42, "test-salt")
    assert set(rows[0]) == {"user_hash", "lang", "mode", "updated_at"}
    assert {"42", "4200", 42, 4200}.isdisjoint(rows[0].values())
    assert (rows[0]["lang"], rows[0]["mode"]) == ("km", "dse")

    # A restart: same database, empty in-memory chat state.
    restarted = SimpleNamespace(bot=FakeBot(), bot_data=context.bot_data, chat_data={}, args=[])
    await handlers.restore_choices(update_for("hello"), restarted)
    assert handlers.lang(restarted) == "km" and handlers.mode(restarted) == "dse"

    # A choice made after the restart is not overwritten by the saved one.
    await handlers.on_callback(update_for(button="mode:senior"), restarted)
    await handlers.restore_choices(update_for("hello"), restarted)
    assert handlers.mode(restarted) == "senior"
    assert db.get_chat_pref(handlers.relay.user_hash(42, "test-salt"))["mode"] == "senior"

    # Group chats are never saved or restored.
    group = SimpleNamespace(bot=FakeBot(), bot_data=context.bot_data, chat_data={}, args=[])
    await handlers.restore_choices(update_for("hi", chat_type="group"), group)
    assert group.chat_data == {}


def test_restore_runs_before_every_handler():
    from telegram.ext import TypeHandler

    app = main.build_application(TOKEN, {"threshold": 0.45, "enable_llm": False})
    first = app.handlers[-1]
    assert any(isinstance(h, TypeHandler) and h.callback is handlers.restore_choices for h in first)


async def test_dse_mode_answers_from_the_curriculum(context, calls, db, monkeypatch):
    title = "Grading scale of the Data Science and Engineering (DSE) bachelor degree"
    source = dse.DseSource("passage:4", title, "passage", "85-100 = GPA 4.0 = A", 0.03, 0.8)
    fake_dse_answer(monkeypatch, dse.DseAnswer("llm", f"A = 85-100. [Source: {title}]", [source]))
    context.chat_data["lang"] = "km"
    await handlers.on_callback(update_for(button="mode:dse"), context)
    assert context.chat_data["mode"] == "dse"
    assert texts(context)[-1] == i18n.text("dse_intro", "km")

    # One answer() call, in DSE mode and the chosen language.
    await handlers.on_text(update_for("what is an A grade"), context)
    assert calls == [("what is an A grade", {"mode": "dse", "language": "km"})]
    # Only the answer: no source list below it and no [Source: ...] tags in it.
    assert texts(context)[-1] == "A = 85-100."
    assert "Was this helpful?" not in texts(context)  # DSE answers are not rated
    assert db.one("SELECT COUNT(*) AS n FROM query_log")["n"] == 0  # nor logged


async def test_dse_mode_extractive_and_abstain_replies(context, calls, monkeypatch):
    context.chat_data.update(lang="en", mode="dse")
    source = dse.DseSource("program:dse", "DSE program overview", "program", "4 years.", 0.03, 0.8)
    fake_dse_answer(monkeypatch, dse.DseAnswer("extractive", None, [source]))
    await handlers.on_text(update_for("how long is the degree"), context)
    reply = texts(context)[-1]
    assert reply.startswith(i18n.text("dse_passages", "en"))
    assert "<b>DSE program overview</b>" in reply and "[Source: DSE program overview]" in reply

    fake_dse_answer(monkeypatch, dse.DseAnswer("abstain", dse.NO_ANSWER, []))
    await handlers.on_text(update_for("rice prices"), context)
    assert texts(context)[-1] == i18n.text("dse_no_answer", "en")
    assert len(calls) == 2


async def test_unknown_mode_button_is_ignored(context, calls):
    await handlers.on_callback(update_for(button="mode:web"), context)
    assert "mode" not in context.chat_data
    assert context.bot.sent == []
    assert calls == []


def test_every_text_has_khmer_and_english():
    for key, variants in i18n.TEXT.items():
        assert set(variants) == set(i18n.LANGUAGES), key
        assert all(value.strip() for value in variants.values()), key
    assert i18n.text("help", "fr") == i18n.text("help", "en")  # unknown -> English


# ---------------------------------------------------------------- T5.5


async def test_ambiguous_name_keyboard(context, calls):
    context.args = ["Keo", "Sophea"]
    await handlers.on_senior(update_for(), context)
    keyboard = context.bot.sent[-1]
    assert keyboard["text"] == "I found 2 seniors named Keo Sophea. Which one?"
    choices = buttons(keyboard)
    assert [b.text for b in choices] == ["Keo Sophea — DSE 2024", "Keo Sophea — ITE 2024"]
    assert all(len(b.callback_data.encode()) <= 64 for b in choices)
    assert not any("<b>Keo Sophea" in t for t in texts(context))  # nobody auto-selected

    # Choosing the second one opens that senior's portfolio.
    await handlers.on_callback(update_for(button=choices[1].callback_data), context)
    assert calls[-1] == ("", {"senior_id": "s-2024-044"})
    assert "ITE · Cohort 2024" in texts(context)[-1]

    # An expired or unknown key asks the user to search again (no service call).
    before = len(calls)
    await handlers.on_callback(update_for(button="pick:deadbeef:0"), context)
    assert texts(context)[-1] == handlers.EXPIRED
    assert len(calls) == before


# ---------------------------------------------------------------- T5.6


async def test_deep_links_and_facet_chips(context, calls, db):
    # senior_<id> opens the portfolio; proj_<id> opens the project.
    context.args = ["senior_s-2024-014"]
    await handlers.on_start(update_for(), context)
    assert calls[-1] == ("", {"senior_id": "s-2024-014"})
    assert "<b>Sok Dara · សុខ ដារា</b>" in texts(context)[-1]

    context.args = ["proj_dse2024-004"]
    await handlers.on_start(update_for(), context)
    assert "<b>Abstract</b>" in texts(context)[-1]
    assert "This fixture project classifies Khmer news" in texts(context)[-1]

    # Unknown ids get an explicit not-found reply.
    context.args = ["senior_s-0000-000"]
    await handlers.on_start(update_for(), context)
    assert texts(context)[-1] == service.NOT_FOUND
    context.args = ["proj_nothing"]
    await handlers.on_start(update_for(), context)
    assert texts(context)[-1] == service.PROJECT_NOT_FOUND

    # /year 2024: the count is the SQLite GROUP BY count, with one chip per program.
    context.args = ["2024"]
    await handlers.on_year(update_for(), context)
    header = [m for m in context.bot.sent if "projects" in m["text"]][-1]
    total = db.facet_counts({"year": 2024})["total"]
    assert header["text"] == f"<b>2024</b> · {total} projects"
    chips = {b.text: b.callback_data for b in buttons(header)}
    assert chips == {
        "DSE 4": "fc:year=2024&program=DSE",
        "ITE 2": "fc:year=2024&program=ITE",
        "Clear all": "fc:",
    }

    # Pressing a chip filters; the active filter can be removed; Clear all resets.
    await handlers.on_callback(update_for(button=chips["DSE 4"]), context)
    assert calls[-1] == ("", {"facets": {"year": 2024, "program": "DSE"}})
    header = [m for m in context.bot.sent if "projects" in m["text"]][-1]
    assert header["text"] == "<b>2024 · DSE</b> · 4 projects"
    chips = {b.text: b.callback_data for b in buttons(header)}
    assert chips == {"✕ DSE": "fc:year=2024", "Clear all": "fc:"}
    await handlers.on_callback(update_for(button="fc:"), context)
    assert calls[-1] == ("", {"facets": {}})
    assert all(len(data.encode()) <= 64 for data in chips.values())


# ---------------------------------------------------------------- suggested questions


def reply_buttons(message):
    """Texts of the suggested-question buttons under the message box."""
    markup = message.get("reply_markup")
    assert isinstance(markup, ReplyKeyboardMarkup), "no suggested-question keyboard"
    return [button.text for row in markup.keyboard for button in row]


async def test_choosing_a_mode_shows_suggested_questions(context, calls, monkeypatch):
    context.chat_data["lang"] = "km"
    await handlers.on_callback(update_for(button="mode:dse"), context)
    intro = context.bot.sent[-1]
    assert reply_buttons(intro) == list(i18n.suggestions("dse", "km"))
    assert intro["reply_markup"].input_field_placeholder == i18n.SUGGEST_PLACEHOLDER["km"]
    assert calls == []  # showing suggestions never calls the answer service

    # A tap sends the question text like a typed message: one answer() call.
    fake_dse_answer(monkeypatch, dse.DseAnswer("abstain", dse.NO_ANSWER, []))
    question = i18n.suggestions("dse", "km")[0]
    await handlers.on_text(update_for(question), context)
    assert calls == [(question, {"mode": "dse", "language": "km"})]

    # Senior Help replaces the keyboard with its own questions; so does /help.
    await handlers.on_callback(update_for(button="mode:senior"), context)
    assert reply_buttons(context.bot.sent[-1]) == list(i18n.suggestions("senior", "km"))
    context.chat_data["lang"] = "en"
    await handlers.on_help(update_for(), context)
    assert reply_buttons(context.bot.sent[-1]) == list(i18n.suggestions("senior", "en"))


def test_every_suggestion_list_has_khmer_and_english():
    for mode in i18n.MODES:
        by_lang = i18n.SUGGESTIONS[mode]
        assert set(by_lang) == set(i18n.LANGUAGES), mode
        assert len(by_lang["km"]) == len(by_lang["en"]) > 0, mode
        assert all(q.strip() for q in by_lang["km"] + by_lang["en"]), mode
    for placeholder in i18n.SUGGEST_PLACEHOLDER.values():
        assert 0 < len(placeholder) <= 64  # Telegram's limit
    assert i18n.suggestions("senior", "fr") == i18n.suggestions("senior", "en")
