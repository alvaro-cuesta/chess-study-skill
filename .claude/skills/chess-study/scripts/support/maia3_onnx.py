"""Runs Maia-3 with ONNX Runtime instead of PyTorch, with the Python that install_engine.py set up for
the onnx builds (not a tool). It answers as maia3_uci.py does, or as maia3_many.py with --many. --half is
for the networks in half precision.

Maia-3's own package needs PyTorch, so what we use of it is done here: how the network sees a board,
and the order of its moves. It sees every position from the side to move, as if it were White.
"""

import json
import os
import random
import sys
from collections import deque

SCRIPTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [d.path for d in os.scandir(SCRIPTS)]  # they import each other across folders
import chess  # noqa: E402
import numpy as np  # noqa: E402
from engines import MAIA3_HISTORY_INPUT as HISTORY_INPUT  # noqa: E402
from machine import available_cpus  # noqa: E402

HISTORY = 8  # the positions it looks at, the last one included


def tokens_of(board: chess.Board) -> np.ndarray:
    """64 squares x 12 pieces: pawn, knight, bishop, rook, queen and king, first of the side to move."""
    kinds = (board.pawns, board.knights, board.bishops, board.rooks, board.queens, board.kings)
    sides = (board.occupied_co[board.turn], board.occupied_co[not board.turn])
    ranks = np.array([side & kind for side in sides for kind in kinds], dtype="<u8").view(np.uint8).reshape(12, 8)
    if board.turn == chess.BLACK:
        ranks = ranks[:, ::-1]
    return np.unpackbits(ranks, axis=1, bitorder="little").T


def place_of(move: chess.Move, turn: chess.Color) -> int:
    """Where the network says the chance of a move: 64 x 64 from and to, and then the promotions."""
    start, end = (move.from_square, move.to_square) if turn else (move.from_square ^ 56, move.to_square ^ 56)
    if not move.promotion:
        return start * 64 + end
    return 4096 + (chess.square_file(start) * 8 + chess.square_file(end)) * 4 + "qrbn".index(chess.piece_symbol(move.promotion))


def read(fen: str, moves: list[str]) -> tuple[chess.Board, np.ndarray]:
    """The position after the moves, and what the network sees of it. At the start of a game, the first
    position takes the place of the missing ones."""
    board = chess.Board(fen)
    seen = deque([tokens_of(board)], maxlen=HISTORY)
    for m in moves:
        board.push(board.parse_uci(m))
        seen.append(tokens_of(board))
    return board, np.concatenate([seen[0]] * (HISTORY - len(seen)) + list(seen), axis=1)


def softmax(x: np.ndarray) -> np.ndarray:
    e = np.exp(x - x.max())
    return e / e.sum()


class Network:
    def __init__(self, path: str, half: bool):
        import onnxruntime as ort
        options = ort.SessionOptions()
        options.log_severity_level = 3  # it warns of the part that install_engine.py disconnected
        if (cpus := available_cpus()) < (os.cpu_count() or 1):  # in a container, it would count the whole computer's
            options.intra_op_num_threads = cpus
        if half:  # with all the optimizations, these networks make ONNX Runtime crash (1.23.2 and 1.32.0)
            options.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_BASIC
        self.precision = np.float16 if half else np.float32
        self.session = ort.InferenceSession(path, options, providers=["CPUExecutionProvider"])

    def ask(self, seen: np.ndarray, elo: int, oppo_elo: int) -> tuple[np.ndarray, np.ndarray]:
        """For each position, its moves and its loss, draw and win, before softmax."""
        elos = {k: np.full(len(seen), v, np.float32) for k, v in (("elo_self", elo), ("elo_oppo", oppo_elo))}
        return self.session.run(["logits_move", "logits_value"], {
            "tokens": seen[:, :, -12:].astype(np.float32), HISTORY_INPUT: seen.astype(self.precision), **elos})


def chances(board: chess.Board, logits: np.ndarray) -> list[tuple[chess.Move, float]]:
    """Every legal move with its chance, the likeliest first."""
    legal = list(board.legal_moves)
    if not legal:
        return []
    found = softmax(logits[[place_of(m, board.turn) for m in legal]].astype(np.float64)).tolist()
    return sorted(zip(legal, found), key=lambda x: -x[1])


def thousandths(parts: list[float]) -> list[int]:
    """Whole numbers that add up to 1000."""
    whole = [int(p * 1000) for p in parts]
    for i in sorted(range(len(parts)), key=lambda i: whole[i] - parts[i] * 1000)[:1000 - sum(whole)]:
        whole[i] += 1
    return whole


def many(network: Network) -> None:
    for line in sys.stdin:
        asked = json.loads(line)
        boards, seen = zip(*(read(*p) for p in asked["positions"]))
        seen, found = np.stack(seen), [{} for _ in boards]
        for elo in asked["elos"]:
            for answer, board, logits in zip(found, boards, network.ask(seen, elo, elo)[0]):
                answer[str(elo)] = {m.uci(): round(c, 4) for m, c in chances(board, logits)}
        print(json.dumps(found), flush=True)


def uci(network: Network) -> None:
    board, seen = read(chess.STARTING_FEN, [])
    settings = {"selfelo": 1500, "oppoelo": 1500, "multipv": 20}
    for line in sys.stdin:
        command, *words = line.split() or [""]
        if command == "uci":
            print("id name Maia3\nid author CSSLab")
            for name in ("Elo", "SelfElo", "OppoElo"):
                print(f"option name {name} type spin default 1500 min 0 max 5000")
            print("option name MultiPV type spin default 20 min 1 max 20\nuciok", flush=True)
        elif command == "isready":
            print("readyok", flush=True)
        elif command == "setoption" and len(words) == 4:  # name X value N
            name, value = words[1].lower(), int(words[3])
            settings.update({"selfelo": value, "oppoelo": value} if name == "elo" else {name: value})
        elif command == "position":
            before, _, moves = " ".join(words).partition("moves")
            fen = chess.STARTING_FEN if before.startswith("startpos") else before.removeprefix("fen").strip()
            board, seen = read(fen, moves.split())
        elif command == "go":
            likely = []
            if not board.is_game_over():
                logits, value = network.ask(seen[None], settings["selfelo"], settings["oppoelo"])
                likely = chances(board, logits[0])
                print("info string value", *thousandths(softmax(value[0]).tolist()[::-1]))
            for move, chance in likely[:settings["multipv"]]:
                print(f"info string policy {move.uci()} {chance:.5f}")
            drawn = random.choices([m for m, _ in likely], [c for _, c in likely])[0].uci() if likely else "0000"
            print("bestmove", drawn, flush=True)
        elif command == "quit":
            return


if __name__ == "__main__":
    (many if "--many" in sys.argv else uci)(Network(sys.argv[1], "--half" in sys.argv))
