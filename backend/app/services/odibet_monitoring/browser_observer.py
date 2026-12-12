"""Playwright persistent-profile observer. Read-only DOM access; no claim actions."""
from __future__ import annotations

import asyncio
import re
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

from .detector import detect_promotion
from .evidence_text import sanitize_promo_text
from .types import ObservationSource, VisibleEvidence
from .visible_dom import COLLECT_VISIBLE_DOM


class BrowserSessionDisconnected(RuntimeError):
    pass


class ManualInterventionRequired(RuntimeError):
    def __init__(self, code: str) -> None:
        self.code = code
        super().__init__(code)


ACCESS_STATE_JS = r"""() => {
  const text = (document.body?.innerText || '').toLowerCase();
  return {
    login_required: /session has expired|session expired|sign in to continue|log in to continue|please log in to continue/.test(text),
    challenge_required: /captcha|verify you are human|complete the security check|unusual traffic/.test(text)
  };
}"""

INSTALL_MUTATION_OBSERVER_JS = r"""() => {
  const install = () => {
    const target = document.body;
    if (!target) return;
    const key = '__odibetVisibleMutationState';
    const prior = window[key];
    if (prior && prior.target === target && prior.observer) return;
    if (prior?.observer) prior.observer.disconnect();
    const state = { target, version: 0, observer: null };
    state.observer = new MutationObserver(records => {
      if (records.length) state.version += 1;
    });
    state.observer.observe(target, {
      subtree: true,
      childList: true,
      characterData: true,
      attributes: true,
      attributeFilter: ['class', 'style', 'aria-hidden', 'aria-live', 'hidden']
    });
    Object.defineProperty(window, key, { value: state, configurable: true });
  };
  if (document.body) install();
  else document.addEventListener('DOMContentLoaded', install, { once: true });
}"""

MUTATION_VERSION_JS = "() => window.__odibetVisibleMutationState?.version ?? null"


def _parse_visible_time(nodes: list[dict], fallback: datetime) -> datetime | None:
    for node in nodes[:3]:
        raw = node.get("datetime")
        if not isinstance(raw, str) or not raw.strip():
            continue
        try:
            parsed = datetime.fromisoformat(raw.strip().replace("Z", "+00:00"))
        except ValueError:
            continue
        if parsed.tzinfo is None:
            return parsed.replace(tzinfo=timezone.utc)
        return parsed.astimezone(timezone.utc)
    return None


class PlaywrightVisibleObserver:
    """Observe an explicitly configured OdiBet page using a persistent profile.

    This class never automates sign-in. If the profile expires or a challenge is
    shown, it requests human reauthentication and stops observation.
    """

    def __init__(
        self,
        *,
        aviator_url: str,
        allowed_hosts: set[str],
        profile_dir: str,
        headless: bool = True,
        interval_seconds: float = 1.5,
    ) -> None:
        parsed = urlsplit(aviator_url)
        host = (parsed.hostname or "").lower()
        normalized_hosts = {entry.lower().strip().rstrip(".") for entry in allowed_hosts if entry.strip()}
        if parsed.scheme != "https" or not host or host not in normalized_hosts:
            raise ValueError("ODIBET_AVIATOR_URL must be HTTPS and match an explicitly configured allowed host")
        if parsed.username or parsed.password or parsed.fragment:
            raise ValueError("ODIBET_AVIATOR_URL cannot contain credentials or a fragment")
        if not 0.5 <= interval_seconds <= 30:
            raise ValueError("interval_seconds must be between 0.5 and 30")
        self.aviator_url = aviator_url
        self.allowed_hosts = normalized_hosts
        self.profile_dir = Path(profile_dir).expanduser()
        self.headless = headless
        self.interval_seconds = interval_seconds
        self._playwright = None
        self._context = None
        self._page = None
        self._mutation_versions: dict[int, int] = {}

    async def start(self) -> None:
        try:
            from playwright.async_api import async_playwright
        except ImportError as exc:
            raise RuntimeError("worker Playwright dependency is missing") from exc
        self.profile_dir.mkdir(parents=True, exist_ok=True)
        self._playwright = await async_playwright().start()
        try:
            self._context = await self._playwright.chromium.launch_persistent_context(
                user_data_dir=str(self.profile_dir),
                headless=self.headless,
                args=["--disable-dev-shm-usage", "--no-sandbox"],
            )
            await self._context.add_init_script(INSTALL_MUTATION_OBSERVER_JS)
            pages = self._context.pages
            self._page = pages[0] if pages else await self._context.new_page()
            self._page.on("framenavigated", self._on_frame_navigated)
            if not self._page.url or self._page.url != self.aviator_url:
                await self._page.goto(self.aviator_url, wait_until="domcontentloaded", timeout=45_000)
            self._validate_current_host()
            await self._check_access_state()
            for frame in list(self._page.frames):
                # Do not inject scripts into third-party frames. Game providers may
                # use an iframe, but its exact HTTPS host must be explicitly
                # approved and added to ODIBET_ALLOWED_HOSTS after discovery.
                if not self._frame_host_allowed(frame):
                    continue
                try:
                    await frame.evaluate(INSTALL_MUTATION_OBSERVER_JS)
                except Exception:
                    continue
        except ManualInterventionRequired:
            await self.close()
            raise
        except Exception as exc:
            await self.close()
            raise BrowserSessionDisconnected("browser_start_failed") from exc

    def _on_frame_navigated(self, frame) -> None:
        self._mutation_versions.pop(id(frame), None)

    def _frame_host_allowed(self, frame) -> bool:
        """Return true only for explicitly allowlisted HTTPS frame origins."""
        try:
            parsed = urlsplit(str(frame.url))
            host = (parsed.hostname or "").lower().rstrip(".")
            return parsed.scheme == "https" and host in self.allowed_hosts
        except Exception:
            return False

    def _validate_current_host(self) -> None:
        if self._page is None:
            raise BrowserSessionDisconnected("page_unavailable")
        if not self._frame_host_allowed(self._page.main_frame):
            raise ManualInterventionRequired("unexpected_host")

    async def _check_access_state(self, frame=None) -> None:
        if self._page is None or self._page.is_closed():
            raise BrowserSessionDisconnected("page_closed")
        target = frame or self._page.main_frame
        if not self._frame_host_allowed(target):
            raise ManualInterventionRequired("unexpected_host")
        try:
            state = await target.evaluate(ACCESS_STATE_JS)
        except Exception as exc:
            raise BrowserSessionDisconnected("page_unresponsive") from exc
        if state.get("challenge_required"):
            raise ManualInterventionRequired("access_challenge")
        if state.get("login_required"):
            raise ManualInterventionRequired("reauth_required")

    async def observe_once(self) -> list[VisibleEvidence]:
        self._validate_current_host()
        evidence: list[VisibleEvidence] = []
        active_frames = list(self._page.frames)
        active_ids = {id(frame) for frame in active_frames}
        self._mutation_versions = {
            frame_id: version for frame_id, version in self._mutation_versions.items()
            if frame_id in active_ids
        }
        for frame in active_frames:
            # Restrict both DOM reads and challenge checks to the exact approved
            # HTTPS hosts. An unrelated payment, analytics, or embedded frame
            # must never be inspected merely because it is visible.
            if not self._frame_host_allowed(frame):
                continue
            await self._check_access_state(frame)
            if frame != self._page.main_frame:
                try:
                    frame_element = await frame.frame_element()
                    visible = await frame_element.evaluate(
                        "el => { const r=el.getBoundingClientRect(); const s=getComputedStyle(el); "
                        "return s.display!=='none' && s.visibility!=='hidden' && Number(s.opacity)>0 "
                        "&& r.width>0 && r.height>0 && r.bottom>0 && r.right>0 && r.top<innerHeight && r.left<innerWidth; }"
                    )
                    if not visible:
                        continue
                except Exception:
                    continue
            try:
                version = await frame.evaluate(MUTATION_VERSION_JS)
                if not isinstance(version, int):
                    await frame.evaluate(INSTALL_MUTATION_OBSERVER_JS)
                    version = await frame.evaluate(MUTATION_VERSION_JS)
                if not isinstance(version, int):
                    continue
                frame_id = id(frame)
                previous_version = self._mutation_versions.get(frame_id)
                self._mutation_versions[frame_id] = version
                if previous_version == version:
                    continue
                result = await frame.evaluate(COLLECT_VISIBLE_DOM)
            except Exception:
                continue
            for node in result.get("promo_nodes", []):
                text = sanitize_promo_text(str(node.get("leaf_text", "")))
                if not text:
                    continue
                state_snippets = [str(value) for value in node.get("state_snippets", []) if value]
                if state_snippets:
                    text = f"{text} {' '.join(state_snippets)}"[:520]
                controls = node.get("controls", [])
                control_labels = [str(control.get("label", "")) for control in controls]
                status_text = " ".join(state_snippets)
                observed_at = datetime.now(timezone.utc)
                visible_at = _parse_visible_time(node.get("times", []), observed_at)
                claim_visible = any(re.search(r"\bclaim\b", label, re.I) for label in control_labels)
                claim_disabled = any(
                    bool(control.get("disabled")) and re.search(r"\bclaim\b", str(control.get("label", "")), re.I)
                    for control in controls
                )
                item = VisibleEvidence(
                    source=ObservationSource.LIVE_UI,
                    observed_at=observed_at,
                    visible_text=text,
                    visible_status=status_text or None,
                    visible_timestamp=visible_at,
                    claim_control_visible=claim_visible,
                    claim_control_disabled=claim_disabled,
                )
                # Only pass evidence that independently meets the app's
                # conservative announcement detector; generic text remains ignored.
                if detect_promotion(item) is not None:
                    evidence.append(item)
        await asyncio.sleep(0)
        return evidence

    async def close(self) -> None:
        context, self._context = self._context, None
        playwright, self._playwright = self._playwright, None
        self._page = None
        if context is not None:
            try:
                await context.close()
            except Exception:
                pass
        if playwright is not None:
            try:
                await playwright.stop()
            except Exception:
                pass
