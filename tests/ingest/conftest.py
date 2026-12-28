from collections.abc import Callable
from pathlib import Path

import httpx
import pytest

SITE_DIR = Path(__file__).parents[1] / "fixtures" / "site"


class FixtureSite:
    root_url = "https://fixture.test/"
    cta_text = "Opisz swój pomysł, a przygotujemy wycenę.\nZapytaj o wycenę"

    def __init__(self) -> None:
        self.requested_paths: list[str] = []
        self.routes: dict[str, Callable[[], httpx.Response]] = {
            "/": self._file("index.html"),
            "/oferta/": self._file("oferta.html"),
            "/promocja/": self._file("promocja.html"),
            "/stara-oferta/": lambda: httpx.Response(301, headers={"location": "/oferta/"}),
            "/robots.txt": self._file("robots.txt"),
            "/sitemap-index.xml": self._file("sitemap-index.xml"),
            "/sitemap-0.xml": self._file("sitemap-0.xml"),
        }

    @staticmethod
    def _file(name: str) -> Callable[[], httpx.Response]:
        kind = "text/html" if name.endswith(".html") else "text/plain"
        body = (SITE_DIR / name).read_text(encoding="utf-8")
        return lambda: httpx.Response(200, text=body, headers={"content-type": kind})

    def replace(self, path: str, old: str, new: str) -> None:
        body = self.routes[path]().text
        assert old in body
        self.routes[path] = lambda: httpx.Response(
            200, text=body.replace(old, new), headers={"content-type": "text/html"}
        )

    def respond(self, path: str, status: int, **headers: str) -> None:
        self.routes[path] = lambda: httpx.Response(status, headers=headers)

    def _handle(self, request: httpx.Request) -> httpx.Response:
        assert request.url.host == "fixture.test", f"unexpected host {request.url.host}"
        self.requested_paths.append(request.url.path)
        route = self.routes.get(request.url.path)
        return route() if route else httpx.Response(404)

    def transport(self) -> httpx.MockTransport:
        return httpx.MockTransport(self._handle)


@pytest.fixture
def fixture_site() -> FixtureSite:
    return FixtureSite()
