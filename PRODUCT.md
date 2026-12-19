# Open Downloader

## Product

An open-source Windows media downloader for a single local PC user. Paste a URL from a supported site, choose a video or audio output, and manage the resulting jobs and files from the same browser workspace. Batch links, optional playlists, format inspection, and subtitle/metadata controls remain available.

## Platform and stack

Browser UI served on loopback by the existing Python standard-library server, using yt-dlp, FFmpeg, and Deno. Keep the dependency-light Windows sign-in setup, existing download folder, no remote accounts in the UI, and no network binding. The redesign remains in native HTML, CSS, and JavaScript (existing stack).

## Success

Make the frequent path (paste a link and download) fast without sacrificing the controls power users need. Show pending and actual processing states, distinguish finished and failed work, make retry discoverable, and make the local files easy to find. Desktop first with keyboard and narrow-screen support. The first view should be a simple download tool, not a promotional page or a crowded dashboard.

## Constraints

Do not imply that every website or stream is supported. Spotify track, album, and playlist links use spotDL to search independent audio sources; Spotify is used for metadata only. Sources are tried in order, and unmatched tracks result in a partial or failed job rather than a false completion. Do not publish the localhost service or user download data.
