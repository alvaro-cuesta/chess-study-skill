"""Asks Maia-3 about many positions at once for eval_many.py, with the Python that install_engine.py
set up (not a tool). UCI, which maia3_uci.py speaks, takes one position at a time.

Each line it reads is {"elos": [...], "positions": [[fen, [moves]], ...]}, and it answers with one
line: for each position, {elo: {move: chance}} with every legal move, the likeliest first.
"""

import json
import sys
from collections import deque

import chess
import torch
from maia3.dataset import get_historical_tokens, tokenize_board
from maia3.uci import load_model, parse_args
from maia3.utils import get_all_possible_moves, mirror_move


def main() -> None:
    answers, sys.stdout = sys.stdout, sys.stderr  # so that nothing else gets in between
    cfg = parse_args(sys.argv[1:])
    model = load_model(cfg)
    index = {m: i for i, m in enumerate(get_all_possible_moves())}

    seen_boards = {}  # the rows of a game share most of their boards, and this is the slow part

    def tokens_of(board: chess.Board) -> torch.Tensor:
        key = (*board.occupied_co, board.pawns, board.knights, board.bishops, board.rooks, board.queens,
               board.kings, board.turn)  # all that tokenize_board looks at
        if key not in seen_boards:
            if len(seen_boards) > 20_000:
                seen_boards.clear()
            seen_boards[key] = tokenize_board(board)
        return seen_boards[key]

    def prepare(fen: str, moves: list[str]):
        board = chess.Board(fen)
        history = deque([tokens_of(board)], maxlen=cfg.history)
        for m in moves:
            board.push(chess.Move.from_uci(m))  # eval_many.py checked that they are legal
            history.append(tokens_of(board))
        legal = [m.uci() for m in board.legal_moves]
        # It sees every position from the side to move, as if it were White.
        seen = legal if board.turn == chess.WHITE else map(mirror_move, legal)
        return get_historical_tokens(history, cfg, 0.0, 0.0, 0.0, 0.0), legal, [index[m] for m in seen]

    for line in sys.stdin:
        asked = json.loads(line)
        tokens, legal, where = zip(*(prepare(*p) for p in asked["positions"]))
        x = torch.stack(tokens).to(cfg.device)
        found = [{} for _ in legal]
        for elo in asked["elos"]:
            rating = torch.full((len(x),), elo, dtype=torch.long, device=cfg.device)
            with torch.no_grad(), torch.autocast("cuda", torch.float16, enabled=cfg.use_amp):
                logits = model(x, rating, rating)[0].float().cpu()
            for answer, row, moves, at in zip(found, logits, legal, where):
                chances = torch.softmax(row[at], -1).tolist() if at else []
                answer[str(elo)] = {m: round(c, 4) for c, m in sorted(zip(chances, moves), key=lambda p: -p[0])}
        print(json.dumps(found), file=answers, flush=True)


if __name__ == "__main__":
    main()
