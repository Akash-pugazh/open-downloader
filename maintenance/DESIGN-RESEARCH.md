# Design research: a local transfer desk

## Rust-port interface review

For this utility, use the workspace guidance for layout and the accessibility checklist for acceptance. Use the anti-slop guides as a critique pass, not as additional style systems. The references were reviewed as text; none of their installers, hooks or scripts is part of the app.

| GitHub reference | Decision in this interface |
| --- | --- |
| [Taste Skill: workspaces](https://github.com/Leonxlnx/taste-skill/blob/bada7b70eb0c0f0d59ebfeac5c3022d54646b0eb/skills/taste-skill/subskills/workspace/SKILL.md) and [operations](https://github.com/Leonxlnx/taste-skill/blob/bada7b70eb0c0f0d59ebfeac5c3022d54646b0eb/skills/taste-skill/subskills/operations/SKILL.md) | Work first. Keep settings nearby, distinguish draft from saved jobs, and preserve edits while a request is pending or rejected. |
| [UI/UX Pro Max](https://github.com/nextlevelbuilder/ui-ux-pro-max-skill/blob/813772fca40395c162d07851e652ce9f01d1c0f1/.claude/skills/ui-ux-pro-max/SKILL.md) | Keyboard focus, text contrast, touch controls, responsive layout and inline errors take priority over style presets. |
| [AntiSlopUI](https://github.com/Vanszs/AntiSlopUI) and [Anti-AI-Slop](https://github.com/Krirox/anti-ai-slop-skills/blob/666bdd64d8142cd7f13a298cfecbc8d299f7000f/SKILL.md) | Remove generic panels, repeated instructions and empty activity filler. Make the source → output line specific to the actual request and the destination an actionable path. |
| [Impeccable](https://github.com/pbakaus/impeccable/blob/58fa66eaad7bd67fb51aa1dc0ad2161d1e4d1f4c/.pi/skills/impeccable/SKILL.md) | Treat this as an operational interface. Review the rendered form, expanded options, Queue and Library rather than judging a landing-page mockup. |

**Finish review:** the empty screen now starts with an actionable field, not a card explaining a card. Desktop keeps the default buttons visible without scrolling at 1280 × 800. At phone width the destination comes before the full-width submit. Synthetic records were used to review the queue and file lists. The browser checks cover both palettes, keyboard submission, filtering, retry, error recovery and layout. Native Explorer and real transfers require separate platform testing. No raster assets ship with this change.

## Earlier design research

### Sources and decisions

- [Reddit discussion](https://www.reddit.com/r/reactjs/comments/1ye2mg7/how_do_you_actually_eliminate_aigenerated_ui_slop/): the author was already using many instructions and registries. The useful advice was to reduce conflicting inputs, constrain tokens, compose around real data, and check rendered overflow and hierarchy before asking for subjective critique.
- [Ten design skills article](https://medium.com/coding-nexus/10-skills-that-kill-ai-slop-and-make-your-ui-designs-look-professional-6108f69d72bb): use concrete design intentions and interaction feedback; the article itself advises starting with one or two skills. It is about judging design decisions, not installing every resource.
- **Taken:** Impeccable and Unslop as already-installed design and critique workflows; existing opt-in Taste and UI/UX Pro Max adapters as optional second opinions. Vercel Web Design Guidelines, Emil Design Engineering, and Make Interfaces Feel Better inform the new opt-in Pi finish pass, without importing hooks or live remote instructions.
- **Not installed:** Anti UI Slop, Anthropic Frontend Design, and Hallmark overlap the existing design passes. Stageshow's presentation and landing-page flow does not solve a desktop utility's core workflow. There is no reason to change Pi's model, trust, or tool defaults for this task.

### Before

The previous interface was usable and already avoided gradients, fake charts, and decorative motion. The weak points were generic app chrome: violet applied to nearly every surface, a full-height navigation rail for three destinations, two competing panels at the top, and a destination that only appeared under job history. The empty screen looked more like a dashboard shell than a place to transfer a file.

### Direction

- **Product:** A local Windows utility that transfers linked video and music into folders you can open.
- **Character:** Matter-of-fact, tactile, exact.
- **World:** A media intake desk and its file-transfer receipt. Use faintly warm paper, graphite text, and one evergreen accent. No fabricated impact metrics or marketing hero.
- **Moments:** The transfer slip answers where a pasted link comes from, how it will be saved, and where it will land before submission. Live activity follows it.
- **Signature:** A ruled From / Format / Save to sequence uses actual input and actual paths, not decorative diagrams.

Verification: desktop and mobile screenshots; keyboard and clipboard flows; Spotify detection; queue states and retry; library filtering; and horizontal-overflow assertions on all three views. Unslop methodology by [Damir Sokolovsky](https://heydamir.design/unslop), CC BY 4.0.
