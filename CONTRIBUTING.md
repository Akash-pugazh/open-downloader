# Contributing

Open Downloader runs on loopback on Linux (including WSL 2) and Windows. Start with the [README](README.md), then run `python -m unittest -v`. For UI changes, run the optional `maintenance/browser_smoke.py` check against a local instance and verify keyboard and narrow-screen use. The browser test mocks download jobs by default.

Keep the frontend dependency-light and the local service bound to `127.0.0.1`. Use synthetic data or media you have permission to download in tests. Do not include downloads, session tokens, browser cookies, playlist history, or local logs in issues or pull requests. Explain what changed and what you verified. Open an issue first for substantial dependency, security-model, or user-flow changes.

By contributing, you agree to license your contribution under the project's [MIT License](LICENSE).
