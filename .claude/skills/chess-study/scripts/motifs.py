#!/usr/bin/env python3
"""Name the tactical motifs in a sequence of moves, to explain *why* a line works.

Plays a line move by move and labels what each move does, using exact rule-based
checks (no engine judgement): checks, double and discovered checks, forks,
discovered attacks, new pins and skewers, captures of undefended pieces, removing a
defender, interference, trapped pieces, sacrifices, pieces left en prise, ignored
threats, promotions, and mate patterns (back-rank, smothered). Motifs that only show in
the moves that follow are labelled from the rest of the line: deflection, attraction,
clearance, x-ray, and in-between moves. Each motif maps to a Lichess puzzle theme, so
the summary can point to matching training.

Where the moves come from:
  --line "Nxf6 c6 Nxe8+"   explicit moves from the position
  --best [N]              the engine's best line from the position (N plies, default 8)
  --played [N]            the next N moves actually played in the PGN (default 6)

Examples:
  motifs.py game.pgn --at 36b --line "Nxf6 c6 Nxe8+"
  motifs.py game.pgn --at 15w --best             # why is the reply strong?
  motifs.py game.pgn --at 36w --played 3         # what happened in the game
  motifs.py --fen "<FEN>" --best 10 --json
"""

from __future__ import annotations

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from chesskit import (ChessError, add_engine_args, add_position_args, engine_limit,  # noqa: E402
                      move_label, open_engine, parse_move, resolve_position)
from inspect_position import (SQ, captured_value, hypothetical_turn, pdesc,  # noqa: E402
                              pins_and_skewers, see, tactics_for_side_to_move, val)

import chess  # noqa: E402

# Motif -> Lichess puzzle theme (https://lichess.org/training/<theme>).
THEMES = {
    "fork": "fork", "pin": "pin", "skewer": "skewer", "discovered attack": "discoveredAttack",
    "discovered check": "discoveredCheck", "double check": "doubleCheck",
    "wins undefended piece": "hangingPiece", "removes the defender": "capturingDefender",
    "sacrifice": "sacrifice", "back-rank mate": "backRankMate", "smothered mate": "smotheredMate",
    "promotion": "promotion", "underpromotion": "underPromotion", "mate": "mate",
    "traps": "trappedPiece", "interference": "interference", "deflection": "deflection",
    "attraction": "attraction", "clearance": "clearance", "x-ray": "xRayAttack",
    "in-between move": "intermezzo",
}


def attacked_targets(board: chess.Board, sq: int) -> set[int]:
    """Enemy pieces attacked from sq that are worth attacking (king, more valuable, or undefended)."""
    piece = board.piece_at(sq)
    out = set()
    for t in board.attacks(sq):
        p = board.piece_at(t)
        if p and p.color != piece.color and (
                p.piece_type == chess.KING or val(p) > val(piece) or not board.attackers(p.color, t)):
            out.add(t)
    return out


def en_prise(board: chess.Board, color: chess.Color) -> dict[int, int]:
    """color's pieces the opponent could win by capturing now: square -> pawns won."""
    b = hypothetical_turn(board, not color)
    moves = b.legal_moves if b is not None else None
    if b is None:
        # color is in check, so "opponent to move" isn't a legal position; captures still
        # tell what's hanging.
        b = board.copy(stack=False)
        b.turn = not color
        b.ep_square = None
        moves = b.generate_pseudo_legal_captures()
    out = {}
    for m in moves:
        p = b.piece_at(m.to_square)
        if p and p.color == color and p.piece_type != chess.KING:
            gain = see(b, m)
            if gain > 0:
                out[m.to_square] = max(out.get(m.to_square, 0), gain)
    return out


def best_capture_on(board: chess.Board, sq: int) -> int:
    """What the side to move wins by capturing on sq (static exchange), at least 0."""
    return max([see(board, m) for m in board.legal_moves if m.to_square == sq] + [0])


def trapped_pieces(board: chess.Board, color: chess.Color) -> set[int]:
    """color's minor and major pieces that are attacked and have no safe square.

    A piece is trapped when the opponent wins material by taking it where it stands, and
    every move it has loses material too. Pinned pieces don't count (that's the pin).
    """
    b = hypothetical_turn(board, color)
    opp = hypothetical_turn(board, not color)
    if b is None or opp is None:
        return set()
    out = set()
    for sq in chess.SquareSet(b.occupied_co[color]):
        p = b.piece_at(sq)
        if p.piece_type in (chess.PAWN, chess.KING) or b.is_pinned(color, sq):
            continue
        if best_capture_on(opp, sq) <= 0:
            continue
        escapes = False
        for m in b.legal_moves:
            if m.from_square != sq:
                continue
            gain = captured_value(b, m)
            b2 = b.copy(stack=False)
            b2.push(m)
            if gain - best_capture_on(b2, m.to_square) >= 0:
                escapes = True
                break
        if not escapes:
            out.add(sq)
    return out


def is_recapture(board: chess.Board, move: chess.Move) -> bool:
    """Taking back on the square where the opponent just captured (part of a trade)."""
    if not board.move_stack or board.peek().to_square != move.to_square:
        return False
    prev = board.copy()
    last = prev.pop()
    return prev.is_capture(last)


def mate_pattern(after: chess.Board, move: chess.Move) -> list[str]:
    if not after.is_checkmate():
        return []
    found = ["mate"]
    loser = after.turn
    k = after.king(loser)
    mover = after.piece_at(move.to_square)
    neighbours = list(chess.SquareSet(chess.BB_KING_ATTACKS[k]))
    if mover and mover.piece_type == chess.KNIGHT and all(
            (after.piece_at(s) and after.piece_at(s).color == loser) or after.is_attacked_by(not loser, s)
            for s in neighbours) and sum(1 for s in neighbours if after.piece_at(s) and after.piece_at(s).color == loser) >= 2:
        found.append("smothered mate")
    back = 0 if loser == chess.WHITE else 7
    if chess.square_rank(k) == back and any(
            after.piece_at(c) and after.piece_at(c).piece_type in (chess.ROOK, chess.QUEEN)
            and chess.square_rank(c) == back for c in after.checkers()):
        forward = [s for s in neighbours if chess.square_rank(s) != back]
        if forward and all(after.piece_at(s) and after.piece_at(s).color == loser for s in forward):
            found.append("back-rank mate")
    return found


def describe_move(before: chess.Board, move: chess.Move, sound: bool = False) -> list[str]:
    """Motifs created by `move` (made by the side to move in `before`).

    sound=True means the move is known to be good (engine best line), so material it
    offers is a sacrifice rather than a piece left en prise.
    """
    me = before.turn
    after = before.copy(stack=False)
    after.push(move)
    notes: list[str] = []

    # Checks and mates.
    checkers = list(after.checkers())
    if len(checkers) >= 2:
        notes.append("double check")
    elif checkers and checkers[0] != move.to_square:
        notes.append(f"discovered check by {pdesc(after, checkers[0])}")
    elif checkers:
        notes.append("check")
    notes += mate_pattern(after, move)

    # Captures.
    captured = before.piece_at(move.to_square)
    if before.is_en_passant(move):
        captured = chess.Piece(chess.PAWN, not me)
    if captured and captured.piece_type != chess.KING:
        if is_recapture(before, move):
            notes.append("recaptures")
        elif not before.attackers(not me, move.to_square):
            notes.append(f"wins undefended piece ({pdesc(before, move.to_square)})")
        # Removing the defender: pieces this one defended are now loose and attacked.
        defended = {t for t in before.attacks(move.to_square)
                    if before.piece_at(t) and before.piece_at(t).color == captured.color
                    and before.piece_at(t).piece_type != chess.KING}
        now_hanging = [t for t in defended if t != move.to_square and after.piece_at(t)
                       and after.piece_at(t).color == captured.color
                       and after.attackers(me, t) and not after.attackers(not me, t)]
        if now_hanging:
            notes.append("removes the defender of " + ", ".join(pdesc(after, t) for t in now_hanging))

    # Forks by the moved piece.
    targets = attacked_targets(after, move.to_square)
    if len(targets) >= 2:
        notes.append("fork: " + " + ".join(pdesc(after, t) for t in sorted(targets)))

    # Discovered attacks: another of my pieces now hits something it didn't.
    for sq in after.pieces(chess.BISHOP, me) | after.pieces(chess.ROOK, me) | after.pieces(chess.QUEEN, me):
        if sq == move.to_square:
            continue
        new = (attacked_targets(after, sq) - attacked_targets(before, sq)) if before.piece_at(sq) else set()
        # Only lines the moved piece opened count, not targets that merely lost a defender.
        new = {t for t in new if after.piece_at(t).piece_type != chess.KING
               and move.from_square in chess.SquareSet(chess.between(sq, t))}
        if new:
            notes.append(f"discovered attack by {pdesc(after, sq)} on " + ", ".join(pdesc(after, t) for t in new))

    # New pins and skewers.
    mine = "White" if me == chess.WHITE else "Black"
    old = set(pins_and_skewers(before))
    for p in pins_and_skewers(after):
        if p not in old and p.startswith(mine):
            notes.append(p[len(mine) + 1:])

    # Interference: the move lands between an enemy piece and one it defended, which
    # can now be won.
    them = not me
    newly_prise = set(en_prise(after, them)) - set(en_prise(before, them))
    for e in chess.SquareSet(before.occupied_co[them]):
        if before.piece_at(e).piece_type not in (chess.BISHOP, chess.ROOK, chess.QUEEN):
            continue
        for t in before.attacks(e):
            tp = before.piece_at(t)
            if (tp and tp.color == them and t in newly_prise and t not in after.attacks(e)
                    and move.to_square in chess.SquareSet(chess.between(e, t))):
                notes.append(f"interference: cuts {pdesc(before, e)} off from {pdesc(before, t)}")

    # Trapped pieces.
    for t in trapped_pieces(after, them) - trapped_pieces(before, them):
        notes.append(f"traps {pdesc(after, t)}")

    # Promotion.
    if move.promotion:
        notes.append("promotion" if move.promotion == chess.QUEEN else
                     f"underpromotion to {chess.piece_name(move.promotion)}")

    # Material offered: can the opponent now win the moved piece (or something else)?
    if not after.is_game_over():
        mine_en_prise = en_prise(after, me)
        offered = mine_en_prise.get(move.to_square, 0)
        gained = val(captured) if captured else 0
        if offered - gained >= 2 and (sound or after.is_check() or targets):
            notes.append(f"sacrifice (offers {pdesc(after, move.to_square)}, worth {offered - gained})")
        others = {s: g for s, g in mine_en_prise.items() if s != move.to_square}
        before_prise = en_prise(before, me)
        newly = {s: g for s, g in others.items() if s not in before_prise}
        if offered - gained > 0 and not any(n.startswith("sacrifice") for n in notes):
            notes.append(f"leaves {pdesc(after, move.to_square)} en prise (loses {offered - gained})")
        for s, g in newly.items():
            notes.append(f"leaves {pdesc(after, s)} en prise (loses {g})")

        # Threats that existed before (opponent's) and still stand.
        b_opp = hypothetical_turn(before, not me)
        if b_opp is not None:
            t_before = tactics_for_side_to_move(b_opp)
            mates_before = set(t_before["mate_in_one"])
            if mates_before and set(tactics_for_side_to_move(after)["mate_in_one"]) & mates_before:
                notes.append("ignores a mate-in-one threat")
    return notes


def line_motifs(boards: list[chess.Board], moves: list[chess.Move]) -> list[list[str]]:
    """Motifs a move sets up for later moves in the line.

    boards[i] is the position before moves[i] (with its move history); the label goes on
    the move that starts the idea.
    """
    notes: list[list[str]] = [[] for _ in moves]
    n = len(moves)
    for i in range(n):
        b0, m0 = boards[i], moves[i]

        # In-between move: the opponent just captured and a recapture was there, but this
        # move plays something forcing first, and the recapture comes later in the line.
        if b0.move_stack:
            prev = b0.copy()
            last = prev.pop()
            c = last.to_square
            if (prev.is_capture(last) and m0.to_square != c
                    and any(m.to_square == c for m in b0.legal_moves)):
                b1 = boards[i + 1]
                forcing = b1.is_check() or any(
                    b1.piece_at(t).piece_type == chess.KING or val(b1.piece_at(t)) >= val(b0.piece_at(c))
                    for t in attacked_targets(b1, m0.to_square))
                later = any(moves[j].to_square == c and boards[j].is_capture(moves[j])
                            for j in range(i + 2, min(n, i + 5), 2))
                if forcing and later:
                    notes[i].append(f"in-between move (recaptures on {SQ(c)} later)")

        if i + 2 >= n:
            continue
        b1, b2, b3 = boards[i + 1], boards[i + 2], boards[i + 3]
        m1, m2 = moves[i + 1], moves[i + 2]
        took_bait = m1.to_square == m0.to_square and b1.is_capture(m1)

        # Deflection: a forcing move makes a defender leave, and the next move wins what
        # it guarded (and couldn't be won before).
        d_from, t = m1.from_square, m2.to_square
        if ((b1.is_check() or took_bait) and t != m1.to_square
                and t in b1.attacks(d_from) and t not in b2.attacks(m1.to_square)):
            pays = b3.is_checkmate() or (b2.is_capture(m2) and see(b2, m2) > 0)
            worked_before = False
            if m2 in b0.legal_moves:
                bb = b0.copy(stack=False)
                bb.push(m2)
                worked_before = bb.is_checkmate() or (b0.is_capture(m2) and see(b0, m2) > 0)
            if pays and not worked_before:
                notes[i].append(f"deflection: pulls {pdesc(b1, d_from)} away from {SQ(t)}")

        # Attraction: a sacrifice (not a trade) is taken, and the next move hits the
        # capturing piece on its new square (check, mate or fork).
        if took_bait and see(b1, m1) > captured_value(b0, m0):
            s = m1.to_square
            lured = b2.piece_at(s)
            if lured.piece_type == chess.KING:
                hit = b3.is_check()
            else:
                targets = attacked_targets(b3, m2.to_square)
                hit = s in targets and len(targets) >= 2
            if hit:
                notes[i].append(f"attraction: lures {pdesc(b2, s)} to {SQ(s)}")

        # Clearance: the move vacates a square or line that the side's next move uses
        # to win something: mate, a winning capture (not just a recapture), a fork or a
        # promotion.
        v = m0.from_square
        recapture = b1.is_capture(m1) and m2.to_square == m1.to_square
        pays = (b3.is_checkmate() or m2.promotion
                or (b2.is_capture(m2) and not recapture and see(b2, m2) > 0)
                or len(attacked_targets(b3, m2.to_square)) >= 2)
        if (not b0.is_castling(m0) and m2.from_square != m0.to_square and pays
                and (m2.to_square == v or v in chess.SquareSet(chess.between(m2.from_square, m2.to_square)))):
            notes[i].append(f"clearance: vacates {SQ(v)} for {pdesc(b2, m2.from_square)}")

        # X-ray: the opponent takes on a square, and a piece that was behind the taker
        # (through it) takes back.
        x = m1.from_square
        if (m1.to_square == m0.to_square and m2.to_square == m0.to_square and b2.is_capture(m2)
                and x in chess.SquareSet(chess.between(m2.from_square, m2.to_square))):
            notes[i].append(f"x-ray: {pdesc(b2, m2.from_square)} backs up {SQ(m0.to_square)} "
                            f"through {pdesc(b1, x)}")
    return notes


def theme_of(note: str) -> str | None:
    for key, theme in THEMES.items():
        if note.startswith(key) or (key in ("pin", "skewer") and f" {key}s " in f" {note} "):
            return theme
    if "pins" in note:
        return "pin"
    if "skewers" in note:
        return "skewer"
    return None


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description="Name the tactical motifs in a line of moves.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="Examples:" + __doc__.split("Examples:", 1)[1],
    )
    add_position_args(ap)
    src = ap.add_mutually_exclusive_group()
    src.add_argument("--best", type=int, nargs="?", const=8, metavar="PLIES",
                     help="annotate the engine's best line (default 8 plies)")
    src.add_argument("--played", type=int, nargs="?", const=6, metavar="PLIES",
                     help="annotate the moves played next in the PGN (default 6 plies)")
    add_engine_args(ap, movetime=3)
    ap.add_argument("--json", action="store_true")
    opts = ap.parse_args(argv)

    # --line means "moves to annotate" here, not "play first" as in the other tools.
    line_text = opts.line
    opts.line = None
    try:
        board, node, _ = resolve_position(opts)
        if line_text:
            moves, b = [], board.copy()
            for tok in line_text.replace(",", " ").split():
                tok = tok.split(".")[-1] if "." in tok and not tok[0].isalpha() else tok
                if tok:
                    m = parse_move(b, tok)
                    moves.append(m)
                    b.push(m)
        elif opts.best:
            engine = open_engine(opts.threads, opts.hash, opts.engine, engine_limit(opts).time)
            try:
                info = engine.analyse(board, engine_limit(opts))
            finally:
                engine.quit()
            moves = (info.get("pv") or [])[:opts.best]
        elif opts.played:
            if node is None:
                raise ChessError("--played needs a PGN position")
            moves, n = [], node
            while n.variations and len(moves) < opts.played:
                n = n.variations[0]
                moves.append(n.move)
        else:
            raise ChessError("say which moves to annotate: --line, --best or --played")
    except ChessError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1

    boards = [board.copy()]
    for m in moves:
        nb = boards[-1].copy()
        nb.push(m)
        boards.append(nb)
    later = line_motifs(boards, moves)
    rows = []
    for i, m in enumerate(moves):
        notes = describe_move(boards[i], m, sound=bool(opts.best)) + later[i]
        rows.append({"move": move_label(boards[i], m), "uci": m.uci(), "motifs": notes,
                     "themes": sorted({t for t in map(theme_of, notes) if t})})
    themes = sorted({t for r in rows for t in r["themes"]})

    sys.stdout.reconfigure(encoding="utf-8")
    if opts.json:
        print(json.dumps({"fen": board.fen(), "moves": rows, "themes": themes,
                          "training": [f"https://lichess.org/training/{t}" for t in themes]},
                         indent=2, ensure_ascii=False))
        return 0
    print(f"FEN: {board.fen()}")
    for r in rows:
        print(f"  {r['move']:16} {'; '.join(r['motifs']) or '-'}")
    if themes:
        print("\nThemes: " + ", ".join(themes))
        print("Training: " + "  ".join(f"https://lichess.org/training/{t}" for t in themes))
    return 0


if __name__ == "__main__":
    sys.exit(main())
