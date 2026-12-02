"""Record the demo walkthrough (DEMO_URL: the live demo, or a local copy of site/) as screencast frames, one folder per scene.

Usage: python3 capture.py durations.json
durations.json: {"s1": 9.5, ...} seconds each scene should last (narration + pause).
Frames: frames/<scene>/NNNNN.jpg with times in frames/<scene>/times.json.
"""
import base64, json, sys, time
from pathlib import Path
from playwright.sync_api import sync_playwright

import os
BASE = os.environ.get("DEMO_URL", "https://barinov-web.github.io/account-health-radar/")
OUT = Path("frames")
DUR = json.load(open(sys.argv[1]))
W, H, SCALE = 1280, 720, 1.5  # 1920x1080 output

CURSOR_JS = """
(() => {
  if (document.getElementById('fake-cursor')) return;
  const c = document.createElement('div');
  c.id = 'fake-cursor';
  c.innerHTML = '<svg width="22" height="22" viewBox="0 0 24 24"><path d="M4 2l16 9-7 2-3 7z" fill="#17161f" stroke="#fff" stroke-width="1.6" stroke-linejoin="round"/></svg>';
  Object.assign(c.style, {position:'fixed', left:'640px', top:'420px', zIndex:99999, pointerEvents:'none',
    transition:'left .9s cubic-bezier(.4,0,.2,1), top .9s cubic-bezier(.4,0,.2,1)', filter:'drop-shadow(0 1px 2px rgba(0,0,0,.3))'});
  document.body.appendChild(c);
  const ring = document.createElement('div'); ring.id = 'fake-ring';
  Object.assign(ring.style, {position:'fixed', width:'34px', height:'34px', marginLeft:'-15px', marginTop:'-15px', borderRadius:'50%',
    border:'3px solid #4b3a9c', opacity:0, zIndex:99998, pointerEvents:'none', transition:'opacity .25s, transform .4s', transform:'scale(.4)'});
  document.body.appendChild(ring);
  window.__cursorAt = (x, y) => { c.style.left = x + 'px'; c.style.top = y + 'px'; };
  window.__pulse = (x, y) => { ring.style.left = x + 'px'; ring.style.top = y + 'px'; ring.style.opacity = 1; ring.style.transform = 'scale(1)';
    setTimeout(() => { ring.style.opacity = 0; ring.style.transform = 'scale(.4)'; }, 450); };
  window.__scrollTo = (y, ms) => new Promise((res) => {
    const y0 = window.scrollY, t0 = performance.now();
    const step = (t) => { const k = Math.min(1, (t - t0) / ms), e = k < .5 ? 2*k*k : 1 - Math.pow(-2*k + 2, 2) / 2;
      window.scrollTo(0, y0 + (y - y0) * e); if (k < 1) requestAnimationFrame(step); else res(); };
    requestAnimationFrame(step); });
  window.__scrollEl = (el, y, ms) => new Promise((res) => {
    const y0 = el.scrollTop, t0 = performance.now();
    const step = (t) => { const k = Math.min(1, (t - t0) / ms), e = k < .5 ? 2*k*k : 1 - Math.pow(-2*k + 2, 2) / 2;
      el.scrollTop = y0 + (y - y0) * e; if (k < 1) requestAnimationFrame(step); else res(); };
    requestAnimationFrame(step); });
})();
"""


class Recorder:
    def __init__(self, page):
        self.page = page
        self.cdp = page.context.new_cdp_session(page)
        self.cdp.on("Page.screencastFrame", self._frame)
        self.dir = None
        self.times = []

    def _frame(self, ev):
        self.cdp.send("Page.screencastFrameAck", {"sessionId": ev["sessionId"]})
        if self.dir is None:
            return
        n = len(self.times)
        (self.dir / f"{n:05d}.jpg").write_bytes(base64.b64decode(ev["data"]))
        self.times.append(time.monotonic())

    def start(self, scene):
        self.dir = OUT / scene
        self.dir.mkdir(parents=True, exist_ok=True)
        for p in self.dir.glob("*"):
            p.unlink()
        self.times = []
        self.t0 = time.monotonic()
        self.cdp.send("Page.startScreencast", {"format": "jpeg", "quality": 92,
                                               "maxWidth": int(W * SCALE), "maxHeight": int(H * SCALE)})
        # nudge a repaint so the first frame arrives at once
        self.page.evaluate("document.body.style.outline='0px solid transparent'")

    def stop(self, scene):
        t1 = time.monotonic()
        self.cdp.send("Page.stopScreencast")
        json.dump({"t0": self.t0, "t1": t1, "times": self.times}, open(self.dir / "times.json", "w"))
        self.dir = None


def wait_until(rec, scene_t0, seconds):
    """Keep the page alive (small repaints) until the scene has lasted `seconds`."""
    page = rec.page
    while time.monotonic() - scene_t0 < seconds:
        page.evaluate("document.body.style.outlineWidth = (Math.random() < .5 ? '0px' : '0.01px')")
        page.wait_for_timeout(40)


def cursor_to(page, el_or_xy, then_click=False, settle=950):
    if isinstance(el_or_xy, tuple):
        x, y = el_or_xy
    else:
        b = el_or_xy.bounding_box()
        x, y = b["x"] + min(b["width"] / 2, 60), b["y"] + b["height"] / 2
    page.evaluate(f"__cursorAt({x}, {y})")
    page.wait_for_timeout(settle)
    if then_click:
        page.evaluate(f"__pulse({x}, {y})")
        page.mouse.click(x, y)
    return x, y


def goto(page, hash_):
    page.goto(BASE + hash_)
    page.wait_for_load_state("networkidle")
    page.wait_for_timeout(500)
    page.evaluate(CURSOR_JS)


def card_page(page, html):
    page.set_content(html)
    page.wait_for_timeout(400)


def run(only=None):
    cards = Path("cards")
    with sync_playwright() as pw:
        b = pw.chromium.launch(args=["--hide-scrollbars"])
        ctx = b.new_context(viewport={"width": W, "height": H}, device_scale_factor=SCALE)
        page = ctx.new_page()
        rec = Recorder(page)

        def scene(name, setup, act):
            if only and name not in only:
                return
            setup()
            rec.start(name)
            act()
            wait_until(rec, rec.t0, DUR[name])
            rec.stop(name)
            print(name, "frames", len(json.load(open(OUT / name / "times.json"))["times"]), flush=True)

        def at(sid, word):
            """Seconds from scene start to where `word` is spoken (narration starts 0.35 s after the cut)."""
            al = json.load(open(f"{sid}.align.json"))
            text = "".join(al["characters"])
            return al["character_start_times_seconds"][text.index(word)] + 0.35

        def wait_scene(t):
            while time.monotonic() - rec.t0 < t:
                page.wait_for_timeout(30)

        def scroll_to(loc, above=110, ms=1500):
            """Smooth scroll so the element sits `above` px under the top of the window (below the sticky bar)."""
            y = page.evaluate("(el) => el.getBoundingClientRect().top + window.scrollY", loc.element_handle())
            page.evaluate(f"__scrollTo({max(y - above, 0)}, {ms})")
            page.wait_for_timeout(ms + 100)

        def mark(loc, color="#fbf1dc"):
            page.evaluate(f"(el) => {{ el.style.transition = 'background .6s, box-shadow .6s'; el.style.background = '{color}'; "
                          f"el.style.boxShadow = '0 0 0 5px {color}'; el.style.borderRadius = '4px'; }}", loc.element_handle())

        # s1: title card, in full from the first frame (GitHub uses it as the preview image)
        scene("s1", lambda: (card_page(page, (cards / "title.html").read_text()),
                             page.evaluate("document.body.classList.add('go')"), page.wait_for_timeout(1500)),
              lambda: None)

        # s2: the accounts page; the problem
        def s2():
            page.wait_for_timeout(1500)
            cursor_to(page, page.locator(".kpi").first)
            wait_scene(at("s2", "five tools"))
            cursor_to(page, page.locator("table thead th").nth(3))
        scene("s2", lambda: goto(page, "#/"), s2)

        # s3: health score column, the 87 At-risk tile, reasons and playbook of the first row
        def s3():
            page.evaluate("__scrollTo(170, 1400)"); page.wait_for_timeout(1500)
            row = page.locator("tbody tr").first
            cursor_to(page, row.locator("td").nth(1), settle=700)
            wait_scene(at("s3", "eighty-seven") - 1.1)
            cursor_to(page, page.locator(".kpi").nth(1), settle=700)
            wait_scene(at("s3", "reasons") - 0.8)
            cursor_to(page, row.locator(".chip").first, settle=600)
            wait_scene(at("s3", "playbook") - 0.8)
            cursor_to(page, row.locator("td").nth(6), settle=600)
        scene("s3", lambda: None, s3)

        # s4: open the first account, then its reasons, each pointed at when the narration names it
        def s4():
            row = page.locator("tbody tr").first
            cursor_to(page, row.locator("td").first, then_click=True, settle=1000)
            page.wait_for_load_state("networkidle"); page.wait_for_timeout(500)
            page.evaluate(CURSOR_JS)
            page.evaluate("__cursorAt(300, 420)")
            wait_scene(at("s4", "Every point") - 0.4)
            why = page.locator(".card").filter(has=page.locator("h2", has_text="Why this score")).first
            scroll_to(why, above=80, ms=1300)
            reasons = why.locator(".reason")
            for k, word in enumerate(["nobody logs in", "a payroll run", "paid modules"]):
                wait_scene(at("s4", word) - 0.5)
                cursor_to(page, reasons.nth(k).locator(".pts"), settle=500)
        scene("s4", lambda: goto(page, "#/"), s4)

        # s5: the pre-call brief, the quote it found, and the checks in code
        def s5():
            brief = page.locator(".card").filter(has=page.locator("h2", has_text="Pre-call brief")).first
            scroll_to(brief, above=80, ms=1300)
            cursor_to(page, brief.locator(".headline"), settle=600)
            wait_scene(at("s5", "Here it found") - 0.6)
            q = brief.locator(".quote").first
            scroll_to(q, above=150, ms=1200)
            mark(q.locator(".pl"))
            cursor_to(page, q.locator(".pl"), settle=600)
            wait_scene(at("s5", "Then code checks") - 0.45)  # stay on the quote until "accounting office." ends
            line = brief.locator(".checkline")
            scroll_to(line, above=430, ms=550)
            mark(line)
            cursor_to(page, line.locator(".ck").nth(0), settle=0)  # rests on it during "every number"
            wait_scene(at("s5", "every quote"))
            cursor_to(page, line.locator(".ck").nth(1), settle=200)
        scene("s5", lambda: None, s5)

        # s6: HubSpot properties and the Slack alert in the right column
        hub = page.locator(".card").filter(has=page.locator("h2", has_text="HubSpot company properties")).first

        def s6():
            cursor_to(page, hub.locator("tr").first, settle=300)
            wait_scene(at("s6", "an alert in Slack") - 1.4)
            alert = page.locator(".slack").first
            scroll_to(alert, above=140, ms=900)
            cursor_to(page, alert.locator(".sf div").first, settle=300)
            wait_scene(at("s6", "never writes") - 1.0)
            mark(alert.locator(".sc"))
            cursor_to(page, alert.locator(".sc"), settle=300)
        scene("s6", lambda: scroll_to(hub, above=80, ms=900), s6)

        # s7: the weekly digest, with the line that it never ranks people
        def s7():
            page.wait_for_timeout(800)
            cursor_to(page, page.locator(".kpi").nth(1), settle=700)
            wait_scene(at("s7", "never ranks") - 0.6)
            sub = page.locator(".head p").first
            mark(sub)
            cursor_to(page, sub, settle=500)
        scene("s7", lambda: goto(page, "#/digest"), s7)

        # s8: "Seen in advance?": the list, then one client that left
        def s8():
            page.wait_for_timeout(600)
            cursor_to(page, page.locator("h1").first, settle=600)
            wait_scene(at("s8", "This client") - 0.5)
            goto(page, "#/case/A0624")
            page.evaluate("__cursorAt(500, 300)")
            wait_scene(at("s8", "The radar flagged") - 0.2)
            box = page.locator(".case-truth")
            hit = box.locator("b").nth(1)
            mark(hit)
            cursor_to(page, hit, settle=600)
            wait_scene(at("s8", "suggested the playbook") - 0.2)
            cursor_to(page, box, settle=500)
        scene("s8", lambda: goto(page, "#/cases"), s8)

        # s9: the comparison table: the radar's row and the common rule's row
        def s9():
            page.wait_for_timeout(400)
            tbl = page.locator(".card").filter(has=page.locator("h2", has_text="All methods")).first
            scroll_to(tbl, above=80, ms=1600)
            rows = tbl.locator("tbody tr")
            radar, simple = rows.first, rows.filter(has_text="Simple rule").first
            wait_scene(at("s9", "eighty percent") - 0.8)
            mark(radar, "#e2dcf7")
            cursor_to(page, radar.locator("td").nth(4), settle=600)
            wait_scene(at("s9", "A common rule") - 0.2)
            mark(simple)
            cursor_to(page, simple.locator("td").nth(4), settle=600)
        scene("s9", lambda: goto(page, "#/quality"), s9)

        # s10: end card
        scene("s10", lambda: card_page(page, (cards / "end.html").read_text()),
              lambda: page.evaluate("document.body.classList.add('go')"))
        b.close()


if __name__ == "__main__":
    run(set(sys.argv[2:]) or None)
