from topicmesh.ingest.extract import extract_page

URL = "https://fixture.test/a/"


def page(body: str, head: str = "") -> str:
    return f"<html><head>{head}</head><body>{body}</body></html>"


def test_sections_follow_the_heading_hierarchy() -> None:
    html = page("<main><h1>A</h1><p>one</p><h2>B</h2><h3>C</h3><p>two</p><h2>D</h2><p>x</p></main>")
    sections = extract_page(html, URL).sections
    assert [(s.heading_path, s.text) for s in sections] == [
        (("A",), "one"),
        (("A", "B", "C"), "two"),
        (("A", "D"), "x"),
    ]


def test_navigation_hidden_text_and_scripts_are_not_content() -> None:
    html = page(
        "<header>top</header><nav>menu</nav><main><h1>A</h1><nav>crumbs</nav>"
        "<p>text <span aria-hidden='true'>+</span></p><aside>author</aside>"
        "<script>js</script></main><footer>foot</footer>"
    )
    assert [s.text for s in extract_page(html, URL).sections] == ["text"]


def test_page_without_main_falls_back_to_body_without_header_and_footer() -> None:
    html = page("<header>top</header><h1>A</h1><div>text</div><footer>foot</footer>")
    assert [s.text for s in extract_page(html, URL).sections] == ["text"]


def test_inline_markup_keeps_words_whole_and_adjacent_elements_apart() -> None:
    html = page("<main><p><b>R</b>emont</p><p><span>od</span><span>1490</span> zł</p></main>")
    assert extract_page(html, URL).sections[0].text == "Remont\nod 1490 zł"


def test_links_keep_anchor_paragraph_and_position() -> None:
    html = page(
        "<nav><a href='/menu/'>Menu</a></nav><main><p>See <a href='../b/#x'>page b</a> now.</p>"
        "<a href='/card/'><h3>Card</h3><p>Body</p></a>"
        "<a href='#top'>up</a><a href='mailto:x@fixture.test'>mail</a>"
        "<a href='https://www.fixture.test/c/'>c</a><a href='https://other.test/'>ext</a></main>"
    )
    links = {link.target_url: link for link in extract_page(html, URL).links}
    assert set(links) == {
        "https://fixture.test/menu/",
        "https://fixture.test/b/",
        "https://fixture.test/card/",
        "https://www.fixture.test/c/",
    }
    b = links["https://fixture.test/b/"]
    assert (b.anchor, b.paragraph, b.in_body) == ("page b", "See page b now.", True)
    assert links["https://fixture.test/card/"].anchor == "Card Body"
    assert links["https://fixture.test/menu/"].in_body is False


def test_metadata() -> None:
    head = (
        "<title> T </title><meta name='Description' content='D'>"
        "<link rel='canonical' href='/c/'><meta name='robots' content='noindex, follow'>"
    )
    result = extract_page(page("<main><p>x</p></main>", head), URL)
    assert (result.title, result.meta_description) == ("T", "D")
    assert result.canonical == "https://fixture.test/c/"
    assert (result.meta_robots, result.noindex) == ("noindex, follow", True)
    assert extract_page(page("<main></main>"), URL).noindex is False


def test_malformed_link_is_ignored() -> None:
    assert extract_page(page("<main><p><a href='http://[bad'>x</a></p></main>"), URL).links == []
