#!/usr/bin/env python3
"""Read-only OdiBet Aviator chat discovery helper.

Purpose
- Attach to an owner-controlled Chrome session that is already signed in and on Aviator.
- Observe visible chat DOM mutations and extract structured evidence for Rain / Free Bet messages.
- Produce JSONL logs for later analysis.

Safety / scope
- Read-only: does NOT click controls, submit forms, bypass MFA/CAPTCHA, or call undocumented APIs.
- Does NOT collect passwords, cookies, localStorage/sessionStorage tokens, or unrelated personal data.
- Redacts obvious email/phone-like strings in captured text.

Usage (owner machine)
1. Close Chrome completely.
2. Start Chrome with remote debugging, e.g.:
   Windows: "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe" --remote-debugging-port=9222 --user-data-dir="%TEMP%\\chrome-odibet-discovery"
3. Manually sign in to OdiBet and navigate to Aviator. Complete any MFA/CAPTCHA manually.
4. Run:
   python scripts/odibet_aviator_discovery.py --cdp http://127.0.0.1:9222 --out ./odibet_discovery.jsonl

The script only records what is visible in the selected chat container.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

try:
    from playwright.sync_api import sync_playwright
except Exception:  # pragma: no cover
    print("Playwright is required: pip install playwright && python -m playwright install chromium", file=sys.stderr)
    raise


EMAIL_RE = re.compile(r"[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}", re.I)
PHONE_RE = re.compile(r"(?<!\d)(?:\+?\d[\d\s\-()]{7,}\d)(?!\d)")


def redact(text: str) -> str:
    text = EMAIL_RE.sub("[redacted-email]", text)
    text = PHONE_RE.sub("[redacted-phone]", text)
    return re.sub(r"\s+", " ", text).strip()


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def classify(text: str) -> str:
    t = text.lower()
    has_rain = "rain" in t
    has_free = ("free bet" in t) or ("freebet" in t) or ("free bets" in t)
    has_claim = "claim" in t
    if has_rain and has_free:
        return "rain_or_free_bet_ambiguous"
    if has_rain:
        return "rain_candidate"
    if has_free:
        return "free_bet_candidate"
    if has_claim:
        return "claim_related_candidate"
    return "ordinary_chat"


JS_OBSERVER = r"""
() => {
  const state = window.__odibetDiscovery = window.__odibetDiscovery || {events: [], seen: new Set()};
  if (state.installed) return {installed: true, selector: state.selector};

  function pickContainer() {
    const selectors = [
      '[data-testid*="chat"]', '[class*="chat"]', '[id*="chat"]',
      '[aria-label*="chat" i]', '[class*="message-list"]', '[class*="messages"]'
    ];
    const scored = [];
    for (const sel of selectors) {
      for (const el of document.querySelectorAll(sel)) {
        const rect = el.getBoundingClientRect();
        if (rect.width < 120 || rect.height < 120) continue;
        const text = (el.innerText || '').toLowerCase();
        let score = 0;
        if (text.includes('rain')) score += 5;
        if (text.includes('free')) score += 4;
        if (text.includes('claim')) score += 4;
        if (el.querySelectorAll('button,[role=button]').length) score += 2;
        score += Math.min(5, Math.floor((el.innerText || '').length / 200));
        scored.push({el, sel, score});
      }
    }
    scored.sort((a,b)=>b.score-a.score);
    return scored[0] || null;
  }

  function visibleControls(root) {
    const out = [];
    for (const el of root.querySelectorAll('button,[role=button],a')) {
      const rect = el.getBoundingClientRect();
      if (rect.width < 10 || rect.height < 10) continue;
      const style = window.getComputedStyle(el);
      if (style.visibility === 'hidden' || style.display === 'none') continue;
      const label = (el.innerText || el.getAttribute('aria-label') || '').trim().slice(0,120);
      if (!label) continue;
      out.push({
        label,
        tag: el.tagName.toLowerCase(),
        disabled: !!(el.disabled || el.getAttribute('aria-disabled') === 'true'),
        ariaLabel: (el.getAttribute('aria-label') || '').slice(0,120),
        className: (typeof el.className === 'string' ? el.className : '').slice(0,200),
      });
    }
    return out.slice(0,30);
  }

  function snapshotNode(node) {
    const el = node.nodeType === 1 ? node : node.parentElement;
    if (!el) return null;
    const text = (el.innerText || el.textContent || '').replace(/\s+/g,' ').trim().slice(0,1000);
    if (!text) return null;
    const key = text.slice(0,300);
    if (state.seen.has(key)) return null;
    state.seen.add(key);
    return {
      observedAt: new Date().toISOString(),
      text,
      controls: visibleControls(el),
      className: (typeof el.className === 'string' ? el.className : '').slice(0,200),
      dataAttrs: Object.fromEntries([...el.attributes].filter(a=>a.name.startsWith('data-')).slice(0,20).map(a=>[a.name,a.value.slice(0,120)])),
      outerHTMLPreview: (el.outerHTML || '').replace(/\s+/g,' ').slice(0,1200),
    };
  }

  const picked = pickContainer();
  const root = picked ? picked.el : document.body;
  state.selector = picked ? picked.sel : 'body-fallback';
  state.installed = true;

  for (const el of root.querySelectorAll('[class*="message"],[class*="chat"],li,div')) {
    const t = (el.innerText || '').toLowerCase();
    if ((t.includes('rain') || t.includes('free') || t.includes('claim')) && (el.innerText||'').trim().length < 1000) {
      const snap = snapshotNode(el);
      if (snap) state.events.push({...snap, source: 'seed'});
    }
    if (state.events.length > 50) break;
  }

  const obs = new MutationObserver((mutations) => {
    for (const m of mutations) {
      for (const n of [...m.addedNodes, ...(m.type === 'characterData' ? [m.target] : [])]) {
        const snap = snapshotNode(n);
        if (snap) state.events.push({...snap, source: 'mutation'});
      }
    }
    if (state.events.length > 500) state.events = state.events.slice(-500);
  });
  obs.observe(root, {subtree: true, childList: true, characterData: true});
  return {installed: true, selector: state.selector, seeded: state.events.length};
}
"""

JS_DRAIN = r"""
() => {
  const state = window.__odibetDiscovery;
  if (!state) return {selector: null, events: []};
  const events = state.events.splice(0, state.events.length);
  return {selector: state.selector, events};
}
"""

JS_SNAPSHOT = r"""
() => {
  function controls() {
    const out = [];
    for (const el of document.querySelectorAll('button,[role=button],a,[aria-label]')) {
      const rect = el.getBoundingClientRect();
      if (rect.width < 10 || rect.height < 10) continue;
      const label = (el.innerText || el.getAttribute('aria-label') || '').trim().slice(0,120);
      if (!label) continue;
      const lower = label.toLowerCase();
      if (lower.includes('claim') || lower.includes('rain') || lower.includes('free') || lower.includes('bet')) {
        out.push({label, disabled: !!(el.disabled || el.getAttribute('aria-disabled') === 'true'), tag: el.tagName.toLowerCase()});
      }
    }
    return out.slice(0,50);
  }
  const body = (document.body?.innerText || '').slice(0,20000);
  return {
    url: location.href,
    title: document.title,
    observedAt: new Date().toISOString(),
    candidateControls: controls(),
    visibleTextHints: {
      hasRain: body.toLowerCase().includes('rain'),
      hasFreeBet: body.toLowerCase().includes('free bet') || body.toLowerCase().includes('freebet'),
      hasClaim: body.toLowerCase().includes('claim'),
      hasExpired: body.toLowerCase().includes('expired'),
      hasClaimed: body.toLowerCase().includes('claimed'),
    }
  };
}
"""


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cdp", default="http://127.0.0.1:9222", help="Chrome CDP endpoint")
    ap.add_argument("--out", default="odibet_discovery.jsonl", help="JSONL output path")
    ap.add_argument("--duration-seconds", type=int, default=0, help="0 = run until Ctrl+C")
    ap.add_argument("--poll-seconds", type=float, default=2.0)
    args = ap.parse_args()

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    deadline = time.time() + args.duration_seconds if args.duration_seconds > 0 else None

    with sync_playwright() as p:
        browser = p.chromium.connect_over_cdp(args.cdp)
        context = browser.contexts[0] if browser.contexts else browser.new_context()
        page = None
        for candidate in context.pages:
            url = (candidate.url or "").lower()
            if "odibet" in url or "aviator" in url:
                page = candidate
                break
        page = page or (context.pages[0] if context.pages else context.new_page())
        print(f"Attached. Active page: {page.url}")
        print("Read-only observer active. Do not automate claims. Press Ctrl+C to stop.")

        install = page.evaluate(JS_OBSERVER)
        with out.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps({"type": "session_start", "observedAt": now_iso(), "url": page.url, "install": install}, ensure_ascii=False) + "\n")
            try:
                while True:
                    if deadline and time.time() >= deadline:
                        break
                    drained = page.evaluate(JS_DRAIN)
                    snap = page.evaluate(JS_SNAPSHOT)
                    for ev in drained.get("events", []):
                        text = redact(str(ev.get("text", "")))
                        record = {
                            "type": "chat_observation",
                            "observedAt": ev.get("observedAt") or now_iso(),
                            "pageUrl": snap.get("url"),
                            "selector": drained.get("selector"),
                            "classification": classify(text),
                            "text": text,
                            "controls": ev.get("controls", []),
                            "dataAttrs": ev.get("dataAttrs", {}),
                            "source": ev.get("source"),
                            "outerHTMLPreviewRedacted": redact(str(ev.get("outerHTMLPreview", ""))),
                        }
                        fh.write(json.dumps(record, ensure_ascii=False) + "\n")
                    fh.write(json.dumps({"type": "page_snapshot", "snapshot": {**snap, "url": redact(str(snap.get("url", "")))}}, ensure_ascii=False) + "\n")
                    fh.flush()
                    time.sleep(max(0.5, args.poll_seconds))
            except KeyboardInterrupt:
                pass
            finally:
                fh.write(json.dumps({"type": "session_end", "observedAt": now_iso(), "url": page.url}, ensure_ascii=False) + "\n")

    print(f"Wrote {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
