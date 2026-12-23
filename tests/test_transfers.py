"""Network failures and cancellation, driven by a virtual clock and local streams."""

import pytest

from conftest import download_player, load_modules


@pytest.fixture
def transport(page):
    load_modules(page, "transfers")
    return page


@pytest.mark.parametrize("stall", ["headers", "body"])
def test_stalled_media_aborts_and_reports_timeout(transport, stall):
    transport.clock.install()
    transport.evaluate("""stall => {
        window.outcome = 'pending';
        window.fetch = (_, {signal}) => {
            window.requestSignal = signal;
            return stall === 'headers'
                ? new Promise((_, reject) => signal.onabort = () => reject(signal.reason))
                : new Response(new ReadableStream({start(stream) {
                    stream.enqueue(new Uint8Array([1]));
                    signal.onabort = () => stream.error(signal.reason);
                }}));
        };
        transfers.buffer('media').catch(e => window.outcome = e.message);
    }""", stall)
    transport.clock.fast_forward(31_000)
    assert transport.evaluate("requestSignal.aborted")
    assert "timed out" in transport.evaluate("outcome")


@pytest.mark.parametrize("body,headers,status,message", [
    ("", {}, 200, "file is empty"),
    ("a", {"Content-Length": "3"}, 200, "incomplete (1 of 3 bytes)"),
    ("a", {"Content-Length": "0"}, 200, "declared size"),
    ("a", {"Content-Length": "-1"}, 200, "invalid file size"),
    ("a", {"Content-Length": "0", "Content-Range": "bytes 0-0/1"}, 206, "inconsistent"),
    ("ab", {"Content-Type": "text/html"}, 200, "media data"),
    ("{}", {"Content-Type": "application/json"}, 200, "media data"),
    ("ab", {"Content-Range": "bytes 0-1/10"}, 206, "only part"),
    ("ab", {"Content-Range": "bytes 2-3/4"}, 206, "only part"),
    ("ab", {"Content-Length": "2"}, 206, "only part"),
])
def test_incomplete_or_non_media_payload_is_rejected(transport, body, headers, status, message):
    result = transport.evaluate("""async ([body, headers, status]) => {
        window.fetch = async () => new Response(body, {headers, status});
        try { await transfers.buffer('media'); return 'accepted'; }
        catch (e) { return e.message; }
    }""", [body, headers, status])
    assert message in result


def test_html_download_never_clears_playback_status(app, tmp_path):
    # Exercise native saving on a real clock, including expiry of its UI notice.
    app.evaluate("setLoadStatus('Playback failed', null, 'error')")
    download_player(app, tmp_path / "framecue.html")
    assert app.text_content("#playNotice") == "Raw HTML downloaded."
    app.locator("#playNotice").wait_for(state="hidden", timeout=5000)
    assert app.is_visible("#loadStatus")
    assert app.inner_text("#loadText") == "Playback failed"


def test_progress_extends_deadline_and_completion_releases_it(transport):
    transport.clock.install()
    transport.evaluate("""() => {
        window.counts = [];
        window.fetch = async (_, {signal}) => {
            window.requestSignal = signal;
            return new Response(new ReadableStream({start(stream) {
                window.next = () => stream.enqueue(new Uint8Array([1]));
                window.finish = () => stream.close();
                signal.onabort = () => stream.error(signal.reason);
            }}));
        };
        window.result = transfers.buffer('media', {onProgress:n => counts.push(n)})
            .then(blob => blob.size, error => error.message);
    }""")
    for _ in range(3):
        transport.clock.fast_forward(20_000)
        transport.evaluate("next()")
    transport.evaluate("finish()")
    assert transport.evaluate("result") == 3
    assert transport.evaluate("counts") == [1, 2, 3]
    transport.clock.fast_forward(60_000)
    assert not transport.evaluate("requestSignal.aborted")


@pytest.mark.parametrize("mode", ["advertised", "stream", "blob"])
def test_size_limit_aborts_without_a_large_allocation(transport, mode):
    message, aborted = transport.evaluate("""async mode => {
        let request;
        window.fetch = async (_, {signal}) => {
            request = signal;
            const limit = transfers.maxBytes;
            const response = {ok:true, headers:new Headers()};
            if (mode === 'advertised') response.headers.set('content-length', limit + 1);
            if (mode === 'stream'){
                response.body = new ReadableStream({start(controller){
                    controller.enqueue(new Uint8Array([1,2]));
                    // Reject the next chunk before trying to store its bytes.
                    controller.enqueue({byteLength:limit - 1});
                    controller.close();
                }});
            }
            if (mode === 'blob') response.blob = async () => ({size:limit + 1});
            return response;
        };
        try { await transfers.buffer('media'); return ['accepted', false]; }
        catch (error) { return [error.message, request.aborted]; }
    }""", mode)
    assert "1 GB" in message and aborted


@pytest.mark.parametrize("status,headers", [
    (200, {"Content-Length": "7", "Content-Encoding": "gzip"}),
    (206, {"Content-Range": "bytes 0-1/2"}),
    (206, {"Content-Range": "bytes 0-6/7", "Content-Encoding": "gzip"}),
])
def test_complete_range_or_decoded_body_is_usable(transport, status, headers):
    assert transport.evaluate("""async ([status, headers]) => {
        window.fetch = async () => new Response('ab', {status, headers});
        return (await transfers.buffer('media')).text();
    }""", [status, headers]) == "ab"


@pytest.mark.parametrize("reject", [True, False])
def test_cancelled_job_cannot_finish_new_job_or_start_another_request(transport, reject):
    assert transport.evaluate("""async reject => {
        const job = transfers.task(), events = [];
        let stale, current, finishOld, finishNew, fetched = false;
        const record = value => events.push(value);
        const old = job.run(signal => new Promise((ok, fail) => {
            stale = signal;
            finishOld = reject ? fail : ok;
        }), record, record);
        const next = job.run(signal => new Promise(ok => {
            current = signal;
            finishNew = ok;
        }), record, record);
        finishOld('obsolete');
        await old;
        const busy = job.busy;
        window.fetch = async () => { fetched = true; return new Response('ab'); };
        const failure = await transfers.buffer('media', {signal:stale}).catch(e => e.name);
        finishNew('latest');
        await next;
        return [failure, fetched, busy, current.aborted, job.busy, events];
    }""", reject) == ["AbortError", False, True, False, False, ["latest"]]


def test_abort_listener_can_start_a_newer_operation(transport):
    assert transport.evaluate("""async () => {
        const job = transfers.task(), events = [];
        const record = value => events.push(value);
        let nested;
        const run = value => job.run(() => {record('start '+value); return value}, record, record);
        const old = job.run(signal => {
            signal.onabort = () => { nested = run('nested'); };
            return 'old';
        }, record, record);
        const middle = run('middle');
        await Promise.all([old, middle, nested]);
        return [events, job.busy];
    }""") == [["start nested", "nested"], False]


def test_cancellation_and_retry_after_synchronous_failure(transport):
    assert transport.evaluate("""async () => {
        const job = transfers.task(), events = [];
        const record = value => events.push(value);
        await job.run(() => { throw Error('failed'); }, record, err => record(err.message));
        const pending = job.run(() => 'stale', record, record);
        job.cancel();
        await pending;
        await job.run(() => 'ok', record, record);
        return [events, job.busy];
    }""") == [["failed", "ok"], False]


def test_slow_drive_listing_keeps_making_progress(transport):
    load_modules(transport, "media-library", "drive-files")
    transport.clock.install()
    transport.evaluate("""() => {
        window.fetch = async (_, {signal}) => new Response(new ReadableStream({start(stream) {
            window.pushText = text => stream.enqueue(new TextEncoder().encode(text));
            window.finish = () => stream.close();
            signal.onabort = () => stream.error(signal.reason);
        }}));
        window.result = driveFiles.list("root", "fake").then(files => files.length, e => e.message);
    }""")
    for chunk in ['{"files":[', '{"id":"a","name":"lecture.mp3"}', ']}']:
        transport.clock.fast_forward(15_000)
        transport.evaluate("chunk => pushText(chunk)", chunk)
    transport.evaluate("finish()")
    assert transport.evaluate("result") == 1


def test_html_failure_is_readable_on_a_phone_and_uses_same_origin_credentials(app):
    app.set_viewport_size({"width": 320, "height": 640})
    result = app.evaluate("""async () => {
        const requests = [];
        window.fetch = async (url, options) => {
            requests.push(options.credentials);
            throw new Error('the request timed out after 30 seconds without progress');
        };
        await downloadRawHtml();
        const notice = document.querySelector('#playNotice').getBoundingClientRect();
        const stage = document.querySelector('#stage').getBoundingClientRect();
        return [requests[0], notice.left >= stage.left && notice.right <= stage.right];
    }""")
    assert result == ["same-origin", True]


def test_drive_query_escapes_folder_and_deduplicates_across_pages(transport):
    load_modules(transport, "media-library", "drive-files")
    query, files = transport.evaluate("""async folder => {
        let query;
        window.fetch = async url => {
            const params = new URL(url).searchParams;
            query = params.get('q');
            const files = [{id:'same', name:'voice.mp3'}];
            return Response.json(params.has('pageToken') ? {files} : {files, nextPageToken:'next'});
        };
        const files = await driveFiles.list(folder, "fake");
        return [query, files.map(driveFiles.recording)];
    }""", "folder\\part'quoted")
    assert query == "'folder\\\\part\\'quoted' in parents and trashed=false"
    assert len(files) == 1 and files[0]["audio"]
    assert "mediaUrl" not in files[0]


def test_surplus_response_bytes_stop_at_declared_size(transport):
    error, counts = transport.evaluate("""async () => {
        const counts = [];
        window.fetch = async () => new Response(new ReadableStream({start(controller){
            for (let i=0; i<6; i++) controller.enqueue(new Uint8Array([i]));
            controller.close();
        }}), {headers:{'Content-Length':'2'}});
        const error = await transfers.buffer('media', {onProgress:n => counts.push(n)})
            .then(() => 'unexpected success', e => e.message);
        return [error, counts];
    }""")
    assert "declared" in error
    assert counts == [1, 2]


def test_cancel_propagates_to_stalled_reader(transport):
    # The response body may stop producing chunks even if fetch has returned.
    result = transport.evaluate("""async () => {
        let cancelled = false, finish;
        const controller = new AbortController();
        window.fetch = async () => new Response(new ReadableStream({
            start(c){ c.enqueue(new Uint8Array([1])); finish = () => c.close(); },
            cancel(){ cancelled = true; }
        }));
        const read = transfers.buffer('media', {
            signal:controller.signal, onProgress:() => controller.abort()
        }).then(()=>'unexpected success', e=>e.name);
        const outcome = await Promise.race([read, new Promise(ok=>setTimeout(()=>ok('stalled'),1000))]);
        if (!cancelled) finish();
        return [outcome, cancelled];
    }""")
    assert result == ["AbortError", True]


def test_many_small_chunks_preserve_bytes_type_and_total(transport):
    result = transport.evaluate("""async () => {
        const bytes = 4096;
        let seen = 0, count = 0;
        window.fetch = async () => new Response(new ReadableStream({
            pull(controller){
                if (count === bytes) return controller.close();
                controller.enqueue(Uint8Array.of(count++));
            }
        }), {headers:{'Content-Length':String(bytes),'Content-Type':'audio/mpeg'}});
        const blob = await transfers.buffer('media', {onProgress:(n,total)=>{
            if (total !== bytes || n <= seen) throw Error('invalid progress');
            seen = n;
        }});
        const values = new Uint8Array(await blob.arrayBuffer());
        return [blob.type, blob.size, seen, values.every((x,i)=>x===i%256)];
    }""")
    assert result == ["audio/mpeg", 4096, 4096, True]
