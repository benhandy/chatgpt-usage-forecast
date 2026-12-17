# The glass case on Home

Start `python3 dashboard.py --demo` and open [Home](http://127.0.0.1:8765/home). Move slowly from the left pane to the right end. The three circles travel behind the narrow posts. A post can hide most of the mark while it crosses. The case is an illustration. Choose **See an example** to explore a fictional bill, or **Start an analysis** for your own figures.

- **Mouse** — Move over the glass to reveal the mark. Leave, click or press Escape to dismiss it.
- **Touch** — Tap a pane. Drag sideways to move the mark above your finger. Tap again to dismiss. Vertical scrolling and pinch zoom remain available.
- **Keyboard** — Tab to the illustration. Enter or Space toggles the mark. Arrow keys move it. Escape or moving focus away puts it back.
- **Reduced motion** — Movement and dismissal are immediate. If scripts are blocked, the empty case remains visible and the links work.

## How the print works

[One perspective projection](../web/home/geometry.js) defines three equal bays, the return, the roof and the sill. The [drawing program](../scripts/engrave.cjs) cuts ink strokes to projected surfaces, using a fixed seed for pressure, stippling and shadow. It downsamples two plates from a 4× drawing. The foreground carries opaque supports and translucent highlights. The interior carries the far structure, darker hatch marks and shadow. The [original logo](../web/mark.svg) sits between the two.

[The controller](../web/home/vitrine.js) constrains the entire footprint at each step. The first tap snaps clear of a post. The mark recedes uniformly around the right corner so each circle stays round. A first-order response advances by `1 − exp(−elapsed_ms / 86)` of the remaining position error. The loop sleeps at rest and cancels when the document or illustration goes out of view. There is no pointer logging, financial request or persistent storage in the illustration.

## Reproducing the assets and checks

The application ships with both plates. Only contributors changing the drawing need the Node and Playwright tools pinned in [offline verification](../.github/workflows/offline.yml). With those installed, run from the project root.

```sh
node scripts/engrave.cjs
git diff --stat -- web/home
```

Inspect both plates together after changing the projection. Browser rasterization can vary between platforms. Check the image and the constraints together before committing. With a disposable local demo on the default port, run `node tests/vitrine.cjs`. The test checks the exported foreground, projected clearances, actual composited pixels across each interior post, touch scrolling, resizing and Escape. [Arrival tests](../tests/arrival.cjs) cover keyboard use, idle frames, the static fallback and Home’s data boundary. Run `bash scripts/verify.sh` on committed sources for the full release check.
