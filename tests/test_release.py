"""Release smoke tests. Use --deployed to check GitHub Pages against this checkout."""

import subprocess
import sys

import pytest

from conftest import REPO, SITE, add_files, demo_file


@pytest.mark.parametrize("filename", ["index.html", "privacy.html", "app.html", "changelog.md", "changelog.html"])
def test_release_matches_checkout(page, http_root, filename):
    response = page.request.get(f"{http_root}/{filename}")
    assert response.status == 200
    assert response.body() == (REPO / filename).read_bytes()


@pytest.mark.parametrize("ext,mime,fixture", [
    ("mpeg", "video/mpeg", "mp3"),
    ("aac", "audio/aac", "aac"),
    ("m4a", "audio/mp4", "m4a"),
])
def test_audio_on_phone(page, http_root, ext, mime, fixture):
    errors = []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    page.set_viewport_size({"width": 360, "height": 700})
    page.goto(f"{http_root}/app.html")
    requests = []
    page.on("request", lambda r: requests.append(r.url) if r.url.startswith("http") else None)
    tone = (REPO / "tests" / "fixtures" / f"tone.{fixture}").read_bytes()
    add_files(page, (f"lecture.{ext}", mime, tone),
              ("lecture.srt", "text/plain", b"1\n00:00:00,000 --> 00:00:05,000\nFirst line\n"),
              ("lecture.json", "application/json", b'{"Topic":"Motion"}'))
    page.wait_for_function("""() => document.querySelector('video').currentTime > .1 &&
        document.querySelector('#subs').textContent === 'First line'""", timeout=8000)
    assert page.inner_text("#audioTitle") == "lecture"
    assert "Motion" in page.inner_text("#meta")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.keyboard.press("p")
    assert not page.is_visible("#audioTitle")
    assert page.is_visible("#subs")
    assert page.locator("#stage").bounding_box() == {"x": 0, "y": 0, "width": 360, "height": 700}
    page.set_viewport_size({"width": 700, "height": 360})
    caption = page.locator("#subs span").bounding_box()
    assert caption["y"] + caption["height"] <= 360 - 56
    page.set_viewport_size({"width": 360, "height": 700})
    page.keyboard.press("p")
    assert page.is_visible("#audioTitle")
    assert not requests, "Local playback should not initiate network requests"
    assert not errors


def test_hosted_demo_streams_and_seeks(page, http_root):
    page.goto(f"{http_root}/app.html")
    page.click("#ytAdd")
    page.fill("#sourceUrl", f"{http_root}/demo/demo-lecture.mp4")
    if http_root != SITE:  # local SimpleHTTPRequestHandler does not support range requests
        page.check("#sourceBuffer")
    page.click("#sourceSubmit")
    page.wait_for_function("document.querySelector('video').currentTime > .1", timeout=20000)
    assert page.evaluate("document.querySelector('video').videoWidth > 0")
    page.evaluate("document.querySelector('video').currentTime = 12")
    page.wait_for_function("""() => {
        const player = document.querySelector('video');
        return !player.seeking && player.currentTime >= 12 && player.readyState >= 2;
    }""", timeout=15000)
    assert not page.is_visible("#audioView")
    assert not page.is_visible("#placeholder")


def test_changelog_is_current(page, http_root):
    subprocess.run([sys.executable, str(REPO / "scripts/changelog.py"), "--check"], check=True)
    page.goto(f"{http_root}/app.html")
    page.click("#menuToggle")
    link = page.locator('#appMenu a[href="changelog.html"]')
    version = link.locator("small").inner_text()
    assert version
    page.set_viewport_size({"width": 320, "height": 640})
    page.goto(f"{http_root}/changelog.html")
    latest = page.locator("section").first
    assert latest.get_attribute("id") == version
    assert latest.locator("time").get_attribute("datetime") == version[1:].replace(".", "-")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    assert page.locator('a[href="changelog.md"]').is_visible()


def test_single_file_copy_links_to_published_docs(page):
    page.goto((REPO / "app.html").as_uri())
    for filename in ("changelog.html", "privacy.html"):
        assert page.locator(f'#appMenu a[href="{SITE}/{filename}"]').count() == 1


def test_touch_presentation_hides_then_recovers_exit(browser, http_root):
    # Exercise a real player and real idle timer, including the published build.
    page = browser.new_page(has_touch=True, viewport={"width": 375, "height": 667})
    try:
        page.goto(f"{http_root}/app.html")
        page.set_input_files("#fileInput", demo_file("demo-lecture.mp4"))
        page.wait_for_function("document.querySelector('video').currentTime > .1")
        page.tap("#menuToggle")
        page.tap("#menuPresent")
        exit_button = page.locator("#exitPresent")
        assert exit_button.is_visible()
        exit_button.wait_for(state="hidden", timeout=6000)
        assert not page.locator("video").evaluate("el => el.paused")
        page.touchscreen.tap(100, 300)
        exit_button.wait_for(state="visible", timeout=2000)
        page.tap("#exitPresent")
        assert page.is_visible("header")
    finally:
        page.close()


def test_homepage_launches_zip_player_on_small_screens(page, http_root):
    page.goto(f"{http_root}/index.html")
    for width in (1024, 700, 640, 390, 360, 320):
        page.set_viewport_size({"width": width, "height": 750})
        assert page.evaluate("""() => document.documentElement.scrollWidth <= innerWidth &&
            [...document.querySelectorAll('header a')].every(link => {
                const box = link.getBoundingClientRect();
                return box.width > 0 && box.left >= 0 && box.right <= innerWidth && box.bottom <= innerHeight;
            })"""), width
    page.locator('header a[href="app.html"]').click()
    assert ".zip" in page.get_attribute("#fileInput", "accept").split(",")
    assert "ZIP" in page.inner_text("#placeholder")
