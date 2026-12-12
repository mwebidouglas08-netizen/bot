#!/usr/bin/env python3
"""Read-only visible-DOM discovery for an owner-supervised OdiBet Chrome tab.

This tool attaches over localhost Chrome DevTools Protocol (CDP). It does not
navigate, click, type, submit, inspect network traffic, or read cookies/storage.
Only promotion-related visible text and DOM shape hints are emitted as JSONL.
"""
from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

PROMO_RE = re.compile(r"\b(rain|free[\s-]?bets?|claim(?:ed)?|expired|distributed)\b", re.I)
FREE_BET_RE = re.compile(r"\bfree[\s-]?bets?\b", re.I)
RAIN_RE = re.compile(r"\brain\b", re.I)
CLAIM_RE = re.compile(r"\b(claim|claimed|already claimed|expired|distributed)\b", re.I)

# The page-side collector only examines visible rendered elements. It never
# serializes page HTML, input values, links, cookies, storage, or network data.
COLLECT_VISIBLE_DOM = r"""() => {
  const visible = (el) => {
    if (!el || !el.isConnected) return false;
    const s = getComputedStyle(el);
    const r = el.getBoundingClientRect();
    return s.display !== 'none' && s.visibility !== 'hidden' && Number(s.opacity) > 0
      && r.width > 0 && r.height > 0 && r.bottom > 0 && r.right > 0
      && r.top < innerHeight && r.left < innerWidth;
  };
  const clean = (s) => (s || '').replace(/\s+/g, ' ').trim();
  const phrase = /\b(rain|free[\s-]?bets?|claim(?:ed)?|expired|distributed)\b/i;
  const messageLike = /(chat|message|bubble|comment)/i;
  const promoNodes = [];
  const all = Array.from(document.body ? document.body.querySelectorAll('*') : []);
  for (const el of all) {
    if (!visible(el)) continue;
    // Avoid reading form controls and huge application/page containers.
    if (/^(INPUT|TEXTAREA|SELECT|OPTION|SCRIPT|STYLE|SVG|PATH)$/.test(el.tagName)) continue;
    const text = clean(el.innerText);
    if (!text || text.length > 420 || !phrase.test(text)) continue;
    // Keep one small leaf-ish text surface per visible message; parent wrappers
    // often duplicate child text in Angular/React render trees.
    const childHasPhrase = Array.from(el.children).some(ch => {
      const t = clean(ch.innerText);
      return t && t.length <= 420 && phrase.test(t);
    });
    if (childHasPhrase) continue;
    let root = el;
    let cur = el;
    for (let depth = 0; depth < 5 && cur && cur.parentElement; depth++) {
      cur = cur.parentElement;
      if (!visible(cur)) break;
      const ct = clean(cur.innerText);
      const role = cur.getAttribute('role') || '';
      const cls = typeof cur.className === 'string' ? cur.className : '';
      const hasTime = !!cur.querySelector('time,[datetime]');
      const hasAction = Array.from(cur.querySelectorAll('button,[role="button"]'))
        .some(b => /claim|claimed|expired/i.test(clean(b.innerText) + ' ' + (b.getAttribute('aria-label') || '')));
      if (ct.length <= 520 && (messageLike.test(cls) || /listitem|article/i.test(role) || hasTime || hasAction)) {
        root = cur;
        break;
      }
    }
    const rootText = clean(root.innerText).slice(0, 520);
    const classes = typeof root.className === 'string'
      ? root.className.split(/\s+/).filter(Boolean).slice(0, 5) : [];
    const role = root.getAttribute('role') || null;
    const times = Array.from(root.querySelectorAll('time,[datetime]')).filter(visible).slice(0, 3).map(t => ({
      datetime: t.getAttribute('datetime'),
      text: clean(t.innerText).slice(0, 40)
    }));
    const controls = Array.from(root.querySelectorAll('button,[role="button"],a'))
      .filter(visible).slice(0, 8).map(b => ({
        tag: b.tagName.toLowerCase(),
        role: b.getAttribute('role') || null,
        label: clean(b.innerText || b.getAttribute('aria-label') || b.getAttribute('title')).slice(0, 64),
        disabled: !!b.disabled || b.getAttribute('aria-disabled') === 'true',
        class_hint: typeof b.className === 'string' ? b.className.split(/\s+/).filter(Boolean).slice(0, 4) : []
      }));
    const stateSnippets = rootText.match(/\b(?:already\s+claimed|claimed|distributed|expired|expiry|expires(?:\s+in(?:\s+\d+\s*(?:seconds?|minutes?|hours?|days?))?))\b/gi) || [];
    promoNodes.push({
      leaf_text: text.slice(0, 280),
      state_snippets: stateSnippets.slice(0, 8),
      tag: root.tagName.toLowerCase(),
      role,
      class_hint: classes,
      times,
      controls
    });
  }

  let chatContainers = 0;
  let ordinaryChatCandidateCount = 0;
  const chatShape = [];
  for (const el of all) {
    if (!visible(el)) continue;
    const cls = typeof el.className === 'string' ? el.className : '';
    const role = el.getAttribute('role') || '';
    if (!messageLike.test(cls) && !/listitem|log/i.test(role)) continue;
    const text = clean(el.innerText);
    if (!text || text.length > 520) continue;
    const hasChatAncestor = el.parentElement && messageLike.test(
      typeof el.parentElement.className === 'string' ? el.parentElement.className : ''
    );
    if (hasChatAncestor) continue;
    chatContainers++;
    if (!phrase.test(text)) ordinaryChatCandidateCount++;
    if (chatShape.length < 12) chatShape.push({
      tag: el.tagName.toLowerCase(), role: role || null,
      class_hint: cls.split(/\s+/).filter(Boolean).slice(0, 5),
      has_time: !!el.querySelector('time,[datetime]'),
      has_button: !!el.querySelector('button,[role="button"]')
    });
  }
  return {
    frame_host: location.hostname,
    promo_nodes: promoNodes.slice(0, 40),
    chat_container_count: chatContainers,
    ordinary_chat_candidate_count: ordinaryChatCandidateCount,
    chat_container_shape: chatShape
  };
}"""


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def sanitize_promo_text(text: str) -> str:
    """Retain promotion-focused suffixes while reducing sender leakage."""
    text = re.sub(r"[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}", "[redacted-email]", text)
    text = re.sub(r"(?<!\w)@[A-Za-z0-9_.-]{2,}", "[redacted-handle]", text)
    lines = []
    for line in re.split(r"[\r\n]+", text):
        line = re.sub(r"\s+", " ", line).strip()
        match = PROMO_RE.search(line)
        if not match:
            continue
        # Drop prefixes such as a visible sender name before "Rain"/"Free Bet".
        line = line[match.start():]
        lines.append(line[:280])
    return " | ".join(lines)[:520]


def classify(text: str) -> str:
    has_rain = bool(RAIN_RE.search(text))
    has_free_bet = bool(FREE_BET_RE.search(text))
    if has_rain and has_free_bet:
        return "ambiguous_rain_and_free_bet"
    if has_rain:
        return "rain_candidate"
    if has_free_bet:
        return "free_bet_candidate"
    if CLAIM_RE.search(text):
        return "claim_or_promotion_status_candidate"
    return "ordinary_chat_or_other"


def state_hints(text: str, controls: list[dict]) -> list[str]:
    joined = text + " " + " ".join(str(c.get("label", "")) for c in controls)
    hints = []
    if re.search(r"\b(expired|expiry|expires)\b", joined, re.I):
        hints.append("expired_text_visible")
    if re.search(r"\b(already\s+claimed|claimed|distributed)\b", joined, re.I):
        hints.append("claimed_or_distributed_text_visible")
    if any(re.search(r"\bclaim\b", str(c.get("label", "")), re.I) for c in controls):
        hints.append("claim_control_visible_not_clicked")
    if any(c.get("disabled") and re.search(r"claim", str(c.get("label", "")), re.I) for c in controls):
        hints.append("claim_control_disabled")
    return hints


def emit(stream, record: dict) -> None:
    stream.write(json.dumps(record, ensure_ascii=False, separators=(",", ":")) + "\n")
    stream.flush()


async def run(args: argparse.Namespace) -> int:
    try:
        from playwright.async_api import async_playwright
    except ImportError:
        print("Playwright is not installed; install tools/odibet-discovery/requirements.txt.", file=sys.stderr)
        return 2

    output = Path(args.output).expanduser()
    output.parent.mkdir(parents=True, exist_ok=True)
    stream = output.open("a", encoding="utf-8")
    async with async_playwright() as playwright:
        try:
            browser = await playwright.chromium.connect_over_cdp(args.cdp, timeout=10_000)
        except Exception as exc:
            print(f"Could not attach to local Chrome CDP ({type(exc).__name__}).", file=sys.stderr)
            print("Start Chrome with remote debugging bound to 127.0.0.1 and retry.", file=sys.stderr)
            stream.close()
            return 2

        contexts = browser.contexts
        pages = [page for context in contexts for page in context.pages]
        if not pages:
            print("No existing Chrome tabs found; open OdiBet and Aviator manually first.", file=sys.stderr)
            stream.close()
            return 2
        print("Chrome tabs (index, hostname only):")
        for index, page in enumerate(pages):
            try:
                host = urlsplit(page.url).hostname or "(no host)"
            except Exception:
                host = "(unavailable)"
            print(f"  {index}: {host}")
        if args.page_index is None or args.page_index < 0 or args.page_index >= len(pages):
            print("Choose the already-open Aviator tab with --page-index N; no page was changed.", file=sys.stderr)
            stream.close()
            return 2

        page = pages[args.page_index]
        host = urlsplit(page.url).hostname or "unknown"
        emit(stream, {
            "event": "discovery_session_started", "observed_at": utc_now(),
            "tool": "readonly_chrome_discovery", "page_host": host,
            "page_index": args.page_index, "mode": "read_only_dom_observation"
        })
        seen: set[str] = set()
        print(f"Observing visible promotion-related DOM on {host}. Ctrl+C stops; nothing is clicked.")
        try:
            while True:
                try:
                    page_is_visible = await page.evaluate("document.visibilityState === 'visible'")
                except Exception:
                    page_is_visible = False
                if not page_is_visible:
                    await asyncio.sleep(args.interval)
                    continue
                for frame_index, frame in enumerate(page.frames):
                    if frame != page.main_frame:
                        try:
                            frame_element = await frame.frame_element()
                            frame_is_visible = await frame_element.evaluate("el => { const r = el.getBoundingClientRect(); const s = getComputedStyle(el); return s.display !== 'none' && s.visibility !== 'hidden' && Number(s.opacity) > 0 && r.width > 0 && r.height > 0 && r.bottom > 0 && r.right > 0 && r.top < innerHeight && r.left < innerWidth; }")
                            if not frame_is_visible:
                                continue
                        except Exception:
                            continue
                    try:
                        result = await frame.evaluate(COLLECT_VISIBLE_DOM)
                    except Exception:
                        # Navigation or frame teardown: do not log page/exception contents.
                        continue
                    frame_host = result.get("frame_host") or "unknown"
                    shape_key = f"shape:{frame_index}:{frame_host}"
                    shape = result.get("chat_container_shape", [])
                    shape_state = {
                        "shape": shape,
                        "count": result.get("chat_container_count", 0),
                        "ordinary_count": result.get("ordinary_chat_candidate_count", 0)
                    }
                    shape_fp = hashlib.sha256(json.dumps(shape_state, sort_keys=True).encode()).hexdigest()[:20]
                    if shape and shape_fp not in seen:
                        seen.add(shape_fp)
                        emit(stream, {
                            "event": "chat_container_structure_observed", "observed_at": utc_now(),
                            "page_host": host, "frame_host": frame_host,
                            "frame_index": frame_index,
                            "visible_chat_container_count": result.get("chat_container_count", 0),
                            "ordinary_chat_candidate_count": result.get("ordinary_chat_candidate_count", 0),
                            "container_shape_hints": shape
                        })
                    for node in result.get("promo_nodes", []):
                        text = sanitize_promo_text(node.get("leaf_text", ""))
                        state_text = " ".join(node.get("state_snippets", []))
                        if state_text:
                            text = (text + " " + state_text).strip()
                        if not text:
                            continue
                        status = state_hints(text, node.get("controls", []))
                        kind = classify(text)
                        event_material = json.dumps({
                            "host": frame_host, "kind": kind, "text": text,
                            "times": node.get("times", []), "status": status,
                            "controls": node.get("controls", [])
                        }, sort_keys=True, ensure_ascii=False)
                        fingerprint = hashlib.sha256(event_material.encode()).hexdigest()
                        if fingerprint in seen:
                            continue
                        seen.add(fingerprint)
                        emit(stream, {
                            "event": "visible_promotion_candidate", "observed_at": utc_now(),
                            "event_id": fingerprint, "page_host": host, "frame_host": frame_host,
                            "frame_index": frame_index, "candidate_type": kind,
                            "message_container_hint": {
                                "tag": node.get("tag"), "role": node.get("role"),
                                "class_hint": node.get("class_hint", [])
                            },
                            "visible_text_redacted": text,
                            "visible_timestamps": node.get("times", []),
                            "visible_controls": node.get("controls", []),
                            "visible_state_hints": status,
                            "claim_action_taken": False
                        })
                await asyncio.sleep(args.interval)
        except KeyboardInterrupt:
            pass
        finally:
            emit(stream, {
                "event": "discovery_session_stopped", "observed_at": utc_now(),
                "page_host": host, "unique_observations": max(0, len(seen))
            })
            stream.close()
            # Disconnecting Playwright's CDP client must not close the owner's Chrome.
            try:
                await browser.close()
            except Exception:
                pass
    return 0


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cdp", default="http://127.0.0.1:9222", help="localhost Chrome DevTools endpoint")
    parser.add_argument("--page-index", type=int, help="index from the hostname-only tab list")
    parser.add_argument("--interval", type=float, default=1.5, help="read-only DOM polling interval in seconds")
    parser.add_argument("--output", default="odibet-discovery.jsonl", help="local JSONL log path")
    return parser.parse_args()


if __name__ == "__main__":
    raise SystemExit(asyncio.run(run(parse_args())))
