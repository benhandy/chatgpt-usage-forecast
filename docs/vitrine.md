# The ink trail on Home

Run `python3 dashboard.py --demo` and open [Home](http://127.0.0.1:8765/home). Draw a slow S through the paper above the engraving and across the glass. The three circles under the pointer stay in front. The fading marks behind them pass under the posts.

- **Mouse** — Move over the artwork or the empty space around it. Stop to see the echoes fade. A click clears the mark until movement resumes. Press Escape over the active artwork to keep the system cursor for the rest of this visit. Click the illustration to opt back in.
- **Touch and pen** — Drag sideways for a shorter trail, lifted above your finger. Releasing clears the leading mark. A tap places one mark in a pane. Tap again to dismiss it. Vertical scrolling and pinch zoom stay available.
- **Keyboard** — Tab to the illustration. Enter or Space toggles a single mark behind the glass. The arrow keys move it. Escape or leaving the control dismisses it.
- **Reduced motion and forced colors** — The native cursor remains in use. Click, tap or use the keyboard to explore without a trail. With scripting disabled the engraving and links still work.

The illustration reads no spending data. Choose **See an example** for a fictional bill or **Start an analysis** for your own figures.

## How the layers work

The [engraving program](../scripts/engrave.cjs) draws two deterministic plates at 4× resolution and downsamples them offline. The rear plate carries the far structure, hatching and contact shadow. The front plate carries the metalwork and reflections. The [projection](../web/home/geometry.js) also defines the safe movement of a single keyboard or tap mark inside the case.

The [controller](../web/home/vitrine.js) places the unmodified [brand mark](../web/mark.svg) at the current mouse coordinates, above the foreground. Only the artwork control can hide the native pointer, after the layers have decoded. The controller reuses eleven images between the plates, updating their transforms and opacity while the trail is active. Leaving the area releases the cursor immediately. Reentry starts a fresh path. Escape, a change of input preference or a viewport change clears the ink.

The [trail](../web/home/trail.js) stores up to 1,024 positions in memory. Each stores its timestamp and cumulative distance. A single backward pass interpolates along the actual segments at decreasing intervals, from 27 to about 17 CSS pixels. The furthest echo is about 241 pixels behind the pointer. Positions older than 560 ms expire, so a slow stroke leaves fewer marks. A touch stroke uses at most six echoes over 380 ms. Only active movement and fading need animation callbacks. There is no pointer logging, persistent tracking or network dependency for the interaction.

## Reproduce the print and tests

The shipped plates are ready to use. Contributors changing the drawing can regenerate them with the Node and Playwright tools pinned in [offline verification](../.github/workflows/offline.yml).

```sh
node scripts/engrave.cjs
git diff --stat -- web/home
```

Inspect both layers together after changing the projection. Browser rasterization can vary across platforms.

Run `node tests/trail.cjs` to test distance, fading, speed, turns and different frame sampling rates. With a disposable local demo on the default port, run `node tests/vitrine.cjs` for projection and screenshot pixel checks, input transitions, motion preferences, layout changes and failure recovery. [Arrival tests](../tests/arrival.cjs) check accessibility, idle callbacks, static fallback and the Home data boundary. Run `bash scripts/verify.sh` for full verification of committed sources.
