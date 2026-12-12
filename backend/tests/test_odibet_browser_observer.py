import asyncio
from pathlib import Path

from app.services.odibet_monitoring.browser_observer import (
    INSTALL_MUTATION_OBSERVER_JS,
    MUTATION_VERSION_JS,
    PlaywrightVisibleObserver,
)
from app.services.odibet_monitoring.visible_dom import COLLECT_VISIBLE_DOM


class FakeFrame:
    def __init__(self, url="https://odibet.example/aviator"):
        self.url = url
        self.version = 0
        self.collects = 0

    async def evaluate(self, script):
        if script == MUTATION_VERSION_JS:
            return self.version
        if script == COLLECT_VISIBLE_DOM:
            self.collects += 1
            return {"promo_nodes": []}
        if script == INSTALL_MUTATION_OBSERVER_JS:
            return None
        raise AssertionError("unexpected page script")


class FakePage:
    def __init__(self, frame):
        self.url = "https://odibet.example/aviator"
        self.frames = [frame]
        self.main_frame = frame

    def is_closed(self):
        return False


def test_mutation_observer_is_visibility_only_and_does_not_capture_dom_contents():
    script = INSTALL_MUTATION_OBSERVER_JS
    assert "MutationObserver" in script
    assert "childList: true" in script and "characterData: true" in script
    assert "document.body.innerText" not in script
    assert "document.cookie" not in script


def test_observer_scans_initial_dom_and_new_mutations_only():
    async def run():
        frame = FakeFrame()
        observer = PlaywrightVisibleObserver(
            aviator_url="https://odibet.example/aviator",
            allowed_hosts={"odibet.example"},
            profile_dir=str(Path("/tmp/unused-odibet-test-profile")),
        )
        observer._page = FakePage(frame)

        async def no_auth_challenge(frame=None):
            return None

        observer._check_access_state = no_auth_challenge
        await observer.observe_once()
        assert frame.collects == 1
        await observer.observe_once()
        assert frame.collects == 1
        frame.version += 1
        await observer.observe_once()
        assert frame.collects == 2

    asyncio.run(run())


def test_observer_rejects_non_allowlisted_or_non_https_target():
    for url, hosts in [
        ("http://odibet.example/aviator", {"odibet.example"}),
        ("https://odibet.example/aviator", {"example.org"}),
        ("https://user:pass@odibet.example/aviator", {"odibet.example"}),
    ]:
        try:
            PlaywrightVisibleObserver(
                aviator_url=url,
                allowed_hosts=hosts,
                profile_dir="/tmp/unused-odibet-test-profile",
            )
        except ValueError:
            pass
        else:
            raise AssertionError("unsafe target was accepted")


def test_observer_never_reads_unapproved_iframe_origin():
    async def run():
        main = FakeFrame("https://odibet.example/aviator")
        external = FakeFrame("https://third-party.example/widget")
        observer = PlaywrightVisibleObserver(
            aviator_url="https://odibet.example/aviator",
            allowed_hosts={"odibet.example"},
            profile_dir=str(Path("/tmp/unused-odibet-test-profile")),
        )
        observer._page = FakePage(main)
        observer._page.frames.append(external)

        async def no_auth_challenge(frame=None):
            return None

        observer._check_access_state = no_auth_challenge
        await observer.observe_once()
        assert main.collects == 1
        assert external.collects == 0

    asyncio.run(run())


def test_observer_rejects_http_redirect_even_when_hostname_matches():
    observer = PlaywrightVisibleObserver(
        aviator_url="https://odibet.example/aviator",
        allowed_hosts={"odibet.example"},
        profile_dir="/tmp/unused-odibet-test-profile",
    )
    class HttpMainFrame:
        url = "http://odibet.example/aviator"
    observer._page = type("Page", (), {
        "main_frame": HttpMainFrame(),
        "is_closed": lambda self: False,
    })()
    try:
        observer._validate_current_host()
    except Exception as exc:
        assert getattr(exc, "code", None) == "unexpected_host"
    else:
        raise AssertionError("HTTP redirect was accepted")
