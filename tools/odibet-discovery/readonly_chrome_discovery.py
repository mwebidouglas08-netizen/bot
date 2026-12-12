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
import ipaddress
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

REPO_ROOT = Path(__file__).resolve().parents[2]
BACKEND_PATH = str(REPO_ROOT / "backend")
if BACKEND_PATH not in sys.path:
    sys.path.insert(0, BACKEND_PATH)


from app.services.odibet_monitoring.evidence_text import classify, sanitize_promo_text, state_hints

# The page-side collector only examines visible rendered elements. It never
# serializes page HTML, input values, links, cookies, storage, or network data.
from app.services.odibet_monitoring.visible_dom import COLLECT_VISIBLE_DOM


def validate_cdp_endpoint(value: str) -> str:
    """Reject remote CDP endpoints; this tool is restricted to local Chrome."""
    try:
        parsed = urlsplit(value)
        port = parsed.port
    except ValueError as exc:
        raise ValueError("Invalid localhost CDP endpoint") from exc
    host = (parsed.hostname or "").lower()
    local = host == "localhost"
    try:
        local = local or ipaddress.ip_address(host).is_loopback
    except ValueError:
        pass
    if (
        parsed.scheme != "http"
        or not local
        or parsed.username is not None
        or parsed.password is not None
        or parsed.path not in {"", "/"}
        or parsed.query
        or parsed.fragment
        or port is None
        or not 1 <= port <= 65535
    ):
        raise ValueError("CDP endpoint must be an HTTP URL on localhost or a loopback IP")
    return value


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def emit(stream, record: dict) -> None:
    stream.write(json.dumps(record, ensure_ascii=False, separators=(",", ":")) + "\n")
    stream.flush()


async def run(args: argparse.Namespace) -> int:
    if sys.version_info < (3, 11):
        print("Python 3.11 or newer is required for discovery.", file=sys.stderr)
        return 2
    try:
        validate_cdp_endpoint(args.cdp)
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    if not 0.5 <= args.interval <= 60:
        print("--interval must be between 0.5 and 60 seconds.", file=sys.stderr)
        return 2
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
            # Do not call browser.close(): the CDP target belongs to the owner.
            # Exiting async_playwright below tears down only this local client.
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
