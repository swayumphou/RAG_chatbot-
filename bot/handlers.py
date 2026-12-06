"""Telegram handlers: each update becomes ONE answer() call, then a formatted reply.

The bot is a thin adapter (CLAUDE.md rule 9). Handlers never search, rank,
apply thresholds, or build prompts; answer.service.answer() does all of that.

Every handler follows the same steps:
  1. private chats only (edited messages are filtered out at registration);
  2. remember the (hashed) user, for the relay;
  3. "typing..." and ONE answer() call, unless the same query was just answered;
  4. format the result (bot/format.py) and send it (bot/sender.py).

Shared objects live in context.bot_data (see bot/main.py):
  client, embedder, db, threshold, enable_llm  -> the answer() dependencies
  salt     -> for hashing Telegram user IDs
  throttle -> ChatThrottle,  recent -> RecentReplies,  chats -> {user hash: chat id}
"""

from __future__ import annotations

import asyncio
import logging
import re

from telegram import Update
from telegram.constants import ChatAction, ChatType
from telegram.ext import (
    CallbackQueryHandler,
    CommandHandler,
    MessageHandler,
    TypeHandler,
    filters,
)

from answer.consent import can_relay
from answer.service import answer, log_result
from bot import i18n, relay, state
from bot.format import (
    SEND_OPTIONS,
    abstain_text,
    abstract_card,
    candidate_keyboard,
    dse_answer_text,
    esc,
    facet_header,
    language_keyboard,
    mode_keyboard,
    not_found_text,
    paginate,
    portfolio_page,
    project_card,
    rating_keyboard,
    read_chip,
    strip_citations,
    suggestion_keyboard,
)

logger = logging.getLogger(__name__)

# English versions (the default language); bot/i18n.py holds the Khmer ones.
HELP = i18n.text("help", "en")
ABOUT = i18n.text("about", "en")
SEARCH_USAGE = i18n.text("search_usage", "en")
SENIOR_USAGE = i18n.text("senior_usage", "en")
YEAR_USAGE = i18n.text("year_usage", "en")
EXPIRED = i18n.text("expired", "en")
RELAY_ASK = i18n.text("relay_ask", "en")
RELAY_SENT = i18n.text("relay_sent", "en")
RELAY_QUEUED = i18n.text("relay_queued", "en")
RELAY_REFUSED = i18n.text("relay_refused", "en")
REPLY_ASK = i18n.text("reply_ask", "en")
REPLY_SENT = i18n.text("reply_sent", "en")
REPLY_FAILED = i18n.text("reply_failed", "en")

# New messages in private chats only: groups and edited messages are ignored.
PRIVATE_NEW = filters.ChatType.PRIVATE & filters.UpdateType.MESSAGE


def register(app):
    """Attach every handler to the application (called by bot/main.py)."""
    commands = {
        "start": on_start,
        "help": on_help,
        "about": on_about,
        "search": on_search,
        "senior": on_senior,
        "year": on_year,
        "language": on_language,
        "mode": on_mode,
    }
    # Group -1 runs before every other handler: restore this chat's saved choices.
    app.add_handler(TypeHandler(Update, restore_choices), group=-1)
    for name, callback in commands.items():
        app.add_handler(CommandHandler(name, callback, filters=PRIVATE_NEW))
    app.add_handler(MessageHandler(PRIVATE_NEW & filters.COMMAND, on_unknown_command))
    app.add_handler(MessageHandler(PRIVATE_NEW & filters.TEXT & ~filters.COMMAND, on_text))
    app.add_handler(CallbackQueryHandler(on_callback))


# ---------------------------------------------------------------- helpers


async def say(context, chat_id, text, markup=None):
    """Send text (split into ≤ 4096-character messages); buttons go on the last message."""
    pages = paginate(text)
    for number, page in enumerate(pages):
        buttons = markup if number == len(pages) - 1 else None
        await context.bot_data["throttle"].send(
            context.bot, chat_id, text=page, reply_markup=buttons, **SEND_OPTIONS
        )


def lang(context) -> str:
    """This chat's language (ADR-006): set by the /start buttons or /language."""
    return context.chat_data.get("lang", i18n.DEFAULT)


def mode(context) -> str:
    """This chat's service (ADR-006): "senior" (Senior Help) or "dse" (DSE Course)."""
    return context.chat_data.get("mode", i18n.DEFAULT_MODE)


def choice_owner(update, context) -> str | None:
    """The salted hash under which a private chat's choices are saved, or None."""
    chat, user = update.effective_chat, update.effective_user
    data = context.bot_data
    if chat is None or user is None or chat.type != ChatType.PRIVATE:
        return None
    if data.get("db") is None or not data.get("salt"):
        return None
    return relay.user_hash(user.id, data["salt"])


async def restore_choices(update, context):
    """After a restart, load this chat's saved language and mode once (ADR-006)."""
    chat_data = context.chat_data
    if chat_data is None or chat_data.get("choices_restored"):
        return
    owner = choice_owner(update, context)
    if owner is None:
        return
    chat_data["choices_restored"] = True
    saved = context.bot_data["db"].get_chat_pref(owner) or {}
    if saved.get("lang") in i18n.LANGUAGES:
        chat_data.setdefault("lang", saved["lang"])
    if saved.get("mode") in i18n.MODES:
        chat_data.setdefault("mode", saved["mode"])


def save_choice(update, context, **choice):
    """Remember lang= or mode= across restarts. Never fails the reply."""
    owner = choice_owner(update, context)
    if owner is None:
        return
    try:
        context.bot_data["db"].set_chat_pref(owner, **choice)
    except Exception as error:  # a full disk must not stop the bot answering
        logger.warning("could not save the chat choice: %r", error)


def sender(context):
    """A send(chat_id, text, markup) function for bot/relay.py."""

    async def send(chat_id, text, markup):
        await say(context, chat_id, text, markup)

    return send


async def remember_user(update, context) -> str:
    """Note where this (hashed) user can be reached; give a senior any waiting relay messages."""
    data = context.bot_data
    me = relay.user_hash(update.effective_user.id, data["salt"])
    data["chats"][me] = update.effective_chat.id
    senior = data["db"].senior_by_telegram_hash(me)
    if senior is not None:
        await relay.deliver_queued(data["db"], senior, data["chats"], sender(context))
    return me


async def ask(update, context, query="", repeat_key=None, **options):
    """THE one answer() call of an interaction.

    `repeat_key` names what the user sent ("text:khmer ocr"); the same thing
    within 30 seconds gets the saved result instead of a second search.
    `options` are answer()'s keyword arguments (intent, senior_id, project_id, facets).
    """
    chat_id = update.effective_chat.id
    recent = context.bot_data["recent"]
    if repeat_key:
        running_or_done = recent.get(chat_id, repeat_key)
        if running_or_done is not None:
            return await running_or_done  # the same query again: no second search

    await context.bot.send_chat_action(chat_id=chat_id, action=ChatAction.TYPING)
    data = context.bot_data
    # answer() is slow (embedding, maybe Gemma), so it runs in a worker thread
    # and the bot keeps serving other chats meanwhile.
    search = asyncio.ensure_future(
        asyncio.to_thread(
            answer,
            query,
            data["client"],
            data["embedder"],
            data["db"],
            data["threshold"],
            data["enable_llm"],
            **options,
        )
    )
    if repeat_key:
        recent.put(chat_id, repeat_key, search)
    try:
        result = await search
    except Exception:
        if repeat_key:
            recent.forget(chat_id, repeat_key)
        raise
    if query and result.route != "DSE":  # the query log is for senior-project searches only
        log_query(update, context, result)
    return result


def log_query(update, context, result):
    """Save the search in query_log (T6.4). Only the salted hash of the user id is stored."""
    data = context.bot_data
    user = relay.user_hash(update.effective_user.id, data["salt"])
    message = getattr(update.effective_message, "message_id", None)
    log_result(data["db"], result, surface="telegram", tg_user_hash=user, tg_message_id=message)


def record_click(context, project_id=None, senior_id=None):
    """Abstract or Portfolio tapped on a result card: set clicked_project on that search (T6.4)."""
    pager = state.get_pager(context.chat_data.get("pager"))
    if pager is None:
        return
    for card in pager.citations:
        if card.project_id == project_id or (senior_id and senior_id in card.senior_ids):
            try:
                context.bot_data["db"].clicked_project(pager.query_id, card.project_id)
            except Exception as error:  # logging must never break the reply
                logger.warning("click log write failed: %s", error)
            return


# ---------------------------------------------------------------- showing results


async def show(update, context, result):
    """Format one AnswerResult and send it."""
    chat_id = update.effective_chat.id
    language = lang(context)

    if result.route == "DSE":  # DSE Course: no project cards, no rating (not in query_log)
        await say(context, chat_id, dse_answer_text(result, language))
    elif result.mode == "portfolio":
        await show_portfolio(context, chat_id, result.portfolio)
        if result.answer:  # "Sok Dara's OCR project" with no matching project
            await say(context, chat_id, no_topic_match_text(result, language))
    elif result.mode == "ambiguous":
        candidates = list(result.resolution.candidates)
        key = state.put_candidates([c["senior_id"] for c in candidates])
        names = {c.get("full_name_latin") for c in candidates}
        name = names.pop() if len(names) == 1 else result.query
        text, markup = candidate_keyboard(name, candidates, key, language)
        await say(context, chat_id, text, markup)
    elif result.mode == "not_found":
        await say(context, chat_id, not_found_text(result, language))
    elif result.mode == "abstain":
        await say(context, chat_id, abstain_text(result, language))
        await ask_for_rating(context, chat_id, result)
    elif result.mode == "project":
        text, markup = abstract_card(result.citations[0], language)
        await say(context, chat_id, text, markup)
    else:  # extractive, llm, extractive_fallback (topic search, question, facet browse)
        if result.route == "FACET_BROWSE":
            text, markup = facet_header(result.facets, result.facet_counts, language)
            await say(context, chat_id, text, markup)
        if result.mode == "llm":  # citations validated by the service; the cards follow
            await say(context, chat_id, esc(strip_citations(result.answer)))
        if result.citations:
            key = state.put_pager(result.query_id, 0, result.citations)
            context.chat_data["pager"] = key
            text, markup = project_card(result.citations[0], 0, len(result.citations), language)
            await say(context, chat_id, text, markup)
        await ask_for_rating(context, chat_id, result)


async def show_portfolio(context, chat_id, portfolio, page=0):
    senior_row = context.bot_data["db"].get_senior(portfolio.senior["senior_id"])
    text, markup = portfolio_page(portfolio, page, can_relay(senior_row), lang(context))
    await say(context, chat_id, text, markup)


def no_topic_match_text(result, language):
    """'None of Sok Dara's indexed projects matched ...' in the chat's language."""
    if language == "en":
        return esc(result.answer)  # the service's own sentence
    name = result.portfolio.senior["full_name_latin"]
    topic = result.normalized_query
    return esc(i18n.text("no_topic_match", language).format(name=name, topic=topic))


async def ask_for_rating(context, chat_id, result):
    if result.query:  # only typed searches are logged, so only they can be rated
        prompt = i18n.text("rate_prompt", lang(context))
        await say(context, chat_id, prompt, rating_keyboard(result.query_id))


# ---------------------------------------------------------------- commands


async def on_start(update, context):
    """/start, or a deep link: /start senior_<id> or /start proj_<id> (T5.6)."""
    await remember_user(update, context)
    payload = context.args[0] if context.args else ""
    if payload.startswith("senior_"):
        result = await ask(update, context, senior_id=payload.removeprefix("senior_"))
        await show(update, context, result)
    elif payload.startswith("proj_"):
        result = await ask(update, context, project_id=payload.removeprefix("proj_"))
        await show(update, context, result)
    else:  # plain /start: choose a language first (ADR-006)
        await say(context, update.effective_chat.id, i18n.CHOOSE_LANGUAGE, language_keyboard())


async def on_language(update, context):
    """/language: show the ភាសាខ្មែរ / English buttons again."""
    await say(context, update.effective_chat.id, i18n.CHOOSE_LANGUAGE, language_keyboard())


async def on_mode(update, context):
    """/mode: show the DSE Course / Senior Help buttons again."""
    current = lang(context)
    prompt = i18n.text("choose_mode", current)
    await say(context, update.effective_chat.id, prompt, mode_keyboard(current))


async def on_help(update, context):
    """/help, with the suggested questions of the current mode under the message box."""
    language = lang(context)
    keyboard = suggestion_keyboard(mode(context), language)
    await say(context, update.effective_chat.id, i18n.text("help", language), keyboard)


async def on_about(update, context):
    await say(context, update.effective_chat.id, i18n.text("about", lang(context)))


async def on_unknown_command(update, context):
    await say(context, update.effective_chat.id, i18n.text("help", lang(context)))


async def on_search(update, context):
    await remember_user(update, context)
    query = " ".join(context.args or [])
    if not query:
        await say(context, update.effective_chat.id, i18n.text("search_usage", lang(context)))
        return
    language = lang(context)
    result = await ask(
        update, context, query, repeat_key=f"text:{language}:{query}", language=language
    )
    await show(update, context, result)


async def on_senior(update, context):
    """/senior <name>: always a name lookup, even for a single unknown word."""
    await remember_user(update, context)
    name = " ".join(context.args or [])
    if not name:
        await say(context, update.effective_chat.id, i18n.text("senior_usage", lang(context)))
        return
    result = await ask(update, context, name, repeat_key=f"senior:{name}", intent="SENIOR_LOOKUP")
    await show(update, context, result)


async def on_year(update, context):
    """/year 2024: facet browse by cohort year (filters, not a text search)."""
    await remember_user(update, context)
    year = context.args[0] if context.args else ""
    if not re.fullmatch(r"20\d\d", year):
        await say(context, update.effective_chat.id, i18n.text("year_usage", lang(context)))
        return
    result = await ask(update, context, repeat_key=f"year:{year}", facets={"year": int(year)})
    await show(update, context, result)


async def on_text(update, context):
    """Plain text: a search (the same path as /search), unless a relay message is expected."""
    me = await remember_user(update, context)
    text = update.effective_message.text or ""
    if "relay_to" in context.chat_data:
        await send_relay_message(update, context, me, text)
        return
    if "reply_to" in context.chat_data:
        await send_relay_reply(update, context, text)
        return
    if mode(context) == "dse":  # DSE Course (ADR-006): the same one answer() call
        language = lang(context)
        key = f"dse:{language}:{text}"
        result = await ask(update, context, text, repeat_key=key, mode="dse", language=language)
        await show(update, context, result)
        return
    language = lang(context)
    result = await ask(
        update, context, text, repeat_key=f"text:{language}:{text}", language=language
    )
    await show(update, context, result)


# ---------------------------------------------------------------- buttons


async def on_callback(update, context):
    """Button presses. The data is short: 'kind:value'."""
    query = update.callback_query
    await query.answer()  # stops the button's loading spinner
    chat = update.effective_chat
    if chat is None or chat.type != ChatType.PRIVATE:
        return
    await remember_user(update, context)
    kind, _, value = (query.data or "").partition(":")

    if kind == "lang":  # language button: lang:km | lang:en (ADR-006); then choose a mode
        if value in i18n.LANGUAGES:
            context.chat_data["lang"] = value
            save_choice(update, context, lang=value)
            confirmation = i18n.text("language_set", value)
            prompt = i18n.text("choose_mode", value)
            await say(context, chat.id, f"{confirmation}\n\n{prompt}", mode_keyboard(value))
    elif kind == "mode":  # mode button: mode:dse | mode:senior (ADR-006); no service call
        if value in i18n.MODES:
            context.chat_data["mode"] = value
            save_choice(update, context, mode=value)
            intro = "dse_intro" if value == "dse" else "help"
            language = lang(context)
            keyboard = suggestion_keyboard(value, language)  # tap to ask, or type your own
            await say(context, chat.id, i18n.text(intro, language), keyboard)
    elif kind == "ab":  # Abstract
        record_click(context, project_id=value)
        await show(update, context, await ask(update, context, project_id=value))
    elif kind == "pf":  # Portfolio, or the next page of a portfolio: pf:<senior_id>[:<page>]
        senior_id, _, page = value.partition(":")
        if not page:  # the Portfolio button on a result card (not a portfolio "Next")
            record_click(context, senior_id=senior_id)
        result = await ask(update, context, senior_id=senior_id)
        if result.mode == "portfolio":
            await show_portfolio(context, chat.id, result.portfolio, int(page or 0))
        else:
            await show(update, context, result)
    elif kind == "pg":  # Next result card: pg:<project_id>:<page>
        await show_next_card(update, context, value)
    elif kind == "pick":  # a senior chosen from the ambiguity keyboard: pick:<key>:<index>
        key, _, index = value.partition(":")
        senior_ids = state.get_candidates(key)
        if senior_ids is None or not index.isdigit() or int(index) >= len(senior_ids):
            await say(context, chat.id, i18n.text("expired", lang(context)))
            return
        await show(update, context, await ask(update, context, senior_id=senior_ids[int(index)]))
    elif kind == "fc":  # facet chip: fc:<encoded facets>, "fc:" = Clear all
        await show(update, context, await ask(update, context, facets=read_chip(value)))
    elif kind == "rate":  # 👍/👎: rate:<query_id>:<1|-1>
        query_id, _, rating = value.rpartition(":")
        await asyncio.to_thread(context.bot_data["db"].rate, query_id, int(rating))
        thanks = i18n.text("rate_thanks", lang(context))
        await query.edit_message_text(thanks)  # the buttons disappear
    elif kind == "relay":  # "Send a message" on a portfolio: relay:<senior_id>
        await start_relay(update, context, value)
    elif kind == "rr":  # "Reply" on a relayed message: rr:<relay_id>
        context.chat_data["reply_to"] = value
        await say(context, chat.id, i18n.text("reply_ask", lang(context)))


async def show_next_card(update, context, value):
    chat_id = update.effective_chat.id
    project_id, _, page = value.rpartition(":")
    pager = state.get_pager(context.chat_data.get("pager"))
    if pager is None or not page.isdigit():
        await say(context, chat_id, i18n.text("expired", lang(context)))
        return
    page = int(page)
    # The button must belong to the latest results of this chat.
    if not 0 < page < len(pager.citations) or pager.citations[page - 1].project_id != project_id:
        await say(context, chat_id, i18n.text("expired", lang(context)))
        return
    pager.page = page
    card = pager.citations[page]
    text, markup = project_card(card, page, len(pager.citations), lang(context))
    await say(context, chat_id, text, markup)


# ---------------------------------------------------------------- relay (T5.8)


async def start_relay(update, context, senior_id):
    chat_id = update.effective_chat.id
    senior = context.bot_data["db"].get_senior(senior_id)
    if not can_relay(senior):
        await say(context, chat_id, esc(i18n.text("consent_denied", lang(context))))
        return
    context.chat_data["relay_to"] = senior_id
    ask_text = i18n.text("relay_ask", lang(context)).format(name=senior["full_name_latin"])
    await say(context, chat_id, esc(ask_text))


async def send_relay_message(update, context, me, text):
    chat_id = update.effective_chat.id
    data = context.bot_data
    senior_id = context.chat_data.pop("relay_to")
    relay_id = relay.queue_relay(data["db"], senior_id, me, text)
    if relay_id is None:
        await say(context, chat_id, i18n.text("relay_refused", lang(context)))
    elif await relay.deliver_relay(data["db"], relay_id, data["chats"], sender(context)):
        await say(context, chat_id, i18n.text("relay_sent", lang(context)))
    else:
        await say(context, chat_id, i18n.text("relay_queued", lang(context)))


async def send_relay_reply(update, context, text):
    chat_id = update.effective_chat.id
    data = context.bot_data
    relay_id = context.chat_data.pop("reply_to")
    if await relay.forward_reply(data["db"], relay_id, text, data["chats"], sender(context)):
        await say(context, chat_id, i18n.text("reply_sent", lang(context)))
    else:
        await say(context, chat_id, i18n.text("reply_failed", lang(context)))
