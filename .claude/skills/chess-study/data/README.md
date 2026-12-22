# Data

- `openings.tsv`: named openings (ECO code, name, moves, and the position's EPD for
  lookups), from Lichess's [chess-openings](https://github.com/lichess-org/chess-openings)
  (CC0 1.0, public domain), with the `epd` column computed by python-chess. To update:
  download `a.tsv` ... `e.tsv` from that repository and recompute the column.
