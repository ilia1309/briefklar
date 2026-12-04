from briefklar.analyze import analyze_letter
from briefklar.bot import RateLimiter, format_analysis, format_reply, split_message
from briefklar.ingest import LetterInput
from tests.helpers import SAMPLE_TEXT, FakeBackend, make_extraction

LETTER = LetterInput(images=[b"jpeg"], text=SAMPLE_TEXT)


def test_rate_limiter_uses_a_sliding_hour():
    limiter = RateLimiter(limit=2)

    assert limiter.allow(1, now=0) and limiter.allow(1, now=10)
    assert not limiter.allow(1, now=20)
    assert limiter.allow(2, now=20)  # other users are independent
    assert limiter.allow(1, now=3611)


def test_split_message_keeps_lines_whole():
    text = "\n".join(f"line {i} " + "x" * 50 for i in range(200))

    chunks = split_message(text, limit=1000)

    assert all(len(c) <= 1000 for c in chunks)
    assert "\n".join(chunks) == text


def test_format_analysis_escapes_model_text():
    evil = make_extraction(summary="<b>bold</b> & <script>")
    result = analyze_letter(LETTER, "en", FakeBackend(evil))

    text = format_analysis(result)

    assert "&lt;b&gt;bold&lt;/b&gt; &amp; &lt;script&gt;" in text
    assert "📅 <b>15.03.2027</b>" in text
    assert "<code>123 456 789</code>" in text
    assert result.disclaimer in text


def test_format_reply_lists_placeholders():
    result = analyze_letter(LETTER, "en", FakeBackend())

    reply = format_reply(result)

    assert reply is not None and "<pre>Betreff:" in reply
    assert "[Ihr Name]" in reply


def test_no_reply_section_when_not_needed():
    result = analyze_letter(LETTER, "en", FakeBackend(make_extraction(reply_needed=False)))
    assert format_reply(result) is None
