#!/usr/bin/env python3
"""List the facts of a position, exact from the rules. No engine.

It counts and lists; it doesn't look for tactics or plans. Each section is complete for
what its heading says, and says what it leaves out: material, king safety, pawn structure
(half-open files, pawns no pawn can protect, squares no pawn can attack, pawn breaks,
majorities, bishops), piece activity, undefended pieces, attackers and defenders of every
attacked piece, enemy pieces lined up on one line, and each side's checks, captures and
mates in one. Whether any of it matters is for the reader to work out, with
eval_position.py to check.

Examples:
  inspect_position.py --fen "<FEN>"
  inspect_position.py game.pgn --at 36b
  inspect_position.py game.pgn --at 36w --line "Ne7"      # after a hypothetical move
  inspect_position.py game.pgn --at 36b --json

What each section lists:
- opening: name and ECO code, offline, from Lichess's list of named openings
  (data/openings.tsv): the position itself, so transpositions count, or else the last named
  position on the way there ("named after 1... b6"). A bare FEN only gets a name when it is
  a named position itself.
- material and bishop pair.
- king safety: attacked squares around each king, enemy pieces hitting that zone, pawn
  shield.
- pawns: passed, isolated, doubled, islands.
- structure: open and half-open files; pawns no pawn can ever protect (and whether they sit
  on a file the opponent can use); squares on the 4th to 6th rank that no enemy pawn can
  ever attack; pawn breaks within 2 moves (a pawn that would hit an enemy pawn; a piece in
  its way is named); majorities by wing; each bishop's own pawns on its color and own pawns
  blocking it. "Never" means by pawn advances; a pawn capture can change it.
- piece activity, for each piece but pawns and the king: the squares it can move to and how
  many are safe (no enemy pawn or cheaper piece attacks it, and it isn't attacked while
  undefended), pins respected and checks ignored; and the squares each side's pieces attack
  in the opponent's half, by wing. A piece with few squares can still be doing an important
  job.
- undefended pieces, including those whose only defenders are pinned to their king.
- contested pieces: every attacked piece with its attackers and defenders, counting pieces
  lined up behind others, and marking the ones pinned to their king.
- enemy pieces lined up: every queen, rook or bishop line that hits one enemy piece with
  another behind it, useful or not. Lines through a side's own piece (discovered attacks)
  aren't listed.
- every legal check, capture and mate in one, for both sides (the other side's as if it were
  its move). Nothing says which are good. When the side to move is in check, the other
  side's can't be listed, and the output says so.
"""

from __future__ import annotations

import argparse
import json
import os
import sys

SCRIPTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [d.path for d in os.scandir(SCRIPTS)]  # they import each other across folders
from chesskit import (PIECE_NAMES, PIECE_VALUES, ChessError, add_position_args, opening_name,  # noqa: E402
                      resolve_position)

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


def doubled_pawns(board: chess.Board, color: chess.Color) -> chess.SquareSet:
    """Its pawns with another of its pawns on the same file."""
    pawns = board.pieces(chess.PAWN, color)
    return chess.SquareSet(s for s in pawns if len(pawns & chess.BB_FILES[chess.square_file(s)]) > 1)


def isolated_pawns(board: chess.Board, color: chess.Color) -> chess.SquareSet:
    """Its pawns with none of its pawns on the files next to them."""
    files = {chess.square_file(s) for s in board.pieces(chess.PAWN, color)}
    return chess.SquareSet(s for s in board.pieces(chess.PAWN, color)
                           if not files & {chess.square_file(s) - 1, chess.square_file(s) + 1})


def passed_pawns(board: chess.Board, color: chess.Color) -> chess.SquareSet:
    """Its pawns with no enemy pawn ahead, on their file or the ones next to it."""
    return chess.SquareSet(
        s for s in board.pieces(chess.PAWN, color)
        if not any(abs(chess.square_file(e) - chess.square_file(s)) <= 1
                   and _behind(not color, chess.square_rank(s), chess.square_rank(e))
                   for e in board.pieces(chess.PAWN, not color)))


def pawn_structure(board: chess.Board) -> dict:
    out = {}
    for c in (chess.WHITE, chess.BLACK):
        islands, prev = 0, -2
        for f in sorted({chess.square_file(s) for s in board.pieces(chess.PAWN, c)}):
            if f != prev + 1:
                islands += 1
            prev = f
        out[COLOR[c].lower()] = {"passed": sorted(map(SQ, passed_pawns(board, c))),
                                 "isolated": sorted(map(SQ, isolated_pawns(board, c))),
                                 "doubled": sorted(map(SQ, doubled_pawns(board, c))), "islands": islands}
    return out


WINGS = {"queenside (a-c)": range(0, 3), "center (d-e)": range(3, 5), "kingside (f-h)": range(5, 8)}


def _forward(c: chess.Color) -> int:
    return 1 if c == chess.WHITE else -1


def _behind(c: chess.Color, rank: int, other: int) -> bool:
    """`other` rank is behind `rank` from `c`'s point of view (where its pawns come from)."""
    return other < rank if c == chess.WHITE else other > rank


def structure(board: chess.Board) -> dict:
    """Positional facts about the pawns, files and bishops, exact from the rules.

    "Never" means by pawn advances: a pawn capture changes files and can change it.
    """
    pawns = {c: board.pieces(chess.PAWN, c) for c in (chess.WHITE, chess.BLACK)}
    pawn_files = {c: {chess.square_file(s) for s in pawns[c]} for c in pawns}
    out: dict = {"open_files": [chess.FILE_NAMES[f] for f in range(8)
                                if f not in pawn_files[chess.WHITE] and f not in pawn_files[chess.BLACK]]}
    for c in (chess.WHITE, chess.BLACK):
        enemy = not c
        start_rank = 1 if c == chess.WHITE else 6
        # files with no pawn of ours but an enemy pawn: our rooks can hit that pawn
        half_open = [chess.FILE_NAMES[f] for f in range(8)
                     if f not in pawn_files[c] and f in pawn_files[enemy]]
        # our pawns that no pawn of ours can ever protect (off the starting rank)
        unprotectable = []
        for s in pawns[c]:
            f, r = chess.square_file(s), chess.square_rank(s)
            if r == start_rank:
                continue
            if not any(abs(chess.square_file(p) - f) == 1 and _behind(c, r, chess.square_rank(p))
                       for p in pawns[c]):
                on_half_open = f not in pawn_files[enemy]
                unprotectable.append(SQ(s) + (" (on a half-open file for the opponent)" if on_half_open else ""))
        # squares on the 4th to 6th rank (seen from c) that no enemy pawn can ever attack;
        # further on, no enemy pawn can attack any square
        holes = []
        fe = _forward(enemy)
        ranks = range(3, 6) if c == chess.WHITE else range(2, 5)
        for f in range(8):
            for r in ranks:
                sq = chess.square(f, r)
                if sq in pawns[enemy]:
                    continue
                # an enemy pawn attacks sq from rank r - fe; it can get there if it is on
                # that rank or behind it
                if any(abs(chess.square_file(e) - f) == 1 and (r - fe - chess.square_rank(e)) * fe >= 0
                       for e in pawns[enemy]):
                    continue
                supported = bool(board.attackers(c, sq) & pawns[c])
                holes.append(SQ(sq) + (" (supported by a pawn)" if supported else ""))
        # pawn breaks: a pawn that attacks an enemy pawn now, or after 1-2 pushes; pieces
        # standing in its way are named, since they can move (a pawn there ends the search)
        breaks = []
        fw = _forward(c)
        for s in sorted(pawns[c]):
            f, r = chess.square_file(s), chess.square_rank(s)
            in_way: list[str] = []
            for k in range(4):
                rk = r + k * fw
                if not 0 <= rk <= 7:
                    break
                sq = chess.square(f, rk)
                if k and board.piece_at(sq):
                    if board.piece_type_at(sq) == chess.PAWN:
                        break
                    in_way.append(pdesc(board, sq))
                cost = k - 1 if (r == start_rank and k >= 2) else k
                if cost > 2:
                    break
                hits = [SQ(e) for e in pawns[enemy]
                        if abs(chess.square_file(e) - f) == 1 and chess.square_rank(e) == rk + fw]
                if hits:
                    when = "now" if cost == 0 else f"{cost} move{'s' if cost > 1 else ''}"
                    breaks.append(f"{SQ(sq)} hits {', '.join(hits)} ({when}"
                                  + (f"; {', '.join(in_way)} in the way" if in_way else "") + ")")
        # majorities by wing
        majorities = []
        for wing, files in WINGS.items():
            mine = sum(1 for s in pawns[c] if chess.square_file(s) in files)
            theirs = sum(1 for s in pawns[enemy] if chess.square_file(s) in files)
            if mine > theirs:
                majorities.append(f"{wing} {mine} vs {theirs}")
        # bishops: own pawns on the bishop's color, own pawns blocking its diagonals next
        bishops = []
        for b in board.pieces(chess.BISHOP, c):
            color = chess.BB_LIGHT_SQUARES if chess.BB_SQUARES[b] & chess.BB_LIGHT_SQUARES else chess.BB_DARK_SQUARES
            same = sum(1 for s in pawns[c] if chess.BB_SQUARES[s] & color)
            ahead = [s for s in board.attacks(b) & pawns[c]
                     if _behind(c, chess.square_rank(s), chess.square_rank(b))]
            blockers = sorted(SQ(s) for s in ahead)
            bishops.append(f"B{SQ(b)} ({'light' if color == chess.BB_LIGHT_SQUARES else 'dark'}): "
                           f"own pawns on its color {same}/{len(pawns[c])}"
                           + (f"; blocked by own pawns {', '.join(blockers)}" if blockers else ""))
        out[COLOR[c].lower()] = {"half_open_files": half_open, "unprotectable_pawns": sorted(unprotectable),
                                 "squares_no_enemy_pawn_can_attack": holes, "pawn_breaks": breaks,
                                 "majorities": majorities, "bishops": bishops}
    return out



def _safe_square(board: chess.Board, sq: int, to: int) -> bool:
    """Could the piece on `sq` stand on `to` without being won? Unsafe when an enemy
    pawn or a cheaper enemy piece attacks `to`, or an enemy piece attacks it and no own
    piece defends it (after the move, so x-rays through `sq` count). Taking an enemy
    piece worth at least as much is always counted as safe."""
    piece = board.piece_at(sq)
    target = board.piece_at(to)
    if target and val(target) >= val(piece):
        return True
    b = board.copy(stack=False)
    b.remove_piece_at(sq)
    b.set_piece_at(to, piece)
    enemy = b.attackers(not piece.color, to)
    if not enemy:
        return True
    if any(val(b.piece_at(a)) < val(piece) for a in enemy):
        return False
    return bool(b.attackers(piece.color, to))


def activity(board: chess.Board) -> dict:
    """Piece activity per side: for each piece (not pawns or the king), the squares it
    can move to and how many of them are safe; the pieces with the fewest safe squares;
    and the squares each side's pieces attack in the opponent's half, by wing."""
    out = {}
    for color in (chess.WHITE, chess.BLACK):
        pieces = []
        for pt in (chess.QUEEN, chess.ROOK, chess.BISHOP, chess.KNIGHT):
            for sq in board.pieces(pt, color):
                dest = board.attacks(sq) & ~board.occupied_co[color] & board.pin(color, sq)
                safe = [t for t in dest if _safe_square(board, sq, t)]
                pieces.append({"piece": pdesc(board, sq), "squares": len(dest), "safe": len(safe),
                               "pinned": board.is_pinned(color, sq)})
        fewest = min((x["safe"] for x in pieces), default=None)
        half = chess.BB_RANK_5 | chess.BB_RANK_6 | chess.BB_RANK_7 | chess.BB_RANK_8 \
            if color == chess.WHITE else chess.BB_RANK_1 | chess.BB_RANK_2 | chess.BB_RANK_3 | chess.BB_RANK_4
        attacked = chess.SquareSet()
        for pt in (chess.QUEEN, chess.ROOK, chess.BISHOP, chess.KNIGHT):
            for sq in board.pieces(pt, color):
                attacked |= board.attacks(sq)
        attacked &= chess.SquareSet(half)
        wings = {name: sum(1 for t in attacked if chess.square_file(t) in files) for name, files in WINGS.items()}
        out[COLOR[color].lower()] = {
            "pieces": pieces,
            "total_safe": sum(x["safe"] for x in pieces),
            "fewest_safe": [x["piece"] for x in pieces if x["safe"] == fewest],
            "attacked_in_enemy_half_by_wing": wings,
        }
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


def _pinned_off(board: chess.Board, piece_sq: int, target: int) -> bool:
    """The piece is pinned to its king and can't move to `target`."""
    color = board.color_at(piece_sq)
    return board.king(color) is not None and target not in board.pin(color, piece_sq)


def loose_pieces(board: chess.Board) -> dict:
    """For each side: its pieces (kings aside) that nothing defends. A defender pinned to
    its king off that square doesn't count; those pieces say so."""
    out = {}
    for c in (chess.WHITE, chess.BLACK):
        loose = []
        for sq, piece in board.piece_map().items():
            if piece.color != c or piece.piece_type == chess.KING:
                continue
            defenders = board.attackers(c, sq)
            if any(not _pinned_off(board, d, sq) for d in defenders):
                continue
            notes = ["attacked"] if board.attackers(not c, sq) else []
            if defenders:
                notes.append("only defended by pinned " + ", ".join(pdesc(board, d) for d in defenders))
            loose.append(pdesc(board, sq) + (f" ({'; '.join(notes)})" if notes else ""))
        out[COLOR[c].lower()] = sorted(loose)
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
            notes = (["behind"] if behind else []) + (["pinned"] if _pinned_off(board, s, sq) else [])
            out[COLOR[board.piece_at(s).color].lower()].append(
                pdesc(board, s) + (f" ({', '.join(notes)})" if notes else ""))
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


def alignments(board: chess.Board) -> list[str]:
    """Every queen, rook or bishop line that hits an enemy piece with another enemy piece
    next behind it. All of them: whether one is a useful pin or skewer isn't judged."""
    found = []
    for sq, piece in sorted(board.piece_map().items()):
        for df, dr in RAYS.get(piece.piece_type, []):
            hits = []
            f, r = chess.square_file(sq) + df, chess.square_rank(sq) + dr
            while 0 <= f < 8 and 0 <= r < 8 and len(hits) < 2:
                s = chess.square(f, r)
                if board.piece_at(s):
                    hits.append(s)
                f, r = f + df, r + dr
            if len(hits) < 2 or any(board.color_at(h) == piece.color for h in hits):
                continue
            king = " (absolute pin)" if board.piece_type_at(hits[1]) == chess.KING else \
                " (check)" if board.piece_type_at(hits[0]) == chess.KING else ""
            found.append(f"{COLOR[piece.color]} {pname(board, sq)}: {pname(board, hits[0])}, "
                         f"then {pname(board, hits[1])}{king}")
    return found


def forcing_moves(board: chess.Board) -> dict:
    """The side to move's mates in one, checks and captures: every legal one."""
    mates, checks, captures = [], [], []
    for m in board.legal_moves:
        san = board.san(m)
        if san.endswith("#"):
            mates.append(san)
        elif san.endswith("+"):
            checks.append(san)
        if board.is_capture(m):
            captures.append(san)
    return {"mate_in_one": sorted(mates), "checks": sorted(checks), "captures": sorted(captures)}


def inspect(board: chess.Board) -> dict:
    data = {
        "fen": board.fen(),
        "side_to_move": COLOR[board.turn].lower(),
        "status": ("checkmate" if board.is_checkmate() else "stalemate" if board.is_stalemate()
                   else "check" if board.is_check() else "normal"),
        "legal_moves": board.legal_moves.count(),
        "opening": opening_name(board),
        "material": material(board),
        "king_safety": king_safety(board),
        "pawns": pawn_structure(board),
        "structure": structure(board),
        "activity": activity(board),
        "loose": loose_pieces(board),
        "contested": contested(board),
        "lined_up": alignments(board),
        "forcing_moves": {},
    }
    for c in (board.turn, not board.turn):
        b = hypothetical_turn(board, c)  # None: the side to move is in check, so it can't pass
        data["forcing_moves"][COLOR[c].lower()] = forcing_moves(b) if b is not None else None
    return data


def fmt_list(xs, empty="none") -> str:
    return ", ".join(xs) if xs else empty


def print_text(d: dict) -> None:
    stm = d["side_to_move"].capitalize()
    print(f"FEN: {d['fen']}")
    if d["opening"]:
        o = d["opening"]
        print(f"Opening: {o['eco']} {o['name']}" + ("" if o["exact"] else f" (named after {o['after']})"))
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
    st = d["structure"]
    print("\nStructure (positional facts; 'never' = by pawn advances, captures can change it):")
    print(f"  Open files: {fmt_list(st['open_files'])}")
    for c in ("white", "black"):
        x = st[c]
        print(f"  {c.capitalize()}: half-open files {fmt_list(x['half_open_files'])}; "
              f"majorities {fmt_list(x['majorities'])}")
        print(f"    pawns off their starting rank that no pawn can ever protect: {fmt_list(x['unprotectable_pawns'])}")
        print(f"    squares on its 4th-6th rank no enemy pawn can ever attack: "
              f"{fmt_list(x['squares_no_enemy_pawn_can_attack'])}")
        print(f"    pawn breaks within 2 moves: {fmt_list(x['pawn_breaks'])}")
        for b in x["bishops"]:
            print(f"    {b}")
    print("\nPiece activity (squares a piece can move to, safe/all; safe = no enemy pawn or "
          "cheaper piece attacks it,\n  and it isn't attacked while undefended):")
    for c in ("white", "black"):
        a = d["activity"][c]
        pcs = ", ".join(f"{x['piece']} {x['safe']}/{x['squares']}{' (pinned)' if x['pinned'] else ''}"
                        for x in a["pieces"])
        w = a["attacked_in_enemy_half_by_wing"]
        print(f"  {c.capitalize()}: {pcs or 'no pieces'}; total safe {a['total_safe']}; "
              f"fewest safe: {fmt_list(a['fewest_safe'])}")
        print(f"    squares attacked in the opponent's half: "
              + ", ".join(f"{k} {v}" for k, v in w.items()))
    print("\nUndefended pieces (kings aside):")
    for c, t in d["loose"].items():
        print(f"  {c.capitalize()}: {fmt_list(t)}")
    print("\nContested pieces (attackers vs defenders; 'behind' = lined up behind another piece;\n"
          "  'pinned' = pinned to its king, so it can't take part; a king can't take a defended piece):")
    for x in d["contested"] or [{"piece": None}]:
        if x["piece"] is None:
            print("  none")
            break
        print(f"  {x['color'].capitalize()} {x['piece']}: {len(x['attackers'])} attacker(s) "
              f"{fmt_list(x['attackers'])} vs {len(x['defenders'])} defender(s) {fmt_list(x['defenders'], '-')}")
    print("\nEnemy pieces lined up (every one, useful or not; lines through a side's own piece aren't listed):")
    for p in d["lined_up"] or ["none"]:
        print(f"  {p}")
    print("\nChecks, captures and mates in one (every legal one, good or bad):")
    for c, o in d["forcing_moves"].items():
        note = "" if c == d["side_to_move"] else " (if it were its move)"
        if o is None:
            print(f"  {c.capitalize()}: not listed, because {stm} is in check and can't pass the move")
            continue
        print(f"  {c.capitalize()}{note}: mates in one {fmt_list(o['mate_in_one'])}; "
              f"checks {fmt_list(o['checks'])}; captures {fmt_list(o['captures'])}")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description="List the concrete facts of a chess position.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__.split("\n", 1)[1].strip(),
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
