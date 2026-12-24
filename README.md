# Open Downloader

An open-source video and audio downloader for Linux (including Ubuntu on WSL 2) and Windows. Paste links, pick an output, and manage downloads from a browser interface at **[127.0.0.1:8765](http://127.0.0.1:8765/)**. It runs on your PC, not on a hosted download service.

- Save supported video or audio links, or inspect their available formats.
- Queue jobs for later, pause and resume, and find saved files in your file manager.
- Optionally match public Spotify playlists to available audio from other sources.

No Docker or Node.js required. The base app uses the Python standard library; optional Spotify support installs spotDL in its own virtual environment.

## Install

### Ubuntu / WSL 2

Run these commands in Ubuntu. On WSL, keep the checkout in your Linux home, not under `/mnt/c`. On other Linux distributions, use the equivalent packages for Python with `venv` and FFmpeg (including FFprobe).

```bash
sudo apt update
sudo apt install ffmpeg python3-venv
mkdir -p ~/projects
git clone https://github.com/Akash-pugazh/open-downloader.git ~/projects/open-downloader
cd ~/projects/open-downloader
python3 -m venv .venv
.venv/bin/python -m pip install 'yt-dlp[default]'
```

Install [Deno for Linux](https://docs.deno.com/runtime/getting_started/installation/) in `~/.deno/bin` or onto your Linux `PATH`. Start the app with `bash run.sh`, then visit **[127.0.0.1:8765](http://127.0.0.1:8765/)**. On WSL, open that same URL in your Windows browser. WSL forwards localhost; no Windows installer, firewall rule, or LAN port is needed.

For background hosting under systemd (optional), with the checkout at `~/projects/open-downloader`:

```bash
mkdir -p ~/.config/systemd/user
cp maintenance/open-downloader.service ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now open-downloader.service
```

Use `systemctl --user restart open-downloader.service` after Python code changes and `systemctl --user stop open-downloader.service` before running it in the foreground. WSL must be running; the service does not launch Ubuntu when Windows starts. Linux queue state and logs are in `${XDG_STATE_HOME:-$HOME/.local/state}/open-downloader`. Video and Spotify files live in your Linux home under `Videos/Online Downloads` and `Music/Spotify Downloads`. On WSL, the app's folder buttons copy the Windows-accessible path for Explorer.

### Windows (native)

From the checkout in PowerShell (no administrator needed; [WinGet](https://learn.microsoft.com/windows/package-manager/winget/) required):

```powershell
git clone https://github.com/Akash-pugazh/open-downloader.git
cd open-downloader
powershell -NoProfile -ExecutionPolicy Bypass -File .\Install.ps1 -Open
```

The installer uses WinGet to locate or install Python, yt-dlp, FFmpeg and Deno. It creates a shortcut in the current user's Startup folder and launches the server. Keep the checkout at the same path, or rerun the installer after moving it. Windows does not run the app while the PC is off, asleep or signed out.

## Workspace

- **Download:** Paste up to eight links. Use **Transfer details** to confirm the source, format, and destination. Queue now or use **Save for later** to create a paused job. Choose Video, Audio, or List formats; Spotify links switch to MP3 automatically. Ctrl+Enter queues from the link field.
- **Queue:** Two distinct Spotify jobs can run at once, alongside one video-site job. Pause, resume, cancel, or retry without losing the original settings. Cancel keeps any existing files. Video transfers resume from partial files when the source supports it. Jobs and recent history are stored locally; after the service restarts, unfinished jobs wait in **Paused** until you resume them.
- **Library:** Find recent video and Spotify media by filename. **Show in folder** selects the file on native Windows, or copies the containing folder path on Linux. On WSL, paste that path into Windows Explorer. Files stay available across app restarts.

## Spotify

Enable the optional, separate spotDL environment once on Ubuntu/Linux:

```bash
state="${XDG_STATE_HOME:-$HOME/.local/state}/open-downloader"
python3 -m venv "$state/spotdl-venv"
"$state/spotdl-venv/bin/python" -m pip install -r requirements-spotify.txt
"$state/spotdl-venv/bin/python" -m pip check
```

Or on native Windows:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\Install.ps1 -EnableSpotify
```

Paste a public Spotify playlist, album, or track link into **Download**. The app switches to **Queue Spotify audio**. Submit Spotify links separately from other sites. Each job saves tagged MP3s and a `playlist.m3u8` under `Music\Spotify Downloads` in a folder named for the Spotify item. No Spotify account or cookies are configured. Use the **Spotify folder** button in Library to find the root folder. Each parallel Spotify job has isolated spotDL temp and cache folders; jobs targeting the same playlist, album, or track wait for one another to prevent output conflicts.

Spotify is the metadata source, not the audio source. If a sound recording is missing or a download fails, the app tries **YouTube Music → YouTube → SoundCloud → Bandcamp**. YouTube is tried immediately when YouTube Music can't match an individual track; later passes cover failed downloads and other sources. The queue distinguishes reading playlist metadata, matching, and processing. A fetched playlist track list is cached locally for up to six hours so retries and fallback passes do not need to fetch it again. A provider that stops reporting activity or writing temporary files for two minutes is stopped so the next one can try. Already saved tracks are skipped on subsequent passes and on retry. **Partial** means at least one track was saved but the requested set did not complete; **Failed** means none was confirmed. The queue shows counts and provider output. Matching is best-effort; it may find a different release or no playable copy. If no eligible source has it, use an authorized download or buy it from the artist. Private playlists and podcasts aren't supported. On resume, completed tracks are skipped and an interrupted track may start again. Suspect unfinished MP3s are preserved in a `.incomplete` subfolder rather than skipped as completed.

## Download options

| Option | Behavior |
| --- | --- |
| Batch downloads | Paste up to eight links, one per line. One video-site job and up to two distinct Spotify jobs can run concurrently. |
| MP4 preferred | Prefer H.264/AAC for compatibility, with other formats as fallbacks. |
| Highest quality | Let yt-dlp select its best streams; merge separate tracks into MKV. |
| Resolution limit | Choose up to 4K, 1440p, 1080p, 720p, 480p or 360p where source resolution is known. No upscaling. |
| Audio only | Extract MP3, M4A, Opus or FLAC. Converting a lossy source to FLAC does not restore lost detail. |
| List formats | Inspect streams without downloading. Open the job's **Show tool output** to see IDs. |
| Exact format IDs | Enter one ID, or a video and audio pair such as `137+140`. IDs vary by video. Overrides the resolution limit. |
| Playlists | Off by default. Set an item limit from 1 to 100 to opt in. |
| Extras | Save English subtitles or thumbnails when available, and optionally embed metadata. |

Site support comes from yt-dlp. Public YouTube, Instagram, TikTok, Vimeo and X links are common examples, not guarantees. Sites can change their APIs or require login; DRM-protected streams aren't supported. The app doesn't read browser cookies. Only download media you have permission to save.

For options outside the UI, run `yt-dlp --help` in a new terminal. To list formats:

```powershell
yt-dlp --paths "$env:USERPROFILE\Videos\Online Downloads" -F "VIDEO_URL"
```

## Maintenance

On Linux, run `python3 -m unittest -v` for offline tests. To update the checkout and yt-dlp, run `git pull --ff-only` and `.venv/bin/python -m pip install --upgrade 'yt-dlp[default]'`, then restart the server. Update Deno and FFmpeg using their installation methods.

On native Windows:

```powershell
python -m unittest -v       # Offline option and HTTP tests
git pull --ff-only          # Update the checkout
powershell -NoProfile -ExecutionPolicy Bypass -File .\Install.ps1 -UpdateTools
```

Run the update when a supported site starts failing. It updates the downloader tools and restarts the app. If the Spotify environment is installed, the update also reconciles it with `requirements-spotify.txt`. Restarting interrupts active jobs. The local `%LOCALAPPDATA%\LocalVideoDownloader\jobs.json` preserves queue entries and recent history; interrupted jobs load paused. Files already downloaded are unaffected. The app does not update itself.

Optional browser verification: with the app running, install Playwright in a separate Python environment, set `CHROMIUM_EXE` to a Chromium executable (or run `python -m playwright install chromium`), then run `python maintenance/browser_smoke.py`. The smoke test mocks job and library requests; it doesn't download media.

To enable CI, authenticate GitHub CLI with workflow permission (`gh auth refresh -h github.com -s workflow`), then move `maintenance/ci.yml` to `.github/workflows/ci.yml` and push. The workflow runs the offline tests and validates PowerShell syntax on pushes and pull requests. Dependabot is configured to check workflow dependencies weekly once the workflow is enabled.

- **Troubleshooting:** Check per-job tool output and `server.log` in the platform's state directory (`%LOCALAPPDATA%\LocalVideoDownloader` on native Windows). If port 8765 is in use, stop the program using it before restarting.
- **Disable auto-start:** Open `shell:startup` in Explorer and delete `Open Downloader.lnk`. To stop it immediately, sign out or end the `pythonw.exe` process running this checkout's `server.py` (not unrelated Python jobs).
- **Keep it local:** Do not bind the server to the network, add a reverse proxy, or expose the port. It is intended for one trusted local user. Queue requests use a same-origin check and session token. The repository does not contain downloaded media or credentials.

## Contributing and license

See [CONTRIBUTING.md](CONTRIBUTING.md) for development and testing, and [SECURITY.md](SECURITY.md) for reporting a security issue. Open Downloader is [MIT licensed](LICENSE). It uses separately installed projects including [yt-dlp](https://github.com/yt-dlp/yt-dlp), [FFmpeg](https://ffmpeg.org/), [Deno](https://deno.com/), and optionally [spotDL](https://github.com/spotDL/spotify-downloader), under their own licenses.
