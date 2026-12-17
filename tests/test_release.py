"""Release smoke tests. Use --deployed to check GitHub Pages against this checkout."""

import pytest

from conftest import REPO, add_files

SITE = "https://nipunbatra.github.io/framecue"


@pytest.fixture(scope="module")
def site(request, http_root):
    return SITE if request.config.getoption("--deployed") else http_root


@pytest.mark.parametrize("filename", ["index.html", "privacy.html", "app.html"])
def test_release_matches_checkout(page, site, filename):
    response = page.goto(f"{site}/{filename}")
    assert response.status == 200
    assert response.body() == (REPO / filename).read_bytes()


@pytest.mark.parametrize("ext,mime,fixture", [
    ("mpeg", "video/mpeg", "mp3"),
    ("aac", "audio/aac", "aac"),
    ("m4a", "audio/mp4", "m4a"),
])
def test_audio_on_phone(page, site, ext, mime, fixture):
    errors = []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    page.set_viewport_size({"width": 360, "height": 700})
    page.goto(f"{site}/app.html")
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


def test_hosted_demo_streams_and_seeks(page, site):
    page.goto(f"{site}/app.html")
    page.click("#ytAdd")
    page.fill("#sourceUrl", f"{site}/demo/demo-lecture.mp4")
    if site != SITE:  # local SimpleHTTPRequestHandler does not support range requests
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
