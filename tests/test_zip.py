"""Real ZIPs through the file picker, drop handler, decoder and overlay UI."""

import io
import json
import struct
import zipfile
from pathlib import Path

import pytest

from conftest import REPO, SITE, add_files, demo_file, load_modules


VIDEO = Path(demo_file("demo-lecture.mp4")).read_bytes()
TONE = (REPO / "tests/fixtures/tone.mp3").read_bytes()
TITLE = "02.05. " + "Long lecture title. " * 8 + "भाग"
STORE, DEFLATE = zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED


def recording(stem, label="Example", audio=False):
    return {
        stem + (".mp3" if audio else ".MP4"): TONE if audio else VIDEO,
        stem + ".srt": f"1\n00:00:00,000 --> 00:00:35,000\n{label}\n",
        stem + ".JSON": json.dumps({"Topic": label}),
    }


def archive(contents, method=DEFLATE, comment=b""):
    raw = io.BytesIO()
    with zipfile.ZipFile(raw, "w", compression=method) as z:
        for name, data in contents.items():
            z.writestr(name, data)
        z.comment = comment
    return raw.getvalue()


def pick_zip(page, payload, name="course.zip"):
    add_files(page, (name, "application/zip", payload))


def assert_playing(page, label="Example", *, audio=False, timeout=8000):
    page.wait_for_function("""([label, audio]) => !video.paused && video.currentTime > .05 &&
        (audio ? !video.videoWidth : video.videoWidth > 0) && subsEl.textContent === label &&
        metaEl.textContent === 'Topic: ' + label""", arg=[label, audio], timeout=timeout)
    assert not page.is_visible("#placeholder")
    assert page.is_visible("#audioView") == audio


@pytest.mark.parametrize("method", [STORE, DEFLATE], ids=["stored", "deflated"])
@pytest.mark.parametrize("offline", [True, False], ids=["standalone", "web"])
def test_long_paths_and_seeking(page, http_root, tmp_path, method, offline):
    # In deployed mode exercise the actual single-file download too.
    if not offline:
        page.goto(f"{http_root}/app.html")
    else:
        path = REPO / "app.html"
        if http_root == SITE:
            page.goto(f"{http_root}/app.html")
            page.click("#menuToggle")
            with page.expect_download() as result:
                page.click("#downloadHtml")
            path = tmp_path / "framecue.html"
            result.value.save_as(path)
            assert path.read_text(encoding="utf-8") == (REPO / "app.html").read_text(encoding="utf-8")
        page.goto(path.as_uri())
    requests, errors = [], []
    page.on("request", lambda r: requests.append(r.url) if r.url.startswith("http") else None)
    page.on("pageerror", lambda e: errors.append(str(e)))
    assert ".zip" in page.get_attribute("#fileInput", "accept").split(",")
    path = tmp_path / "test.ZIP"
    contents = {"__MACOSX/._ignore.mp4": b"junk", "empty/": b"", "info.pdf": b"ignored"}
    for label in ("A", "B"):
        stem = f"Course recordings/{TITLE}/{label}/{TITLE}"
        assert len(stem) > 350
        contents.update(recording(stem, label))
    path.write_bytes(archive(contents, method, b"Lecture archive"))
    with page.expect_file_chooser() as chooser:
        page.click("#openMedia")
    chooser.value.set_files(path)
    assert_playing(page, "A")
    assert page.locator("#list .item").count() == 2
    for label, index in (("B", 1), ("A", 0)):
        page.locator("#list .item").nth(index).click()
        assert_playing(page, label)
        assert page.inner_text("#list .active .name") == TITLE
        page.evaluate("video.currentTime = 12.5")
        page.wait_for_function("video.currentTime >= 12 && !video.seeking && video.readyState >= 2")
        assert_playing(page, label)
    assert not requests and not errors


def test_drop_zip_and_play_audio(app):
    data = archive(recording("Lecture", audio=True))
    app.evaluate("""bytes => {
        const transfer = new DataTransfer();
        transfer.items.add(new File([new Uint8Array(bytes)], 'audio.zip'));
        document.dispatchEvent(new DragEvent('drop', {dataTransfer:transfer}));
    }""", list(data))
    assert_playing(app, audio=True)
    assert app.inner_text("#audioTitle") == "Lecture"


def test_zip64_directory_and_entry_offsets(app, monkeypatch):
    # Force genuine ZIP64 structures without a multi-gigabyte fixture.
    monkeypatch.setattr(zipfile, "ZIP64_LIMIT", 1)
    payload = archive(recording("Part.02.05"))
    assert b"PK\x06\x06" in payload and b"PK\x06\x07" in payload
    pick_zip(app, payload)
    assert_playing(app)


def test_streamed_zip_with_data_descriptor(app):
    class Pipe(io.BytesIO):
        def seek(self, *args):
            raise io.UnsupportedOperation()

    pipe = Pipe()
    with zipfile.ZipFile(pipe, "w", compression=DEFLATE) as z:
        for name, data in recording("lesson").items():
            z.writestr(name, data)
    assert b"PK\x07\x08" in pipe.getvalue()
    pick_zip(app, pipe.getvalue())
    assert_playing(app)


def test_combined_zip_and_file_selection_keeps_matches_separate(app):
    add_files(app, ("one.zip", "application/zip", archive(recording("clip", "A"))),
              ("two.zip", "application/zip", archive(recording("clip", "B"))),
              ("clip.mp4", "video/mp4", VIDEO))
    app.wait_for_function("items.length === 3")
    assert app.evaluate("!items.find(i => !i.dir).meta")
    for name, label in (("two.zip", "B"), ("one.zip", "A")):
        app.locator("#list .item", has_text=name).click()
        assert_playing(app, label)


def test_adding_zip_preserves_active_playback_and_ignores_stray_attachments(app):
    app.set_input_files("#fileInput", demo_file("demo-lecture.mp4"))
    app.wait_for_function("video.currentTime>.1")
    url = app.evaluate("video.currentSrc")
    pick_zip(app, archive({**recording("other"), "demo-lecture.txt": "unrelated"}))
    app.wait_for_function("items.length === 2")
    assert app.evaluate("!video.paused && !currentItem().meta && video.currentSrc") == url
    app.locator("#list .item", has_text="other").click()
    assert_playing(app)


def test_bad_archive_preserves_playback_and_retry(app):
    pick_zip(app, archive(recording("Part")))
    assert_playing(app)
    url = app.evaluate("video.currentSrc")
    pick_zip(app, b"incomplete")
    app.wait_for_function("document.querySelector('#playNotice').textContent.includes('Could not open ZIP')")
    assert app.evaluate("video.currentSrc") == url
    assert_playing(app)
    pick_zip(app, archive(recording("Part", "Updated")))
    assert_playing(app, "Updated")
    assert app.locator("#list .item").count() == 1


def test_late_index_cannot_override_newer_file_selection(app):
    app.evaluate("""() => {
        const entries = zipFiles.entries;
        zipFiles.entries = zip => new Promise(resolve => {
            window.finishIndex = () => resolve(entries(zip));
        });
    }""")
    pick_zip(app, archive(recording("Old")))
    app.set_input_files("#fileInput", demo_file("demo-lecture.mp4"))
    app.evaluate("finishIndex()")
    app.wait_for_function("video.currentTime > .1")
    assert app.evaluate("items.map(i => i.name)") == ["demo-lecture"]


def test_lazy_reads_and_cancel_when_switching(app):
    app.evaluate("""() => {
        const entries = zipFiles.entries;
        window.opened = [];
        window.pending = [];
        zipFiles.entries = async (...args) => {
            const files = await entries(...args);
            for (const file of files) {
                const open = file.openZip;
                file.openZip = options => {
                    opened.push(file.name);
                    if (!file.name.startsWith('A.')) return open(options);
                    return new Promise(resolve => pending.push({signal:options.signal, resolve}));
                };
            }
            return files;
        };
    }""")
    pick_zip(app, archive({**recording("A", "A"), **recording("B", "B")}))
    app.wait_for_function("pending.length === 3 && mediaDownload.busy")
    assert sorted(app.evaluate("opened")) == ["A.JSON", "A.MP4", "A.srt"]
    app.locator("#list .item .name", has_text="B").click()
    assert_playing(app, "B")
    assert app.evaluate("pending.every(read => read.signal.aborted) && !mediaDownload.busy")
    url = app.evaluate("video.currentSrc")
    app.evaluate("pending.forEach(read => read.resolve(new Blob(['broken'])))")
    assert_playing(app, "B")
    assert app.evaluate("video.currentSrc") == url


def write_large_zip(path, method, mib):
    """Pad a real seekable recording with a valid MP4 free-space box."""
    block = bytes(1024**2)
    level = 1 if method == DEFLATE else None
    with zipfile.ZipFile(path, "w", compression=method, compresslevel=level) as z:
        with z.open("clip.mp4", "w") as entry:
            entry.write(VIDEO)
            entry.write(struct.pack(">I4s", mib * len(block) + 8, b"free"))
            for _ in range(mib):
                entry.write(block)


def test_large_stored_video_uses_slice_without_reading_whole_member(app, tmp_path):
    path = tmp_path / "stored.zip"
    write_large_zip(path, STORE, 260)
    app.evaluate("""() => {
        const read = Blob.prototype.arrayBuffer;
        window.readBytes = 0;
        Blob.prototype.arrayBuffer = function(){
            readBytes += this.size;
            if (this.size > 100000) throw Error('Unexpected full read');
            return read.call(this);
        };
    }""")
    app.set_input_files("#fileInput", path)
    app.wait_for_function("video.videoWidth > 0 && video.currentTime > .1")
    assert app.evaluate("currentItem().video.size") > 256*1024**2
    assert app.evaluate("readBytes") < 100000
    app.evaluate("video.currentTime=14")
    app.wait_for_function("video.currentTime>=14 && !video.seeking && video.readyState>=2")


def test_deflate_over_preview_limit_and_progress(app, tmp_path):
    path = tmp_path / "large.zip"
    write_large_zip(path, DEFLATE, 257)
    app.evaluate("""() => {
        window.updates = [];
        const render = setLoadStatus;
        setLoadStatus = (msg, progress, kind) => {
            if (msg?.includes('ZIP') && progress > 0) updates.push(progress);
            render(msg, progress, kind);
        };
    }""")
    app.set_input_files("#fileInput", path)
    app.wait_for_function("video.videoWidth > 0 && video.currentTime > .1", timeout=45000)
    assert app.evaluate("currentItem().video.size > 256*1024**2 && updates.length > 0")
    assert not app.is_visible("#loadStatus")


def patch_zip(payload, section, field, value, width=4):
    data = bytearray(payload)
    signature = {"end": b"PK\x05\x06", "central": b"PK\x01\x02", "local": b"PK\x03\x04"}[section]
    pos = data.index(signature) + field
    data[pos:pos+width] = value.to_bytes(width, "little")
    return bytes(data)


@pytest.mark.parametrize("case,expected", [
    ("empty", "shorter path"), ("short", "incomplete"), ("truncated", "incomplete"),
    ("no-media", "No supported"), ("duplicate", "duplicate"), ("alias", "duplicate"),
    ("encoding", "UTF-8"), ("parent", "Unsupported path"),
    ("absolute", "Unsupported path"), ("drive", "Unsupported path"), ("split", "Split ZIP"),
    ("directory-size", "directory exceeds"), ("count", "directory exceeds"),
    ("offset", "incomplete"), ("bad-name-length", "incomplete"),
])
def test_bad_directory_never_adds_partial_results(app, case, expected):
    payload = archive({"a.mp4": b"example"})
    if case == "empty":
        payload = b""
    elif case == "short":
        payload = b"not a ZIP"
    elif case == "truncated":
        payload = payload[:-1]
    elif case == "no-media":
        payload = archive({"readme.txt": "hi", "nested.zip": payload})
    elif case in {"duplicate", "alias"}:
        # Windows zipfile normalizes backslashes at write time. Patch both
        # records afterwards so each browser actually receives the alias.
        payload = archive({"one/a.mp4": b"first", "two/a.mp4": b"second"})
        payload = payload.replace(b"two/a.mp4", b"one\\a.mp4" if case == "alias" else b"one/a.mp4")
    elif case == "encoding":
        payload = payload.replace(b"a.mp4", b"\xff.mp4")
    elif case in {"parent", "absolute", "drive"}:
        name = {"parent": "../bad.mp4", "absolute": "/bad.mp4", "drive": "C:\\bad.mp4"}[case]
        payload = archive({"valid.mp4": VIDEO, name: b"ignored"})
    elif case == "split":
        payload = patch_zip(payload, "end", 4, 1, 2)
    elif case == "directory-size":
        payload = patch_zip(payload, "end", 12, 9*1024**2)
    elif case == "count":
        payload = patch_zip(payload, "end", 8, 10001 | (10001 << 16))
    elif case == "offset":
        payload = patch_zip(payload, "central", 42, len(payload))
    elif case == "bad-name-length":
        payload = patch_zip(payload, "central", 28, 4096, 2)
    pick_zip(app, payload)
    app.wait_for_selector("#placeholder.error", timeout=4000)
    assert expected in app.inner_text("#placeholder")
    assert app.evaluate("!items.length && !localRead.busy && !video.currentSrc")


@pytest.mark.parametrize("case,expected", [
    ("encrypted", "Encrypted"), ("unsupported", "compression"), ("empty", "empty"),
    ("size", "1 GiB"), ("stored-crc", "damaged"), ("deflate-crc", "decompress"),
    ("expanded", "decompress"), ("invalid-header", "damaged"), ("name", "damaged"),
])
def test_bad_entry_does_not_block_other_recordings(app, case, expected):
    contents = {"A.mp4": b"" if case == "empty" else b"bad video" * 1000, **recording("B")}
    data = archive(contents, STORE if case == "stored-crc" else DEFLATE)
    if case == "encrypted":
        data = patch_zip(data, "central", 8, 1, 2)
    elif case == "unsupported":
        data = patch_zip(data, "central", 10, 12, 2)
    elif case == "size":
        data = patch_zip(data, "central", 24, 1024**3+1)
    elif case == "expanded":
        # Both headers lie about output size, forcing the stream guard to catch it.
        data = patch_zip(patch_zip(data, "central", 24, 1), "local", 22, 1)
    elif case.endswith("-crc"):
        data = patch_zip(patch_zip(data, "central", 16, 12), "local", 14, 12)
    elif case == "invalid-header":
        data = patch_zip(data, "local", 0, 0)
    elif case == "name":
        data = data.replace(b"A.mp4", b"Z.mp4", 1)
    pick_zip(app, data)
    app.wait_for_selector("#placeholder.error", timeout=4000)
    assert expected in app.inner_text("#placeholder")
    assert app.evaluate("!mediaDownload.busy && !video.hasAttribute('src')")
    app.locator("#list .item .name", has_text="B").click()
    assert_playing(app)


def test_bad_attachment_does_not_stop_video_or_captions(app):
    data = archive({"clip.json": "invalid", "clip.mp4": VIDEO, "clip.vtt": "0 --> 35\nGood"})
    pick_zip(app, patch_zip(data, "central", 24, 9*1024**2))
    app.wait_for_function("video.currentTime>.1 && subsEl.textContent==='Good'")
    assert "8 MiB" in app.inner_text("#playNotice")
    assert not app.inner_text("#meta")
    src = app.evaluate("video.currentSrc")
    add_files(app, ("clip.json", "application/json", b'{"Topic":"Fixed"}'))
    app.wait_for_function("metaEl.textContent==='Topic: Fixed'")
    assert app.evaluate("video.currentSrc") == src


def test_only_direct_zip_selection_opens_an_archive(app, tmp_path):
    folder = tmp_path / "folder"
    folder.mkdir()
    (folder / "backup.zip").write_bytes(archive(recording("Hidden")))
    (folder / "visible.mp4").write_bytes(VIDEO)
    app.set_input_files("#dirInput", folder)
    app.wait_for_function("video.currentTime>.1")
    assert app.evaluate("items.map(i=>i.name)") == ["visible"]


def test_reopen_zip_drops_removed_metadata_and_captions(app):
    pick_zip(app, archive(recording("lesson")))
    assert_playing(app)
    original = app.evaluate("video.currentSrc")
    pick_zip(app, archive({"lesson.MP4": VIDEO}))
    app.wait_for_function("url => video.currentSrc !== url && video.currentTime > .1", arg=original)
    assert app.evaluate("items.length === 1 && !metaEl.textContent && !subsEl.textContent")


def test_zip64_offsets_beyond_four_gibibytes(app):
    # Model an unselected 4 GiB prefix without allocating or transferring it.
    prefix = 2**32

    class LargeZip(io.BytesIO):
        def tell(self):
            return super().tell() + prefix

        def seek(self, offset, whence=0):
            super().seek(offset if whence else offset-prefix, whence)
            return self.tell()

    raw = LargeZip()
    with zipfile.ZipFile(raw, "w", compression=STORE) as z:
        for name, data in recording("audio", audio=True).items():
            z.writestr(name, data)
        z.comment = b"x" * 65535
    assert b"PK\x06\x06" in raw.getvalue()
    app.evaluate("""async bytes => {
        const body = new Blob([new Uint8Array(bytes)]);
        const prefix = 2 ** 32;
        const zip = {name:'big.zip', size:prefix+body.size, slice(start,end){
            if (start < prefix) throw Error('Unexpected read of earlier members');
            return body.slice(start-prefix,end-prefix);
        }};
        addRecordings(await zipFiles.entries(zip));
    }""", list(raw.getvalue()))
    assert_playing(app, audio=True)


def test_failed_local_file_can_be_reopened_from_original_zip(app):
    add_files(app, ("lesson.MP4", "video/mp4", b""))
    app.wait_for_selector("#placeholder.error", timeout=5000)
    assert "ZIP" in app.inner_text("#placeholder")
    pick_zip(app, archive(recording("lesson")))
    assert_playing(app)
    assert app.evaluate("currentItem().dir") == "course.zip"


def test_abort_deflate_during_real_stream_read(app):
    pick_zip(app, archive(recording("lesson")))
    assert_playing(app)
    # Abort inside the first progress update. No partial blob may escape.
    outcome = app.evaluate("""async () => {
        const controller = new AbortController(), signal = controller.signal;
        let at = 0;
        try {
            await currentItem().video.openZip({signal, onProgress(bytes){
                at ||= bytes;
                controller.abort();
            }});
            return ['unexpected success'];
        } catch(error) { return [error.name, at]; }
    }""")
    assert outcome[0] == "AbortError"
    assert 0 < outcome[1] < len(VIDEO)
    assert_playing(app)


def test_zip_member_labels_are_plain_text_and_do_not_cross_directories(app):
    name = "<b>title"
    label = "<em>Example</em>"
    pick_zip(app, archive({
        **recording("A/" + name, label), "B/" + name + ".JSON": '{"Topic":"wrong"}',
        "B/" + name + ".srt": "0 --> 35\nwrong",
    }))
    # Subtitle markup is stripped, while JSON strings are displayed literally.
    app.wait_for_function("""video.currentTime > .05 && subsEl.textContent === 'Example' &&
        metaEl.textContent === 'Topic: <em>Example</em>'""", timeout=5000)
    assert app.text_content("#list .name") == name
    assert not app.locator("#list .name b, #meta em, #subs em").count()


def test_mixed_selection_keeps_valid_files_and_names_failed_archive(app):
    add_files(app, ("bad.zip", "application/zip", b"broken"),
              ("other.mp3", "audio/mpeg", TONE),
              ("good.zip", "application/zip", archive(recording("lesson"))))
    app.wait_for_function("!localRead.busy")
    assert sorted(app.evaluate("items.map(i => i.name)")) == ["lesson", "other"]
    assert "bad.zip" in app.inner_text("#playNotice")
    app.locator("#list .name", has_text="lesson").click()
    assert_playing(app)


@pytest.mark.parametrize("loose_first", [True, False])
def test_zip_limit_is_independent_of_loose_file_order(app, loose_first):
    # Exercise the combined ZIP limit without constructing 10,000 controls.
    app.evaluate("zipFiles.maxEntries = 3")
    files = [(name + ".zip", "application/zip", archive(recording(name, audio=True)))
             for name in ("first", "second")]
    files.insert(0 if loose_first else len(files), ("loose.mp3", "audio/mpeg", TONE))
    add_files(app, *files)
    app.wait_for_function("!localRead.busy")
    assert sorted(app.evaluate("items.map(i => i.name)")) == ["first", "loose"]
    assert "second.zip" in app.inner_text("#playNotice")
    assert_playing(app, audio=True)


def test_full_zip_directory_keeps_thousands_of_identical_basenames_separate(page, tmp_path):
    path = tmp_path / "series.zip"
    with zipfile.ZipFile(path, "w") as z:
        for index in range(2500):
            stem = "long folder/" * 24 + f"{index:04d}/clip"
            for ext in ("mp3", "srt", "txt", "json"):
                z.writestr(f"{stem}.{ext}", str(index))
    page.set_content('<input type="file">')
    load_modules(page, "media-library", "transfers", "zip-files", "local-files")
    page.set_input_files("input", path)
    result = page.evaluate("""async () => {
        const files = [...document.querySelector('input').files];
        const {selected, failures} = await localFiles.collect(files, [], new AbortController().signal);
        const {videos} = mediaLibrary.indexFiles(selected);
        const matched = videos.every(({video, vtt, meta, metaType}, i) =>
            metaType === 'json' && [video, vtt, meta].every(file =>
                file.webkitRelativePath.includes('/'+String(i).padStart(4,'0')+'/clip.')));
        return [failures, selected.length, videos.length, matched, await videos.at(-1).meta.text()];
    }""")
    assert result == [[], 10_000, 2500, True, "2499"]


def test_updated_archive_replaces_its_snapshot_including_removed_tracks(app):
    pick_zip(app, archive({**recording("A"), **recording("B")}))
    assert_playing(app)
    app.set_input_files("#fileInput", demo_file("demo-lecture.mp4"))
    pick_zip(app, archive(recording("C", "New")))
    app.wait_for_function("items.some(i => i.name === 'C')")
    assert sorted(app.evaluate("items.map(i => i.name)")) == ["C", "demo-lecture"]
    assert_playing(app, "New")


def test_zip_video_replaced_by_audio_does_not_reuse_old_video(app):
    pick_zip(app, archive(recording("Talk")))
    assert_playing(app)
    pick_zip(app, archive(recording("Talk", "Audio", audio=True)))
    app.wait_for_function("metaEl.textContent.includes('Audio')")
    assert app.evaluate("currentItem().video.name") == "Talk.mp3"
    assert_playing(app, "Audio", audio=True)


def test_two_archives_with_same_filename_keep_corresponding_attachments(app):
    add_files(app, *[("course.zip", "application/zip", archive(recording("A", label)))
                     for label in ["First", "Second"]])
    app.wait_for_function("!localRead.busy")
    assert app.locator("#list .item").count() == 2
    for directory, label in (("course.zip", "First"), ("course.zip (2)", "Second")):
        app.get_by_text(directory, exact=True).click()
        assert_playing(app, label)


@pytest.mark.parametrize("field", [18, 22], ids=["packed", "unpacked"])
@pytest.mark.parametrize("zip64", [False, True], ids=["zip", "zip64"])
def test_zip_local_sizes_must_agree_with_the_directory(app, monkeypatch, field, zip64):
    if zip64:
        monkeypatch.setattr(zipfile, "ZIP64_LIMIT", 1)
    data = archive(recording("clip"), STORE)
    if zip64:
        # The ZIP64 extra field stores unpacked size before packed size.
        start = 30 + len("clip.MP4")
        assert data[start:start+4] == struct.pack("<HH", 1, 16)
        field = start + 4 + (8 if field == 18 else 0)
    data = patch_zip(data, "local", field, 1, width=8 if zip64 else 4)
    pick_zip(app, data)
    app.wait_for_function("video.currentTime > .05 || placeholder.classList.contains('error')")
    assert app.is_visible("#placeholder.error")
    assert not app.evaluate("video.currentSrc")
