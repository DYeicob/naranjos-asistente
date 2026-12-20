# SPDX-License-Identifier: GPL-3.0-or-later
import pytest

from asistente.confirm import Pending
from asistente.tools import abrir_web

SITES = {"youtube": "https://www.youtube.com", "Correo": "https://mail.example.org"}


def _tool():
    opened = []

    def opener(url):
        opened.append(url)
        return True

    return abrir_web.make_tool(SITES, opener=opener), opened


def test_alias_opens_directly():
    tool, opened = _tool()
    result = tool.run({"destino": "YouTube"})
    assert isinstance(result, str)
    assert opened == ["https://www.youtube.com"]


def test_alias_is_accent_and_case_insensitive():
    tool, opened = _tool()
    tool.run({"destino": "  CORREO "})
    assert opened == ["https://mail.example.org"]


def test_unknown_https_requires_confirmation():
    tool, opened = _tool()
    result = tool.run({"destino": "https://example.net/pagina"})
    assert isinstance(result, Pending)
    assert opened == []
    result.run()
    assert opened == ["https://example.net/pagina"]


@pytest.mark.parametrize(
    "bad",
    ["http://x.com", "javascript:alert(1)", "file:///etc/passwd", "ftp://x.com", "algo raro"],
)
def test_rejects_http_javascript_file(bad):
    tool, opened = _tool()
    result = tool.run({"destino": bad})
    assert isinstance(result, str)
    assert opened == []


def test_rejects_userinfo_trick():
    tool, opened = _tool()
    result = tool.run({"destino": "https://google.com@evil.com"})
    assert isinstance(result, str)
    assert opened == []
    assert abrir_web.validate_url("https://google.com@evil.com") is None


def test_rejects_long_or_spaced_url():
    assert abrir_web.validate_url("https://example.com/" + "a" * 300) is None
    assert abrir_web.validate_url("https://example.com/a b") is None
    assert abrir_web.validate_url("https://") is None


def test_pending_says_exact_url():
    tool, _ = _tool()
    result = tool.run({"destino": "https://example.net/x?q=1"})
    assert "https://example.net/x?q=1" in result.say
    assert result.say.endswith("¿Lo hago?")


def test_missing_destination():
    tool, opened = _tool()
    assert isinstance(tool.run({}), str)
    assert opened == []


@pytest.mark.parametrize(
    "spoken, url",
    [
        ("example.org", "https://example.org"),
        ("Example.ORG", "https://Example.ORG"),
        ("example.org.", "https://example.org"),
        ("www.example.org/pagina", "https://www.example.org/pagina"),
        ("  sub.example.co.uk ", "https://sub.example.co.uk"),
    ],
)
def test_bare_domain_gets_https_and_still_requires_confirmation(spoken, url):
    tool, opened = _tool()
    result = tool.run({"destino": spoken})
    assert isinstance(result, Pending)
    assert url in result.say
    assert opened == []
    result.run()
    assert opened == [url]


@pytest.mark.parametrize(
    "bad",
    [
        "páginaexample.org",
        "example",
        "localhost",
        "1.2",
        "-bad.org",
        "example.org evil.com",
        "google.com@evil.com",
        "javascript:alert(1)",
        "example.org:8080",
        "example.org/a b",
    ],
)
def test_bare_domain_rejects_odd_input(bad):
    tool, opened = _tool()
    result = tool.run({"destino": bad})
    assert isinstance(result, str)
    assert opened == []


def _failing_tool():
    return abrir_web.make_tool(SITES, opener=lambda url: False)


def test_confirmed_open_reports_failure_when_the_browser_does_not_open():
    result = _failing_tool().run({"destino": "https://example.net"})
    answer = result.run()
    assert "Abierto" not in answer
    assert "No he podido abrir" in answer


def test_alias_open_reports_failure_when_the_browser_does_not_open():
    answer = _failing_tool().run({"destino": "youtube"})
    assert "Abriendo" not in answer
    assert "No he podido abrir" in answer


def test_open_still_reports_success_when_the_browser_opens():
    tool, _ = _tool()
    assert tool.run({"destino": "https://example.net"}).run() == "Abierto."
    assert tool.run({"destino": "youtube"}) == "Abriendo youtube."


class _FakeProc:
    def __init__(self, code=0, hangs=False):
        self._code, self._hangs = code, hangs

    def wait(self, timeout=None):
        self.timeout = timeout
        if self._hangs:
            raise abrir_web.subprocess.TimeoutExpired("xdg-open", timeout)
        return self._code


def _open_with(proc, which="/usr/bin/xdg-open", fallback=lambda url: "fallback"):
    calls = []

    def popen(cmd, **kwargs):
        calls.append((cmd, kwargs))
        return proc

    result = abrir_web.open_url(
        "https://example.org",
        popen=popen,
        which=lambda name: which,
        fallback=fallback,
        platform="linux",  # the xdg-open path, also when the suite runs on Windows
    )
    return result, calls


def test_open_url_succeeds_when_xdg_open_exits_with_zero():
    result, calls = _open_with(_FakeProc(0))
    assert result is True
    assert calls[0][0] == ["xdg-open", "https://example.org"]
    assert "shell" not in calls[0][1]


def test_open_url_fails_when_xdg_open_exits_with_an_error():
    assert _open_with(_FakeProc(3))[0] is False


def test_open_url_counts_a_still_running_launcher_as_opened():
    assert _open_with(_FakeProc(hangs=True))[0] is True


def test_open_url_falls_back_to_webbrowser_without_xdg_open():
    result, calls = _open_with(_FakeProc(0), which=None)
    assert result == "fallback"
    assert calls == []


def test_open_url_on_windows_uses_the_default_browser_handler():
    opened = []
    result = abrir_web.open_url(
        "https://example.org",
        popen=lambda *a, **k: pytest.fail("no xdg-open on Windows"),
        platform="win32",
        startfile=opened.append,
    )
    assert result is True
    assert opened == ["https://example.org"]


def test_open_url_on_windows_reports_a_failure():
    def broken(url):
        raise OSError("no browser")

    assert abrir_web.open_url("https://example.org", platform="win32", startfile=broken) is False


def test_open_url_waits_at_most_two_seconds_for_the_launcher():
    proc = _FakeProc(hangs=True)
    assert _open_with(proc)[0] is True
    assert 0 < proc.timeout <= 2


def test_a_site_name_one_letter_off_opens_the_listed_site():
    opened = []
    tool = abrir_web.make_tool(
        {"campus": "https://campus.example"}, opener=lambda url: opened.append(url) or True
    )
    assert tool.run({"destino": "canpus"}) == "Abriendo canpus."
    assert opened == ["https://campus.example"]


@pytest.mark.parametrize("target", ["cantos", "cam", "campuss.example"])
def test_names_further_off_are_not_guessed(target):
    opened = []
    tool = abrir_web.make_tool(
        {"campus": "https://campus.example"}, opener=lambda url: opened.append(url) or True
    )
    tool.run({"destino": target})
    assert opened == []


def test_an_ambiguous_near_name_is_not_guessed():
    opened = []
    tool = abrir_web.make_tool(
        {"correo": "https://correo.example", "correa": "https://correa.example"},
        opener=lambda url: opened.append(url) or True,
    )
    tool.run({"destino": "corre"})
    assert opened == []


def test_description_lists_the_users_sites_so_the_model_can_match_misheard_names():
    tool = abrir_web.make_tool({"campus": "https://campus.example", "Correo": "https://c.example"})
    assert "campus" in tool.description and "Correo" in tool.description
    assert "conocido, una dirección" in tool.description
    assert "Webs de la lista" not in abrir_web.make_tool({}).description
