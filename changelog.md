# FrameCue changelog

Versions use the release date in YYYY.MM.DD format. Entries before v2026.12.21 group changes by day from the Git history.

## v2026.12.23 — Reliable imports and shared stream handling

- A damaged ZIP directory no longer blocks other files in the same selection. Reopening a ZIP refreshes its recordings and attachments. Same-named ZIPs selected together keep separate library entries.
- Folder drops preserve relative paths, recover direct files when entry reads fail and stop scheduling batches when a newer selection takes over.
- Local imports, Drive listings, media downloads and attachment reads share cancellation logic. Late results and errors cannot replace a newer selection.
- Downloads and Deflate streams share byte limits and progress reporting. The browser builds the playback blob without retaining a JavaScript array of every chunk. FrameCue rejects excess bytes as they arrive and checks local ZIP and ZIP64 sizes against the directory when the writer supplies them.
- Browser tests cover conflicting archive headers, interrupted folder reads, stalled downloads and thousands of small chunks. The Windows Chrome and Edge suites now include transfer and remote playback tests.

## v2026.12.22 — ZIP playback and long local paths

- Pick files and drag and drop now open local ZIP and ZIP64 archives without extraction. Recordings and attachments match by path inside the archive, so long internal paths do not need Windows filenames.
- The player reads the central directory first. Stored media plays from a seekable slice. Deflate streams only the selected recording into a temporary blob, with progress and cancellation on source changes.
- Compressed recordings are limited to 1 GiB after decompression and attachments to 8 MiB each. FrameCue checks sizes and verifies checksums for Deflate and stored entries up to 8 MiB. Larger stored media skips the full checksum scan.
- Browser tests cover large stored and Deflate recordings, ZIP64 offsets, damaged archives, rapid selection changes, offline downloads and matching captions and metadata across folders.
- The homepage keeps Launch app on the first row and wraps navigation links on small screens. The release test opens the ZIP player from a 320-pixel viewport.
- Local playback errors show recovery steps above the filename. Very long names stay on one line in the error panel, with the full name available on hover and in the library.
- FrameCue suggests a shorter path when a browser reports zero bytes, returns an empty folder or cannot read an attachment. A missing attachment does not stop playback.
- After a zero-byte playback failure, selecting one nonempty file with the same name in a different folder automatically starts that copy. An ambiguous selection leaves the current item in place.
- File drops retain a copy of the browser’s file list until the asynchronous entry reader finishes, so a failed read can fall back to direct files.
- Windows Chrome and Edge tests check full paths from 258 to 261 characters, long filenames, deep folders, Unicode and names that differ only at the end. They verify native file access separately and require playback, captions and metadata after recovery.

## v2026.12.21 — Presentation controls and timecode

- Exit hides after 2.5 seconds of inactivity during playback. Moving the pointer, tapping the player or pausing restores it. Keyboard focus keeps the button visible.
- Elapsed time and duration stay on one line. The clock fits its saved position to the player bounds when its text, scale or available space changes.
- Link, Drive and metadata dialogs share keyboard navigation and focus handling. Reopening a linked recording preserves attached subtitles, metadata and timing adjustments.
- Switching sources and disconnecting Drive cancel pending downloads and release local media URLs. Late progress events cannot replace the current status. Only public sources can fall back to streaming.
- Keyboard shortcuts and menu buttons use the same actions and size limits. Cancelling a touch drag releases its listeners and preserves the last position.
- Metadata preview and playback share a text renderer. JSON export preserves keys that match JavaScript property names and uses the same download helper as the standalone app.
- Drive sign-in and retry share one setup path. Closing a picker invalidates its callbacks, and a late folder response cannot clear a newer session.
- Separated file matching and caption parsing from the player UI. Metadata and subtitles load independently, reuse unchanged files and discard stale reads after edits.
- Updating metadata or detecting audio now refreshes just the current recording’s tags. Google sign-in and YouTube share script loading, timeout cleanup and retry handling.
- Native clock updates follow playback events. Only playing captions request animation frames. Paused seeks and subtitle timing changes still refresh the display.
- Media, Drive listings and standalone HTML downloads share a stream reader. Requests time out after 30 seconds without progress. Media buffering rejects empty or incomplete responses, and download notices leave playback errors visible.
- Drive keeps full filenames, skips malformed rows and deduplicates IDs. Folder browsing stops at 100 pages or 10,000 entries. Authenticated media requests use the Drive API endpoint derived from the file ID.
- Dialogs restore focus to the opening control even when a pointer click leaves focus elsewhere. The browser suite now supports WebKit and can run HTTP tests against the deployed site.
- Added regression tests for idle controls, timer placement, dialog focus, cancelled requests, keyboard controls, metadata export and the separation of private and public requests.

## v2026.12.17 — Audio playback and subtitle timing

- Expanded file selection and Drive browsing to recognize MPEG, AAC, M4A, WAV, FLAC, Ogg and Opus. The browser decodes the tracks, so support still depends on the codec. Audio-only playback shows the recording title and playback state.
- Indexed sorted subtitle cues by their running maximum end time. Binary search now finds the first active cue even when cues overlap. Folder drops read files in bounded batches.
- Added per-recording subtitle offsets in 0.25-second steps, ten-second seeking and touch controls for leaving presentation mode. Fixed mobile presentation sizing and kept audio captions above playback controls.
- Added playback fixtures and deployment checks for the hosted pages, local audio and seeking through the demo.

## v2026.11.30 — MP3 fallback

- Added MP3 playback with matching subtitles and metadata. When a folder contains both audio and video with the same base name, the video takes priority.

## v2026.07.20 — Drive and remote playback

- Added direct media URLs, public Drive file links and a read-only Drive browser for private recordings. Private downloads use an in-memory access token.
- Added streaming and optional full buffering with progress, a 1 GB limit and incomplete-download checks. Private Drive files require authenticated buffering.
- Added responsive overlay sizing, a mobile library and automated browser tests on pull requests and updates to the main branch.

## v2026.07.16 — YouTube playback

- Connected the YouTube iframe player to the same timecode, subtitle and metadata overlays as local files. Added playback error handling and a Playwright test suite with a simulated player.

## v2026.07.06 — Movable overlays

- Added drag positioning and double-click reset for metadata, subtitles and the clock. Added a shared scale control and persisted overlay positions.

## v2026.07.05 — Overlay contrast

- Added six background and text treatments for overlays, including translucent, frosted and outlined styles. Added light and dark demo variants for checking readability.

## v2026.06.30 — Local player

- Introduced the single-file player with local video, matched WebVTT and SRT subtitles, JSON or plain-text metadata, a running timecode and presentation mode.
- Added an in-browser metadata editor, JSON import and export, saved display preferences and a working demo.
