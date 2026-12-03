"""Sentence and clause boundary chunker for low-latency streaming TTS."""

from collections.abc import AsyncIterator

_SENTENCE_ENDINGS = (".", "!", "?")
_CLAUSE_ENDINGS = (",", ";", ":")


async def chunk_text_stream(
    tokens: AsyncIterator[str],
    *,
    min_first_words: int = 3,
    min_chunk_words: int = 6,
) -> AsyncIterator[str]:
    """Buffer LLM tokens and flush when text reaches a clause/sentence boundary.

    Flushes early on the first clause/sentence (>= ``min_first_words``) to minimize
    time-to-first-audio, then prefers full sentences or ``min_chunk_words`` clauses
    to keep TTS prosody natural.
    """
    buffer = ""
    emitted_first = False

    async for token in tokens:
        if not token:
            continue
        buffer += token
        stripped = buffer.strip()
        if not stripped:
            continue

        word_count = len(stripped.split())
        ends_sentence = stripped.endswith(_SENTENCE_ENDINGS)
        ends_clause = stripped.endswith(_CLAUSE_ENDINGS)

        if not emitted_first:
            if (ends_sentence and word_count >= 2) or (
                ends_clause and word_count >= min_first_words
            ):
                yield stripped
                buffer = ""
                emitted_first = True
        elif ends_sentence or (ends_clause and word_count >= min_chunk_words):
            yield stripped
            buffer = ""

    remainder = buffer.strip()
    if remainder:
        yield remainder
