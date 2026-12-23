"""Google Drive and generic remote-video behavior."""

from conftest import add_files, demo_file, fulfill_demo


DRIVE_ID = "1AbC_defGhijkLMNopQr"
DRIVE_LINK = f"https://drive.google.com/file/d/{DRIVE_ID}/view?usp=sharing"
DRIVE_MEDIA = "https://drive.usercontent.google.com/download**"
REMOTE_URL = "https://cdn.example.test/media/lecture.mp4?token=test"
VTT = b"WEBVTT\n\n00:00.000 --> 59:59.000\nRemote subtitle\n"


def add_link(page, url, buffer=False):
    page.click("#ytAdd")
    page.fill("#sourceUrl", url)
    if buffer:
        page.check("#sourceBuffer")
    page.click("#sourceSubmit")


def test_google_drive_link_streams_with_native_clock_and_sidecars(app):
    app.route(DRIVE_MEDIA, fulfill_demo)
    add_link(app, DRIVE_LINK)

    app.wait_for_function("items.length === 1 && items[0].type === 'gdrive'")
    app.wait_for_function("video.currentTime > 0.2", timeout=10_000)
    assert app.evaluate("items[0].mediaUrl") == (
        f"https://drive.usercontent.google.com/download?id={DRIVE_ID}&export=download&confirm=t"
    )
    assert app.locator("#list .tag.drive").text_content() == "drive"
    assert "/" in app.text_content("#clock")

    add_files(app, (f"{DRIVE_ID}.vtt", "text/vtt", VTT),
                   (f"{DRIVE_ID}.json", "application/json", b'{"Source":"Drive"}'))
    app.wait_for_function("document.querySelector('#subs').textContent === 'Remote subtitle'")
    app.wait_for_function("document.querySelector('#meta').textContent.includes('Drive')")


def test_full_buffer_fetches_to_blob_before_playback(app):
    app.route(REMOTE_URL, fulfill_demo)
    add_link(app, REMOTE_URL, buffer=True)

    app.wait_for_function("items.length === 1 && items[0].buffer")
    app.wait_for_function("curObjUrl && curObjUrl.startsWith('blob:')", timeout=10_000)
    app.wait_for_function("video.currentTime > 0.2", timeout=10_000)
    assert app.locator("#list .tag.buffer").text_content() == "full buffer"
    assert app.evaluate("video.preload") == "auto"


def test_blocked_full_buffer_falls_back_to_streaming(app):
    resource_types = []

    def route_remote(route, request):
        resource_types.append(request.resource_type)
        if request.resource_type == "fetch":
            route.abort()
        else:
            fulfill_demo(route)

    app.route(REMOTE_URL, route_remote)
    add_link(app, REMOTE_URL, buffer=True)
    app.wait_for_function("video.currentTime > 0.2", timeout=10_000)

    # WebKit reports a native video request as "other". Verify the source directly.
    assert resource_types[0] == "fetch" and len(resource_types) >= 2
    assert app.evaluate("video.currentSrc") == REMOTE_URL
    assert app.evaluate("curObjUrl") is None
    assert app.evaluate("items[0].buffer") is True


def test_drive_failure_is_actionable_and_recoverable(app):
    app.route(DRIVE_MEDIA, lambda route: route.abort())
    add_link(app, DRIVE_LINK)
    app.wait_for_function(
        "!placeholder.classList.contains('hidden') && placeholder.textContent.includes('Anyone with the link')",
        timeout=10_000,
    )
    link = app.locator("#placeholder a")
    assert link.text_content() == "Open the file in Google Drive"
    assert link.get_attribute("href") == f"https://drive.google.com/file/d/{DRIVE_ID}/view"

    app.unroute(DRIVE_MEDIA)
    app.route(DRIVE_MEDIA, fulfill_demo)
    app.click(f"#list .item:has-text('{DRIVE_ID}')")
    app.wait_for_function("video.currentTime > 0.2", timeout=10_000)
    assert app.locator("#placeholder").evaluate("el => el.classList.contains('hidden')")


def test_duplicate_remote_link_updates_buffer_preference(app):
    app.route(REMOTE_URL, fulfill_demo)
    add_link(app, REMOTE_URL, buffer=False)
    app.wait_for_function("items.length === 1")
    add_link(app, REMOTE_URL, buffer=True)
    app.wait_for_function("items[0].buffer && curObjUrl && curObjUrl.startsWith('blob:')", timeout=10_000)
    assert app.evaluate("items.length") == 1
    assert app.locator("#list .tag.buffer").is_visible()


def test_drop_direct_video_url(app):
    app.route(REMOTE_URL, fulfill_demo)
    app.evaluate("""url => {
        window.pendingDrop = addFiles([], [{isDirectory:true, name:'old', createReader:()=>({
            readEntries(done){ window.finishDrop = () => done([]); }
        })}]);
        const dt = new DataTransfer();
        dt.setData('text/uri-list', url);
        document.dispatchEvent(new DragEvent('drop', { dataTransfer: dt, bubbles: true, cancelable: true }));
    }""", REMOTE_URL)
    assert app.evaluate("!localRead.busy")
    app.evaluate("finishDrop(); pendingDrop")
    app.wait_for_function("items.length === 1 && items[0].type === 'remote'")
    app.wait_for_function("video.currentTime > 0.2", timeout=10_000)
    assert not app.is_visible("#playNotice")


def test_switched_source_ignores_late_progress_and_completion(app):
    # Simulate a slow transport which delivers callbacks even after cancellation.
    app.evaluate("""() => {
        transfers.buffer = (_, {signal, onProgress}) => new Promise(resolve => {
            window.wasAborted = () => signal.aborted;
            window.finish = () => {
                onProgress(50,100);
                resolve(new Blob(['late']));
            };
        });
    }""")
    add_link(app, REMOTE_URL, buffer=True)
    app.wait_for_function("typeof window.finish === 'function'")
    app.set_input_files("#fileInput", demo_file("demo-lecture.mp4"))
    app.click("#list .item:has-text('demo-lecture')")
    app.wait_for_function("video.currentTime > .1")
    assert app.evaluate("wasAborted()")
    url = app.evaluate("video.currentSrc")
    app.evaluate("finish()")
    assert app.evaluate("video.currentSrc") == url
    assert app.evaluate("curObjUrl") == url
    assert not app.is_visible("#loadStatus")


def test_readding_link_keeps_sidecars_and_timing(app):
    app.route(REMOTE_URL, fulfill_demo)
    add_link(app, REMOTE_URL)
    add_files(app, ("lecture.vtt", "text/vtt", VTT), ("lecture.txt", "text/plain", b"Example"))
    app.wait_for_selector("#subs span")
    app.keyboard.press("z")
    add_link(app, REMOTE_URL, buffer=True)
    app.wait_for_function("video.currentSrc.startsWith('blob:') && video.currentTime > .1")
    assert app.locator("#list .item").count() == 1
    assert app.inner_text("#meta") == "Example"
    assert app.inner_text("#subs") == "Remote subtitle"
    assert "-0.25" in app.text_content("#syncLabel")
