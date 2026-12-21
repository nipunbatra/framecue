"""Private Google Drive OAuth, keyless browser, menu, and raw-download behavior."""

import json
import pathlib
import re
from urllib.parse import parse_qs, urlparse

from conftest import FAKE_GOOGLE, REPO, fulfill_demo


CLIENT_ID = "123456789012-abcdefghijklmnopqrstuvwxyz.apps.googleusercontent.com"
LIST_API = re.compile(r"https://www\.googleapis\.com/drive/v3/files\?.*")
MEDIA_API = re.compile(r"https://www\.googleapis\.com/drive/v3/files/[^?]+\?alt=media.*")
PRIVATE_VIDEO = {
    "id": "privateDriveVideo01", "name": "Private Lecture.mp4",
    "mimeType": "video/mp4", "size": "1048576",
}


def open_drive_dialog(page):
    page.click("#menuToggle")
    page.click("#driveOpen")


def configure(page):
    open_drive_dialog(page)
    page.wait_for_function("!driveConnect.disabled")


def fulfill_listing(route, files=None, next_page=None, status=200):
    body = {"files": files if files is not None else [PRIVATE_VIDEO]}
    if next_page:
        body["nextPageToken"] = next_page
    route.fulfill(
        status=status, content_type="application/json", body=json.dumps(body),
        headers={"Access-Control-Allow-Origin": "*"},
    )


def connect_and_browse(page, files=None):
    page.route(LIST_API, lambda route: fulfill_listing(route, files))
    configure(page)
    page.click("#driveConnect")
    page.wait_for_selector('#driveBrowserModal:not(.hidden) #driveBrowserList[aria-busy="false"]')


def connect_and_pick(page, files=None):
    connect_and_browse(page, files)
    page.locator(".drive-entry", has_text="Private Lecture.mp4").click()
    page.wait_for_function("items.length === 1 && items[0].type === 'gdrive-auth'")


def test_private_drive_browser_uses_readonly_scope_and_authenticated_buffer(app):
    list_requests = []
    media_requests = []

    def route_list(route, request):
        list_requests.append((request.method, request.headers.get("authorization")))
        fulfill_listing(route)

    def route_media(route, request):
        media_requests.append((request.method, request.headers.get("authorization")))
        fulfill_demo(route)

    app.route(LIST_API, route_list)
    app.route(MEDIA_API, route_media)
    configure(app)
    app.click("#driveConnect")
    app.wait_for_selector(".drive-entry")
    app.locator(".drive-entry", has_text="Private Lecture.mp4").click()
    app.wait_for_function("curObjUrl && curObjUrl.startsWith('blob:')", timeout=10_000)
    app.wait_for_function("video.currentTime > 0.2", timeout=10_000)

    assert list_requests == [("GET", "Bearer test-access-token")]
    assert media_requests == [("GET", "Bearer test-access-token")]
    assert app.evaluate("__lastTokenConfig.scope") == "https://www.googleapis.com/auth/drive.readonly"
    assert app.locator("#driveApiKey").count() == 0
    assert app.evaluate("typeof gapi") == "undefined"
    assert app.evaluate("items[0].name") == "Private Lecture"
    assert app.locator("#list .tag.drive").text_content() == "my drive"
    assert app.locator("#list .tag.buffer").text_content() == "full buffer"

    # OAuth configuration, access tokens, and API keys never persist in storage.
    assert app.evaluate("localStorage.getItem('vso-google-config-v2')") is None
    assert app.evaluate("localStorage.getItem('vso-google-config-v1')") is None
    all_storage = app.evaluate("JSON.stringify({...localStorage})")
    assert "test-access-token" not in all_storage
    assert "AIza" not in all_storage


def test_drive_disconnect_revokes_and_stops_private_media(app):
    app.route(MEDIA_API, fulfill_demo)
    connect_and_pick(app)
    app.wait_for_function("curObjUrl && curObjUrl.startsWith('blob:')", timeout=10_000)

    app.click("#menuToggle")
    app.click("#driveDisconnect")
    assert app.evaluate("googleAccessToken") is None
    assert app.evaluate("curObjUrl") is None
    assert app.evaluate("__googleLog.includes('revoke')")
    assert "disconnected" in app.text_content("#placeholder").lower()


def test_token_expiry_requires_explicit_reconnect(app):
    app.route(MEDIA_API, fulfill_demo)
    connect_and_pick(app)
    app.wait_for_function("curObjUrl && curObjUrl.startsWith('blob:')", timeout=10_000)
    app.evaluate("googleTokenExpiresAt = 0")
    app.click("#list .item")
    app.wait_for_function("placeholder.textContent.includes('expired')")
    assert app.evaluate("curObjUrl") is None


def test_drive_media_auth_failure_clears_token(app):
    app.route(MEDIA_API, lambda route: route.fulfill(
        status=401, content_type="application/json", body='{"error":"unauthorized"}',
        headers={"Access-Control-Allow-Origin": "*"}))
    connect_and_pick(app)
    app.wait_for_function("placeholder.textContent.includes('Reconnect')")
    assert app.evaluate("googleAccessToken") is None
    assert not app.evaluate("hasGoogleToken()")


def test_drive_listing_auth_failure_closes_browser_and_clears_token(app):
    app.route(LIST_API, lambda route: fulfill_listing(route, status=403))
    configure(app)
    app.click("#driveConnect")
    app.wait_for_function("loadText.textContent.includes('expired or was denied')")
    assert not app.is_visible("#driveBrowserModal")
    assert app.evaluate("googleAccessToken") is None


def test_hosted_config_is_ready_without_visitor_configuration_or_api_key(app):
    open_drive_dialog(app)
    app.wait_for_function("!driveConnect.disabled")
    assert app.locator("#driveSetupDetails").count() == 0
    assert app.locator("#driveClientId").count() == 0
    assert app.locator("#driveApiKey").count() == 0
    assert app.evaluate("localStorage.getItem('vso-google-config-v2')") is None
    assert app.evaluate("__lastTokenConfig.client_id").startswith("754571415429-")
    assert "Ready" in app.text_content("#driveStatus")


def test_retired_picker_configuration_is_fully_purged(app):
    app.evaluate("""([clientId, retiredKey]) => {
        localStorage.setItem('vso-google-config-v1', JSON.stringify({
            clientId, apiKey: retiredKey, accessToken: 'must-not-survive'
        }));
        localStorage.setItem('vso-google-config-v2', JSON.stringify({clientId}));
    }""", [CLIENT_ID, "AI" + "za" + "A" * 35])
    app.reload()
    assert app.evaluate("localStorage.getItem('vso-google-config-v1')") is None
    assert app.evaluate("localStorage.getItem('vso-google-config-v2')") is None
    assert "must-not-survive" not in app.evaluate("JSON.stringify({...localStorage})")
    open_drive_dialog(app)
    app.wait_for_function("!driveConnect.disabled")
    assert app.evaluate("__lastTokenConfig.client_id").startswith("754571415429-")


def test_browser_filters_non_video_and_blocks_oversized_before_fetch(app):
    files = [
        {"id": "folder01", "name": "Lectures", "mimeType": "application/vnd.google-apps.folder"},
        {"id": "doc01", "name": "Notes.pdf", "mimeType": "application/pdf", "size": "10"},
        {"id": "safe01", "name": "<img src=x onerror=alert(1)>.mp4", "mimeType": "video/mp4", "size": "10"},
        {"id": "huge01", "name": "Huge.mp4", "mimeType": "video/mp4", "size": "1073741825"},
    ]
    media_requests = []
    app.route(MEDIA_API, lambda route, request: (media_requests.append(request.url), route.abort()))
    connect_and_browse(app, files)

    assert app.locator(".drive-entry", has_text="Lectures").count() == 1
    assert app.locator(".drive-entry", has_text="Notes.pdf").count() == 0
    assert app.locator("#driveBrowserList img").count() == 0
    assert app.locator(".drive-entry", has_text="<img src=x").count() == 1
    huge = app.locator(".drive-entry", has_text="Huge.mp4")
    assert huge.is_disabled()
    assert "Over 1 GB" in huge.text_content()
    assert media_requests == []


def test_browser_follows_pagination_and_folder_breadcrumbs(app):
    calls = []

    def route_list(route, request):
        query = parse_qs(urlparse(request.url).query)
        q = query.get("q", [""])[0]
        page_token = query.get("pageToken", [""])[0]
        calls.append((q, page_token, request.headers.get("authorization")))
        if "'folder01'" in q:
            fulfill_listing(route, [{
                "id": "childVideo", "name": "Child.mp4", "mimeType": "video/mp4", "size": "100"
            }])
        elif page_token == "next-2":
            fulfill_listing(route, [{
                "id": "rootVideo", "name": "Root.mp4", "mimeType": "video/mp4", "size": "100"
            }])
        else:
            fulfill_listing(route, [{
                "id": "folder01", "name": "Lectures", "mimeType": "application/vnd.google-apps.folder"
            }], next_page="next-2")

    app.route(LIST_API, route_list)
    configure(app)
    app.click("#driveConnect")
    app.wait_for_function("document.querySelectorAll('.drive-entry').length === 2")
    assert "1 folder · 1 video" in app.text_content("#driveBrowserStatus")
    app.locator(".drive-entry", has_text="Lectures").click()
    app.wait_for_function("driveBrowserList.textContent.includes('Child.mp4')")
    assert "My Drive›Lectures" in app.text_content("#driveBreadcrumbs")
    app.locator("#driveBreadcrumbs button", has_text="My Drive").click()
    app.wait_for_function("driveBrowserList.textContent.includes('Root.mp4')")
    assert len(calls) == 5  # two root pages, one child page, then two root pages again
    assert all(call[2] == "Bearer test-access-token" for call in calls)


def test_browser_stops_on_a_repeated_page_token(app):
    calls = []

    def repeat_token(route, request):
        calls.append(request.url)
        fulfill_listing(route, [], next_page="stuck-token")

    app.route(LIST_API, repeat_token)
    configure(app)
    app.click("#driveConnect")
    app.wait_for_function("driveBrowserStatus.textContent.includes('repeated a page token')")

    assert len(calls) == 2
    assert app.locator("#driveBrowserList button", has_text="Retry").count() == 1
    assert app.get_attribute("#driveBrowserList", "aria-busy") == "false"


def test_connect_coalesces_double_clicks_and_disables_while_pending(app):
    app.route(LIST_API, lambda route: fulfill_listing(route, []))
    configure(app)
    app.evaluate("""() => {
      window.__googleTokenDelay = 100;
      driveConnect.onclick();
      driveConnect.onclick();
    }""")

    assert app.locator("#driveConnect").is_disabled()
    app.wait_for_selector("#driveBrowserModal")
    requests = app.evaluate("__googleLog.filter(x => x.startsWith('request-token:'))")
    assert requests == ["request-token:select_account"]
    assert app.evaluate("googleAuthPending") is False


def test_connect_error_reenables_the_action(app):
    configure(app)
    app.evaluate("window.__googleTokenError = {type: 'popup_closed'}")
    app.click("#driveConnect")
    app.wait_for_function("driveStatus.textContent.includes('closed')")

    assert not app.locator("#driveConnect").is_disabled()
    assert app.evaluate("googleAuthPending") is False


def test_google_script_failure_can_retry(page, http_root):
    page.route("https://accounts.google.com/gsi/client", lambda route: route.abort())
    page.goto(f"{http_root}/app.html")
    open_drive_dialog(page)
    page.wait_for_function("driveStatus.textContent.includes('Could not load')")
    assert page.locator("#driveConnect").is_disabled()

    page.unroute("https://accounts.google.com/gsi/client")
    page.route("https://accounts.google.com/gsi/client", lambda route: route.fulfill(
        content_type="application/javascript", body=FAKE_GOOGLE))
    assert page.locator("#driveRetry").is_visible()
    page.click("#driveRetry")
    page.wait_for_function("!driveConnect.disabled")


def test_drive_browser_closes_with_escape(app):
    connect_and_browse(app)
    app.keyboard.press("Escape")
    assert not app.is_visible("#driveBrowserModal")


def test_file_protocol_explains_google_origin_requirement(page):
    page.goto((REPO / "app.html").as_uri())
    open_drive_dialog(page)
    assert "hosted app or http://localhost:5173" in page.text_content("#driveStatus")
    assert page.locator("#driveConnect").is_disabled()
    assert page.locator("#driveClientId").count() == 0


def test_download_raw_html_from_menu(app):
    app.click("#menuToggle")
    with app.expect_download() as info:
        app.click("#downloadHtml")
    download = info.value
    assert download.suggested_filename == "framecue.html"
    html = pathlib.Path(download.path()).read_text()
    assert "<!DOCTYPE html>" in html
    assert 'id="dirInput"' in html
    assert re.search(r"AI" + r"za[0-9A-Za-z_-]{30,}", html) is None


def test_menu_keyboard_navigation_and_escape(app):
    app.focus("#menuToggle")
    app.click("#menuToggle")
    app.focus("#driveOpen")
    app.keyboard.press("ArrowDown")
    assert app.locator("#downloadHtml").evaluate("el => document.activeElement === el")
    app.keyboard.press("Escape")
    assert app.locator("#appMenu").evaluate("el => el.classList.contains('hidden')")
    assert app.locator("#menuToggle").evaluate("el => document.activeElement === el")


def test_privacy_page_discloses_readonly_google_data_lifecycle(page, http_root):
    page.goto(f"{http_root}/privacy.html")
    text = page.text_content("main")
    assert "drive.readonly" in text
    assert "does not request Gmail access" in text
    assert "cannot upload, edit, share, or delete" in text
    assert "never written to local storage" in text
    assert "Disconnect Google Drive" in text


def test_private_failure_does_not_fall_back_to_public_streaming(app):
    requests = []

    def fail(route, request):
        requests.append(request.resource_type)
        route.fulfill(status=503, body="", headers={"Access-Control-Allow-Origin": "*"})

    app.route(MEDIA_API, fail)
    connect_and_pick(app)
    app.wait_for_function("placeholder.textContent.includes('503')", timeout=5000)
    assert requests == ["fetch"]
    assert app.get_attribute("#video", "src") is None
    assert app.evaluate("!mediaDownload.busy && hasGoogleToken()")


def test_public_buffer_never_inherits_drive_authorization(app):
    connect_and_browse(app)
    app.keyboard.press("Escape")
    assert app.evaluate("hasGoogleToken()")
    headers = []
    url = "https://cdn.example.test/shared.mp4"

    def media(route, request):
        headers.append("authorization" in request.headers)
        fulfill_demo(route)

    app.route(url, media)
    app.evaluate("url => addParsedSource(mediaLibrary.parseMediaSource(url), true)", url)
    app.wait_for_function("video.currentTime > .1")
    assert headers == [False]


def test_drive_browser_focus_cycles_and_returns_to_menu(app):
    connect_and_browse(app)
    app.focus("#driveBrowserClose")
    app.keyboard.press("Shift+Tab")
    assert app.locator(".drive-entry:focus").count() == 1
    app.keyboard.press("Tab")
    assert app.locator("#driveBrowserClose:focus").count() == 1
    app.keyboard.press("Escape")
    assert app.locator("#menuToggle:focus").count() == 1


def test_dismissed_account_picker_cannot_override_new_sign_in(app):
    # Deliver callbacks out of order, without relying on network timings.
    app.route(LIST_API, lambda route: fulfill_listing(route))
    configure(app)
    app.evaluate("""() => {
        window.dismissed = __lastTokenConfig;
        window.__googleTokenDelay = 60000;
    }""")
    app.click("#driveConnect")
    app.keyboard.press("Escape")
    app.evaluate("dismissed.callback(__googleTokenResponse)")
    assert not app.is_visible("#driveBrowserModal")
    assert app.evaluate("googleAccessToken") is None

    configure(app)
    app.click("#driveConnect")
    app.evaluate("""() => {
        dismissed.error_callback({type: 'popup_closed'});
        dismissed.callback(__googleTokenResponse);
    }""")
    assert app.locator("#driveConnect").is_disabled()
    assert app.evaluate("googleAccessToken") is None
    app.evaluate("__lastTokenConfig.callback(__googleTokenResponse)")
    app.wait_for_selector(".drive-entry")


def test_cancelled_folder_response_cannot_log_out_current_session(app):
    connect_and_browse(app)
    app.evaluate("""() => {
        const fetchOriginal = window.fetch;
        window.fetch = () => new Promise(resolve => {
            window.finishFolder = () => resolve(new Response('', {status:403}));
        });
        window.oldListing = browseDriveFolder('previous', [{id:'previous', name:'Previous'}]);
        window.fetch = fetchOriginal;
    }""")
    app.keyboard.press("Escape")
    open_drive_dialog(app)
    app.wait_for_selector(".drive-entry")
    app.evaluate("finishFolder(); oldListing")
    assert app.is_visible("#driveBrowserModal")
    assert app.evaluate("hasGoogleToken()")
    assert "Private Lecture.mp4" in app.text_content("#driveBrowserList")


def test_empty_pages_with_unique_tokens_are_bounded_and_retryable(app):
    connect_and_browse(app)
    count = app.evaluate("""async () => {
        let pages = 0;
        window.fetch = async () => Response.json({
            files: [], nextPageToken: ++pages <= 110 ? String(pages) : ''
        });
        await browseDriveFolder('root', [{id:'root', name:'My Drive'}]);
        return pages;
    }""")
    assert count <= 100
    assert app.is_visible("#driveBrowserList button:has-text('Retry')")
    assert app.get_attribute("#driveBrowserList", "aria-busy") == "false"


def test_drive_keeps_long_extensions_and_ignores_duplicate_or_invalid_rows(app):
    name = "long" * 55
    entry = {**PRIVATE_VIDEO, "name": name + ".mp4", "mimeType": "application/octet-stream"}
    app.route(MEDIA_API, fulfill_demo)
    connect_and_browse(app, [None, {"name": "missing-id.mp4"}, {"id": "bad", "name": 37},
                             {"id": "bad-mime", "mimeType": 1}, entry, entry])
    assert app.locator(".drive-entry").count() == 1
    app.locator(".drive-entry").click()
    app.wait_for_function("video.currentTime > 0", timeout=5000)
    assert app.evaluate("[items[0].name, items[0].format]") == [name, "mp4"]


def test_private_timeout_preserves_sign_in_and_retries_without_streaming(app):
    app.route(MEDIA_API, fulfill_demo)
    connect_and_browse(app)
    app.clock.install()
    app.evaluate("""() => {
        const original = window.fetch;
        window.fetch = (_, {signal}) => new Promise((_, reject) => {
            window.fetch = original;
            signal.onabort = () => reject(signal.reason);
        });
    }""")
    app.locator(".drive-entry").click()
    app.clock.fast_forward(31_000)
    assert "timed out" in app.inner_text("#placeholder")
    assert app.get_attribute("#video", "src") is None
    assert app.evaluate("!mediaDownload.busy && hasGoogleToken()")
    app.click("#list .item")
    app.wait_for_function("video.currentTime > .1", timeout=5000)
    assert app.evaluate("video.currentSrc.startsWith('blob:')")


def test_late_media_denial_cannot_expire_a_reconnected_account(app):
    connect_and_browse(app)
    app.evaluate("""() => {
        const original = window.fetch;
        window.fetch = () => new Promise(resolve => {
            window.fetch = original;
            window.deny = () => resolve(new Response('', {status:403}));
        });
    }""")
    app.locator(".drive-entry").click()
    app.evaluate("""() => {
        googleTokenExpiresAt = 0;
        window.__googleTokenResponse.access_token = 'new-test-token';
    }""")
    configure(app)
    app.click("#driveConnect")
    app.wait_for_selector(".drive-entry")
    app.evaluate("deny()")
    app.wait_for_function("!mediaDownload.busy")
    assert app.evaluate("googleAccessToken") == "new-test-token"
    assert app.is_visible("#driveBrowserModal")


def test_malformed_listing_offers_a_clean_retry(app):
    connect_and_browse(app)
    app.evaluate("""async () => {
        const original = window.fetch;
        window.fetch = async () => Response.json({files:'unexpected'});
        try { await browseDriveFolder('root', [{id:'root', name:'My Drive'}]); }
        finally { window.fetch = original; }
    }""")
    assert "invalid folder" in app.inner_text("#driveBrowserStatus")
    assert app.locator(".drive-entry").count() == 0
    app.get_by_role("button", name="Retry", exact=True).click()
    app.wait_for_selector(".drive-entry", timeout=5000)
    assert app.get_attribute("#driveBrowserList", "aria-busy") == "false"
