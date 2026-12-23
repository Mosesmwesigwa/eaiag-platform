# Website motion (free tools only)

| Piece | Where | Made with |
|---|---|---|
| Spinning Africa globe (home page) | `eaiag/static/media/globe.mp4` (97 KB) and `globe.jpg` | Blender, rendered once (`tools/globe/`). Land outlines: Natural Earth, public domain |
| Story chart animations | `static/charts/<id>-<hash>.mp4` with a still image | Manim (`eaiag/charts.py`), rendered once per story at drafting time |
| Scroll-linked easing | `eaiag/static/motion.js` (`initScroll`), `site.css` | Plain JavaScript and CSS |
| Country tiles that drop and settle | `eaiag/static/src/tiles.js`, built to `eaiag/static/tiles.js` | three.js (MIT), simple physics written for EAIAG |

Rules kept: Red and Gold on a pure white page, nothing plays off screen, nothing moves for readers who
ask for reduced motion.

## Story charts

A chart is drawn only from the figures already written in a story's reported fact, and only when it
has at least two figures in the same unit (for example three US dollar amounts). Each bar is labelled
with the figure exactly as written and the few words before it. Nothing is estimated or added.

In GitHub Actions the nightly drafting run installs Manim and renders charts for new drafts into
`data/charts`, which is kept on the `data` branch, so later builds only copy them. Locally:
`pip install -e ".[charts]"` (needs Cairo, Pango and ffmpeg), then `eaiag charts`.

## Country tiles

The tiles are links to country pages: the African countries with the most published stories, topped
up with pilot countries. The three.js file (about 135 KB compressed) loads only when the section comes
near the screen, and never with reduced motion, data saver, a 2G connection or no WebGL. Those readers,
and keyboard users, get the same links as a plain list.

Rebuild after editing `eaiag/static/src/tiles.js`: in `tools/tiles`, run `npm install` then `npm run build`.

## Scrollcraft

ScrollCraft (MIT licence) is a site builder app rather than a library that can be added to a page, so
none of its code is used. The scroll-linked easing here follows the same idea (motion tied to the
scroll position) and is written for EAIAG.

## Globe

To change it: in `tools/globe`, download `land.geojson` (command at the top of `texture.py`), run
`python texture.py`, then the Blender and ffmpeg commands at the top of `globe.py`.
