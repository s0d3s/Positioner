<div align="center">

[![Positioner — Your desktop. In perfect motion.](https://s0d3s.github.io/Positioner/media/readme/banner.webp)](https://s0d3s.github.io/Positioner/)

# Positioner — Save and restore Windows desktop icon layouts

**Windows moved your icons? Put them back in one click.**

Positioner is a free, open-source desktop icon layout manager for Windows 10 and 11.
Save icon positions, switch between snapshots and hide icons for a presentation.

**[Download for Windows](https://github.com/s0d3s/Positioner/releases/latest)** · **[Try the browser demo](https://s0d3s.github.io/Positioner/#demo)** · **[Quick start](#save-your-first-layout)**

![Windows 10 and 11 x64](https://img.shields.io/badge/Windows_10_%26_11-x64-157ba3)
[![Latest release](https://img.shields.io/github/v/release/s0d3s/Positioner)](https://github.com/s0d3s/Positioner/releases/latest)
![Downloads](https://img.shields.io/github/downloads/s0d3s/Positioner/total)

**In the download:** Save and restore snapshots, use quick slots and hide or show icons.<br>
**In the preview:** Studio, shader effects and automatic restore when displays reconnect.

[![Scattered icons dissolve and reappear on the left for Work, on the right for Focus and across the top for Play](https://s0d3s.github.io/Positioner/media/readme/hero.webp)](https://s0d3s.github.io/Positioner/#demo)

*Preview with sample icons. [Try restoring the desktop yourself](https://s0d3s.github.io/Positioner/#demo) — no installation or access to your desktop.*

</div>

## Save your first layout

1. [Download Positioner](https://github.com/s0d3s/Positioner/releases/latest) for **Windows 10 or 11 x64**. Run the installer or extract the entire portable ZIP to a writable folder.
2. Arrange your desktop icons the way you like.
3. Save a snapshot and assign it to a quick slot.
4. Click that slot whenever you want the layout back.

Save **before** a shuffle. Positioner restores a layout you captured, not an arrangement Windows has already forgotten.

## One desktop, different jobs

| When you… | Use Positioner to… |
| --- | --- |
| Restart Windows | Restore a saved layout manually or at sign-in. |
| Unplug a monitor | Switch between [laptop and desk layouts](https://s0d3s.github.io/Positioner/guides/multiple-monitor-layouts.html). |
| Share your screen | Hide desktop icons, then show them again. |
| Change projects | Keep different arrangements and switch with a quick slot. |

## Preview: desktop icons in motion

[![Native close-ups: Disintegration and Silk above Vortex and Digital](https://s0d3s.github.io/Positioner/media/readme/gallery.webp)](https://s0d3s.github.io/Positioner/#motion)

Watch a folder dissolve into particles and reassemble at its saved position.
[Slow down Disintegration, Silk, Vortex or Digital](https://s0d3s.github.io/Positioner/#motion)
and compare each with Smooth. Prefer no animation? The next Windows version also offers **Instant** placement.

### Design a transition in Studio

[![Studio curve editor and off-screen transition timeline](https://s0d3s.github.io/Positioner/media/readme/studio.webp)](https://s0d3s.github.io/Positioner/#studio)

Edit curves and keyframes, then scrub the timeline without moving your icons.
Share a [JSON preset](docs/guide.md#transition-presets), automate a [CLI restore](docs/guide.md#cli)
or undo a verified move. [Explore the preview guide](docs/guide.md).

## Frequently asked questions

**Does Positioner back up my files?**

No. A snapshot records desktop icon positions, not file contents. [How to save and restore positions](https://s0d3s.github.io/Positioner/guides/save-desktop-icon-positions.html).

**Why do icons move after a restore?**

Explorer's Auto arrange icons can override placement. Align icons to grid can round coordinates.
[Check Windows settings](https://s0d3s.github.io/Positioner/guides/desktop-icons-keep-moving.html).

**Can I use multiple monitors?**

Save a layout for each setup. The preview adds display planning and opt-in restore on reconnect.
Display IDs can change, and mixed-DPI and cross-display effects are experimental.

**Do I need to install Positioner?**

No. Choose the portable ZIP from the release assets. The browser demo uses sample icons only.

## Get Positioner

**[Download the latest release and read the changelog](https://github.com/s0d3s/Positioner/releases/latest)**.
Upgrading? [Keep your existing layouts](docs/guide.md#existing-installations).

[Report a problem](https://github.com/s0d3s/Positioner/issues) · [Run from source](docs/guide.md#run-from-source-on-windows) · [Generate promo media](docs/promo.md) · [AGPL-3.0](LICENSE)
