"""Exercise long paths with real files, including the standalone player."""

import json
from shutil import copyfile

import pytest

from conftest import REPO, demo_file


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


def check_selection(page, picker, root, files):
    # Inspect the browser's File API before FrameCue clears the input. This
    # distinguishes OS/browser read failures from indexing or decoder errors.
    page.evaluate("""picker => document.getElementById(picker).addEventListener('change', e => {
        window.selectedFiles = [...e.target.files];
    }, {once:true, capture:true})""", picker)
    page.set_input_files("#" + picker, root if picker == "dirInput" else list(files))
    expected = {f.suffix: f.stat().st_size for f in files}
    actual = page.evaluate("""async () => Promise.all((window.selectedFiles || []).map(async f => {
        const ext = f.name.slice(f.name.lastIndexOf('.'));
        try { return [ext, f.size, (await f.arrayBuffer()).byteLength]; }
        catch (err) { return [ext, f.size, err.name]; }
    }))""")
    assert sorted(actual) == sorted([ext, size, size] for ext, size in expected.items()), (
        f"Disk path length {len(str(files[0]))}, disk bytes {expected}, browser size and read {actual}")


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
def test_long_paths_play_with_matching_attachments(page, tmp_path, picker, folders, stem):
    root = tmp_path / "Lectures"
    files = write_recording(root.joinpath(*folders), stem)
    assert len(files[0].relative_to(tmp_path).as_posix()) > 260
    page.goto((REPO / "app.html").as_uri())
    check_selection(page, picker, root, files)
    assert_playing(page, stem)
    assert page.locator("#list .item").count() == 1
    assert page.evaluate("currentItem().video.size") == files[0].stat().st_size


@pytest.mark.parametrize("vary", ["folder", "filename"])
def test_shared_prefix_keeps_recordings_and_attachments_separate(app, tmp_path, vary):
    parent = tmp_path / "Recordings.2025"
    for label in ("A", "B"):
        folder = STEM + label if vary == "folder" else "Session"
        stem = STEM + label if vary == "filename" else "Part.02.05"
        write_recording(parent / folder, stem, label)

    app.set_input_files("#dirInput", parent)
    app.wait_for_function("items.length === 2", timeout=5000)
    for label in ("A", "B", "A"):
        selector = ".dir" if vary == "folder" else ".name"
        app.locator("#list .item").filter(has=app.locator(selector, has_text=STEM + label)).click()
        assert_playing(app, STEM + label if vary == "filename" else "Part.02.05", label)


def test_retry_after_empty_long_file_keeps_attachments(app, tmp_path):
    video, captions, metadata = write_recording(tmp_path, STEM)
    video.write_bytes(b"")
    app.set_input_files("#fileInput", [video, captions, metadata])
    app.wait_for_selector("#placeholder.error", timeout=5000)
    assert "empty" in app.inner_text("#placeholder")
    copyfile(demo_file("demo-lecture.mp4"), video)
    app.set_input_files("#fileInput", video)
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


@pytest.mark.parametrize("length", [259, 260, 261])
def test_at_path_length_boundary(app, tmp_path, length):
    stem = "Part.02.05"
    # Count the complete path. The matching .JSON path is one character longer.
    remaining = length - len(str(tmp_path / (stem + ".MP4"))) - 1
    folder = tmp_path / ("a" * remaining)
    files = write_recording(folder, stem)
    assert len(str(files[0])) == length
    check_selection(app, "fileInput", folder, files)
    assert_playing(app, stem)
