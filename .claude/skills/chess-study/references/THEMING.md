# Changing how the boards look

For when the user wants other colors, pieces or anything else about the look of the diagrams, the live board and the board as text. They can ask for something exact ("dark squares #739552"), vague ("something calmer"), or send a screenshot to copy. Do your best with any of them.

A theme is a folder, `data/theme/`, that you write by hand and both boards read. All of it is optional, and what it doesn't say is as on Lichess by default:

- **`theme.json`**: the colors, and the user's wishes.
- **`pieces/`**: another set of pieces, 12 images called `wK wQ wR wB wN wP bK bQ bR bB bN bP` (`.svg`, `.png`, `.jpg` or `.webp`).
- **`style.css`**: any other CSS, for the live board's page and the HTML sheets. Pictures (PNG, SVG) don't use it.

```json
{
  "about": "Asked for something like Chess.com's green board, but darker around it. Finds bright yellow tiring.",
  "light": "#ebecd0", "dark": "#739552",
  "last-move": "#ffff3380", "selected": "#ffff3380",
  "arrow-green": "#15781b", "arrow-red": "#882020", "arrow-blue": "#003088", "arrow-yellow": "#e68f00",
  "board": "wood4.jpg",
  "coordinates": {"diagrams": true, "live": "outside", "text": true},
  "text-board": "wide-symbols", "white-pieces": "#f8f8f8", "black-pieces": "#565352",
  "background": "#302e2b", "panel": "#262522", "text": "#e8e8e6", "dim": "#a3a19e", "line": "#45423e", "accent": "#81b64c",
  "font": "Georgia, serif"
}
```

- **`about`** is for you: what they asked for, in their words, and what they turned down. Read it before you change the theme in a later session, and keep it up to date.
- **`last-move`** and **`selected`** (the piece they pick up on the live board, and where it can go) are painted over the square, so give them some transparency: the last two digits.
- **`board`** is an image of the whole board, in the theme's folder. Set `light` and `dark` close to it anyway: the coordinates use them.
- **`coordinates`**, as in Lichess's settings: `true` (at the edges, inside the board: the default), `"outside"` (at its right and below it), `"squares"` (on all the squares) or `false`. One value is for both boards. The diagrams (and sheets) and the live board can also have their own, as in the example, and so can the board as text, with `true` or `false` (it can only have them around it).
- **`text-board`** is how `render_board.py` prints the board as text, without color: `"narrow-letters"` (the default), `"narrow-symbols"`, `"wide-letters"` or `"wide-symbols"`. The symbols (♔ ♞) line up in apps and browsers when wide, and in terminals when narrow. How they look depends on the font and the colors of the user's app, so ask them. `--spaced` leaves more room around the pieces. In a terminal, `--color` and `--big` paint the board, with `light`, `dark` and `last-move`.
- **`white-pieces`** and **`black-pieces`** are for those painted boards, where the pieces can't be images: one color for each side. If you change `pieces/`, take them from there. There is no outline, so make sure that they can be told apart from both squares and from the last move. Without them, the pieces are white and black, and squares too pale for white ones are painted darker.
- **`background`** to **`accent`** are for everything around the board, and go together: all six or none. Each can be one color, or two, `["#for light mode", "#for dark mode"]`, to follow the user's system. Pictures can't follow it, so they take the second.
- **Arrow colors keep their names.** You will go on saying "the red arrow", so red should still look red. If the user can't tell some of them apart, choose others that they can, and note in `about` which name looks like what.

## How to go about it

1. **Try it before you save it.** Write the theme in a temporary folder, and look at it yourself: `render_board.py --fen ... --theme FOLDER --size 480 -o try.png`, on a position with a last move, a check, arrows and, if you changed what is around the board, `--show players,moves,eval`. Can both sides' pieces be told apart from both colors of square, and from the last move? `--theme none` is the look without a theme, Lichess's.
2. **If the request leaves room, show them two or three that really differ**, rather than asking for details that they may not know how to give. If it's exact, do that.
3. **Copy it to `data/theme/`.** Every diagram from then on uses it, and an open live board changes within a second or two, so it's a good place to adjust it together. If there is a mistake in the theme, the tools say what it is and go on without it.

To go back, delete `data/theme/`, or only the part that they don't want. Diagrams made before keep the look they had.

From a screenshot, take the colors of the squares away from pieces, highlights and coordinates. If you can read the file, read the pixels instead of judging by eye. In one of Lichess, the board may be dimmer than its image, because players can turn its brightness down, and the pieces and highlights are dimmed less than the board. So measure each: an SVG can hold the image with black over it, and the pieces and `last-move` get their own colors. The pieces can't be copied from a screenshot: look for the most similar set. Chess.com's own pieces and boards aren't free to use, but Lichess has similar ones (`staunty` is the nearest to its default pieces).

## Pieces and boards from Lichess

At `https://raw.githubusercontent.com/lichess-org/lila/master/public/`: `piece/<set>/wK.svg` and so on, and `images/board/<file>`. They are free for personal use, each with its own license ([list](https://github.com/lichess-org/lila/blob/master/COPYING.md)). They are small, so there is no need to ask before downloading them. In a sandbox, that domain may have to be allowed.

- **Classic, with outlines:** `cburnett` (the default), `merida`, `alpha`, `leipzig`, `chess7`, `companion`, `cardinal`, `kosal`, `icpieces`, `mpchess`, `chessnut`, `reillycraig`, `california`, `caliente`
- **Shaded or with volume:** `staunty`, `maestro`, `fresca`, `tatiana`, `gioco`, `governor`, `cooke`, `monarchy` (`.webp`), `celtic`, `fantasy`, `spatial`
- **Plain shapes:** `pirouetti`, `riohacha`, `papercut`, `minimal-warmth`, `totoy`, `kiwen-suwi`
- **With color:** `dubrovny` and `shahi-ivory-brown` (cream and dark red), `rhosgfx` (cream and orange), `firi` (white and gold), `anarcandy` (pink and navy)
- **For fun or practice:** `horsey` and `xkcd` (drawn by hand), `chessboart` (sketched), `pixel`, `letter` (only letters), `shapes` (abstract)
- **Boards:** `wood.jpg` (orange), `wood2.jpg` (olive), `wood3.jpg` (gray and brown), `wood4.jpg`, `maple.jpg`, `maple2.jpg`, `leather.jpg`, `marble.jpg` (green), `blue-marble.jpg`, `blue2.jpg`, `blue3.jpg`, `canvas2.jpg` (blue), `metal.jpg`, `grey.jpg`, `olive.jpg`, `green-plastic.png`, `purple-diag.png`, `pink-pyramid.png`, `horsey.jpg`. For plain colors, `light` and `dark` are enough

For pieces in other colors, download an SVG set and change the colors inside. The default ones need no download: they are in `chess.svg.PIECES`, in the vendored python-chess, and you can also redraw them (a horn on the knights for a unicorn theme). A board can be an SVG that you draw, too. Keep each piece easy to recognize when it is small.
