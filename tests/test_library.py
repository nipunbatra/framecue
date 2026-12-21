"""Library and sidecar updates through the player UI."""

import pytest

from conftest import add_files, demo_file


def test_edit_survives_a_slow_metadata_read(app):
    app.set_input_files("#fileInput", demo_file("demo-lecture.mp4"))
    app.evaluate("""() => {
        const item = items[activeIdx];
        item.metaType = 'json';
        item.meta = {text: () => new Promise(done => window.finish = done)};
        window.pending = loadSides(item);
    }""")
    app.click("#metaBuild")
    app.locator(".mb-v").first.fill("Edited")
    app.click("#mbApply")
    app.evaluate("""() => { finish('{"Lecture":"Old"}'); return pending; }""")
    assert "Lecture: Edited" in app.text_content("#meta")


def test_only_changed_files_are_read_and_playback_is_preserved(app):
    app.set_input_files("#fileInput", demo_file("demo-lecture.mp4"))
    app.wait_for_function("video.currentTime > .1")
    url = app.evaluate("video.pause(); video.currentSrc")
    app.evaluate("""() => {
        window.reads = [];
        const read = Blob.prototype.text;
        Blob.prototype.text = function(){ reads.push(this.name); return read.call(this); };
    }""")
    app.set_input_files("#fileInput", [demo_file("demo-lecture.vtt"), demo_file("demo-lecture.json")])
    app.wait_for_function("metaEl.textContent && !document.querySelector('#earlier').disabled")
    app.keyboard.press("z")
    add_files(app, ("demo-lecture.txt", "text/plain", b"Updated"))
    app.wait_for_function("metaEl.textContent === 'Updated'")
    assert "-0.25" in app.text_content("#syncLabel")
    add_files(app, ("demo-lecture.srt", "text/plain", b"1\n0 --> 50\nNew cue"))
    app.wait_for_function("subsEl.textContent === 'New cue'")
    assert "0.00" in app.text_content("#syncLabel")
    assert sorted(app.evaluate("reads")) == sorted([
        "demo-lecture.vtt", "demo-lecture.json", "demo-lecture.txt", "demo-lecture.srt",
    ])
    assert app.evaluate("video.paused && video.currentSrc") == url


def test_slow_captions_do_not_delay_metadata_or_restore_stale_text(app):
    assert app.evaluate("""async () => {
        let finish;
        const pending = loadSides({
            vtt: {text: () => new Promise(done => finish = done)},
            meta: {text: async () => 'First'}, metaType: 'txt'
        });
        await new Promise(done => setTimeout(done, 0));
        const before = metaEl.textContent;
        await loadSides({meta: new Blob(['Latest']), metaType:'txt'});
        finish('0 --> 50\\nStale');
        await pending;
        return [before, metaEl.textContent, document.querySelector('#earlier').disabled];
    }""") == ["First", "Latest", True]


def test_failed_sidecar_can_be_retried_without_losing_other_track(app):
    assert app.evaluate("""async () => {
        let reads = 0, retries = 0;
        const item = {
            vtt: {text: async () => { reads++; return '0 --> 8\\nCaption'; }},
            meta: {text: async () => { if (!retries++) throw Error('unavailable'); return 'Recovered'; }}
        };
        await loadSides(item);
        await loadSides(item);
        return [reads, metaEl.textContent, document.querySelector('#earlier').disabled];
    }""") == [1, "Recovered", False]


def test_edit_updates_only_the_current_library_entry(app):
    app.set_input_files("#fileInput", [demo_file("demo-lecture.mp4"), demo_file("demo-lecture-light.mp4")])
    app.wait_for_function("video.currentTime > .1")
    app.evaluate("window.rowsBefore = [...listEl.children]")
    app.click("#metaBuild")
    app.locator(".mb-v").first.fill("Edited")
    app.click("#mbApply")
    assert app.evaluate("rowsBefore.every((row, i) => row === listEl.children[i])")
    assert "meta·json" in app.text_content("#list .active")
    assert "no meta" in app.text_content("#list .item:not(.active)")


def test_link_drop_cannot_switch_recordings_under_a_dialog(app):
    app.set_input_files("#fileInput", demo_file("demo-lecture.mp4"))
    app.click("#metaBuild")
    app.locator(".mb-v").first.fill("Original")
    app.evaluate("""() => {
        const dt = new DataTransfer();
        dt.setData('text/uri-list', 'https://youtu.be/aircAruvnKk');
        document.dispatchEvent(new DragEvent('drop', {dataTransfer: dt}));
    }""")
    app.click("#mbApply")
    assert app.locator("#list .item").count() == 1
    assert app.text_content("#list .active .name") == "demo-lecture"
    assert "Original" in app.text_content("#meta")


@pytest.mark.parametrize("reopen", [True, False])
def test_late_metadata_import_cannot_replace_a_newer_edit(app, reopen):
    app.click("#metaBuild")
    app.evaluate("""() => {
        File.prototype.text = () => new Promise(done => window.resolveFile = done);
    }""")
    add_input = app.locator("#mbLoadInput")
    add_input.set_input_files({"name": "first.json", "mimeType": "application/json", "buffer": b"{}"})
    app.wait_for_function("typeof resolveFile === 'function'")
    if reopen:
        app.keyboard.press("Escape")
        app.click("#metaBuild")
    app.locator(".mb-v").first.fill("Second")
    app.evaluate("""() => resolveFile('{"Lecture":"First"}')""")
    assert app.locator(".mb-v").first.input_value() == "Second"


def test_concurrent_updates_share_a_pending_read(app):
    assert app.evaluate("""async () => {
        let finish, reads = 0;
        const vtt = {text: () => { reads++; return new Promise(done => finish = done); }};
        const first = loadSides({vtt});
        const second = loadSides({vtt, meta: new Blob(['New'])});
        finish('0 --> 10\\nCaption');
        await Promise.all([first, second]);
        return [reads, metaEl.textContent, cues[0].text];
    }""") == [1, "New", "Caption"]


def test_queued_native_events_do_not_hide_a_new_player_error(app):
    app.set_input_files("#fileInput", demo_file("demo-lecture.mp4"))
    app.wait_for_function("video.currentTime > .1")
    app.evaluate("addYouTube('err00000101')")
    app.wait_for_selector("#placeholder.error", timeout=5000)
    before = app.text_content("#placeholder")
    app.evaluate("""() => {
        for (const type of ['loadedmetadata', 'playing', 'canplay', 'waiting', 'stalled']){
            video.dispatchEvent(new Event(type));
        }
    }""")
    assert app.is_visible("#placeholder.error")
    assert app.text_content("#placeholder") == before
    assert not app.is_visible("#loadStatus")
