"""Exercise a built Pages site over throttled localhost, never the user's desktop."""

import threading
import unittest
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from PySide6.QtGui import QImage
from playwright.sync_api import sync_playwright

from tools.promo.__main__ import release_links


LATEST = "https://api.github.com/repos/s0d3s/Positioner/releases/latest"
RELEASES = "https://github.com/s0d3s/Positioner/releases"
INSTALLER = dict(name="positioner_installer_x64.exe", state="uploaded")
PORTABLE = dict(name="positioner_installer_x64.zip", state="uploaded")
BUILT = dict(tag_name="v1.9", published_at="2026-01-01T00:00:00Z", assets=[INSTALLER])


class Site(SimpleHTTPRequestHandler):
    def __init__(self, *args):
        super().__init__(*args, directory="artifacts/promo/site")

    def log_message(self, *_):
        pass


class NetworkTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not Path("artifacts/promo/site/media/motion.js").is_file():
            raise RuntimeError("Build the promo website before testing playback")
        server = ThreadingHTTPServer(("127.0.0.1", 0), Site)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        cls.addClassCleanup(server.server_close)
        cls.addClassCleanup(server.shutdown)
        cls.url = f"http://127.0.0.1:{server.server_port}/"
        playwright = sync_playwright().start()
        cls.addClassCleanup(playwright.stop)
        cls.browser = playwright.chromium.launch(channel="msedge")
        cls.addClassCleanup(cls.browser.close)

    def page(self, mbps, latency, **options):
        page = self.browser.new_page(**options)
        self.addCleanup(page.close)
        page.route(LATEST, lambda route: route.fulfill(json=BUILT))
        page.set_default_timeout(20000)
        session = page.context.new_cdp_session(page)
        session.send("Network.enable")
        session.send("Network.setCacheDisabled", {"cacheDisabled": True})
        session.send("Network.emulateNetworkConditions", {
            "offline": False, "latency": latency, "downloadThroughput": mbps*125000,
            "uploadThroughput": 125000,
        })
        page.add_init_script("""
            window.timings = [];
            document.addEventListener("click", e => {
              if (e.target.closest("#restore,#replay,#play")) window.clicked = performance.now();
            }, true);
            for (const type of ["playing", "waiting", "ended"]) {
              document.addEventListener(type, event => {
                if (!event.target.closest("#overlay,#primary")) return;
                const now = performance.now();
                const last = timings.at(-1);
                if (type === "playing" && (!last || last.end)) {
                  const run = {start:now, delay:now-window.clicked, maxGap:0, maxWait:0,
                               buffered:event.target.src.startsWith("blob:")};
                  timings.push(run);
                  let previous = now;
                  function frame(time) {
                    if (run.end) return;
                    run.maxGap = Math.max(run.maxGap, time-previous);
                    previous = time;
                    event.target.requestVideoFrameCallback(frame);
                  }
                  event.target.requestVideoFrameCallback(frame);
                } else if (last && !last.end) {
                  if (type === "waiting") last.waiting = now;
                  else if (last.waiting) {
                    last.maxWait = Math.max(last.maxWait, now-last.waiting);
                    delete last.waiting;
                  }
                  if (type === "ended") last.end = now;
                }
              }, true);
            }
        """)
        return page

    def release_page(self, handler, **options):
        page = self.browser.new_page(reduced_motion="reduce", **options)
        self.addCleanup(page.close)
        template = Path("website/index.html").read_text(encoding="utf-8")
        page.route(self.url, lambda route: route.fulfill(
            content_type="text/html; charset=utf-8", body=release_links(template, BUILT)))
        page.route(LATEST, handler)
        return page

    def test_release_refresh_cache_and_late_assets(self):
        requests = []
        latest = dict(tag_name="v1.10", published_at="2026-02-01T00:00:00Z",
                      assets=[dict(INSTALLER, state="open"), PORTABLE])

        def respond(route):
            requests.append(route.request.url)
            route.fulfill(json=latest)

        page = self.release_page(respond, viewport={"width": 320, "height": 568})
        page.goto(self.url)
        page.wait_for_function("document.querySelector('#release').textContent.includes('v1.10')")
        self.assertEqual(page.locator("#installer").get_attribute("href"), f"{RELEASES}/latest")
        self.assertEqual(page.locator("#portable").get_attribute("href"),
                         f"{RELEASES}/download/v1.10/{PORTABLE['name']}")
        self.assertEqual(page.locator("#release").get_attribute("href"), f"{RELEASES}/tag/v1.10")
        self.assertTrue(page.evaluate("document.body.scrollWidth <= innerWidth"))

        page.reload()
        self.assertIn("v1.10", page.locator("#release").inner_text())
        self.assertEqual(requests, [LATEST])
        latest["assets"] = [INSTALLER, PORTABLE]
        page.clock.fast_forward(15*60*1000)
        page.reload()
        page.wait_for_function("document.querySelector('#installer').href.includes('/download/v1.10/')")
        self.assertEqual(requests, [LATEST, LATEST])

    def test_new_build_beats_cached_and_remote_older_release(self):
        older = dict(BUILT, tag_name="v1.8", published_at="2025-12-01T00:00:00Z")
        page = self.release_page(lambda route: route.fulfill(json=older))
        page.route(self.url, lambda route: route.fulfill(content_type="text/html; charset=utf-8",
                                                        body=Path("website/index.html").read_bytes()), times=1)
        page.goto(self.url)
        page.wait_for_function("document.querySelector('#release').textContent.includes('v1.8')")
        with page.expect_response(LATEST) as response:
            page.reload()
        response.value.finished()
        self.assertIn("v1.9", page.locator("#release").inner_text())
        self.assertIn("/download/v1.9/", page.locator("#installer").get_attribute("href"))

    def test_release_failure_keeps_build_downloads(self):
        pending = []
        for failure, handler in (
            ("offline", lambda route: route.abort("internetdisconnected")),
            ("rate limit", lambda route: route.fulfill(status=403)),
            ("invalid", lambda route: route.fulfill(json=dict(BUILT, tag_name="../bad"))),
            ("prerelease", lambda route: route.fulfill(json=dict(BUILT, prerelease=True))),
            ("timeout", pending.append),
        ):
            with self.subTest(failure=failure):
                page = self.release_page(handler)
                with page.expect_console_message(lambda msg: "Release check failed" in msg.text, timeout=8000):
                    page.goto(self.url)
                if pending:
                    pending.pop().abort()
                self.assertIn("v1.9", page.locator("#release").inner_text())
                self.assertIn("/download/v1.9/", page.locator("#installer").get_attribute("href"))
                page.close()

    def test_release_without_storage_or_javascript(self):
        def respond(route):
            route.fulfill(json=dict(BUILT, assets=[INSTALLER, PORTABLE]))

        page = self.release_page(respond, java_script_enabled=False)
        page.goto(self.url)
        self.assertIn("/download/v1.9/", page.locator("#installer").get_attribute("href"))
        self.assertEqual(page.locator("#portable").get_attribute("href"), f"{RELEASES}/latest")

        page = self.release_page(respond)
        page.add_init_script("""Object.defineProperty(window, "localStorage", {
            get() { throw new DOMException("Storage disabled", "SecurityError"); }
        })""")
        page.goto(self.url)
        page.wait_for_function("document.querySelector('#portable').href.includes('/download/v1.9/')")

    def check_playback(self, timing):
        self.assertTrue(timing["buffered"])
        # Chromium can dispatch waiting/playing in the same frame on a fully buffered blob.
        self.assertLess(timing["maxWait"], 1000/60)
        self.assertLess(timing["maxGap"], 100)
        self.assertAlmostEqual(timing["end"] - timing["start"], 1500, delta=75)

    def test_cold_and_warm_restore(self):
        for mbps, latency in ((1, 250), (3, 150), (5, 100), (10, 100)):
            with self.subTest(mbps=mbps):
                page = self.page(mbps, latency)
                requests = []
                page.on("request", lambda r: requests.append(r.url))
                page.goto(self.url)
                page.locator("#restore").click()
                page.wait_for_function("timings[0]?.end")
                page.locator("#replay").click()
                page.wait_for_function("timings[1]?.end")
                timings = page.evaluate("timings")
                self.assertEqual(sum("shuffle-work-" in url for url in requests), 1)
                self.assertFalse(any("/frames/" in url for url in requests))
                base = page.evaluate("""performance.getEntriesByType('resource')
                    .filter(r => !r.name.includes('.mp4') && !r.name.startsWith('blob:'))
                    .reduce((sum,r) => sum+r.transferSize, performance.getEntriesByType('navigation')[0].transferSize)""")
                self.assertLess(base, 1_000_000)
                print(f"{mbps} Mbps, {latency} ms: base {base} B, "
                      f"cold {timings[0]['delay']:.0f} ms, replay {timings[1]['delay']:.0f} ms, "
                      f"max gap {max(t['maxGap'] for t in timings):.0f} ms")
                if mbps >= 5:
                    self.assertLess(timings[0]["delay"], 1500)
                for t in timings:
                    self.check_playback(t)
                if mbps == 10:
                    page.reload()
                    page.locator("#restore").click()
                    page.wait_for_function("timings[0]?.end")
                    self.assertEqual(sum("shuffle-work-" in url for url in requests), 1)
                page.close()

    def test_featured_intro_and_replay(self):
        page = self.page(5, 100)
        page.goto(self.url)
        page.locator("#views").evaluate("""el => {
          window.clicked = performance.now();
          el.scrollIntoView({block:'center', behavior:'instant'});
        }""")
        page.wait_for_function("timings[0]?.end")
        page.wait_for_function("!document.querySelector('#still').hidden")
        page.locator("#play").click()
        page.wait_for_function("timings[1]?.end")
        first, replay = page.evaluate("timings")
        self.assertLess(first["delay"], 1500)
        for t in (first, replay):
            self.check_playback(t)
        self.assertEqual(page.evaluate("""performance.getEntriesByType('resource')
            .filter(r => r.name.includes('closeup-disintegration-')).length"""), 1)
        print(f"Motion Lab: cold {first['delay']:.0f} ms, replay {replay['delay']:.0f} ms, "
              f"max gap {max(first['maxGap'], replay['maxGap']):.0f} ms")

    def test_buffered_comparison_and_lossless_opt_in(self):
        page = self.page(5, 100, reduced_motion="reduce")
        requests = []
        page.on("request", lambda r: requests.append(r.url))
        page.goto(self.url+"#motion")
        self.assertFalse(any(".mp4" in url or "/frames/" in url for url in requests))
        page.locator("#compare").check()
        page.locator("#play").click()
        page.wait_for_function("timings[0]?.end")
        self.check_playback(page.evaluate("timings[0]"))
        self.assertFalse(any("/frames/" in url for url in requests))
        self.assertTrue(page.locator("#reference video").is_visible())
        page.locator("#seek").fill("500")
        page.wait_for_function("""Array.from(document.querySelectorAll('#views video')).every(
            v => Math.abs(v.currentTime/v.duration-0.5)<0.01)""")
        page.locator("#options").click()
        page.locator("#inspect").check()
        page.wait_for_function("document.querySelector('#origin').textContent.includes('Lossless')")
        self.assertTrue(page.locator("#study").is_visible())
        self.assertTrue(any("/frames/" in url for url in requests))

    def test_cancel_and_recover_from_failed_download(self):
        page = self.page(1, 250)
        page.add_init_script("Object.defineProperty(navigator, 'connection', {value:{saveData:true}})")
        page.goto(self.url)
        page.locator("#restore").click()
        page.locator('#desktopLoad [data-action="cancel"]').click()
        self.assertFalse(page.locator("#desktop").is_hidden())
        page.route("**/shuffle-work-*.mp4*", lambda route: route.fulfill(status=503), times=1)
        page.locator("#restore").click()
        page.locator('#desktopLoad [data-action="retry"]').click()
        page.wait_for_function("timings[0]?.end")
        self.assertIn("Work restored", page.locator("#status").inner_text())
        self.assertEqual(page.evaluate("timings.length"), 1)

    def test_slow_download_can_switch_to_lite_without_starting_twice(self):
        page = self.page(1, 250, viewport={"width":375, "height":812})
        page.add_init_script("Object.defineProperty(navigator, 'connection', {value:{saveData:true}})")
        page.goto(self.url)
        page.locator("#demo select").select_option("balanced")
        page.locator("#restore").click()
        page.locator('#desktopLoad [data-action="lite"]').click()
        page.wait_for_function("timings[0]?.end")
        self.assertEqual(page.evaluate("timings.length"), 1)
        self.assertTrue(page.evaluate("""performance.getEntriesByType('resource').some(
            r => r.name.includes('shuffle-work-lite.mp4') && r.encodedBodySize > 0)"""))
        self.assertTrue(page.evaluate("document.body.scrollWidth <= innerWidth"))

    def test_desktop_tone_at_start_of_both_routes(self):
        def tone(stage):
            image = QImage.fromData(stage.screenshot())
            self.assertFalse(image.isNull())
            # Sample clear wallpaper on either side of the initial scattered icons.
            pixels = [image.pixelColor(image.width()*x//100, image.height()*y//100).getRgb()
                      for x in (2, 3, 4, 96, 97, 98) for y in range(4, 96)]
            return [sum(pixel[c] for pixel in pixels)/len(pixels) for c in range(3)]

        for tier in ("lite", "balanced"):
            with self.subTest(tier=tier):
                page = self.page(10, 100, viewport={"width":1366, "height":768})
                page.goto(self.url)
                page.locator("#wallpaper").wait_for()
                page.locator("#demo select").select_option(tier)
                stage = page.locator("#stage")
                before = tone(stage)
                page.locator("#restore").click()
                video = page.locator("#overlay video")
                video.evaluate("""async el => {
                  el.pause();
                  el.currentTime = 0;
                  await new Promise(resolve => el.addEventListener('seeked', resolve, {once:true}));
                }""")
                during = tone(stage)
                self.assertLess(max(abs(a-b) for a, b in zip(before, during)), 1.0)
                page.close()

    def test_playground_fits_and_compare_uses_one_row(self):
        page = self.page(10, 100, reduced_motion="reduce", device_scale_factor=1.5)
        page.goto(self.url+"#motion")
        page.evaluate("document.fonts.ready")
        for width, height in ((1920,1080), (1366,768), (1280,720), (1024,768), (768,1024),
                              (390,844), (375,667), (320,568), (844,390), (568,320)):
            page.set_viewport_size({"width":width, "height":height})
            for compare in (False, True):
                with self.subTest(width=width, height=height, compare=compare):
                    page.locator("#compare").set_checked(compare)
                    page.wait_for_function("on => document.querySelector('#reference').hidden !== on", arg=compare)
                    page.locator("#motion").evaluate("el => el.scrollIntoView({behavior:'instant'})")
                    self.assertEqual(page.evaluate("""() => {
                      const section = document.querySelector('#motion');
                      const elements = [section, ...section.querySelectorAll('figure,button,input,select,output,a')];
                      return elements.filter(el => {
                        const r = el.getBoundingClientRect();
                        return r.width && (r.top < -1 || r.bottom > innerHeight+1 ||
                          r.left < -1 || r.right > innerWidth+1);
                      }).map(el => el.id || el.tagName);
                    }"""), [])
                    screen = page.locator("#screens figure").last.bounding_box()
                    self.assertAlmostEqual(screen["width"]/screen["height"], 16/9, delta=0.01)
                    if compare:
                        reference = page.locator("#reference").bounding_box()
                        self.assertAlmostEqual(screen["y"], reference["y"], delta=1)
                        if width <= 680 or height <= 560:
                            self.assertAlmostEqual(screen["x"], reference["x"], delta=1)
                            page.locator("#split").fill("35")
                            self.assertIn("65%", page.locator("#reference").evaluate("el=>getComputedStyle(el).clipPath"))

    def test_fullscreen_shortcuts_and_frame_stepping(self):
        page = self.page(10, 100, reduced_motion="reduce")
        page.goto(self.url+"#motion")
        page.locator("#demo select").select_option("balanced")
        page.locator("#views").focus()
        page.keyboard.press("f")
        page.wait_for_function("document.activeElement.id === 'views' && !!document.fullscreenElement")
        page.keyboard.press("ArrowRight")
        page.wait_for_function("document.querySelector('#seek').value==='211'")
        page.keyboard.press("ArrowLeft")
        page.wait_for_function("document.querySelector('#seek').value==='200'")
        page.keyboard.press("Space")
        page.wait_for_function("document.querySelector('#play').textContent==='Pause'")
        page.keyboard.press("Space")
        page.keyboard.press("Escape")
        page.locator("#motion.expanded").wait_for(state="detached")


if __name__ == "__main__":
    unittest.main()
