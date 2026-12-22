# Themes

The themes to name when explaining a move, how to detect each one with the tools, and
the Lichess puzzle theme to train it (`https://lichess.org/training/<slug>`; every slug
below exists). Name a theme only when a tool output shows it.

## Tactics: detected by `motifs.py`

`motifs.py` labels these on each move of a line (`--best`, `--played`, `--line`) and
prints the matching training links.

| Theme | What it is | `motifs.py` label | Slug |
|---|---|---|---|
| Fork | One piece attacks two targets (king, more valuable, or undefended pieces) | `fork: X + Y` | `fork` |
| Pin | A piece can't move (absolute) or shouldn't (relative) without exposing what's behind | `pins ... (absolute/relative pin)` | `pin` |
| Skewer | Like a pin, but the more valuable piece is in front | `skewers ... through to ...` | `skewer` |
| Discovered attack | Moving one piece opens a line for another | `discovered attack by X on Y` | `discoveredAttack` |
| Discovered check | The same, with check | `discovered check by X` | `discoveredCheck` |
| Double check | Two pieces give check; only a king move helps | `double check` | `doubleCheck` |
| Hanging piece | Capturing a piece nobody defends | `wins undefended piece` | `hangingPiece` |
| Removing the defender | Capturing the piece that guarded another | `removes the defender of X` | `capturingDefender` |
| Sacrifice | Giving material for something bigger | `sacrifice (offers X, worth N)` | `sacrifice` |
| Back-rank mate | Mate on the back rank, the king boxed in by its own pawns | `back-rank mate` | `backRankMate` |
| Smothered mate | Knight mate, the king surrounded by its own pieces | `smothered mate` | `smotheredMate` |
| Promotion / underpromotion | | `promotion`, `underpromotion to ...` | `promotion`, `underPromotion` |
| Mate | | `mate` | `mate`, `mateIn1`, `mateIn2` |
| Interference | A piece lands between an enemy piece and one it defended, which can now be won | `interference: cuts X off from Y` | `interference` |
| Trapped piece | An attacked piece whose every move loses material | `traps X` | `trappedPiece` |

These need the moves that follow, so they're labelled on the move that starts the idea
only when the rest of the line shows it working (use `--best` or `--played` with enough
plies, or a `--line` that includes the follow-up):

| Theme | Rule over the line | `motifs.py` label | Slug |
|---|---|---|---|
| Deflection | A check or a taken bait makes a defender leave; the next move wins what it guarded (mate or a winning capture not available before) | `deflection: pulls X away from sq` | `deflection` |
| Attraction (decoy) | A sacrifice (not a trade) is taken; the next move hits the taker on its new square (check, mate, fork) | `attraction: lures X to sq` | `attraction` |
| Clearance | The move vacates a square or line that the side's next move uses to mate, win material, fork or promote | `clearance: vacates sq for X` | `clearance` |
| X-ray | The opponent takes on a square, and a piece that stood behind the taker takes back | `x-ray: X backs up sq through Y` | `xRayAttack` |
| In-between move | The opponent just captured; instead of recapturing, a check or bigger threat first, and the recapture comes later | `in-between move (recaptures on sq later)` | `intermezzo` |

Labels for the *losing* side's move, the usual cause of a mistake:

- `leaves X en prise (loses N)`: the move hangs material (static exchange, so only
  simple captures; check deeper tactics with the engine line).
- `ignores a mate-in-one threat`.

## Tactics to recognise yourself

`motifs.py` doesn't label these, and its line-based labels are conservative: a
deflection or clearance whose payoff comes later than the next move goes unlabelled.
Recognise these from the engine line, then confirm with `inspect_position.py` and
`eval_position.py --line`:

| Theme | Hint in the line | Slug |
|---|---|---|
| Quiet move | The key move is not a check or capture | `quietMove` |
| Defensive move | The only move that holds | `defensiveMove` |
| Zugzwang | Any move worsens the position; `tablebase.py` shows it in endgames | `zugzwang` |
| Attacking f2/f7 | Early attacks on the weakest square near the king | `attackingF2F7` |
| En passant | | `enPassant` |

## Positional themes

No puzzle slug for most of these; train them by studying model games (`explorer.py
--top-games`) and the user's own games. Evidence comes from `inspect_position.py`, and
from the engine preferring a quiet move. How to use them: COACH.md, "Positional moments";
what they mean and the plans they suggest: `coach/strategy.md`.

| Theme | Evidence |
|---|---|
| King safety / exposed king | `king_safety`: attacked squares around the king, attackers in the zone, missing pawn shield. Slugs `exposedKing`, `kingsideAttack` |
| Weak pawns | `pawn_structure`: isolated and doubled pawns, pawn islands; `structure`: pawns no pawn can ever protect, worst on a file the opponent can use (a fixed target: pile up on it) |
| Pawn majority | `structure`: majorities by wing. A passed pawn in the making, mostly for the endgame; push the majority where your own king isn't behind it |
| Pawn breaks | `structure`: pawn breaks. The pawn move that opens lines for your plan; count its moves against the opponent's break |
| Castling choice | No single fact: castle where your rooks join your plan (the files of your breaks) and away from the opponent's breaks and pieces |
| Weakening your own king | Before pushing a pawn in front of your king: which lines and squares it gives up, which enemy piece can use them, what blocks it, whether that block can disappear and how fast, and whether your push threatens something first |
| Passed pawn | `pawn_structure`: passed pawns. Slug `advancedPawn` for far-advanced ones |
| Piece activity | `activity`: safe squares per piece (the fewest = candidate worst piece), squares attacked in the opponent's half by wing. Compare before and after a move |
| Open files, outposts | `structure`: open and half-open files; squares no enemy pawn can ever attack (supported by a pawn = outpost) |
| Good and bad bishops | `structure`: own pawns on the bishop's colour and own pawns blocking it. The opponent's pawns on one colour leave the other colour's squares weak |
| Bishop pair | `material`: bishop pair |
| Space | Pawns and controlled squares past the middle |

## Phases and endgames

- Opening: `explorer.py`, `--deviation`. Slug `opening`.
- Middlegame: slug `middlegame`.
- Endgames: `tablebase.py` for 7 or fewer pieces. Slugs `endgame`, `pawnEndgame`,
  `rookEndgame`.
