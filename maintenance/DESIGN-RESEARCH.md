# Design research: a local transfer desk

## Sources and decisions

- [Reddit discussion](https://www.reddit.com/r/reactjs/comments/1ye2mg7/how_do_you_actually_eliminate_aigenerated_ui_slop/): the author was already using many instructions and registries. The useful advice was to reduce conflicting inputs, constrain tokens, compose around real data, and check rendered overflow and hierarchy before asking for subjective critique.
- [Ten design skills article](https://medium.com/coding-nexus/10-skills-that-kill-ai-slop-and-make-your-ui-designs-look-professional-6108f69d72bb): use concrete design intentions and interaction feedback; the article itself advises starting with one or two skills. It is about judging design decisions, not installing every resource.
- **Taken:** Impeccable and Unslop as already-installed design and critique workflows; existing opt-in Taste and UI/UX Pro Max adapters as optional second opinions. Vercel Web Design Guidelines, Emil Design Engineering, and Make Interfaces Feel Better inform the new opt-in Pi finish pass, without importing hooks or live remote instructions.
- **Not installed:** Anti UI Slop, Anthropic Frontend Design, and Hallmark overlap the existing design passes. Stageshow's presentation and landing-page flow does not solve a desktop utility's core workflow. There is no reason to change Pi's model, trust, or tool defaults for this task.

## Before

The previous interface was usable and already avoided gradients, fake charts, and decorative motion. The weak points were generic app chrome: violet applied to nearly every surface, a full-height navigation rail for three destinations, two competing panels at the top, and a destination that only appeared under job history. The empty screen looked more like a dashboard shell than a place to transfer a file.

## Direction

- **Product:** A local Windows utility that transfers linked video and music into folders you can open.
- **Character:** Matter-of-fact, tactile, exact.
- **World:** A media intake desk and its file-transfer receipt. Use faintly warm paper, graphite text, and one evergreen accent. No fabricated impact metrics or marketing hero.
- **Moments:** The transfer slip answers where a pasted link comes from, how it will be saved, and where it will land before submission. Live activity follows it.
- **Signature:** A ruled From / Format / Save to sequence uses actual input and actual paths, not decorative diagrams.

Verification: desktop and mobile screenshots; keyboard and clipboard flows; Spotify detection; queue states and retry; library filtering; and horizontal-overflow assertions on all three views. Unslop methodology by [Damir Sokolovsky](https://heydamir.design/unslop), CC BY 4.0.
