# Positioner guide

[Overview](../README.md) · [Installation](#installation) · [CLI](#cli) · [Promotional media](promo.md)

Positioner uses [rusty-desktop-icons](https://github.com/s0d3s/rusty-desktop-icons)
on Windows 10 and 11 x64. Desktop work runs outside the GUI thread. Explorer
still controls placement: Auto Arrange can override coordinates and Windows
Snap to Grid can round them. Mixed-DPI and cross-display effects are experimental.

## Quick panel and Studio

Use an empty slot to capture a layout or click a filled card to restore it.
The checkmark indicates that icons match the selected placement strategy
and, if enabled, the saved desktop flags. The squares show a simplified
map of saved positions; nearby icons may share a square. **+ Save** lets
you name a new layout and optionally assign it to a free slot.

Right-click a filled card for instant restore, preview, rename, color,
transition and detach actions. **Update from desktop** replaces the slot's
binding after confirmation and keeps the previous layout in the library.
Each layout can override the panel transition; choose **Use panel selection**
to clear the override. Explicit CLI transitions and **Restore instantly**
take precedence.

If you delete a shortcut, Positioner skips it and restores the remaining
icons without requiring recovery. The saved layout stays intact, so an icon
that returns with the same identity can be restored again. If none of the
saved icons exist, the restore leaves your desktop and Undo point unchanged.
Select the status to see which icons were missing. To receive one tray
notification per affected restore, enable **Settings → Notifications →
Notify when saved icons are missing** (off by default). Failed moves still
trigger recovery, regardless of this preference.

The quick panel opens at the bottom right of the primary display. Drag its
title bar to move it. The minus button hides it to the tray. Click the tray
icon or choose **Show control panel** to bring it back. If a display change
leaves the panel off-screen, Positioner moves it back into view.
The other windows have independent close and resize controls.
Double-click Studio's title to maximize or restore. Select the panel status
to open operation details. **Open Studio** to search and manage layouts.

In **Layouts**, the map shows the displays and icon positions saved in the
snapshot. Cyan marks the primary display. A dashed amber border means the
saved display ID was not found in the current setup. Hover over a display
for its resolution, scale and icon count. Click a display or use **All
displays** to change the view without changing where icons will be restored.
Double-click the map or choose **Expand** for a larger view. Press **Esc**
to leave it or return to all displays. An outline around a marker indicates
overlapping icons. Older snapshots without display data show a simple grid.

* **Transitions**: pick a preset from the gallery or dropdown, edit the X and Y curves, timing, built-in
  effect, intensity, labels and badges. Use **Edit curves** for Bézier handles,
  keyframe points and effect envelopes. Scrub, reverse or play the off-screen scene
  and export a PNG frame. Preview uses current artwork, not wallpaper or
  other windows. Missing items are marked with placeholders. The renderer
  can fall back to immediate placement during live playback.
* **Displays**: choose exact physical pixels, grid planning, fit to work
  area, primary-only placement, or restore only items from one display.
  Grid planning reserves cells, independently of Explorer's grid preference.
  Opt in per layout to restore when that display configuration reconnects.
  Windows display IDs can change across sessions. If they do, save a new
  layout for the current configuration before enabling automatic restoration.
* **Desktop features**: the amber flask groups experimental Interaction and
  Advanced settings. Explorer may ignore them or behave differently across
  Windows versions. Positioner remembers your expansion preference, but
  opens the section when you return with any experimental setting active.
  Collapse it to keep just the active count visible.
* **Settings**: choose instant hide, gathering or a custom transition.
  Under Appearance, change each slot color, hide waves or miniatures, or
  switch to the compact panel. Reduce interface motion affects the UI only,
  not desktop transitions; select Instant to skip desktop animation.
  Configure startup separately; automatic startup restoration defaults to
  instant placement. At sign-in Positioner waits briefly for Explorer to
  populate its icon list. Emptying a startup slot does not change the logon
  command: restoration is skipped with a log warning until the slot is filled
  again. A manual CLI restore of an empty slot still reports an error.
* **Recovery**: After Gather, Positioner waits briefly for Explorer to list
  the icons again. If that fails, use **Studio → Recovery → Recover desktop**
  to retry, even if the icons are already visible in a pile.
  Stop requests that icons stay where they are; it is not Undo.
  If the move already completed, Positioner verifies the result as usual.
  On cancellation, failure or
  partial restoration, inspect the details and recover the original layout.
  To keep the current desktop instead, archive the recovery as a normal
  layout. Archiving a Gather recovery restores temporary arrangement and
  filename settings without moving icons back. Restores that need no changes
  preserve the previous Undo point and do not create a recovery journal.

### Release notifications

  The GUI checks the latest published [GitHub release](https://github.com/s0d3s/Positioner/releases/latest)
  at startup and every six hours. When the release is newer than your installed
  version, an **↑ Update** badge appears next to the Positioner logo. Select it
  to read the release notes, copy the release URL or open it in your browser.
  **Skip this version** hides the badge for that release, even after restarting.
  Checks continue and the next new release will appear automatically.
  There is no automatic download or installation. GitHub drafts and releases
  marked as prereleases are excluded. Offline checks only write to the log.

### Previewing transitions

Studio's **Transitions** page renders an off-screen scene. It never moves
desktop icons. The inspector moves into a drawer in smaller windows.

- **Fit content** frames both endpoints and the movement path together so
  the camera stays still while playing. Use **Refresh** after rearranging
  icons or changing artwork. The scene is reused while scrubbing.
- **Full desktop** shows display boundaries, including displays to the left
  or above the primary screen. Select a display to focus on its targets.
- **Effect showcase** uses up to 12 current icons in example arrangements.
  These are demonstrations, not changes to the layout. Some patterns
  intentionally cross or gather icons.

Scroll over the viewport to zoom, drag to pan, or double-click to fit.
With the viewport focused, **Space** plays or pauses, **Home/End** jump to
the endpoints, **Left/Right** step by 1/30 second, **Ctrl+0** resets zoom,
**F** expands the viewer and **Esc** leaves expanded mode.

**Preview settings** controls the background, detail and quality independently
of the saved transition. Auto hides labels or badges when icons get small
and uses schematic markers at the smallest scales. Hover for a file name.
Preview labels are drawn separately, shortened or omitted if they would
overlap; live Explorer labels and their shader effects can differ. Distances
for timing are measured before scaling. PNG export captures the complete
transparent scene, not the viewer background or zoom crop. Its own quality
budget is set under **Import & export**.

### Transition presets

Use **Save as preset** or import/export a JSON preset. Legacy Python callbacks
are not executed. The following is a complete example:

```json
{
  "id": "arc",
  "name": "Arc",
  "ms": 650,
  "curve": "bezier",
  "bezier": [0.25, 0.1, 0.25, 1],
  "curveY": "keyframes",
  "keyframes": [[0, 0], [0.6, 0.85], [1, 1]],
  "effect": "silk-flow",
  "intensity": 0.65,
  "labels": true,
  "badges": true
}
```

Advanced JSON accepts `duration: "distance"` with `speed` (pixels per
second), `minMs` and `maxMs`, spring `damping`, `stiffness` and `mass`,
`bounces` and `decay`, and an effect `envelope` of time/strength pairs.
`overrides` maps icon IDs to individual motion or effect options. Only named
built-in effects are accepted in imported JSON, never shader or Python source.
**Load HLSL** is a separate session-only override for reviewed local shaders.
It requires confirmation, pauses automatic display switching, and clears on
hide/show, recovery, undo, flag changes or exit. Untrusted shaders can freeze
the display. A session override is never saved or exported with a preset.

### Existing installations

Keep `configs` beside the application. Existing `app_config.json` and
`snapshots_data.json` are read directly; each gets a `.bak` before its first
rewrite. Slot bindings retain their snapshot hashes. New layouts include
monitor geometry and a preset ID. Legacy locked HiddenPoint/RestorePoint pairs
appear under Recovery. `recovery.json` is written before hiding or moving icons,
and `undo.json` records the previous layout after a verified restore. Back up
the whole folder before downgrading. Only one instance may use a configuration
at a time.

## Installation

Download the installer or portable ZIP from the
[latest release](https://github.com/s0d3s/Positioner/releases/latest).
Run the installer or extract the whole archive to a writable folder.
See [Existing installations](#existing-installations) before upgrading.

Both distributions include Positioner's [AGPL-3.0 license](../LICENSE)
and [third-party notices](../licenses/NOTICES.txt). Keep the `licenses`
directory, `frozen_application_license.txt` and the font license under
`lib\src\positioner_ui\fonts` with the application.

### Run from source on Windows

Install [uv](https://docs.astral.sh/uv/getting-started/installation/)

Use x64 CPython with a published wheel (3.9-3.14 for the pinned engine).
The prebuilt wheel needs no Rust or C++ compiler. For a safe mock UI:

```powershell
uv run --locked python -m tools.ui preview --all
uv run --locked python -m tools.ui preview --scenario all-slots-filled
uv run --locked python -m tools.ui preview --scenario custom-gather
uv run --locked python -m tools.ui preview --scenario transition-preview
uv run --locked python -m tools.ui preview --scenario dense-preview
uv run --locked python -m tools.ui preview --scenario layout-displays
uv run --locked python -m tools.ui preview --scenario layout-mismatch
uv run --locked python -m tools.ui preview --scenario update-available
uv run --locked python -m unittest discover -s tests
```

To launch the **real desktop application**:

```powershell
uv run --locked python main.py
```

### CLI

Slots are zero-based. `--exit` skips the GUI but **still performs actions**.
Use `--list-transitions` to list IDs without accessing Explorer. Example
commands for the installed application:

```powershell
Positioner.exe --list-transitions
Positioner.exe --save-slot 0 --exit
Positioner.exe --restore-slot 0 --restore-transition smooth --exit
```

For headless actions, exit codes are 0 for success (including skipped missing
icons), 1 for failure and 2 for partial restoration. The application logs to
`logs\runtime.log`.

`uv run --locked --group build python setup.py build` creates the standalone
application in `build\exe`. The freeze step uses relative Python source
filenames and omits the build hostname. Run
`uv run --locked --group build python -I -S tools\check_frozen.py build\exe`
with the same Python version before packaging. It checks loose and archived
bytecode for absolute source paths, checks build constants and required
licenses, then loads presets, Qt windows and the tray menu with a fake
desktop. It does not exercise Explorer or install the application.
