# Data

- `openings.tsv`: named openings (ECO code, name, moves, and the position's EPD for lookups), from Lichess's [chess-openings](https://github.com/lichess-org/chess-openings) (CC0 1.0, public domain), with the `epd` column computed by python-chess. To update: download `a.tsv` ... `e.tsv` from that repository and recompute the column.
- `ratings/`: the tables that `convert_rating.py` reads, to go between Maia-3's ratings, Lichess's and Chess.com's, in bullet, blitz, rapid, classical, daily and Lichess puzzles. They are our own approximation, from January 2027. `ratings/METHOD.md` says how they were made, and how to make them again (`ratings/measure.py`, and what it doesn't do).
