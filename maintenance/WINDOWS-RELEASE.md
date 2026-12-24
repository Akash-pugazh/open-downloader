# Single-file Windows release

## For users

Download **Open-Downloader.exe** from the release's Assets, not the source ZIP. On Windows 10/11 x64, double-click the file. Allow time on first launch for private extraction. The default browser opens `http://127.0.0.1:8765/`. There is no installer, account, system PATH change, sign-in shortcut or extra tool download. Internet is still needed for online media. The Rust launcher includes a private Python runtime because the server port is not yet complete.

Closing the tab leaves transfers running. Run the EXE again to reopen it. To stop it, pause any active jobs and click **Quit app** in the footer. If a source installation already owns the port, the launcher reopens that instance rather than starting a competing server. Stop the old service and remove its Startup shortcut before switching.

For an update, quit the running version and open the new executable. To remove the portable version, quit it, delete the EXE and remove `%LOCALAPPDATA%\OpenDownloader\versions`. Each build caches its own files here. The queue under `%LOCALAPPDATA%\LocalVideoDownloader` and saved media in Videos and Music are separate. Removing the cache does not remove those files.

## For maintainers

Use Python 3.11+, uv and stable Rust on a **build machine** only. Start with a clean checkout on Ubuntu or Debian. `maintenance/build-media.sh` requires MinGW-w64 x86_64 GCC (POSIX variant) and binutils, mingw-w64-common notices, make, NASM, pkg-config, curl and Perl. It downloads verified source archives and builds FFmpeg and ffprobe against one set of shared libraries. This avoids carrying two copies of the codecs. Only the selected media tools and libraries are bundled; this is not a general-purpose FFmpeg distribution. Run the script from a path without spaces. The `Media-Sources.tar` asset also contains the inputs and build script and can be extracted in an empty directory to rebuild these tools without re-downloading the sources.

For a Linux cross-build, set up LLVM's linker as below. Some older GNU linkers produced a Windows startup crash even though compilation passed; always run the packaged self-test on Windows.

```sh
bash maintenance/build-media.sh
rustup target add x86_64-pc-windows-gnu
mkdir -p target/lld
ln -sf "$(rustc --print sysroot)/lib/rustlib/x86_64-unknown-linux-gnu/bin/rust-lld" target/lld/ld.lld
export CARGO_TARGET_X86_64_PC_WINDOWS_GNU_LINKER=x86_64-w64-mingw32-gcc-posix
export CARGO_TARGET_X86_64_PC_WINDOWS_GNU_RUSTFLAGS="-C link-arg=-B$PWD/target/lld/ -C link-arg=-fuse-ld=lld"
```

For a Windows MSVC build, first copy the generated `target/windows-media` directory and `target/dist/Media-Sources.tar` from the Linux build. Then, on either platform, from the repository root:

```sh
python maintenance/package.py
```

This produces `target/dist/Open-Downloader.exe`, `Open-Downloader.exe.sha256` and `Python-Sources.tar`. Ship both source tar files with the EXE and checksum in Releases. The `release/` directory in the branch contains a copy of the tested EXE and checksum. Verify both with `cd release && sha256sum -c Open-Downloader.exe.sha256` and compare with the published asset. Do not edit a published build in place; use a new version for changes. Only the enumerated application files, purpose-built tools, verified upstream binaries and locked Windows wheels go into the EXE. Do not package a working checkout, personal data, logs or credentials. Rebuild to update dependencies. To refresh the Windows wheel lock after reviewing `requirements-spotify.txt`:

```sh
uv pip compile requirements-spotify.txt --no-config --python-platform windows --python-version 3.14 --only-binary :all: --no-header --no-annotate --no-python-downloads --generate-hashes -o maintenance/windows-requirements.lock
```

On Windows check the actual asset, not just the launcher stub. This runs a temporary extraction, offline tool/import checks and two local server launch/quit cycles without opening a browser:

```powershell
$p = Start-Process .\target\dist\Open-Downloader.exe -ArgumentList '--self-test' -Wait -PassThru
if ($p.ExitCode -ne 0) { throw 'Package self-test failed' }
```

Before publishing: verify the hash, test first and second launch on a clean Windows profile, quit/reopen, saved queue and Explorer selection. Check any signing or distribution requirements. Unsigned development builds can trigger Windows reputation warnings. Never instruct users to disable security protections.

## Third-party components

The application source is MIT licensed. Bundled components retain their own licenses. The build pins SHA-256 for each upstream archive and requires wheel hashes. The ZIP payload hash is embedded in the Rust executable; this detects corruption, not publisher identity.

- [CPython 3.14.11](https://www.python.org/downloads/release/python-31411/): embeddable x64 distribution, `runtime/LICENSE.txt`.
- [Deno 2.9.10](https://github.com/denoland/deno/tree/v2.9.10): `tools/deno-license.txt`.
- [FFmpeg 9.1](https://github.com/FFmpeg/FFmpeg/tree/74e4393595cf2b5857f0da925c4e0dd74ea306e5) with LAME 3.100, Opus 1.5.2 and zlib 1.3.1: license files in `tools`, matching source archives and build instructions in `Media-Sources.tar`. FFmpeg and ffprobe run as separate processes. Their shared DLLs can be replaced inside the extracted `tools` directory. See [FFmpeg licensing](https://ffmpeg.org/legal.html).
- The MinGW-w64 runtime `libwinpthread-1.dll` is accompanied by its package notices in `tools/MinGW-LICENSE.txt`.
- [yt-dlp](https://github.com/yt-dlp/yt-dlp), [spotDL](https://github.com/spotDL/spotify-downloader) and their Python dependencies: exact versions in `windows-requirements.lock`, package metadata and included license files under `runtime/Lib/site-packages`.
- `Python-Sources.tar` contains upstream source distributions of Mutagen, Unidecode, pykakasi and certifi. The included Python code is also available directly under `runtime/Lib/site-packages`.
- Rust launcher dependencies are recorded in `Cargo.lock` in the release source, with license texts in `Rust-notices.txt` in the extracted application directory.
