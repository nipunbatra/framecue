"""Audio playback through the same player and overlay path as video."""

from pathlib import Path

import pytest

from conftest import add_files, demo_file
from test_google_drive_auth import MEDIA_API, connect_and_browse
from test_remote import add_link

FIXTURES = Path(__file__).parent / "fixtures"
TONE = (FIXTURES / "tone.mp3").read_bytes()
SUB = b"WEBVTT\n\n00:00.000 --> 00:04.000\nAudio caption\n"


@pytest.mark.parametrize("ext,mime,fixture", [
    ("MPEG", "video/mpeg", "mp3"),  # mislabeled MPEG Layer III
    ("mpeg", "audio/mpeg", "mp3"),
    ("mpg", "application/octet-stream", "mp3"),
    ("AAC", "audio/aac", "aac"),
    ("m4a", "audio/mp4", "m4a"),
    ("wav", "audio/wav", "wav"),
    ("flac", "audio/flac", "flac"),
    ("ogg", "audio/ogg", "opus"),
    ("opus", "audio/ogg", "opus"),
    ("custom", "audio/mpeg", "mp3"),
])
def test_audio_decodes_with_overlays(app, ext, mime, fixture):
    add_files(app, ("sample." + ext, mime, (FIXTURES / ("tone." + fixture)).read_bytes()),
              ("sample.vtt", "text/vtt", SUB), ("sample.txt", "text/plain", b"Speaker"))
    app.wait_for_function("video.currentTime > .1 && subsEl.textContent === 'Audio caption'", timeout=5000)
    assert app.text_content("#meta") == "Speaker"
    assert app.text_content("#list .tag.audio") == "♪ " + ext.lower()
    assert app.locator("#audioTitle").is_visible()
    assert app.text_content("#audioTitle") == "sample"
    app.evaluate("video.pause()")
    app.wait_for_function("$('audioState').textContent === 'Paused'")
    app.keyboard.press("p")
    assert not app.locator("#audioTitle").is_visible()


def test_picker_and_mobile_entry(app):
    app.set_viewport_size({"width": 320, "height": 620})
    with app.expect_file_chooser() as picker:
        app.click("#openMedia")
    assert {"audio/*", ".mpeg", ".aac", ".m4a"} <= set(app.get_attribute("#fileInput", "accept").split(","))
    picker.value.set_files(FIXTURES / "tone.m4a")
    app.wait_for_selector("#audioView", timeout=5000)
    assert app.evaluate("document.documentElement.scrollWidth === 320")


def test_directory_selection_and_precedence(app, tmp_path):
    for name in ("one", "two"):
        d = tmp_path / name
        d.mkdir()
        (d / "talk.mpeg").write_bytes(TONE)
        (d / "talk.txt").write_text(name)
    (tmp_path / "two" / "talk.mp4").write_bytes(Path(demo_file("demo-lecture.mp4")).read_bytes())
    app.set_input_files("#dirInput", tmp_path)
    app.wait_for_function("video.currentTime > .1 && metaEl.textContent === 'one'")
    app.keyboard.press("Shift+ArrowRight")
    app.wait_for_function("video.videoWidth > 0 && metaEl.textContent === 'two'")
    assert not app.is_visible("#audioView")
    assert app.locator("#list .item.active").count() == 1


def test_drop_and_replace_active_audio_with_video(app):
    app.evaluate("""async () => {
        const dt = new DataTransfer();
        dt.items.add(new File([await (await fetch('tests/fixtures/tone.mp3')).blob()], 'demo-lecture.mpeg'));
        document.dispatchEvent(new DragEvent('drop', {dataTransfer: dt}));
    }""")
    app.wait_for_selector("#audioView", timeout=5000)
    app.set_input_files("#fileInput", demo_file("demo-lecture.mp4"))
    app.wait_for_function("video.videoWidth > 0 && video.currentTime > .1")
    assert not app.is_visible("#audioView")
    assert app.evaluate("items.length") == 1


@pytest.mark.parametrize("bad", [b"", b"truncated"])
def test_bad_file_can_be_replaced(app, bad):
    add_files(app, ("broken.mpeg", "audio/mpeg", bad))
    app.wait_for_selector("#placeholder.error", timeout=5000)
    assert "broken.mpeg" in app.text_content("#placeholder")
    assert ("empty" if not bad else "codec") in app.text_content("#placeholder")
    add_files(app, ("broken.mp3", "audio/mpeg", TONE))
    app.wait_for_function("video.currentTime > .1", timeout=5000)
    assert not app.is_visible("#placeholder")


@pytest.mark.parametrize("buffer", [True, False])
def test_audio_link(app, buffer):
    url = "https://cdn.example.test/sample.mpeg?signature=example"
    app.route(url, lambda route: route.fulfill(body=TONE, content_type="audio/mpeg",
              headers={"Access-Control-Allow-Origin": "*"}))
    add_link(app, url, buffer)
    app.wait_for_function("video.currentTime > .1 && items[0].audio", timeout=5000)
    assert app.is_visible("#audioView")
    assert app.evaluate("!!curObjUrl") == buffer


def test_drive_audio_with_readonly_browser(app):
    app.route(MEDIA_API, lambda route: route.fulfill(body=TONE, content_type="audio/mpeg",
              headers={"Access-Control-Allow-Origin": "*"}))
    connect_and_browse(app, [{"id": "sound", "name": "sample.mpeg", "mimeType": "audio/mpeg"}])
    app.locator(".drive-entry", has_text="sample.mpeg").click()
    app.wait_for_function("video.currentTime > .1 && items[0].audio", timeout=5000)
    assert app.text_content("#audioTitle") == "sample"
    app.evaluate("clearGoogleAuthorization(false)")
    assert not app.is_visible("#audioView")
    assert app.evaluate("curObjUrl === null")


def test_stale_sidecar_cannot_overwrite_newer_one(app):
    assert app.evaluate("""async () => {
        let release;
        const pending = loadSides({meta:{text:()=>new Promise(r => release = r)}});
        await loadSides({meta:new Blob(['latest'])});
        release('old');
        await pending;
        return metaEl.textContent;
    }""") == "latest"


def test_indexed_cues_match_linear_search_after_seeking(app):
    assert app.evaluate("""async () => {
        const lines = Array.from({length:20000}, (_,i) =>
            i*2+' --> '+(i*2+(i%7===0 ? 5 : 1))+'\\nCue '+i);
        await loadSides({vtt:new Blob([lines.join('\\n\\n')])});
        return cues.length === 20000 && [39999,40001,1,2,5,0,11.5,18000,8.5,10].every(t =>
            cueAt(t) === (cues.find(c => t >= c.start && t <= c.end) || null));
    }""")


def test_directory_drop_drains_batches_and_skips_unreadable_files(app):
    assert app.evaluate("""async () => {
        const file = name => ({isFile:true, name, file(ok, fail){
            if (!name) fail();
            else ok(new File(['tone'], name));
        }});
        const folder = (name, batches) => ({isDirectory:true, name,
            createReader:()=>({readEntries:cb=>cb(batches.shift() || [])})});
        const out = [];
        await localFiles.readEntries([folder('root', [
            Array.from({length:100}, (_,i)=>file(i+'.m4a')),
            [file(''), folder('sub', [[file('more.aac'), file('more.vtt')]])]
        ])], out);
        const {videos} = mediaLibrary.indexFiles(out);
        return [videos.length, videos.some(v=>v.dir==='root/sub' && v.vtt && v.audio)];
    }""") == [101, True]


def test_rapid_switches_keep_rows_and_latest_overlays(app):
    add_files(app, ("alpha.mp3", "audio/mpeg", TONE), ("beta.mp3", "audio/mpeg", TONE),
              ("alpha.txt", "text/plain", b"A"), ("beta.txt", "text/plain", b"B"))
    app.wait_for_selector("#audioView")
    assert app.evaluate("""() => {
        const first = listEl.firstChild;
        for(let i = 0; i < 20; i++) load(i % 2);
        return listEl.firstChild === first;
    }""")
    app.wait_for_function("video.currentTime > .1 && metaEl.textContent === 'B'")
    assert app.text_content("#audioTitle") == "beta"
    assert app.text_content("#list .active .name") == "beta"


def test_audio_recovery_after_mislabeled_video_failure(app):
    add_files(app, ("clip.mpeg", "video/mpeg", b"broken"))
    app.wait_for_selector("#placeholder.error")
    add_files(app, ("clip.mp3", "audio/mpeg", TONE))
    app.wait_for_function("video.currentTime > .1 && items[0].audio", timeout=5000)
    assert app.text_content(".tag.audio") == "♪ mp3"


def test_audio_stays_buffering_until_playback_resumes(app):
    add_files(app, ("tone.mp3", "audio/mpeg", TONE))
    app.wait_for_function("video.currentTime > .1 && !video.paused")
    assert app.evaluate("""() => {
        const events = ['waiting', 'stalled', 'canplay', 'playing'];
        return events.map(type => {
            video.dispatchEvent(new Event(type));
            return document.querySelector('#audioState').textContent;
        });
    }""") == ["Buffering", "Buffering", "Buffering", "Playing"]
