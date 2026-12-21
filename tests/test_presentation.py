"""Live presentation controls, subtitle timing and malformed sidecars."""

import pytest

from conftest import REPO, add_files, demo_file

TONE = (REPO / "tests/fixtures/tone.mp3").read_bytes()
CAPTION = b"WEBVTT\n\n00:01.000 --> 00:02.000\nExample"


def prepare_pair(app):
    add_files(app, *[file for name in ("a", "b") for file in (
        (name + ".mp3", "audio/mpeg", TONE),
        (name + ".vtt", "text/vtt", CAPTION),
    )])
    app.wait_for_function("video.readyState >= 2 && cues.length === 1")
    app.evaluate("video.pause(); video.currentTime = 1.1")
    app.wait_for_selector("#subs span")


def test_delay_works_while_paused_and_follows_recording(app):
    prepare_pair(app)
    app.keyboard.press("x")
    app.wait_for_selector("#subs span", state="detached")
    assert "+0.25" in app.inner_text("#playNotice")
    assert app.evaluate("video.currentTime") == pytest.approx(1.1, abs=.01)
    app.keyboard.press("Shift+ArrowRight")
    app.wait_for_function("activeIdx === 1 && cues.length")
    assert "+0.25" not in app.text_content("#syncLabel")
    assert not app.is_visible("#playNotice")
    app.keyboard.press("Shift+ArrowLeft")
    app.wait_for_function("activeIdx === 0 && cues.length && video.readyState >= 2")
    assert "+0.25" in app.text_content("#syncLabel")
    app.evaluate("video.pause(); video.currentTime = 1.1")
    app.keyboard.press("0")
    app.wait_for_selector("#subs span")
    assert "0.00" in app.text_content("#syncLabel")


def test_advance_from_menu_and_reset(app):
    prepare_pair(app)
    app.evaluate("video.currentTime = .85")
    app.wait_for_selector("#subs span", state="detached")
    app.click("#menuToggle")
    app.click("#earlier")
    app.wait_for_selector("#subs span")
    assert "-0.25" in app.text_content("#syncLabel")
    app.click("#syncReset")
    app.wait_for_selector("#subs span", state="detached")
    assert not app.is_visible("#syncReset")


def test_sync_bounds_and_no_caption_state(app):
    assert app.is_disabled("#earlier") and app.is_disabled("#later")
    for key in ["j", "k", "l", "z", "x", "0"]:
        app.keyboard.press(key)
    assert not app.is_visible("#playNotice")
    prepare_pair(app)
    for step, button in [(.25, "later"), (-.25, "earlier")]:
        app.evaluate("s => {for(let i=0;i<500;i++) adjustSync(s)}", step)
        assert app.evaluate("items[0].offset") == 60 * (1 if step > 0 else -1)
        assert app.is_disabled("#" + button)


def test_seek_clamps_and_preserves_pause(app):
    app.set_input_files("#fileInput", demo_file("demo-lecture.mp4"))
    app.wait_for_function("video.currentTime > .1")
    app.keyboard.press("k")
    assert app.evaluate("video.paused")
    app.keyboard.press("j")
    assert app.evaluate("video.currentTime") == 0
    app.keyboard.press("l")
    assert app.evaluate("video.currentTime") == pytest.approx(10, abs=.01)
    assert app.evaluate("video.paused")
    app.evaluate("video.currentTime = video.duration - 1")
    app.keyboard.press("l")
    assert app.evaluate("Math.abs(video.currentTime - video.duration)") < .01


def test_youtube_seek_and_pause(app):
    app.evaluate("addYouTube('fakevideo01')")
    app.wait_for_function("ytReady && curTime() > 0")
    app.keyboard.press("k")
    start = app.evaluate("curTime()")
    app.keyboard.press("l")
    assert app.evaluate("curTime()") == pytest.approx(start + 10)
    app.keyboard.press("j")
    assert app.evaluate("curTime()") == pytest.approx(start)


@pytest.mark.parametrize("flag", ["ctrlKey", "metaKey", "altKey", "isComposing"])
def test_modified_shortcuts_do_not_change_player(app, flag):
    prepare_pair(app)
    app.evaluate("""flag => {
        for(const key of ['p','x','l','k','m']){
            document.body.dispatchEvent(new KeyboardEvent('keydown', {key, [flag]:true, bubbles:true}));
        }
    }""", flag)
    assert app.evaluate("!document.body.classList.contains('present') && showMeta && video.paused")
    assert app.evaluate("video.currentTime") == pytest.approx(1.1, abs=.01)
    assert app.is_visible("#subs span")


def test_escape_and_menu_space(app):
    app.focus("#menuToggle")
    app.keyboard.press("Space")
    assert app.is_visible("#appMenu")
    app.keyboard.press("p")
    app.keyboard.press("Escape")
    assert app.is_visible("header") and not app.is_visible("#appMenu")


@pytest.mark.parametrize("width,height", [(375, 667), (700, 360)])
def test_touch_exit(browser, http_root, width, height):
    page = browser.new_page(has_touch=True, viewport={"width":width, "height":height})
    try:
        page.goto(f"{http_root}/app.html")
        prepare_pair(page)
        add_files(page, ("a.txt", "text/plain", b"Topic"))
        page.wait_for_selector("#meta")
        page.tap("#menuToggle")
        page.tap("#menuPresent")
        assert page.is_visible("#exitPresent")
        meta = page.locator("#meta").bounding_box()
        assert meta["x"] >= 56 or meta["y"] >= 40
        page.tap("#exitPresent")
        assert page.is_visible("header")
    finally:
        page.close()


@pytest.mark.parametrize("newline", ["\n", "\r", "\r\n"])
def test_caption_comments_whitespace_and_invalid_ranges(app, newline):
    raw = "\ufeffWEBVTT\n\nNOTE\n1 --> 3\nnot a caption\n \n1..5 --> 2\nbad\n\t\n"
    raw += "00:01,500 --> 00:03,000 align:start\nHello\n\n4 --> 5\n<i></i>"
    assert app.evaluate("text => sidecars.parseVTT(text)", raw.replace("\n", newline)) == [
        {"start": 1.5, "end": 3, "text": "Hello"}]


def test_replacing_subtitles_resets_sync_but_metadata_keeps_it(app):
    prepare_pair(app)
    app.keyboard.press("x")
    add_files(app, ("a.txt", "text/plain", b"Notes"))
    app.wait_for_function("metaEl.textContent === 'Notes'")
    assert "+0.25" in app.text_content("#syncLabel")
    add_files(app, ("a.srt", "text/plain", b"1\n00:00:01,000 --> 00:00:02,000\nNew"))
    app.wait_for_function("subsEl.textContent === 'New'")
    assert "0.00" in app.text_content("#syncLabel")


@pytest.mark.parametrize("width", [320, 375, 430])
def test_touch_menu_stays_inside_window(app, width):
    app.set_viewport_size({"width":width, "height":640})
    prepare_pair(app)
    app.click("#menuToggle")
    app.click("#later")
    box = app.locator("#appMenu").bounding_box()
    assert box["x"] >= 0 and box["x"] + box["width"] <= width
    assert box["y"] >= 0 and box["y"] + box["height"] <= 640


def test_held_p_does_not_toggle_repeatedly(app):
    app.keyboard.down("p")
    app.keyboard.down("p")
    app.keyboard.up("p")
    assert not app.is_visible("header")
    app.keyboard.press("Escape")
    assert app.is_visible("header")


def test_idle_exit_resets_on_activity_and_pause(app):
    app.set_input_files("#fileInput", demo_file("demo-lecture.mp4"))
    app.wait_for_function("video.currentTime > .1")
    app.clock.install()
    app.keyboard.press("p")
    exit_button = app.locator("#exitPresent")
    assert exit_button.is_visible()
    app.clock.fast_forward(1800)
    app.mouse.move(120, 100)
    app.clock.fast_forward(1200)
    assert exit_button.is_visible()
    app.clock.fast_forward(1500)
    assert not exit_button.is_visible()
    app.mouse.move(130, 100)
    assert exit_button.is_visible()
    app.clock.fast_forward(2800)
    assert not exit_button.is_visible()
    app.evaluate("video.pause()")
    exit_button.wait_for(state="visible", timeout=2000)
    app.clock.fast_forward(3000)
    assert exit_button.is_visible()
    app.keyboard.press("Escape")
    assert app.is_visible("header")


def test_youtube_idle_exit_and_source_switch(app):
    app.clock.install()
    app.evaluate("addYouTube('fakevideo01')")
    app.wait_for_function("ytReady && curTime() > 0")
    app.keyboard.press("p")
    app.clock.fast_forward(2800)
    assert not app.is_visible("#exitPresent")
    app.keyboard.press("k")
    assert app.is_visible("#exitPresent")
    app.keyboard.press("k")
    app.clock.fast_forward(1500)
    add_files(app, ("a.mp3", "audio/mpeg", TONE))
    app.keyboard.press("Shift+ArrowLeft")
    app.wait_for_function("!isYt() && video.readyState >= 2")
    app.evaluate("video.pause()")
    app.clock.fast_forward(3000)
    assert app.is_visible("#exitPresent")
    app.keyboard.press("Escape")
    assert app.is_visible("header")


def test_keyboard_focus_keeps_exit_available(app):
    app.clock.install()
    app.evaluate("addYouTube('fakevideo01')")
    app.wait_for_function("ytReady && curTime() > 0")
    app.keyboard.press("p")
    app.clock.fast_forward(3000)
    assert not app.is_visible("#exitPresent")
    app.keyboard.press("Tab")
    app.focus("#exitPresent")
    app.clock.fast_forward(3000)
    assert app.is_visible("#exitPresent")
    app.keyboard.press("Enter")
    assert app.is_visible("header")


@pytest.mark.parametrize("width", [320, 390, 700, 1280])
def test_saved_clock_fits_after_resize_and_hour_rollover(app, width):
    app.evaluate("""localStorage.setItem('vso-settings-v1', JSON.stringify({
        uiScale: 2.5, adaptiveScale: false, pos: {clock:{l:97,t:96}}
    }))""")
    app.reload()
    app.evaluate("addYouTube('fakevideo01')")
    app.wait_for_function("ytReady && curTime() > 0")
    app.evaluate("ytPlayer.pauseVideo(); ytPlayer._dur=368000; ytPlayer.seekTo(406)")
    app.set_viewport_size({"width": width, "height": 460})
    for key, seconds in [("p", 406), ("Escape", 36012)]:
        app.keyboard.press(key)
        app.evaluate("t => ytPlayer.seekTo(t)", seconds)
        app.wait_for_function("""t => {
            const r = clockEl.getBoundingClientRect(), stage = stageDiv.getBoundingClientRect();
            return clockEl.textContent === sidecars.fmtTime(t) + ' / 102:13:20' &&
                r.left >= stage.left - 1 && r.right <= stage.right + 1 &&
                r.top >= stage.top - 1 && r.bottom <= stage.bottom + 1;
        }""", arg=seconds, timeout=3000)
        assert app.locator("#clock").evaluate("""clock => {
            const text = document.createRange();
            text.selectNodeContents(clock);
            return new Set([...text.getClientRects()].map(r => Math.round(r.top))).size === 1 &&
                clock.scrollWidth <= clock.clientWidth + 1;
        }""")
    assert app.evaluate("overlayPos.clock") == {"l": 97, "t": 96}


def test_clock_padding_changes_without_text_resize(app):
    app.set_viewport_size({"width": 740, "height": 360})
    app.evaluate("""() => {
        uiScale = 2.5;
        adaptiveScale = false;
        overlayPos.clock = {l:96, t:90};
        applyScale();
        applyAllPos();
        addYouTube('fakevideo01');
    }""")
    app.keyboard.press("p")
    app.wait_for_function("ytReady && clockEl.textContent.includes('18:40')")
    app.evaluate("ytPlayer.pauseVideo()")
    for width in (740, 1024, 768):
        app.set_viewport_size({"width": width, "height": 360})
        box = app.locator("#clock").bounding_box()
        assert box["x"] + box["width"] <= width + .5
        assert box["y"] + box["height"] <= 360.5


@pytest.mark.parametrize("paused", [False, True], ids=["empty", "paused"])
def test_idle_player_does_not_schedule_animation_frames(app, paused):
    if paused:
        prepare_pair(app)
    frames = app.evaluate("""async () => {
        const raf = window.requestAnimationFrame;
        let scheduled = 0;
        window.requestAnimationFrame = callback => { scheduled++; return raf(callback); };
        await new Promise(resolve => setTimeout(resolve, 200));
        return scheduled;
    }""")
    assert frames <= 1


def test_paused_overlays_catch_up_after_hidden_seek(app):
    prepare_pair(app)
    app.keyboard.press("s")
    app.keyboard.press("t")
    assert app.text_content("#subs") == ""
    app.evaluate("video.currentTime = .25")
    app.wait_for_function("!video.seeking")
    app.keyboard.press("t")
    assert app.text_content("#elapsed") == "0:00"
    app.evaluate("video.currentTime = 1.25")
    app.wait_for_function("!video.seeking")
    app.keyboard.press("s")
    assert app.text_content("#subs") == "Example"
    assert app.text_content("#elapsed") == "0:01"
