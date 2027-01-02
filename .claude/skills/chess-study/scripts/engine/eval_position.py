#!/usr/bin/env python3
"""Evaluate one position with an engine: top lines, or specific candidate moves.

Read first:
- Scores are from White's point of view (like Lichess's), and win% is for the side to move.
- Before you teach a move or a claim, check it with the strongest engine, stockfish.
- Each engine has its own scale for evals: between engines, compare the moves, not the numbers.
- The default 5 s is no deeper than analyze_game.py's first pass, so it isn't a second opinion on it.

Or see what a player of some rating would play in it (--elo).

Use it to check an idea before writing it down: "is 24. Qh5 really winning?",
"what happens after 18... Ne7 19. Qf3?", "which of these three moves is best?".

Examples:
  eval_position.py --fen "<FEN>" --engine stockfish                   # top 3 lines, 5 seconds
  eval_position.py game.pgn --at 23b --engine stockfish --moves "Qh5,Nf3,d4"  # compare candidate moves
  eval_position.py game.pgn --at 23b --engine stockfish --line "Qh5 g6"  # play a line first, then evaluate
  eval_position.py game.pgn --at 23b --engine stockfish --movetime 15   # think longer
  eval_position.py game.pgn --at 11b --engine stockfish --compare "O-O,O-O-O" --then "c6 f4"  # like with like

  eval_position.py game.pgn --at 23w --engine lc0                    # how does it judge this one?
  eval_position.py game.pgn --at 23w --engine lc0 --build cpu --net medium   # in one configuration
  eval_position.py game.pgn --at 14b --engine maia3 --elo 700,1500   # what would people play?
  eval_position.py game.pgn --at 14b --engine maia3 --elo 1500 --moves Nf6   # how likely is this move?
  eval_position.py --fen "<FEN>" --engine maia3 --elo 1500           # a reply in a game with the user

--compare plays each candidate, then the same follow-up (--then), and evaluates both
points, so candidates are compared like with like rather than each by its own best line.

Choose the engine by the question: install_engine.py --help says what each is good at.
- lc0 and maia3 have several configurations (--build, --net): install_engine.py --list shows the
  installed ones, and the answer says which one it came from.
- lc0's nvidia build uses the graphics card, so ask it and stockfish at the same time. Two engines on
  the CPU share it, and two nvidia builds share the card: run those one after the other, or each
  sees less.

With --elo:
- maia3 needs it, because its whole answer depends on whose moves you ask about. Its ratings go from
  600 to 2600, and only look like Lichess's in blitz: the time control changes them. To play like a
  person, don't give it their rating, but the number that convert_rating.py --to maia --clock 3+2
  says. It shows the likely
  moves with their chances, and draws one at random with those chances, as if a person had moved:
  ask again and it can be another one. A rating's likeliest move is stronger than a player of
  that rating: it is what most of them agree on. It sees the moves before the position too: give
  it the PGN if you can, not a FEN.
- The chance that maia3 gives a move is also how intuitive it is at that rating, and several ratings show
  from which level. If several moves are good, add them up. It's for a game, where nobody says that
  there is something to find: a queen sacrifice that mates in two, rated 1420 as a puzzle on Lichess, got
  0.1% even at 2600. So not intuitive isn't the same as too difficult, and if a puzzle has a rating, that
  says better how hard it is to solve.
- maia3 also gives the score that the side to move can expect from there, against somebody of the
  same rating (a draw is half a point). It says how much an advantage is worth in practice at that
  level, which Stockfish's win% overstates: a player of about 1500 scored 69% from positions with a win%
  of 80 to 90, and maia3 expected 69%. It's a judgment at a glance, which can miss a tactic, so it
  doesn't say who is better or whether a move was a mistake. In bullet, a big advantage is worth less than it says.
- The rest play at full strength without it. With stockfish, it lowers that: "would play" is its
  move at that strength, and the lines above it are what it sees. The rating is on the engine's
  own scale, only roughly like a person's, and an engine that is made weaker still doesn't err
  like one. lc0 can't be limited.
- So the same rating isn't the same strength in two engines: in quick games, Stockfish at 1600
  was clearly stronger than maia3 at 1600.

Notes:
- Each line gives the eval, the win%, the depth and the moves in SAN.
- Several lines cost depth: Stockfish's authors measured 3 lines as clearly weaker than 1 in
  the same time. When the question is only "what's the best move or eval here?", use --multipv 1.
- --moves takes even bad moves the engine wouldn't list.
- With stockfish, also shows Lichess's cloud eval (Stockfish's too) when it has one for the
  position: a cached deep evaluation (often depth 40-70) that exists mostly for opening and
  other popular positions; nothing once a game leaves well-trodden lines. It needs lichess.org,
  and it isn't asked with --moves.
- Names the opening (see inspect_position.py --help).
- With --compare, it says where the follow-up stops being legal for a candidate.
"""

from __future__ import annotations

import argparse
import json
import os
import random
import re
import sys

SCRIPTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [d.path for d in os.scandir(SCRIPTS)]  # they import each other across folders
from helptext import from_docstring  # noqa: E402
from chesskit import (ChessError, add_engine_args, add_position_args, chosen_engine,  # noqa: E402
                      cloud_eval, engine_limit, engine_name, fmt_pov, label, limit_desc, limit_strength, line_san,
                      open_engine, opening_name, parse_move, resolve_position, win_percent)
from engines import base, syzygy_status  # noqa: E402

import chess  # noqa: E402
import chess.engine  # noqa: E402


MAIA3_RATINGS = (600, 2600)  # what its authors use: outside, it answers all the same, but it means little
FEW_PIECES = 7  # where the endgame tables matter: tablebase.py has these positions, the local tables up to 5
MAIA3_MOVES = 20  # the most moves that Maia-3 gives chances for
POLICY = re.compile(r"policy ([a-h][1-8][a-h][1-8][qrbn]?) ([\d.]+)$")  # what maia3_uci.py adds for each move
VALUE = re.compile(r"value (\d+) (\d+) (\d+)$")  # and for the position: win, draw and loss, in thousandths


def moves_of(board: chess.Board, text: str) -> list[chess.Move]:
    return [parse_move(board, t) for t in re.split(r"[,\s]+", text.strip()) if t]


def ratings(text: str) -> list[int]:
    return [int(x) for x in text.split(",")]


def _people(engine, board: chess.Board, only: list[chess.Move] | None, count: int) -> dict:
    """Maia-3: the chances of the likely moves (or of `only`), one drawn with them, and the score to expect."""
    texts = []
    with engine.analysis(board, chess.engine.Limit(nodes=1),
                         multipv=min(MAIA3_MOVES, board.legal_moves.count())) as analysis:
        for info in analysis:
            texts.append(info.get("string", ""))
    chances = {board.parse_uci(m[1]): float(m[2]) for m in map(POLICY.match, texts) if m}
    if not chances:
        raise ChessError("maia3 gave no chances for the moves")
    value = next((list(map(int, m.groups())) for m in map(VALUE.match, texts) if m), None)
    ordered = sorted(chances, key=lambda m: -chances[m])
    shown = only or ordered[:max(count, 5)]
    played = random.choices(ordered, [chances[m] + 1e-9 for m in ordered])[0]
    return {"moves": [{"move": board.san(m), "uci": m.uci(),
                       "chance": round(chances[m], 4) if m in chances else None} for m in shown],
            "others": round(max(0.0, 1 - sum(chances.get(m, 0) for m in shown)), 4),
            "least_shown": round(chances[ordered[-1]], 4), "plays": board.san(played),
            "expected": value and {"side": "White" if board.turn else "Black", "score": (value[0] + value[1] / 2) / 1000,
                                   **{k: v / 1000 for k, v in zip(("win", "draw", "loss"), value)}}}


def _limited(engine, board: chess.Board, limit, only: list[chess.Move] | None, opts) -> dict:
    """An engine at some strength: the lines it sees, and the move it plays."""
    count = min(len(only) if only else opts.multipv, board.legal_moves.count())
    with engine.analysis(board, limit, multipv=count, root_moves=only) as analysis:
        best = analysis.wait().move
        infos = analysis.multipv
    return {"lines": [{"move": board.san(i["pv"][0]), "uci": i["pv"][0].uci(), "eval": fmt_pov(i["score"]),
                       "depth": i.get("depth"), "line": line_san(board, i["pv"], opts.pv_length)}
                      for i in infos if i.get("pv") and "score" in i],
            "plays": board.san(best) if best else None}


def note_tables(board: chess.Board) -> None:
    """In a simple endgame, say what knows more than an engine without the endgame tables."""
    if chess.popcount(board.occupied) <= FEW_PIECES and syzygy_status() == "missing":
        print("note: with this few pieces, tablebase.py gives the exact result. The engine doesn't have the "
              "endgame tables, which would help it here (install_syzygy.py, about 400 MB)", file=sys.stderr)


def _game_over(board: chess.Board) -> bool:
    """Say so if there is nothing left to ask an engine."""
    if outcome := board.outcome():
        print(f"game over: {outcome.termination.name.lower()}, result {outcome.result()}")
    return bool(outcome)


def play_like(opts, kind: str) -> int:
    """--elo: what a player of each rating would play."""
    board, _, _ = resolve_position(opts)
    if _game_over(board):
        return 0
    only = moves_of(board, opts.moves) if opts.moves else None
    limit = engine_limit(opts)
    answers = []
    engine = open_engine(kind, opts.threads, opts.hash, opts.server, limit.time)
    try:
        name = f"Maia-3{label(kind)}" if base(kind) == "maia3" else engine_name(engine, kind)
        for elo in opts.elo:
            how = limit_strength(engine, kind, elo)
            answers.append({"elo": elo, "strength": how,
                            **(_people(engine, board, only, opts.multipv) if base(kind) == "maia3"
                               else _limited(engine, board, limit, only, opts))})
    finally:
        engine.quit()

    sys.stdout.reconfigure(encoding="utf-8")
    searched = "" if base(kind) == "maia3" else f", {limit_desc(limit)}"
    if opts.json:
        print(json.dumps({"fen": board.fen(), "engine": name + searched, "answers": answers},
                         indent=2, ensure_ascii=False))
        return 0
    print(f"FEN: {board.fen()}\n{'White' if board.turn else 'Black'} to move. {name}{searched}."
          + ("" if base(kind) == "maia3" else " Evals from White's point of view."))
    for a in answers:
        print(f"\n{a['strength'].capitalize()}:")
        for m in a.get("moves", []):
            print(f"  {m['chance']:6.1%}  {m['move']}" if m["chance"] is not None
                  else f"  under {a['least_shown']:.1%}  {m['move']}")
        if a.get("others"):
            print(f"  {a['others']:6.1%}  other moves")
        if e := a.get("expected"):
            print(f"  expected score from here: {e['score']:.0%} for {e['side']} "
                  f"(win {e['win']:.0%}, draw {e['draw']:.0%}, loss {e['loss']:.0%})")
        for i, l in enumerate(a.get("lines", []), 1):
            print(f"{i}. {l['move']:8} {l['eval']:>6}  (d{l['depth']})  {l['line']}")
        print(f"  would play: {a['plays']}" + (" (drawn at random with these chances)" if base(kind) == "maia3" else ""))
    return 0


def compare(opts, kind: str) -> int:
    """--compare: each candidate, then the same follow-up, evaluated at both points."""
    try:
        board, _, _ = resolve_position(opts)
        cands = moves_of(board, opts.compare)
        then = [t for t in re.split(r"[,\s]+", (opts.then or "").strip())
                if t and not re.fullmatch(r"\d+\.+", t)]
        limit = engine_limit(opts)
        engine = open_engine(kind, opts.threads, opts.hash, opts.server, limit.time)
        rows = []
        try:
            name = engine_name(engine, kind)
            for c in cands:
                row = {"move": board.san(c)}
                b = board.copy()
                b.push(c)
                row["after_move"] = _eval_at(engine, b, limit, opts.pv_length)
                if then:
                    played, err = [], None
                    for tok in then:
                        try:
                            m = parse_move(b, re.sub(r"^\d+\.+", "", tok))
                        except ChessError:
                            err = f"{tok} is not legal here"
                            break
                        played.append(m)
                        b.push(m)
                    start = board.copy()
                    start.push(c)
                    row["then"] = start.variation_san(played) if played else ""
                    row["after_then"] = {"error": err} if err else _eval_at(engine, b, limit, opts.pv_length)
                rows.append(row)
        finally:
            engine.quit()
    except (ChessError, chess.engine.EngineError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 1

    sys.stdout.reconfigure(encoding="utf-8")
    if opts.json:
        print(json.dumps({"fen": board.fen(), "engine": f"{name}, {limit_desc(limit)}",
                          "then": opts.then, "candidates": rows}, indent=2, ensure_ascii=False))
        return 0
    print(f"FEN: {board.fen()}")
    print(f"{'White' if board.turn else 'Black'} to move. {name}, {limit_desc(limit)}. "
          "Evals from White's point of view.")
    if then:
        print(f"Each candidate, then the same follow-up: {' '.join(then)}")
    for r in rows:
        a = r["after_move"]
        print(f"\n{r['move']}: {a['eval']} after the move  ({a['line']})")
        if "after_then" in r:
            t = r["after_then"]
            if "error" in t:
                print(f"  then {r['then'] or '-'}: stops, {t['error']}")
            else:
                print(f"  then {r['then']}: {t['eval']}  ({t['line']})")
    return 0


def _eval_at(engine, b: chess.Board, limit, pv_length: int) -> dict:
    if b.is_game_over():
        return {"eval": b.result(), "line": b.outcome().termination.name.lower()}
    info = engine.analyse(b, limit)
    return {"eval": fmt_pov(info["score"]), "line": line_san(b, info.get("pv") or [], pv_length)}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(**from_docstring(__doc__))
    add_position_args(ap)
    add_engine_args(ap, movetime=5)
    ap.add_argument("--multipv", type=int, default=3, help="number of lines (default 3)")
    ap.add_argument("--moves", help="only consider these moves (SAN or UCI, comma separated)")
    ap.add_argument("--pv-length", type=int, default=12, help="moves shown per line (default 12)")
    ap.add_argument("--elo", type=ratings, metavar="RATING",
                    help="what a player of this rating would play, or of several: 1100,1500,1900 (maia3 needs it; the "
                         "rest play at full strength without it)")
    ap.add_argument("--compare", metavar="MOVES",
                    help="candidate moves (comma separated) to compare with the same follow-up")
    ap.add_argument("--then", metavar="LINE",
                    help="with --compare: the follow-up played after each candidate")
    ap.add_argument("--no-cloud", action="store_true",
                    help="don't ask Lichess for its cached deep evaluation of the position")
    ap.add_argument("--json", action="store_true", help="print JSON instead of text")
    opts = ap.parse_args(argv)
    if opts.then and not opts.compare:
        ap.error("--then needs --compare")
    try:
        kind = chosen_engine(opts)
        if opts.compare and (opts.elo or base(kind) == "maia3"):
            raise ChessError("--compare is for evals: it doesn't go with --elo or maia3")
        if base(kind) == "maia3" and not opts.elo:
            raise ChessError("maia3 needs --elo: whose moves do you want to know? One of its ratings, or several "
                             "(1100,1500,1900). For a person, convert_rating.py --to maia --clock 3+2 says which")
        if base(kind) == "maia3" and not MAIA3_RATINGS[0] <= min(opts.elo) <= max(opts.elo) <= MAIA3_RATINGS[1]:
            raise ChessError("maia3 only has ratings from {} to {}".format(*MAIA3_RATINGS))
        if opts.elo:
            return play_like(opts, kind)
    except (ChessError, chess.engine.EngineError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    if opts.compare:
        return compare(opts, kind)

    try:
        board, node, game = resolve_position(opts)
        if _game_over(board):
            return 0
        root_moves = moves_of(board, opts.moves) if opts.moves else None
        multipv = len(root_moves) if root_moves else opts.multipv
        multipv = min(multipv, board.legal_moves.count())
        note_tables(board)

        limit = engine_limit(opts)
        engine = open_engine(kind, opts.threads, opts.hash, opts.server, limit.time)
        try:
            infos = engine.analyse(board, limit, multipv=multipv, root_moves=root_moves)
            name = engine_name(engine, kind)
        finally:
            engine.quit()
    except (ChessError, chess.engine.EngineError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 1

    side = "White" if board.turn else "Black"
    lines = []
    for info in infos:
        pv = info.get("pv") or []
        if not pv:
            continue
        lines.append({
            "move": board.san(pv[0]),
            "uci": pv[0].uci(),
            "eval": fmt_pov(info["score"]),
            "win_side_to_move": round(win_percent(info["score"].pov(board.turn)), 1),
            "depth": info.get("depth"),
            "line": line_san(board, pv, opts.pv_length),
        })

    # Lichess's cached deep evaluation (popular positions only), next to the local search.
    cloud = None if (opts.no_cloud or root_moves or base(kind) != "stockfish") else cloud_eval(board, min(opts.multipv, 5))
    cloud_lines = [{"move": board.san(c["pv"][0]), "uci": c["pv"][0].uci(), "eval": fmt_pov(c["score"]),
                    "win_side_to_move": round(win_percent(c["score"].pov(board.turn)), 1),
                    "depth": c["depth"], "line": line_san(board, c["pv"], opts.pv_length)}
                   for c in (cloud or []) if c["pv"]]
    opening = opening_name(board)

    sys.stdout.reconfigure(encoding="utf-8")
    if opts.json:
        out = {"fen": board.fen(), "side_to_move": side.lower(),
               "engine": f"{name}, {limit_desc(limit)}", "lines": lines}
        if cloud_lines:
            out["cloud"] = cloud_lines
        if opening:
            out["opening"] = opening
        print(json.dumps(out, indent=2, ensure_ascii=False))
        return 0
    print(f"FEN: {board.fen()}")
    if opening:
        print(f"Opening: {opening['eco']} {opening['name']}"
              + ("" if opening["exact"] else f" (named after {opening['after']})"))
    print(f"{side} to move. {name}, {limit_desc(limit)}"
          + (". Restricted to: " + ", ".join(board.san(m) for m in root_moves) if root_moves else "")
          + ". Evals from White's point of view.")
    for i, l in enumerate(lines, 1):
        print(f"{i}. {l['move']:8} {l['eval']:>6}  ({side} win {l['win_side_to_move']:5.1f}%, "
              f"d{l['depth']})  {l['line']}")
    if cloud_lines:
        print(f"Lichess cloud eval (depth {cloud_lines[0]['depth']}, cached by Lichess):")
        for i, l in enumerate(cloud_lines, 1):
            print(f"{i}. {l['move']:8} {l['eval']:>6}  ({side} win {l['win_side_to_move']:5.1f}%)  {l['line']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
