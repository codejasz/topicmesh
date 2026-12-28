import pytest

from topicmesh.ingest.fetch import IngestError
from topicmesh.ingest.sitemap import _parse

URL = "https://fixture.test/sitemap.xml"
BOMB = (
    '<!DOCTYPE urlset [<!ENTITY a "aaaaaaaaaa"><!ENTITY b "&a;&a;&a;&a;">]>'
    "<urlset><url><loc>https://fixture.test/&b;</loc></url></urlset>"
)


@pytest.mark.parametrize("encoding", ["utf-8", "utf-16"])
def test_sitemap_with_a_dtd_is_rejected(encoding: str) -> None:
    with pytest.raises(IngestError, match="DTD"):
        _parse(BOMB.encode(encoding), URL)


def test_only_page_locations_are_returned() -> None:
    body = (
        b'<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" xmlns:i="urn:image">'
        b"<url><loc> https://fixture.test/a/ </loc>"
        b"<i:image><i:loc>https://fixture.test/a.webp</i:loc></i:image></url></urlset>"
    )
    assert _parse(body, URL) == ("urlset", ["https://fixture.test/a/"])
