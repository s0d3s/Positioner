# Positioner launch kit

Use Windows x64, [uv](https://docs.astral.sh/uv/), Git, a stable Rust MSVC
toolchain (Rust 1.88+ with Visual Studio C++ build tools) and a full FFmpeg
build on `PATH` with `ffprobe`, libx264rgb, libx264, libvpx-vp9 and libwebp_anim. Run from the
repository root. No Node build, personal wallpaper, Explorer icon
enumeration or installed copy of Positioner is needed. Check out the matching
[renderer source](https://github.com/s0d3s/rusty-desktop-icons/tree/v0.2.30)
beside Positioner in `..\rusty-desktop-icons`, or set `$env:RDI_SOURCE` to
an existing Git checkout containing the v0.2.30 commit. A different checkout
branch is fine. The build reads the pinned commit, not uncommitted files.

```powershell
uv run --locked python -m tools.promo build --all
uv run --locked python -m tools.promo validate
```

The site is self-contained. For a Pages-like preview, run the following and
open <http://127.0.0.1:8731/>. Stop it with Ctrl+C. Directly opening the HTML
also works for the simulator, but some embedded browsers block local videos.

```powershell
uv run --locked python -m http.server 8731 --bind 127.0.0.1 --directory artifacts\promo\site
```

Open `artifacts\promo\contact.png` and review each capture and social card;
also play the clips and check the desktop, phone layout and reduced-motion
setting before publishing. Artwork, captions and cursor paths are composed at
fixed frame times, not recorded from the screen. Font rasterization, DPI and
encoder builds can still affect pixels and compressed sizes.

## Outputs

| Under `artifacts\promo` | Contents |
| --- | --- |
| `site\media\readme` | 1920 × 600 WebP banner, 30 fps hero and featured close-up, five 24 fps mini-demos and four-shader comparison |
| `site\media` | Mock captures, icons, 1080p60 MP4/WebM hero, eleven stories, fifteen 720p60 studies and a native fidelity report |
| `site\media\frames` | On-demand lossless WebP sheets for the comparison viewer and transparent quick-slot animations |
| `social` | 1280 × 640 GitHub preview, 1200 × 630 Open Graph card, 1600 × 900 release cover, banner, 1080p poster, square, vertical and 1080p60 master video |
| `Positioner-<version>-promo.zip` | Social package; version defaults to `version.json`, or pass `--version v1.2.3` |
| `captures`, `masters` | Source PNGs, diagnostics and lossless 60 fps RGB masters (1440p hero, 720p studies and stories), not for publication |

The site includes `LICENSE.txt` for Positioner and `media\OFL.txt` next
to the Orbitron font. The `site` command refreshes both from the
[project license](../LICENSE) and [font license](../src/positioner_ui/fonts/OFL.txt),
including when the workflow reuses cached media.

Do not commit build products. The README deliberately uses the **same Pages
deployment** as the live demo. Its remote images become available after the
first complete deployment. In GitHub repository settings, upload
`social\social.png` as the social preview and set the About website to
`https://s0d3s.github.io/Positioner/`. The Open Graph card is automatic.

## Iterating

```powershell
uv run --locked python -m tools.promo capture --all
uv run --locked python -m tools.promo banners
uv run --locked python -m tools.promo render hero
uv run --locked python -m tools.promo gallery
uv run --locked python -m tools.promo build --target readme
uv run --locked python -m tools.promo build --target website
uv run --locked python -m tools.promo site
```

`site` refreshes the web files and license texts over a complete build. The two partial
builds are for review, **not deployment**. Use `validate --target readme` or
`validate --target website` for them. Use `--offscreen` for headless capture
checks only; it uses Basic controls. Native mock rendering is the default.
After QML changes regenerate the captures first or use a full build.

Edit [scenes.json](../tools/promo/scenes.json) to change the storyboards.
`moves` are `[time in seconds, destination, preset ID]` and must finish back
at `start` without overlapping. Use `"slot"` for the destination's promo
preset. Optional `panel` times control when the Quick Panel appears and
disappears. `shots` are `[time, capture name]` cuts with
short crossfades. Add the first at zero. Brand colors and the wordmark come
from the app theme.

### Native motion and verification

The stock wheel resolves artwork through Explorer. Instead, [the build helper](../tools/promo/native.py)
exports the exact engine commit into a temporary directory, applies a small
[integration patch](../tools/promo/native/artwork.patch) and builds a private
[artwork binding](../tools/promo/native/artwork.rs). It does not modify the source
checkout, install a replacement wheel or create a desktop controller. The
binding supplies premultiplied BGRA pixels to the same scene evaluator and
Direct3D renderer used by Positioner, with no Shell labels or badges.
Motion specs use the application's preset compiler, including effect envelopes,
padding and seeds. Update the revision in the helper and workflow together
when changing the engine pin. Recheck the patch against that release.

Use hardware Direct3D by default. For a machine without a hardware adapter
use `--warp` to explicitly choose Microsoft's software Direct3D driver, as in
CI. Both execute the engine's shaders. GPU and WARP output need not be bit
identical. There is no fallback to CSS particles or a hand-drawn shader.

The ordered gallery in [timeline.py](../tools/promo/timeline.py) defines
the featured preset (first entry), preview fractions and descriptions. It
renders Disintegration, Silk, Vortex, Digital and Smooth on identical endpoints
for Desktop, Close-up and Coordinated. Work uses the featured effect, Focus
uses Silk and Play uses Vortex. These are demo choices only. The 14-second
hero starts scattered and triggers Work at 1.2 seconds. Its poster is sampled
from that first native transition.

Work puts both columns on the left, Focus moves both to the right and Play
uses two rows at the top. Browser slot maps and the promo mock read the same
saved coordinates from `LAYOUTS`. Run the full build after changing them:
the animation sheets, browser manifest and captured quick panel must match.

Motion Lab starts with a lightweight Disintegration still at 20% progress
(frame 18). It plays once on entry, holds the result and returns to the
still unless the visitor takes control. Reduced motion and browser data
saver disable automatic playback and speculative sheet loading.
The browser samples the same native frames
at 1×, 0.5× or 0.25×. Side-by-side Smooth playback uses the same **normalized**
progress, not the same number of elapsed milliseconds. Fixed desktop routes
also use native frames. Shuffle chooses a different one of three curated
arrangements. Each has native restores to all three slots. Scattering icons
and restoring arbitrary drag positions use the sampled Smooth curve.

For each study the build compares the effect against a disabled-effect control,
then checks lossless master and browser pixels at 0, 10, 25, 50, 75, 90 and
100 percent (nearest frame). Video delivery is compressed, not bit-identical:
the build requires average SSIM of at least 0.98 against the scaled reference.
Use the lossless masters for archival comparisons. `site\media\native.json`
records the driver, engine revision, study scores and asset integrity hashes.
Run a full build before publication; partial builds aren't a release package.

## Publishing

1. Under **Settings → Pages**, choose **GitHub Actions**. Configure required
   reviewers on the `github-pages` environment for a human approval gate.
2. Run **Positioner promo** manually with `all` and publishing off, or open a
   PR. Download the review artifact. Check `contact.png`, the site, native
   diagnostics, every movement loop and the versioned ZIP.
3. Merge to `master`, or dispatch `all` from `master` with publishing enabled.
   Stable release events also deploy and use the release tag on the cover.
   Prereleases and partial manual runs only produce review artifacts.
4. The workflow resolves the visible tag, software metadata and available
   installer and portable filenames from GitHub's latest non-prerelease.
   Missing assets link to the release page
   instead. For a local equivalent pass `--release-json <file>` to `site`
   with a GitHub REST latest-release response.
5. Check the published demo, README images and guide links before announcing
   the release. Submit `https://s0d3s.github.io/Positioner/sitemap.xml` to
   search tools after verifying ownership. Keep [the sitemap](../website/sitemap.xml)
   and canonical URLs in sync when adding guides. Update the preview labels
   in the README and site when Studio or other preview features ship.

For website-only changes the workflow reuses cached media when its rendering
inputs match. The build checks QML warnings, missing assets, invalid scenes,
image visibility, banner bounds, clip dimensions, frame counts, duration,
sampled content and delivery budgets. This does not verify live Explorer
behavior, arbitrary occlusion, artwork rights or visual fidelity. Only the
static `site` directory goes to Pages; release installers are built separately.
