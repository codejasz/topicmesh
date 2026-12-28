import re
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass

TokenCounter = Callable[[str], int]

_TOKEN = re.compile(r"\w{1,5}|[^\w\s]")
_SENTENCE = re.compile(r"[^\n]+?(?:[.!?…]+(?=\s)|(?=\n)|$)")


@dataclass(frozen=True)
class Section:
    heading_path: tuple[str, ...]
    text: str
    repeated: bool = False


@dataclass(frozen=True)
class ChunkDraft:
    heading_path: tuple[str, ...]
    text: str
    token_count: int


def count_tokens(text: str) -> int:
    """Approximate a multilingual subword tokenizer; see ADR 0004 for the measured error."""
    return len(_TOKEN.findall(text))


def chunk_sections(
    sections: Sequence[Section],
    *,
    count_tokens: TokenCounter,
    max_tokens: int,
    min_tokens: int,
    overlap: int,
) -> list[ChunkDraft]:
    return [
        ChunkDraft(section.heading_path, text, count_tokens(text))
        for section in _merge_short_siblings(sections, count_tokens, max_tokens, min_tokens)
        for text in _split(section.text, count_tokens, max_tokens, overlap)
    ]


def _merge_short_siblings(
    sections: Sequence[Section], count: TokenCounter, max_tokens: int, min_tokens: int
) -> Iterator[Section]:
    group: list[Section] = []
    for section in sections:
        if not section.text.strip():
            continue
        fits = (
            bool(group)
            and _are_siblings(group[-1], section)
            and count(_merged(group).text) < min_tokens
            and count(section.text) < min_tokens
            and count(_merged([*group, section]).text) <= max_tokens
        )
        if group and not fits:
            yield _merged(group)
            group = []
        group.append(section)
    if group:
        yield _merged(group)


def _are_siblings(left: Section, right: Section) -> bool:
    return (
        not left.repeated
        and not right.repeated
        and len(left.heading_path) == len(right.heading_path)
        and left.heading_path[:-1] == right.heading_path[:-1]
    )


def _merged(group: Sequence[Section]) -> Section:
    if len(group) == 1:
        return group[0]
    # The sibling headings leave the path, so they are kept in the text.
    text = "\n".join("\n".join((*s.heading_path[-1:], s.text)) for s in group)
    return Section(group[0].heading_path[:-1], text)


def _split(text: str, count: TokenCounter, max_tokens: int, overlap: int) -> Iterator[str]:
    text = text.strip()
    if count(text) <= max_tokens:
        yield text
        return
    current: list[str] = []
    for unit in _units(text, count, max_tokens):
        if current and count("".join([*current, unit])) > max_tokens:
            yield "".join(current).strip()
            current = _tail(current, count, overlap)
            if count("".join([*current, unit])) > max_tokens:
                current = []
        current.append(unit)
    yield "".join(current).strip()


def _units(text: str, count: TokenCounter, max_tokens: int) -> Iterator[str]:
    """Yield sentences with their trailing whitespace; cut the ones above the cap into words."""
    starts = [match.start() for match in _SENTENCE.finditer(text)]
    for start, end in zip(starts, [*starts[1:], len(text)], strict=True):
        sentence = text[start:end]
        if count(sentence) <= max_tokens:
            yield sentence
        else:
            yield from re.findall(r"\s*\S+\s*", sentence)


def _tail(units: Sequence[str], count: TokenCounter, overlap: int) -> list[str]:
    start = len(units)
    while start > 0 and count("".join(units[start - 1 :])) <= overlap:
        start -= 1
    return list(units[start:])
