# Strategy

What the positional facts mean and which plans they suggest, for explaining positional
moments (COACH.md, "Positional moments"). These are rules of thumb that strong players
use to choose a plan, not proofs: every claim about a concrete position still comes from
the tools (`inspect_position.py` and its Structure section, `eval_position.py
--character` and `--compare`). When the engine disagrees with a rule here, the position
is the exception: find out why, and say so.

Each section: how to recognise it, the usual plans for each side, what to check, and a
question for the board. Phrase every explanation with this position's pieces and
squares, at the user's level (COACH.md, "Level").

## Reading the pawn facts

| Fact (Structure section) | What it usually means |
|---|---|
| Half-open file for you | A file for your rooks (and queen): it hits the opponent's pawn on it. Double rooks there when the pawn is weak |
| Open file | Whoever controls it first with rooks gets entry squares (often the 7th rank). Contest it, or cover the entry squares |
| Pawn no pawn can ever protect | A target. Fix it (stop it advancing), attack it with pieces, pile up more attackers than it can get defenders. Worst on a file the opponent can use |
| Square in the opponent's half no enemy pawn can attack | An outpost when your pawn supports it: a knight there is hard to remove (only by a piece trade). A square in front of a pawn that can't be protected is the classic one |
| Majority on a wing | A passed pawn in the making. Mostly an endgame asset; in the middlegame it is space, or a pawn storm. Push the pawn with no opposing pawn in front first |
| Pawn break | The pawn move that opens lines. Count moves to each side's break: the first break to land usually decides who gets the open lines |
| Bishop with own pawns on its colour, blocked by own pawns | A bad bishop: trade it, get it outside the pawn chain, or move the pawns to the other colour |
| The opponent's pawns mostly on one colour | The squares of the other colour are weak: a bishop of that colour and a knight aimed at those squares are strong |

Check with: `inspect_position.py` (Structure, King safety); the engine line for whether
the break or the piece route actually appears (`eval_position.py --character`, "Recurring").

## Common pawn structures

### Isolated d-pawn (a d-pawn with no pawn on the c- or e-file)
- **Side with it:** activity and space; pieces on e5/c5 (supported by the d-pawn); a
  kingside attack; the d4-d5 (or ...d5-d4) push to open lines. Avoid piece trades: each
  trade makes the pawn weaker.
- **Side against it:** blockade the square in front (a knight is the best blockader),
  trade pieces, aim at the pawn in the endgame.
- Question: "Does my plan want more pieces on the board or fewer?"

### Hanging pawns (two pawns side by side on c and d, no pawn on b or e)
- **Side with them:** space and the push of one of them to open lines at the right
  moment. Pushing too early leaves a hole behind the pawn that moves.
- **Side against them:** attack them with pieces and a pawn lever to force one forward,
  then use the square it leaves.
- Question: "If one of these pawns moves, which square does it give up?"

### Carlsbad (White d4 and e3 against Black c6 and d5, the c-file half-open for White)
- **White:** the minority attack: b4-b5, so that ...cxb5 leaves a pawn on d5 no pawn can
  protect, or bxc6 leaves a weak c6 pawn. Or a central break with f3 and e4.
- **Black:** kingside play (a knight on e4, ...f5), or meeting b5 with ...c5 / ...cxb5.
- Question: "Which of their pawns can I turn into one that no pawn can protect?"

### Pawn chains (diagonal chains such as d4-e5 against d5-e6, or d5-e4 against d6-e5)
- Play on the side the chain points to (the side where your front pawn is): there you
  have more space.
- Break at the base of the opponent's chain; breaking at the head only trades it
  forward. Against d4-e5 (French structure) Black breaks with ...c5 (the base, d4) and
  ...f6 (the head); White often answers with play on the kingside.
- The bishop behind its own chain (Black's light-squared bishop in the French) is bad:
  trade it or get it outside the chain.
- Question: "Which pawn holds their chain up, and which of my pawns can hit it?"

### Open Sicilian (White pawn on e4 against Black pawns d6 and e6, c-file half-open for Black, d-file for White)
- **White:** a kingside pawn storm or the f4-f5 push, pieces aimed at Black's king, the
  d5 square.
- **Black:** queenside play on the half-open c-file, ...b5-b4, the central break ...d5.
- Question: "Whose break lands first, and what does it open toward the other king?"

### Missing f-pawn or e-pawn (after an exchange on e5 or f6, as in many Owen, French and Dutch lines)
- The side missing the f-pawn: the f-file is half-open for it, and the e-pawn often
  becomes a pawn no pawn can protect, with the square in front of it a permanent outpost
  for the other side.
- Plans against it: pile up on that pawn on the e-file, a rook on the f-file and the
  break f4-f5 to hit it, keep the king it shields in the centre.
- Question: "Which of their pawns has lost its protection for good, and which of my
  pieces can hit it?"

## Kings

- **Where to castle:** where your rooks join your plan (the files your breaks open), and
  away from the side where the opponent's breaks and pieces point. A king in the centre
  is a target once the centre opens: open it quickly against an uncastled king.
- **Same-side castling:** pushing pawns in front of your own king to attack theirs also
  opens lines toward yours. Do it only when the centre is closed or under control.
- **Opposite-side castling:** a race. Count the moves each side needs to open a file
  toward the other king with pawns; the first to arrive usually wins. Don't waste moves
  on the other wing.
- **Pushing a pawn in front of your own king:** which lines and squares does it give up,
  which enemy piece can use them, what blocks it, can that block disappear and how
  fast, and does the push threaten something sooner?
- Check with: `inspect_position.py` (King safety: attacked zone squares, pieces hitting
  the zone, pawn shield) before and after the move.

## Pieces

- **The worst piece:** improve it first. A piece with few safe squares, or one blocked
  by its own pawns, is usually the one to reroute or trade.
- **Knight or bishop:** knights like closed centres and outposts; bishops like open
  positions and pawns on both wings. With pawns on both wings in an endgame, the bishop
  is usually better.
- **Rooks:** on open and half-open files, behind passed pawns (yours or the opponent's),
  and on the 7th rank, where they hit pawns that can't be protected from the side.
- **Trades:** when ahead in material, trade pieces, not pawns. When attacking, avoid
  trades; when defending, look for them. Trade your bad pieces for their good ones. The
  side with less space usually wants trades.
- Check with: `inspect_position.py`, "Piece activity" (safe squares per piece, the
  fewest first; run it again after the planned move to see the gain).
- Question: "Which of my pieces does least, and where would it do most?"

## Space

- Pawns past the middle of the board give your pieces room behind them and cramp theirs.
- The side with more space avoids trades; the cramped side frees itself with pawn breaks
  and trades.
- Question: "Where can my pieces go that theirs can't?"

## Endgames

- **Majority:** turn it into a passed pawn; push the pawn with no opposing pawn in front
  first, supported by the others.
- **Outside passed pawn:** far from the kings, it pulls the enemy king away while your
  king takes the other pawns.
- **King:** in the endgame it is a strong piece: bring it to the centre or toward the
  pawns.
- **Rooks:** behind passed pawns; an active rook is often worth a pawn.
- Check with: `tablebase.py` for 7 pieces or fewer: there is no rule of thumb to quote
  when the exact answer is available.

## Positional or calculation?

A rule here explains a plan; it doesn't replace calculation. When the engine's edge
rests on one long forcing line (COACH.md, "Positional or engine-deep?"), say so, and
use these rules only for what could be judged without calculating it all, the more so
the faster the time control.
