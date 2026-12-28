import itertools

from topicmesh.ingest.chunk import Section, chunk_sections, count_tokens


def count_words(text: str) -> int:
    return len(text.split())


def test_chunk_never_crosses_a_long_section_boundary() -> None:
    sections = [Section(("A",), "a " * 80), Section(("B",), "b " * 80)]
    chunks = chunk_sections(
        sections, count_tokens=count_words, max_tokens=100, min_tokens=20, overlap=0
    )
    assert [c.heading_path for c in chunks] == [("A",), ("B",)]


def test_short_sibling_sections_are_merged_under_their_parent() -> None:
    sections = [Section(("FAQ", "Q1"), "a " * 5), Section(("FAQ", "Q2"), "b " * 5)]
    chunks = chunk_sections(
        sections, count_tokens=count_words, max_tokens=100, min_tokens=20, overlap=0
    )
    assert [c.heading_path for c in chunks] == [("FAQ",)]
    assert "Q1" in chunks[0].text and "Q2" in chunks[0].text


def test_no_chunk_exceeds_the_cap() -> None:
    sections = [Section(("A",), "a " * 450)]
    chunks = chunk_sections(
        sections, count_tokens=count_words, max_tokens=100, min_tokens=20, overlap=10
    )
    assert all(count_words(c.text) <= 100 for c in chunks)
    assert sum(count_words(c.text) for c in chunks) >= 450


def test_long_section_is_split_between_sentences_with_overlap() -> None:
    sentences = [f"Zdanie numer {n} ma sześć słów." for n in range(12)]
    chunks = chunk_sections(
        [Section(("A",), " ".join(sentences))],
        count_tokens=count_words,
        max_tokens=30,
        min_tokens=5,
        overlap=6,
    )
    assert len(chunks) > 1
    assert all(c.text.endswith(".") for c in chunks)
    for previous, current in itertools.pairwise(chunks):
        last_sentence = "Zdanie" + previous.text.rsplit("Zdanie", 1)[1]
        assert current.text.startswith(last_sentence)


def test_repeated_section_is_not_merged_with_its_neighbour() -> None:
    sections = [
        Section(("Page", "Q1"), "a " * 5),
        Section(("Page", "Call us"), "b " * 5, repeated=True),
    ]
    chunks = chunk_sections(
        sections, count_tokens=count_words, max_tokens=100, min_tokens=20, overlap=0
    )
    assert [c.heading_path for c in chunks] == [("Page", "Q1"), ("Page", "Call us")]


def test_default_counter_splits_long_words_and_punctuation() -> None:
    assert count_tokens("remont, wykończeniowy") == 2 + 1 + 3
