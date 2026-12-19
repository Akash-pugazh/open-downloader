# Open Downloader design system

Open Downloader is a local utility, not a landing page. Its home screen is a single download form, with Queue and Library in the header. Keep advanced controls available but collapsed. Use the inline **Source / Output / Save to** receipt to check the operation before submitting. Recent jobs are real and subordinate to the form.

- **Palette:** work surface `#f5f6fa`, form `#fff`, text `#171e30`, secondary text `#4c566c`, action blue `#274bc4`, and route surface `#eef2ff`. Status colors always accompany text.
- **Type:** Segoe UI with system fallback. Use a compact heading and readable labels, tabular numerals for counts, and monospace only for tool logs and shortcuts.
- **Controls:** Native inputs, radios, selects, and details. Selected output shows a checkmark as well as a surface change. Keep label and error associations, focus rings, and usable controls on narrow screens.
- **Responsive:** The three-column transfer receipt wraps before it clips. The main action takes the full row on phones. Queue and Library keep their original operations without squeezing widths.
- **Assets:** The open-tray mark is original SVG; no remote imagery, fonts, or tracking. No decorative motion.

See [DIRECTION.md](DIRECTION.md) for intent and `maintenance/browser_smoke.py` for interaction and viewport checks. Earlier research and Unslop attribution are in [maintenance/DESIGN-RESEARCH.md](maintenance/DESIGN-RESEARCH.md).
