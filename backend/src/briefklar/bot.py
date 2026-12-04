"""Telegram bot: send a photo or PDF of a letter, get the explanation back.

Long polling (no public server needed). Files are kept in memory only; nothing is stored, and
only metadata is logged. Run: `uv run python -m briefklar bot` with TELEGRAM_BOT_TOKEN set.
"""

import asyncio
import html
import time
from collections import defaultdict, deque

import structlog
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, InputFile, Update
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

from briefklar.analyze import analyze_letter
from briefklar.config import APP_NAME, SUPPORTED_LANGUAGES, Settings
from briefklar.export import ReplyExport, to_docx
from briefklar.ingest import IngestError, load_letter
from briefklar.llm import LLMError, OllamaBackend
from briefklar.models import LetterAnalysis

log = structlog.get_logger()
MAX_MESSAGE = 4000  # Telegram's limit is 4096 characters
URGENCY_ICON = {"high": "🔴", "medium": "🟠", "low": "🟢"}
WELCOME = (
    f"<b>{APP_NAME}</b> explains German official letters and drafts a reply.\n\n"
    "Send a <b>photo</b> (one page) or a <b>PDF</b> of the letter. Nothing is stored.\n"
    "/lang changes the language. This is not legal advice."
)


class RateLimiter:
    """At most `limit` events per user in a sliding hour."""

    def __init__(self, limit: int, window_s: float = 3600) -> None:
        self.limit, self.window_s = limit, window_s
        self._events: dict[int, deque[float]] = defaultdict(deque)

    def allow(self, user_id: int, now: float | None = None) -> bool:
        now = time.monotonic() if now is None else now
        events = self._events[user_id]
        while events and now - events[0] > self.window_s:
            events.popleft()
        if len(events) >= self.limit:
            return False
        events.append(now)
        return True


def split_message(text: str, limit: int = MAX_MESSAGE) -> list[str]:
    """Split at line breaks so no chunk exceeds Telegram's limit (and no HTML tag is cut)."""
    chunks, current = [], ""
    for line in text.split("\n"):
        if current and len(current) + len(line) + 1 > limit:
            chunks.append(current)
            current = ""
        current = f"{current}\n{line}" if current else line
    return [*chunks, current] if current else chunks


def format_analysis(result: LetterAnalysis) -> str:
    """The analysis as Telegram HTML. All model text is escaped."""
    e = html.escape
    sender = result.sender
    parts = []
    if result.meta.injection_warning:
        parts.append(
            "⚠️ <b>Warning:</b> this letter contains text addressed to AI tools. Real authorities "
            "never do this; it may be a scam. That text was ignored."
        )
    head = f"{URGENCY_ICON[result.urgency.level]} <b>{e(sender.name)}</b>: {e(sender.letter_type)}"
    if sender.reference_number:
        head += f"\nRef.: <code>{e(sender.reference_number)}</code>"
    parts += [head, e(result.summary), f"<i>{e(result.urgency.reason)}</i>"]

    if result.action_items:
        parts.append("<b>To do</b>\n" + "\n".join(f"☐ {e(a.text)}" for a in result.action_items))
    if result.dates:
        lines = []
        for d in result.dates:
            when = f"{d.date:%d.%m.%Y}" if d.date else "no exact date"
            line = f"📅 <b>{when}</b> {e(d.label)}"
            if d.is_estimate:
                line += f" (<b>estimate, verify</b>: {e(d.calculation or '')})"
            lines.append(f"{line}\n   <i>“{e(d.source_quote)}”</i>")
        parts.append("<b>Dates</b>\n" + "\n".join(lines))
    if result.money:
        lines = []
        for m in result.money:
            line = f"💶 <b>{m.amount} {e(m.currency)}</b> {e(m.purpose)}"
            if m.iban:
                line += f"\n   IBAN <code>{e(m.iban)}</code>"
            if m.payment_reference:
                line += f"\n   Reference <code>{e(m.payment_reference)}</code>"
            lines.append(line)
        parts.append("<b>Money</b> (compare with the letter before paying)\n" + "\n".join(lines))
    if result.glossary:
        terms = "\n".join(f"• <b>{e(g.term)}</b>: {e(g.explanation)}" for g in result.glossary)
        parts.append("<b>Words</b>\n" + terms)
    parts.append(f"<i>{e(result.disclaimer)}</i>")
    return "\n\n".join(parts)


def format_reply(result: LetterAnalysis) -> str | None:
    if result.reply is None:
        return None
    e = html.escape
    text = f"<b>Draft reply (German)</b>\n<pre>{e(result.reply.german_text)}</pre>"
    if result.placeholders:
        text += "\nReplace before sending: " + ", ".join(e(p) for p in result.placeholders)
    return text + f"\n\n<b>Translation</b>\n{e(result.reply.translation)}"


def language_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [InlineKeyboardButton(lang.display_name, callback_data=f"lang:{code}")]
            for code, lang in SUPPORTED_LANGUAGES.items()
        ]
    )


class LetterBot:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.llm = OllamaBackend(host=settings.ollama_host, model=settings.model_name)
        self.limiter = RateLimiter(settings.bot_analyses_per_hour)
        self.model_slot = asyncio.Lock()  # one analysis at a time, like the API

    async def start(self, update: Update, _: ContextTypes.DEFAULT_TYPE) -> None:
        await update.effective_message.reply_html(WELCOME, reply_markup=language_keyboard())

    async def choose_language(self, update: Update, _: ContextTypes.DEFAULT_TYPE) -> None:
        await update.effective_message.reply_text(
            "Choose a language:", reply_markup=language_keyboard()
        )

    async def set_language(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        query = update.callback_query
        code = (query.data or "").removeprefix("lang:")
        if code in SUPPORTED_LANGUAGES:
            context.user_data["lang"] = code  # in memory only
            await query.answer()
            await query.edit_message_text(
                f"Language: {SUPPORTED_LANGUAGES[code].display_name}. Now send a letter."
            )

    async def letter(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        message = update.effective_message
        if not self.limiter.allow(update.effective_user.id):
            await message.reply_text("Limit reached. Please try again in an hour.")
            return
        attachment = message.photo[-1] if message.photo else message.document
        if attachment.file_size and attachment.file_size > self.settings.max_upload_mb * 2**20:
            await message.reply_text(f"The file is larger than {self.settings.max_upload_mb} MB.")
            return

        data = bytes(await (await attachment.get_file()).download_as_bytearray())
        lang = context.user_data.get("lang", "en")
        status = await message.reply_text("Reading the letter… this takes about a minute.")
        started = time.perf_counter()
        try:
            letter = load_letter([data], max_pages=self.settings.max_pages)
            async with self.model_slot:
                result = await asyncio.to_thread(analyze_letter, letter, lang, self.llm)
        except (IngestError, LLMError) as exc:
            log.info("bot_failed", error=type(exc).__name__)
            await status.edit_text(str(exc))
            return
        log.info("bot_analyzed", lang=lang, latency_s=round(time.perf_counter() - started, 1))

        await status.delete()
        for chunk in split_message(format_analysis(result)):
            await message.reply_html(chunk)
        if reply := format_reply(result):
            for chunk in split_message(reply):
                await message.reply_html(chunk)
            docx = to_docx(ReplyExport(text=result.reply.german_text))
            await message.reply_document(InputFile(docx, filename="antwort.docx"))

    async def other(self, update: Update, _: ContextTypes.DEFAULT_TYPE) -> None:
        await update.effective_message.reply_text("Please send a photo or a PDF of the letter.")


def run_bot(settings: Settings) -> None:
    token = settings.telegram_bot_token.get_secret_value() if settings.telegram_bot_token else ""
    if not token:
        raise SystemExit("Set TELEGRAM_BOT_TOKEN (from @BotFather) in backend/.env first.")
    bot = LetterBot(settings)
    app = Application.builder().token(token).build()
    app.add_handler(CommandHandler(["start", "help"], bot.start))
    app.add_handler(CommandHandler("lang", bot.choose_language))
    app.add_handler(CallbackQueryHandler(bot.set_language, pattern=r"^lang:"))
    letters = filters.PHOTO | filters.Document.PDF | filters.Document.IMAGE
    app.add_handler(MessageHandler(letters, bot.letter))
    app.add_handler(MessageHandler(~filters.COMMAND, bot.other))
    log.info("bot_started", model=settings.model_name)
    app.run_polling()
