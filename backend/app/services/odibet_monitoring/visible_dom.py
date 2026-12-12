"""Shared allowlisted visible-DOM collector used by discovery and worker code.

Only visible promotion candidates, generic chat shape, timestamps, and nearby
visible controls are returned; no HTML, values, storage, or network data.
"""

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
    const stateSnippets = rootText.match(/\b(?:already\s+claimed|claimed|distributed|available|unavailable|not\s+available|expired|expiry|expires(?:\s+in(?:\s+\d+\s*(?:seconds?|minutes?|hours?|days?))?))\b/gi) || [];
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
