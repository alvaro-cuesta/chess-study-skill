# Web board

The page of `scripts/live_board.py`: `board.html`, `board.css` and `board.js`.

`chessground/` is [Chessground](https://github.com/lichess-org/chessground) 10.5.0, the board of lichess.org, copyright its authors, under the GPL 3.0 or later (the same license as this skill, in `LICENSE`). The five files are unchanged copies from its npm package: `dist/chessground.min.js`, `dist/glyph.js` (the signs, which `render_board.py` reads too) and `assets/chessground.{base,brown,cburnett}.css`. The source code of that version is in the package too: https://registry.npmjs.org/@lichess-org/chessground/-/chessground-10.5.0.tgz

The pieces in `chessground.cburnett.css` are by Colin M.L. Burnett (GFDL, BSD and GPL).

To update it, copy the same files from a newer package, change the version here, and try the board in a browser: no test covers what the page looks like.
