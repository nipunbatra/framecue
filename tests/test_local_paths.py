"""Exercise long paths with real files, including the standalone player."""

import json
import sys
from shutil import copyfile

import pytest

from conftest import REPO, SITE, add_files, demo_file, load_modules


# Keep every component within 255 bytes. The combined relative path, not
# pytest's platform-dependent temp directory, should exceed 260 characters.
TITLE = "02.05 - " + "A long lecture title. " * 6 + "17.09.2025"
STEM = "Lecture.02." + "x" * 232
DEEP = tuple(f"Lesson {i:02d}. Recordings" for i in range(16))


def write_recording(folder, stem, label="Example"):
    folder.mkdir(parents=True, exist_ok=True)
    video = folder / f"{stem}.MP4"
    captions = folder / f"{stem}.vtt"
    metadata = folder / f"{stem}.JSON"
    copyfile(demo_file("demo-lecture.mp4"), video)
    captions.write_text(f"WEBVTT\n\n00:00.000 --> 00:35.000\n{label}\n", encoding="utf-8")
    metadata.write_text(json.dumps({"Topic": label}), encoding="utf-8")
    return video, captions, metadata


def pick_from_disk(page, picker, root, files):
    """Verify native file reads independently of FrameCue and identify OS rejections."""
    page.evaluate("""picker => {
        window.selectedFiles = null;
        document.getElementById(picker).addEventListener('change', e => {
            window.selectedFiles = [...e.target.files];
        }, {once:true, capture:true});
    }""", picker)
    page.set_input_files("#" + picker, root if picker == "dirInput" else list(files))
    reads = page.evaluate("""async () => Promise.all(window.selectedFiles.map(async f => {
        try { return [f.name, f.size, (await f.arrayBuffer()).byteLength]; }
        catch (err) { return [f.name, f.size, err.name]; }
    }))""")
    # Windows Chromium can omit a whole subtree, or report 0 bytes and
    # NotFoundError for a nonempty file. Never accept an app timeout as proof.
    paths = {f.name: f for f in files}
    blocked = {f.name for f in files if sys.platform == "win32" and len(str(f)) >= 260}
    if not reads:
        assert picker == "dirInput" and blocked == set(paths)
        return blocked
    assert sorted(r[0] for r in reads) == sorted(paths)
    unavailable = set()
    for name, size, result in reads:
        if name in blocked and (size, result) == (0, "NotFoundError"):
            unavailable.add(name)
        else:
            expected = paths[name].stat().st_size
            assert size == result == expected, (name, size, result, expected)
    return unavailable


def play_or_recover(page, picker, root, files, tmp_path):
    """Always require decoded playback, captions and metadata, even after a failed pick."""
    video, _, metadata = files
    stem = video.stem
    missing = pick_from_disk(page, picker, root, files)
    if not missing:
        assert page.locator("#list .item").count() == 1
    elif video.name in missing:
        error = page.locator("#placeholder.error")
        error.wait_for(timeout=4000)
        assert "shorter folder path" in error.inner_text()
        # Move exactly the same bytes. Very long individual filenames need
        # shortening too, including their matching subtitle and JSON names.
        short = tmp_path / "OK"
        short.mkdir()
        if len(str(short / metadata.name)) >= 260:
            stem = "Lesson.02.05"
        copies = [copyfile(f, short / (stem + f.suffix)) for f in files]
        assert not pick_from_disk(page, picker, short, copies)
        if stem != video.stem:
            page.locator("#list .item", has_text=stem).click()
    else:
        # A .JSON path can cross the boundary one character before .MP4.
        assert missing == {metadata.name}
        page.wait_for_function("video.currentTime > .1 && subsEl.textContent === 'Example'")
        assert "metadata" in page.inner_text("#playNotice")
        assert "shorter folder path" in page.inner_text("#playNotice")
        source = page.evaluate("video.currentSrc")
        page.set_input_files("#fileInput", copyfile(metadata, tmp_path / metadata.name))
        assert page.evaluate("video.currentSrc") == source
    assert_playing(page, stem)
    assert page.evaluate("currentItem().video.size") == video.stat().st_size


def assert_playing(page, stem, label="Example"):
    page.wait_for_function("""label => !video.paused && video.currentTime > .1 &&
        video.videoWidth > 0 && subsEl.textContent === label &&
        metaEl.textContent === 'Topic: ' + label""", arg=label, timeout=8000)
    assert page.text_content("#list .active .name") == stem
    assert not page.is_visible("#placeholder")


@pytest.mark.parametrize("folders,stem", [
    ((TITLE,), TITLE),
    (("Archive.2025", "Session.02"), STEM),
    (("d" * 240,), "Lecture.02.05.17.09.2025"),
    (DEEP, "Lecture 02.05 – भाग 1 [final].v2"),
], ids=["repeated-title", "long-filename", "long-folder", "deep-unicode"])
@pytest.mark.parametrize("picker", ["fileInput", "dirInput"])
def test_long_paths_play_with_matching_attachments(page, tmp_path, picker, folders, stem, http_root):
    root = tmp_path / "Lectures"
    files = write_recording(root.joinpath(*folders), stem)
    assert len(files[0].relative_to(tmp_path).as_posix()) > 260
    page.goto(f"{SITE}/app.html" if http_root == SITE else (REPO / "app.html").as_uri())
    play_or_recover(page, picker, root, files, tmp_path)


def assert_distinct_recordings(app, vary, prefix):
    selector = ".dir" if vary == "folder" else ".name"
    for label in ("A", "B", "A"):
        app.locator("#list .item").filter(has=app.locator(selector, has_text=prefix + label)).click()
        assert_playing(app, prefix + label if vary == "filename" else "Part.02.05", label)


@pytest.mark.parametrize("vary", ["folder", "filename"])
def test_shared_prefix_in_folder_picker(app, tmp_path, vary):
    root = tmp_path / "Series.2025.Archive"
    prefix = STEM
    if sys.platform == "win32":
        # Both copies must be readable for this test, including their JSON files.
        prefix = STEM[:259 - len(str(root / "A" / "Part.02.05.JSON"))]
    for label in ("A", "B"):
        directory = prefix + label if vary == "folder" else "Session"
        stem = prefix + label if vary == "filename" else "Part.02.05"
        write_recording(root / directory, stem, label)
    app.set_input_files("#dirInput", root)
    assert app.locator("#list .item").count() == 2
    assert_distinct_recordings(app, vary, prefix)


@pytest.mark.parametrize("vary", ["folder", "filename"])
def test_shared_prefix_in_dropped_entries(app, vary):
    # Feed real demo bytes through the dropped-folder reader. This checks the
    # full names on every OS independently of native file picker restrictions.
    app.set_input_files("#fileInput", demo_file("demo-lecture.mp4"))
    app.evaluate("""async ([vary, prefix]) => {
        const video = currentItem().video;
        const file = (name, data) => ({isFile:true, name, file:ok => ok(new File([data], name))});
        const folder = (name, entries) => ({isDirectory:true, name,
            createReader:() => ({readEntries:ok => { ok(entries); entries = []; }})});
        const roots = ['A','B'].map(label => {
            const stem = vary === 'filename' ? prefix + label : 'Part.02.05';
            return folder(vary === 'folder' ? prefix + label : 'Session', [
                file(stem + '.mp4', video),
                file(stem + '.vtt', '0 --> 35\\n' + label),
                file(stem + '.json', JSON.stringify({Topic:label}))
            ]);
        });
        const files = [];
        await localFiles.readEntries([folder('Series.2025.Archive', roots)], files);
        addFiles(files);
    }""", [vary, STEM])
    assert app.locator("#list .item").count() == 3  # original demo plus the two copies
    assert_distinct_recordings(app, vary, STEM)


def test_empty_folder_does_not_interrupt_playback(app, tmp_path):
    files = write_recording(tmp_path, "Part.02.05")
    app.set_input_files("#fileInput", list(files))
    assert_playing(app, "Part.02.05")
    source = app.evaluate("video.currentSrc")
    app.evaluate("document.getElementById('dirInput').dispatchEvent(new Event('change'))")
    assert "shorter folder path" in app.inner_text("#playNotice")
    assert_playing(app, "Part.02.05")
    assert app.evaluate("video.currentSrc") == source


def test_unreadable_drop_entries_fall_back_to_native_files(app, tmp_path):
    files = write_recording(tmp_path, "Part.02.05")
    app.set_input_files("#fileInput", list(files))
    assert_playing(app, "Part.02.05")
    app.evaluate("""() => {
        const entry = {isFile:true, file:(_, fail) => fail()};
        const drop = new Event('drop');
        drop.dataTransfer = {
            items:[{webkitGetAsEntry:() => entry}],
            files:[new File(['0 --> 35\\nUpdated'], 'Part.02.05.vtt')]
        };
        document.dispatchEvent(drop);
        drop.dataTransfer.files = [];
    }""")
    app.wait_for_function("subsEl.textContent === 'Updated'", timeout=3000)
    assert app.evaluate("!video.paused && metaEl.textContent === 'Topic: Example'")


def test_retry_after_empty_long_file_keeps_attachments(app):
    name = STEM + ".mp4"
    add_files(app, (name, "video/mp4", b""),
              (STEM + ".vtt", "text/vtt", b"0 --> 35\nExample"),
              (STEM + ".json", "application/json", b'{"Topic":"Example"}'))
    app.wait_for_selector("#placeholder.error", timeout=5000)
    assert "empty" in app.inner_text("#placeholder")
    add_files(app, (name, "video/mp4", (REPO / "demo/demo-lecture.mp4").read_bytes()))
    assert_playing(app, STEM)
    assert app.locator("#list .item").count() == 1


@pytest.mark.parametrize("width,height", [(320, 640), (640, 320), (1024, 720)])
def test_error_for_unbroken_filename_fits_player(app, tmp_path, width, height):
    app.set_viewport_size({"width": width, "height": height})
    video = tmp_path / f"{STEM}.mp4"
    video.touch()
    app.set_input_files("#fileInput", video)
    panel = app.locator("#placeholder.error .placeholder-panel")
    panel.wait_for(timeout=5000)
    assert "shorter folder path" in panel.inner_text()
    assert panel.locator(".error-filename").text_content() == video.name
    assert panel.evaluate("""el => {
        const box = el.getBoundingClientRect(), stage = el.parentElement.getBoundingClientRect();
        return el.scrollWidth <= el.clientWidth + 1 && el.scrollHeight <= el.clientHeight + 1 &&
            box.left >= stage.left - 1 &&
            box.right <= stage.right + 1 && box.top >= stage.top - 1 && box.bottom <= stage.bottom + 1;
    }""")


def test_retry_from_shorter_folder_plays_the_selected_copy(app, tmp_path):
    original = tmp_path / "Series.with.a.long.title"
    video, *_ = write_recording(original, "Lesson.02.05", "Old")
    video.write_bytes(b"")
    app.set_input_files("#dirInput", original)
    app.wait_for_selector("#placeholder.error", timeout=5000)

    short = tmp_path / "02-05"
    write_recording(short, "Lesson.02.05", "New")
    app.set_input_files("#dirInput", short)
    assert app.evaluate("currentItem().dir") == short.name
    assert_playing(app, "Lesson.02.05", "New")


@pytest.mark.parametrize("state", ["playing", "ambiguous", "unrelated"])
def test_folder_retry_never_hijacks_a_good_or_ambiguous_selection(app, tmp_path, state):
    original = tmp_path / "Original"
    video, *_ = write_recording(original, "Lesson.02.05", "Old")
    if state != "playing":
        video.write_bytes(b"")
    app.set_input_files("#dirInput", original)
    if state == "playing":
        assert_playing(app, "Lesson.02.05", "Old")
    else:
        app.wait_for_selector("#placeholder.error", timeout=5000)
    new = tmp_path / "New"
    write_recording(new / "One", "Other" if state == "unrelated" else "Lesson.02.05")
    if state == "ambiguous":
        write_recording(new / "Two", "Lesson.02.05")
    app.set_input_files("#dirInput", new)
    assert app.evaluate("currentItem().dir") == original.name
    assert app.is_visible("#placeholder.error") == (state != "playing")


@pytest.mark.parametrize("length", [258, 259, 260, 261])
def test_at_path_length_boundary(app, tmp_path, length):
    stem = "Part.02.05"
    # Count the complete path. The matching .JSON path is one character longer.
    remaining = length - len(str(tmp_path / (stem + ".MP4"))) - 1
    folder = tmp_path / ("a" * remaining)
    files = write_recording(folder, stem)
    assert len(str(files[0])) == length
    play_or_recover(app, "fileInput", folder, files, tmp_path)


def test_partial_drop_recovers_only_missing_direct_files(app, tmp_path):
    app.set_input_files("#fileInput", list(write_recording(tmp_path, "Part.02.05")))
    assert_playing(app, "Part.02.05")
    app.evaluate("""() => {
        const sub = new File(['0 --> 35\\nUpdated'], 'Part.02.05.vtt');
        const meta = new File(['{"Topic":"Updated"}'], 'Part.02.05.json');
        const event = new Event('drop');
        event.dataTransfer = {
            items:[sub, meta].map((file, i) => ({kind:'file', webkitGetAsEntry:()=>({
                name:file.name, isFile:true, file:(ok, fail)=>i ? fail() : ok(file)
            })})),
            files:[sub, meta]
        };
        document.dispatchEvent(event);
        event.dataTransfer.files = [];
    }""")
    app.wait_for_function("subsEl.textContent === 'Updated'")
    assert app.evaluate("currentItem().meta.name") == "Part.02.05.json"
    assert_playing(app, "Part.02.05", "Updated")


def test_slow_folder_drop_cannot_replace_a_newer_selection(app, tmp_path):
    app.evaluate("""() => {
        const event = new Event('drop');
        const folder = {name:'Archive', isDirectory:true, createReader:()=>({
            readEntries(done){
                if (window.finishDrop) return done([]);
                window.finishDrop = () => done([{
                    name:'Part.02.05.txt', isFile:true,
                    file(ok){ok(new File(['Stale'], 'Part.02.05.txt'))}
                }]);
            }
        })};
        event.dataTransfer = {items:[{webkitGetAsEntry:()=>folder}], files:[]};
        document.dispatchEvent(event);
    }""")
    app.set_input_files("#fileInput", list(write_recording(tmp_path, "Part.02.05")))
    assert_playing(app, "Part.02.05")
    app.evaluate("finishDrop()")
    assert app.evaluate("currentItem().meta.name") == "Part.02.05.JSON"


@pytest.mark.parametrize("placeholder", [True, False])
def test_direct_file_in_mixed_drop_survives_missing_folder_placeholder(page, placeholder):
    load_modules(page, "local-files")
    assert page.evaluate("""placeholder => {
        const folder = {isDirectory:true, name:'Talks'};
        const file = new File(['attached'], 'lesson.txt');
        const drop = localFiles.captureDrop({
            items:[{kind:'string'}, {webkitGetAsEntry:()=>folder},
                   {webkitGetAsEntry:()=>({isFile:true, name:file.name}), getAsFile:()=>null}],
            files:placeholder ? [new File([],folder.name), file] : [file]
        });
        return [drop.entries.length, drop.entries[0] === folder, drop.files[0] === file];
    }""", placeholder) == [1, True, True]


def test_restricted_folder_entries_do_not_flatten_or_block_siblings(page):
    load_modules(page, "local-files")
    assert page.evaluate("""async () => {
        const broken = () => { throw Error('Unavailable'); };
        const file = Object.freeze(new File(['ok'], 'clip.txt', {type:'text/plain', lastModified:42}));
        const out = [];
        await localFiles.readEntries([
            {isFile:true, file:broken}, {isDirectory:true, createReader:broken},
            {isDirectory:true, createReader:()=>({readEntries:broken})},
            {isDirectory:true, name:'Day 1', createReader(){
                const rows = [{isFile:true, name:file.name, file:ok=>ok(file)}];
                return {readEntries:ok=>ok(rows.splice(0))};
            }}
        ], out);
        const [copy] = out;
        return [out.length, copy.webkitRelativePath, copy.type, copy.lastModified, await copy.text()];
    }""") == [1, "Day 1/clip.txt", "text/plain", 42, "ok"]


def test_abort_stops_scheduling_later_folder_batches(page):
    load_modules(page, "local-files")
    error, started, imported = page.evaluate("""async () => {
        const controller = new AbortController(), out = [];
        let started = 0;
        const entries = Array.from({length:1000}, (_, i) => ({
            isFile:true, name:i+'.mp3', file(ok){
                started++;
                queueMicrotask(() => {
                    controller.abort();
                    ok(new File([], this.name));
                });
            }
        }));
        const error = await localFiles.readEntries(entries, out, '', controller.signal).catch(e=>e.name);
        return [error, started, out.length];
    }""")
    assert error == "AbortError" and 0 < started <= 16 and imported == 0
