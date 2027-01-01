"""Runs Maia-3 for the engine tools, with the Python that install_engine.py set up (not a tool).

Maia-3's own program says which moves are likely and in what order, but not how likely. This
one says it: "info string policy e2e4 0.412" for each move, the likeliest first. It also gives the
chances of the position itself, for the side to move, in thousandths of win, draw and loss: "info
string value 523 61 416". The original gives those after each move instead, which takes most of its
time, and would mislead whoever compared moves with them: it doesn't look ahead.
"""

import sys

import torch
from maia3.dataset import get_legal_moves_mask
from maia3.uci import Maia3UCIEngine, parse_args, sample_from_logits, wdl_from_value_logits


class Engine(Maia3UCIEngine):
    def cmd_go(self, line: str) -> None:
        self.ensure_model_loaded()
        legal = get_legal_moves_mask(self.board, self.all_moves_dict)
        if self.board.is_game_over() or not legal.any():
            return self.print_bestmove(None)
        tokens = self._tokens_from_history(self.history).unsqueeze(0).to(self.cfg.device)
        ratings = (torch.tensor([elo], device=self.cfg.device) for elo in (self.self_elo, self.oppo_elo))
        with torch.no_grad():
            moves, value, _ = self.model(tokens, *ratings)
        print("info string value", *wdl_from_value_logits(value[0]))
        moves = moves[0].float().cpu().masked_fill(~legal, float("-inf"))
        chances, where = torch.softmax(moves, -1).topk(min(self.multipv, int(legal.sum())))
        for chance, index in zip(chances.tolist(), where.tolist()):
            print(f"info string policy {self._move_from_index(index).uci()} {chance:.5f}")
        self.print_bestmove(self._move_from_index(sample_from_logits(moves, self.temperature, self.top_p)))


if __name__ == "__main__":
    Engine(parse_args(sys.argv[1:])).run()
