# FrameCue

Play local or linked audio and video with **synced subtitles**, **responsive timecode**, and a **constant metadata overlay**, all rendered
inside a single self-contained HTML file. Built for **sharing a Chrome tab** over Google Meet,
Zoom, or any screen share — because the subtitles and metadata are drawn into the page, they
show up in the shared view (unlike OS-level captions or a separate window).

FrameCue is the playback companion to **[FrameCut](https://nipunbatra.github.io/framecut/)**, which trims Drive videos and saves metadata sidecars.

**▶️ Live app:** https://nipunbatra.github.io/framecue/app.html
**📖 Docs:** https://nipunbatra.github.io/framecue/

[Release history](changelog.md) · [Published changelog](https://nipunbatra.github.io/framecue/changelog.html)

## Demo

A ~37-second **linear-regression explainer** narrated with **Gemini TTS**, with synced subtitles and a constant metadata overlay, lives in [`demo/`](demo/). It ships in **three background styles** — all sharing the same narration/subtitles — so you can see how the subtitle overlay reads on different content:

- `demo-lecture.mp4` — dark [Manim](https://www.manim.community/) animation (3Blue1Brown-style)
- `demo-lecture-light.mp4` — the same animation on a **light** background
- `demo-lecture-slides.mp4` — a **light lecture-slides** montage

On the **[live page](https://nipunbatra.github.io/framecue/#demo)** you can switch between them and cycle the **subtitle background** (`g`) — the effect is most visible on the light clips. Or open any `demo/*.mp4` (with its sibling `.vtt`/`.json`) in the app.

https://github.com/nipunbatra/framecue/raw/main/demo/demo-lecture.mp4

## Features

- **Auto-matched files** — open a folder or ZIP and each recording finds its same-named `.vtt`/`.srt` subtitles and `.json`/`.txt` metadata.
- **Local and linked media** — play local files, YouTube links, public or privately selected Google Drive files, and direct HTTP(S) media URLs.
- **Safer remote playback** — stream with browser preloading, or explicitly buffer the full remote file in memory before playback; blocked full-buffer requests fall back to streaming.
- **Constant metadata overlay** — title, date, or any fields stay on screen for the whole clip.
- **Synced subtitles** — custom WebVTT/SRT renderer, resizable and repositionable for a shared screen.
- **Live timecode** — always-visible `current / duration` readout.
- **Responsive overlays** — metadata, subtitles, and the timer adapt to the actual video area while retaining manual size controls.
- **Presentation mode** — one key hides the UI so the video fills the tab.
- **Local-file privacy** — selected files stay in your browser and are never uploaded. Linked videos naturally connect to their source host.

## Usage

### Play a ZIP without extracting it

Choose **Pick files** and select the downloaded ZIP, or drop the ZIP onto the player. Pick a recording in the library. Captions and metadata match by folder and base name inside the ZIP. This works offline and keeps the archive on your device. Selecting a folder leaves any ZIP backups inside it unopened.

On Windows, only the ZIP itself needs a path the browser can read. If necessary, save it directly in Downloads. The paths inside it can exceed 260 characters.

Select same-named ZIPs together to keep both. The library labels them `course.zip`, `course.zip (2)` and so on in selection order. Opening `course.zip` again refreshes the first copy and removes recordings and attachments that disappeared from it. If FrameCue cannot read a ZIP directory, it keeps the previous copy and imports other readable files in the selection.

- FrameCue reads the directory first and opens only the selected recording and its attachments. For large videos, use **Store** when making the ZIP. Stored media is seekable directly in the archive. For files over 8 MiB the player skips the full checksum scan so playback can start immediately.
- **Deflate** recordings decompress into a temporary browser blob before playback. The limit is 1 GiB per decompressed recording. Switching recordings cancels the previous read. Each attachment is limited to 8 MiB.
- Each ZIP or ZIP64 archive can have up to 10,000 entries and an 8 MiB directory. Select up to 10,000 supported files across ZIPs at once. Use UTF-8 names. Extract encrypted, split or unsupported archives locally. ZIPs inside ZIPs stay unopened.

### Local audio and video

**Audio recordings** work with the same subtitles, metadata and timecode as video. Choose files, drop a folder, paste a direct link or browse Drive. Presentation mode hides the audio filename. In a folder, a matching video takes priority over audio.

FrameCue accepts MP3, MPEG/MPG, AAC, M4A, WAV, FLAC, Ogg, Opus and other files identified as audio or video by the browser. The browser decodes the actual tracks. A file named `talk.mpeg` may contain playable MP3 audio, older MPEG Layer II audio or MPEG video that needs conversion. If playback fails, try exporting locally to MP3 or H.264 MP4. Renaming the extension does not convert a codec.

Name files with the **same base name** and put them in a folder:

```
my-folder/
├── talk.mp4      ← video (or talk.m4a for audio)
├── talk.vtt      ← subtitles  (optional, or talk.srt)
└── talk.json     ← metadata overlay  (optional, or talk.txt)
```

`talk.json` renders as `key: value` lines:

```json
{
  "Lecture": "Linear Regression — Introduction to ML",
  "Topic": "Fitting a line to data",
  "Date": "30 Jun 2026"
}
```

A plain `talk.txt` is shown verbatim.

> **Don't want to hand-write JSON?** Click **✎ New metadata** in the app — add fields with a live preview, then download a ready-to-use `.json` (named to match your video) or apply it to the current clip instantly.

### Linked videos

Click **＋ Add link** and paste any of these — or drag a supported URL onto the page:

- a YouTube URL or 11-character video ID;
- a Google Drive **file** link;
- a direct `http://` or `https://` video URL, including signed URLs with query parameters.

Google Drive and direct links use the native HTML video player, so custom subtitles, metadata, the timecode, seeking, and keyboard playback controls work the same way as with a local file. YouTube uses its official embedded player with the overlays drawn above it.

#### Google Drive files

1. Upload an ordinary video file such as MP4/H.264 (a Google Vids project itself is not a video blob).
2. Set **General access → Anyone with the link → Viewer**.
3. Make sure viewers are allowed to download the file.
4. Paste the `/file/d/…/view` sharing link into **＋ Add link**.

Drive folder links are intentionally rejected: add the individual video file link. Organization policies, disabled downloads, private files, and Drive quota/rate limits can prevent browser playback; the app then shows a link back to the original Drive file.

#### Private Google Drive

Private Drive access uses **Sign in with Google**, the Drive REST API, and the read-only `drive.readonly` scope. The app can list Drive file names and folders so you can browse to a recording, and it can download the file you select. It cannot upload, edit, share, or delete Drive files and does not request Gmail access. Access tokens remain in memory and disappear on reload. **Menu → Disconnect Google Drive** revokes the grant.

The hosted app is already configured with the same public, origin-restricted Web OAuth client used by [FrameCut](https://github.com/nipunbatra/framecut). No API key is required, and visitors never need to enter an OAuth identifier. The normal flow is simply **Menu → Open from Google Drive → Continue with Google**.

A fork on a different web origin needs one-time Google Cloud configuration:

1. Create or select a Google Cloud project.
2. Enable the **Google Drive API**.
3. Configure the Google Auth consent screen and add this repo's [`privacy.html`](privacy.html) URL.
4. Create an **OAuth client ID → Web application**. Add the exact app origins under **Authorized JavaScript origins**, for example:
   - `https://nipunbatra.github.io`
   - `http://localhost:5173` for local development
5. Replace `GOOGLE_OAUTH_CLIENT_ID` in [`app.html`](app.html) with that deployment's public Web client ID.

The client ID is public and must be present in browser source, but it should remain origin-restricted in Google Cloud. Never put a client secret, API key, access token, refresh token, `oauth_credentials.json`, or token pickle into this repository. In particular, the desktop credentials from `video-process` cannot be reused by this static web app; they use a different OAuth client type and contain secret/refreshable material.

The in-app browser uses read-only `files.list` requests and filters the result to folders, audio and video files. Playback uses `files.get?alt=media` with the short-lived access token. Since a native `<video>` request cannot attach that OAuth header, the selected file is fully buffered into a temporary browser blob before playback. The same 1 GB guard applies. Download larger private videos locally first. Each folder is limited to 100 pages or 10,000 distinct playable files and subfolders, whichever comes first.

#### Buffering remote video

Remote links stream with `preload="auto"` by default, so the browser buffers ahead without waiting for the entire file. For a fragile connection, enable **Buffer the full remote file before playing** in the link dialog. The app downloads into a temporary in-memory blob, reports progress, caps the allocation at 1 GB, and aborts it if you switch videos.

Full buffering requires the remote host to allow cross-origin browser downloads (CORS). If it does not, the app explains why and falls back to ordinary streaming. After 30 seconds without download progress, FrameCue tries ordinary streaming for public links. For a private Drive file it shows an error and keeps the file private. Select the recording again to retry. YouTube controls its own buffering. Buffered blobs disappear when the tab closes or another source replaces them.

#### Matching sidecars to linked video

Match the YouTube or public Drive ID, or use the filename for private Drive selections and direct URLs.

- **Metadata** — easiest: **✎ New metadata → Apply to current** (and **Download .json** to keep it for next time). Or add a same-named `.json` via **Pick files** / drag & drop.
- **Subtitles** — add a same-named `.vtt` or `.srt`. YouTube's own captions aren't accessible from an embed, so bring your own sidecar.

YouTube notes:

- Works on the **[hosted app](https://nipunbatra.github.io/framecue/app.html)** or any http-served copy. YouTube refuses to play inside a page opened as a **local file** (`file://` sends no referrer → YouTube error 153) — if you downloaded `app.html`, serve it first: `python3 -m http.server 5173`, then open `http://localhost:5173/app.html`. Local videos are unaffected either way.
- Videos whose owner disabled embedding won't play (YouTube error 150/101).
- Keyboard shortcuts work while the embedded player isn't focused.

Then:

1. Open the app and click **Pick folder** (or drag a folder onto the page).
2. Click a video in the sidebar — subtitles and metadata load automatically.
3. Share the **Chrome Tab** in Meet/Zoom and tick **“Also share tab audio.”**

> Playback uses the browser's codecs — **MP4 (H.264)** and **WebM** are safe. `.mkv`/`.avi` may not decode in Chrome.

**If a recording shows as empty on Windows**, open the original ZIP directly with **Pick files**. For loose files, move the recording and its attachments to a short folder such as `C:\Media\02-05\` and select them again. If needed, shorten all the filenames together, keeping the same base name for the recording, captions and metadata. Periods inside a title are fine. If File Explorer also shows zero bytes after extraction, download the individual recording again.

In our Windows Chrome and Edge tests, a file with a 259-character full path was readable. At 260 characters the browser reported zero bytes for the same recording. This can affect just one attachment because `.json` adds one more character than `.mp4`. Some folders can appear empty in the picker. The exact limit may vary.

## Adjust subtitles during playback

Use **Menu → Overlay controls** or press `z` to show captions earlier and `x` to show them later. Each step shifts the captions by 0.25 seconds, up to one minute either way. Press `0` to reset. The adjustment stays with the recording while you switch clips. Replacing the recording or subtitle file, or reloading the page, clears it. The original files and player clock stay unchanged.

## Keyboard shortcuts

| Key | Action |
|-----|--------|
| `Space` or `k` | Play / pause |
| `j` / `l` | Back / forward 10 seconds |
| `z` / `x` / `0` | Subtitles earlier / later / reset |
| `m` | Metadata on / off |
| `s` | Subtitles on / off |
| `t` | Timecode on / off |
| `b` | Subtitles bottom / top |
| `g` | Overlay background — subtitles, metadata & timecode (box → lighter → faint → frosted → no-box) |
| `+` / `−` | Subtitle size |
| `]` / `[` | Metadata size |
| `.` / `,` | Scale all overlays up / down |
| `v` | Move mode — drag any overlay anywhere (double-click to reset) |
| `p` | Toggle presentation mode. Press `Esc` or use **Exit** to leave. During playback, Exit hides after 2.5 seconds. Move the pointer, tap or pause to bring it back. |
| `⇧→` / `⇧←` | Next / previous video |

## Run locally — just download one file

There's nothing to install. Local files are not uploaded; remote links connect only to the host you supplied. The whole app is the single file [`app.html`](https://raw.githubusercontent.com/nipunbatra/framecue/main/app.html). Download it from **Menu → Download raw HTML**, or use the commands below.

**1. Download `app.html`**

- **macOS / Linux:**
  ```bash
  curl -O https://raw.githubusercontent.com/nipunbatra/framecue/main/app.html
  ```
- **Windows (PowerShell):**
  ```powershell
  iwr https://raw.githubusercontent.com/nipunbatra/framecue/main/app.html -OutFile app.html
  ```
- **Or no command line:** open the [raw file](https://raw.githubusercontent.com/nipunbatra/framecue/main/app.html), then **Save Page As… → `app.html`**.

**2. Open it in Chrome**

- **macOS:** `open -a "Google Chrome" app.html`
- **Linux:** `google-chrome app.html`  *(or `xdg-open app.html`)*
- **Windows:** `start chrome app.html`  *(or just double-click the file)*

> A Chromium browser (Chrome, Edge, Brave) is recommended — **Pick folder** and **"share tab audio"** work best there. Google authorization requires an authorized HTTP(S) origin, so use the hosted app or serve the downloaded file with `python3 -m http.server 5173`; it cannot run from `file://`.

Then point the app at a folder of videos (see [Usage](#usage)). It all runs inside the browser tab: no server, no sign-up, no upload.

*Developers:* you can still `git clone` the repo if you want the source, demo files and tests. The test suite (pytest + Playwright driving Chrome, Edge, Brave on macOS or Playwright Chromium, with YouTube and remote media mocked) runs with:

```bash
uv run --with-requirements requirements-dev.txt pytest tests/ -q          # full suite
uv run --with-requirements requirements-dev.txt pytest tests/ -q --webkit # alternate browser engine
uv run --with-requirements requirements-dev.txt pytest tests/ -q --live   # + real YouTube embed
```

For WebKit, first run `uv run --with-requirements requirements-dev.txt playwright install webkit`. The full media suite needs a browser and system with the demo codecs installed. The optional live YouTube test uses Google Chrome.

Run `uv run --with-requirements requirements-dev.txt pytest tests/test_local_paths.py tests/test_zip.py -q` to check local files, folders and archives. The tests create temporary recordings from the bundled demo, including a stored ZIP over 260 MiB. Windows CI runs ZIP, path, playback, library, transfer and remote media tests separately in Chrome and Edge alongside the full Linux suite. To require a specific browser, add `--chromium-channel chrome` or `--chromium-channel msedge`.

After Pages deploys, run `uv run --with-requirements requirements-dev.txt pytest tests/test_release.py -q --deployed` from the deployed revision. It compares the published HTML and Markdown files byte for byte, plays local audio at phone width and seeks through the hosted demo. Use `pytest tests/ -q --deployed` in the same environment to exercise all HTTP tests and long-path imports against Pages. Isolated scripts and standalone file checks still run from the checkout. To repeat the Linux and Windows jobs against Pages, run `gh workflow run test.yml --ref main -f deployed=true` after the deployment finishes.

See the [privacy policy](privacy.html) for the exact Google user-data handling and retention behavior.

## Working on the player

Edit `app.html` directly. The named script blocks run in order and the file needs no build step.

| Script | Responsibility |
| --- | --- |
| `media-library` | Recognize file formats, parse links, match attachments and merge recordings. Preserve the current record by object identity across sorting. |
| `sidecars` | Parse and index captions, format time and metadata, and manage independent file reads. Only the latest read for a given attachment may update the display. |
| `transfers` | Manage cancellable tasks and network timeouts. Count bytes, enforce limits and report progress for downloads and Deflate streams. |
| `zip-files` | Index local ZIP and ZIP64 directories, check entry bounds and read selected files on demand. |
| `local-files` | Capture dropped files, walk folders in batches and collect complete ZIP directories alongside loose files. |
| `drive-files` | Validate Drive rows, follow bounded pagination and construct authenticated requests from file IDs. |
| `player` | Own UI state, sign-in, playback, streaming fallback and the visible controls. |

Keep all blocks except `player` independent of the UI. The module tests run their exact contents in a blank browser page. Give each independent operation its own `transfers.task()`. Call `run(read, apply, fail)` with an asynchronous reader that accepts the cancellation signal and synchronous callbacks that update the UI. Starting a new read cancels its predecessor and ignores late results and errors. Only the Drive module constructs bearer headers.

Use native playback events for clock updates and paused seeks. Only active captions during playback need animation frames. The YouTube iframe lacks a time-update event, so a visible overlay also checks for seeks every 250 ms when the frame loop is off.

For a focused check, run `uv run --with-requirements requirements-dev.txt pytest tests/test_parsing.py tests/test_transfers.py tests/test_library.py -q`. The library tests exercise the assembled player, including out-of-order file reads.

## Maintaining the changelog

Use one entry per release day in `changelog.md`, newest first. Follow the existing `## vYYYY.MM.DD — Title` heading and plain bullet format. Run `python3 scripts/changelog.py` to update the published page and the version in the app menu. Commit all three files together. The browser suite runs `python3 scripts/changelog.py --check` and verifies the newest entry against the menu.

## License

MIT © Nipun Batra
