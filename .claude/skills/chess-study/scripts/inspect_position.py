#!/usr/bin/env python3
"""List the concrete facts of a position, to explain *why* a move is good or bad.

No engine: everything here is computed exactly from the rules, so it is safe to
quote. Reports material, king safety, pawn structure, pieces that are en prise or
loose, pins and skewers, checks and captures (with static exchange values),
mate-in-one, possible forks, and what the side NOT to move would threaten if it
were its turn.

Examples:
  inspect_position.py --fen "<FEN>"
  inspect_position.py game.pgn --at 36b
  inspect_position.py game.pgn --at 36w --line "Ne7"      # after a hypothetical move
  inspect_position.py game.pgn --at 36b --json
"""

from __future__ import annotations

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from chesskit import PIECE_NAMES, PIECE_VALUES, ChessError, add_position_args, resolve_position  # noqa: E402

import chess  # noqa: E402

SQ = chess.square_name
COLOR = {chess.WHITE: "White", chess.BLACK: "Black"}


def val(piece: chess.Piece | None) -> int:
    return PIECE_VALUES[piece.piece_type] if piece else 0


def pdesc(board: chess.Board, sq: int) -> str:
    p = board.piece_at(sq)
    return f"{p.symbol().upper() if p.piece_type != chess.PAWN else ''}{SQ(sq)}" if p else SQ(sq)


def pname(board: chess.Board, sq: int) -> str:
    p = board.piece_at(sq)
    return f"{PIECE_NAMES[p.piece_type]} {SQ(sq)}"


# --------------------------------------------------------------------------- exchanges

def captured_value(board: chess.Board, move: chess.Move) -> int:
    if board.is_en_passant(move):
        return 1
    return val(board.piece_at(move.to_square))


def see(board: chess.Board, move: chess.Move) -> int:
    """Static exchange evaluation of a capture, in pawns, for the side making it.

    Plays out the cheapest legal recapture on the square each time, letting either
    side stop when continuing would lose material. Uses legal moves, so pins count.
    """
    target = move.to_square
    gains = [captured_value(board, move)]
    b = board.copy(stack=False)
    on_square = val(b.piece_at(move.from_square))
    if move.promotion:
        on_square = PIECE_VALUES[move.promotion]
        gains[0] += on_square - 1
    b.push(move)
    while True:
        recaptures = [m for m in b.legal_moves if m.to_square == target]
        if not recaptures:
            break
        m = min(recaptures, key=lambda m: val(b.piece_at(m.from_square)))
        gains.append(on_square - gains[-1])
        on_square = val(b.piece_at(m.from_square))
        b.push(m)
    while len(gains) > 1:
        last = gains.pop()
        gains[-1] = -max(-gains[-1], last)
    return gains[0]


def hypothetical_turn(board: chess.Board, color: chess.Color) -> chess.Board | None:
    """The board with `color` to move (a 'null move'), or None if that's illegal."""
    if board.turn == color:
        return board
    b = board.copy(stack=False)
    b.turn = color
    b.ep_square = None
    return b if b.is_valid() else None


# --------------------------------------------------------------------------- sections

def material(board: chess.Board) -> dict:
    out = {}
    for c in (chess.WHITE, chess.BLACK):
        counts = {PIECE_NAMES[t]: len(board.pieces(t, c)) for t in range(1, 6)}
        out[COLOR[c].lower()] = {"points": sum(PIECE_VALUES[t] * len(board.pieces(t, c)) for t in range(1, 6)),
                                 "pieces": counts,
                                 "bishop_pair": len(board.pieces(chess.BISHOP, c)) >= 2}
    out["balance"] = out["white"]["points"] - out["black"]["points"]
    return out


def pawn_structure(board: chess.Board) -> dict:
    out = {}
    for c in (chess.WHITE, chess.BLACK):
        pawns = board.pieces(chess.PAWN, c)
        enemy = board.pieces(chess.PAWN, not c)
        files = [chess.square_file(s) for s in pawns]
        doubled = sorted({SQ(s) for s in pawns if files.count(chess.square_file(s)) > 1})
        isolated = sorted(SQ(s) for s in pawns
                          if not any(abs(f - chess.square_file(s)) == 1 for f in files))
        passed = []
        for s in pawns:
            f, r = chess.square_file(s), chess.square_rank(s)
            ahead = (lambda rr: rr > r) if c == chess.WHITE else (lambda rr: rr < r)
            if not any(abs(chess.square_file(e) - f) <= 1 and ahead(chess.square_rank(e)) for e in enemy):
                passed.append(SQ(s))
        islands, prev = 0, -2
        for f in sorted(set(files)):
            if f != prev + 1:
                islands += 1
            prev = f
        out[COLOR[c].lower()] = {"passed": sorted(passed), "isolated": isolated,
                                 "doubled": doubled, "islands": islands}
    return out


def king_safety(board: chess.Board) -> dict:
    out = {}
    for c in (chess.WHITE, chess.BLACK):
        k = board.king(c)
        if k is None:
            continue
        zone = list(chess.SquareSet(chess.BB_KING_ATTACKS[k]))
        attacked = [s for s in zone if board.is_attacked_by(not c, s)]
        attackers = set()
        for s in zone + [k]:
            attackers |= set(board.attackers(not c, s))
        shield_rank = 1 if c == chess.WHITE else -1
        shield = [s for s in zone if chess.square_rank(s) == chess.square_rank(k) + shield_rank
                  and board.piece_at(s) == chess.Piece(chess.PAWN, c)]
        out[COLOR[c].lower()] = {
            "king": SQ(k),
            "in_check": board.is_check() and board.turn == c,
            "zone_squares_attacked": f"{len(attacked)}/{len(zone)}",
            "attacked_squares": sorted(SQ(s) for s in attacked),
            "enemy_pieces_hitting_zone": sorted(pdesc(board, s) for s in attackers),
            "pawn_shield": sorted(SQ(s) for s in shield),
        }
    return out


def threatened_pieces(board: chess.Board) -> dict:
    """For each side: its pieces the opponent could win by capturing (SEE > 0), and loose pieces."""
    out = {}
    for c in (chess.WHITE, chess.BLACK):
        b = hypothetical_turn(board, not c)
        en_prise, loose = [], []
        for sq, piece in board.piece_map().items():
            if piece.color != c or piece.piece_type == chess.KING:
                continue
            defended = bool(board.attackers(c, sq))
            attacked = bool(board.attackers(not c, sq))
            if not defended:
                loose.append(pdesc(board, sq) + (" (attacked)" if attacked else ""))
            if b is not None and attacked:
                caps = [m for m in b.legal_moves if m.to_square == sq]
                best = max((see(b, m) for m in caps), default=0)
                if best > 0:
                    en_prise.append({"piece": pname(board, sq), "wins": best,
                                     "by": sorted({b.san(m) for m in caps if see(b, m) == best})})
        out[COLOR[c].lower()] = {"en_prise": en_prise, "loose": sorted(loose)}
    return out


def lined_up(board: chess.Board, sq: int) -> dict:
    """Every piece of each side that bears on sq, in the order they can take part in an
    exchange: direct attackers first, then pieces lined up behind them (batteries, x-rays)."""
    b = board.copy(stack=False)
    out = {"white": [], "black": []}
    seen: set[int] = set()
    behind = False
    while True:
        new = [s for s in chess.SquareSet(b.attackers_mask(chess.WHITE, sq) | b.attackers_mask(chess.BLACK, sq))
               if s not in seen]
        if not new:
            return out
        for s in new:
            out[COLOR[board.piece_at(s).color].lower()].append(pdesc(board, s) + (" (behind)" if behind else ""))
            seen.add(s)
            b.remove_piece_at(s)
        behind = True


def contested(board: chess.Board) -> list[dict]:
    """Attacked pieces (kings aside) with everything attacking and defending them."""
    out = []
    for sq, piece in sorted(board.piece_map().items()):
        if piece.piece_type == chess.KING or not board.attackers(not piece.color, sq):
            continue
        sides = lined_up(board, sq)
        own, opp = COLOR[piece.color].lower(), COLOR[not piece.color].lower()
        out.append({"piece": pname(board, sq), "color": own,
                    "attackers": sides[opp], "defenders": sides[own]})
    return out


RAYS = {chess.ROOK: [(1, 0), (-1, 0), (0, 1), (0, -1)],
        chess.BISHOP: [(1, 1), (1, -1), (-1, 1), (-1, -1)]}
RAYS[chess.QUEEN] = RAYS[chess.ROOK] + RAYS[chess.BISHOP]


def pins_and_skewers(board: chess.Board) -> list[str]:
    found = []
    for sq, piece in board.piece_map().items():
        if piece.piece_type not in RAYS:
            continue
        for df, dr in RAYS[piece.piece_type]:
            hits = []
            f, r = chess.square_file(sq) + df, chess.square_rank(sq) + dr
            while 0 <= f < 8 and 0 <= r < 8 and len(hits) < 2:
                s = chess.square(f, r)
                if board.piece_at(s):
                    hits.append(s)
                f, r = f + df, r + dr
            if len(hits) < 2:
                continue
            front, back = board.piece_at(hits[0]), board.piece_at(hits[1])
            if front.color == piece.color or back.color == piece.color:
                continue
            who = f"{COLOR[piece.color]} {pname(board, sq)}"
            defended = lambda s: bool(board.attackers(board.piece_at(s).color, s))  # noqa: E731
            # Winning the back piece is worth it if it is undefended or worth more than the attacker.
            back_wins = back.piece_type != chess.KING and (not defended(hits[1]) or val(back) > val(piece))
            front_must_move = (front.piece_type == chess.KING or val(front) > val(piece)
                               or not defended(hits[0]))
            if back.piece_type == chess.KING:
                found.append(f"{who} pins {pname(board, hits[0])} to the king (absolute pin)")
            elif val(back) > val(front) and back_wins:
                found.append(f"{who} pins {pname(board, hits[0])} to {pname(board, hits[1])} (relative pin)")
            elif val(front) > val(back) and front_must_move and back_wins:
                found.append(f"{who} skewers {pname(board, hits[0])} through to {pname(board, hits[1])}")
    return found


def tactics_for_side_to_move(board: chess.Board) -> dict:
    checks, captures, mates, forks = [], [], [], []
    for m in board.legal_moves:
        san = board.san(m)
        if board.is_capture(m):
            captures.append({"move": san, "see": see(board, m)})
        b = board.copy(stack=False)
        b.push(m)
        if b.is_checkmate():
            mates.append(san)
        elif b.is_check():
            checks.append(san)
        # Forks: the moved piece attacks two or more targets worth hitting.
        mover = b.piece_at(m.to_square)
        targets = []
        for t in b.attacks(m.to_square):
            p = b.piece_at(t)
            if not p or p.color == mover.color:
                continue
            if p.piece_type == chess.KING or val(p) > val(mover) or not b.attackers(p.color, t):
                targets.append(pdesc(b, t))
        if len(targets) >= 2:
            safe = not b.attackers(not mover.color, m.to_square) or \
                all(see(b, r) <= 0 for r in b.legal_moves if r.to_square == m.to_square)
            forks.append({"move": san, "targets": targets, "piece_safe_on_square": safe})
    captures.sort(key=lambda c: -c["see"])
    return {"mate_in_one": mates, "checks": checks, "captures": captures, "forks": forks}


def inspect(board: chess.Board) -> dict:
    data = {
        "fen": board.fen(),
        "side_to_move": COLOR[board.turn].lower(),
        "status": ("checkmate" if board.is_checkmate() else "stalemate" if board.is_stalemate()
                   else "check" if board.is_check() else "normal"),
        "legal_moves": board.legal_moves.count(),
        "material": material(board),
        "king_safety": king_safety(board),
        "pawns": pawn_structure(board),
        "threatened": threatened_pieces(board),
        "contested": contested(board),
        "pins_and_skewers": pins_and_skewers(board),
        "side_to_move_options": tactics_for_side_to_move(board),
    }
    other = hypothetical_turn(board, not board.turn)
    if other is not None:
        t = tactics_for_side_to_move(other)
        data["opponent_threats"] = {
            "mate_in_one": t["mate_in_one"],
            "winning_captures": [c for c in t["captures"] if c["see"] > 0],
            "forks": [f for f in t["forks"] if f["piece_safe_on_square"]],
        }
    return data


def fmt_list(xs, empty="none") -> str:
    return ", ".join(xs) if xs else empty


def print_text(d: dict) -> None:
    stm = d["side_to_move"].capitalize()
    print(f"FEN: {d['fen']}")
    print(f"{stm} to move. Status: {d['status']}. Legal moves: {d['legal_moves']}.")
    m = d["material"]
    bal = m["balance"]
    print(f"\nMaterial: White {m['white']['points']} vs Black {m['black']['points']} "
          f"({'equal' if bal == 0 else ('White' if bal > 0 else 'Black') + f' +{abs(bal)}'})")
    for c in ("white", "black"):
        pcs = ", ".join(f"{n}{'s' if k != 1 else ''} {k}" for n, k in m[c]["pieces"].items() if k)
        print(f"  {c.capitalize()}: {pcs}{' (bishop pair)' if m[c]['bishop_pair'] else ''}")
    print("\nKing safety:")
    for c, k in d["king_safety"].items():
        print(f"  {c.capitalize()} king {k['king']}{' (in check)' if k['in_check'] else ''}: "
              f"zone squares attacked {k['zone_squares_attacked']} ({fmt_list(k['attacked_squares'])}); "
              f"enemy pieces hitting zone: {fmt_list(k['enemy_pieces_hitting_zone'])}; "
              f"pawn shield: {fmt_list(k['pawn_shield'])}")
    print("\nPawns:")
    for c, p in d["pawns"].items():
        print(f"  {c.capitalize()}: passed {fmt_list(p['passed'])}; isolated {fmt_list(p['isolated'])}; "
              f"doubled {fmt_list(p['doubled'])}; islands {p['islands']}")
    print("\nPieces in danger (if the opponent were to move; 'wins' = pawns won by exchange):")
    for c, t in d["threatened"].items():
        ep = [f"{x['piece']} (wins {x['wins']} via {fmt_list(x['by'])})" for x in t["en_prise"]]
        print(f"  {c.capitalize()}: en prise: {fmt_list(ep)}; loose (undefended): {fmt_list(t['loose'])}")
    print("\nContested pieces (attackers vs defenders; 'behind' = lined up behind another piece):")
    for x in d["contested"] or [{"piece": None}]:
        if x["piece"] is None:
            print("  none")
            break
        print(f"  {x['color'].capitalize()} {x['piece']}: {len(x['attackers'])} attacker(s) "
              f"{fmt_list(x['attackers'])} vs {len(x['defenders'])} defender(s) {fmt_list(x['defenders'], '-')}")
    print("\nPins and skewers:")
    for p in d["pins_and_skewers"] or ["none"]:
        print(f"  {p}")
    o = d["side_to_move_options"]
    print(f"\n{stm}'s options:")
    print(f"  Mate in one: {fmt_list(o['mate_in_one'])}")
    print(f"  Checks: {fmt_list(o['checks'])}")
    print(f"  Captures (exchange value): "
          f"{fmt_list([c['move'] + ' ' + format(c['see'], '+d') for c in o['captures']])}")
    print(f"  Forks: {fmt_list([f['move'] + ' → ' + '+'.join(f['targets']) + ('' if f['piece_safe_on_square'] else ' (piece can be taken)') for f in o['forks']])}")
    if "opponent_threats" in d:
        t = d["opponent_threats"]
        opp = "Black" if stm == "White" else "White"
        print(f"\n{opp}'s threats (what {opp} could do if it were {opp}'s move):")
        print(f"  Mate in one: {fmt_list(t['mate_in_one'])}")
        print(f"  Winning captures: {fmt_list([c['move'] + ' ' + format(c['see'], '+d') for c in t['winning_captures']])}")
        print(f"  Safe forks: {fmt_list([f['move'] + ' → ' + '+'.join(f['targets']) for f in t['forks']])}")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description="List the concrete facts of a chess position.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="Examples:" + __doc__.split("Examples:", 1)[1],
    )
    add_position_args(ap)
    ap.add_argument("--json", action="store_true", help="print JSON instead of text")
    opts = ap.parse_args(argv)
    try:
        board, _, _ = resolve_position(opts)
    except ChessError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    data = inspect(board)
    sys.stdout.reconfigure(encoding="utf-8")
    if opts.json:
        print(json.dumps(data, indent=2, ensure_ascii=False))
    else:
        print_text(data)
    return 0


if __name__ == "__main__":
    sys.exit(main())
