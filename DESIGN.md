# Open Downloader interface

A local transfer tool, not a dashboard. Use one column (760 px maximum) with a shared left edge for the tray mark, heading, form, results and footer. Use rules between jobs instead of cards, shadows or tinted containers. Never add sample activity to the product.

## What stays visible

- The first screen is the link field, output controls, destination and one filled action. Paste is available when the browser exposes the Clipboard API. The link field supports ordinary paste and Ctrl+Enter even without clipboard permission.
- The field's last line starts as a one-link-per-line hint. When a host is present, the line becomes the source → output preview. Keep the link count beside it. The destination path itself opens the folder. Inspection mode explains why there is no destination.
- Keep the output switch and relevant selects together. The checkmark and outline must convey selection without relying on color. Exact IDs override the resolution cap. Count applied advanced settings even while collapsed. Keep errors near their input and preserve the draft on rejection.
- Only show Recent transfers when there is work or an initial connection error. Use the same title, detail, status and progress hierarchy on Queue. Keep job controls beside their own output and Library actions beside the relevant file. Keep connection status and source attribution quiet in the footer.

## Presentation

Use Segoe UI or the system font, tabular numbers for progress and counts, and monospace for logs. The light palette uses paper `#fafbfc`, graphite `#1c2430` and ink blue `#244db7`. Follow the system dark preference with paper `#16181c`, text `#eef0f4` and blue `#99b8ff`. Status colors accompany text. Keep CSS variables in `app.css` as the palette source of truth. Use the project's own SVGs, no remote fonts or images, and no decorative motion.

On narrow screens, stack the output settings, wrap the preview and give the primary action a full row. Keep touch controls usable and keyboard focus visible. Test both themes, the empty form, long inputs, real error states and populated rows before replacing the current renderer.

See [direction](DIRECTION.md), [design research](maintenance/DESIGN-RESEARCH.md), [browser checks](maintenance/browser_smoke.py) and [Rust migration review](maintenance/RUST-PORT.md).
