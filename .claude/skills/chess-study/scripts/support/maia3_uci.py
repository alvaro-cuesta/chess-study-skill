"""Runs Maia-3 for the engine tools, with the Python that install_engine.py set up (not a tool).

Maia-3's own program says which moves are likely and in what order, but not how likely. This
one adds a line for each: "info string policy e2e4 0.412". Its chances of winning are for after each
move, so this one also adds those of the position itself, for the side to move, in thousandths of
win, draw and loss: "info string value 523 61 416".
"""

import sys

import torch
from maia3.uci import Maia3UCIEngine, parse_args, wdl_from_value_logits


class Engine(Maia3UCIEngine):
    def value(self) -> tuple[int, int, int]:
        tokens = self._tokens_from_history(self.history).unsqueeze(0).to(self.cfg.device)
        ratings = (torch.tensor([elo], device=self.cfg.device) for elo in (self.self_elo, self.oppo_elo))
        with torch.no_grad():
            return wdl_from_value_logits(self.model(tokens, *ratings)[1][0])

    def cmd_go(self, line: str) -> None:
        self.ensure_model_loaded()
        move, top = self.score_moves()
        print("info string value", *self.value())
        for item in top:
            print(f"info string policy {item['move'].uci()} {item['policy']:.5f}")
        for rank, item in enumerate(top, 1):
            win, draw, loss = item["wdl"]
            print(f"info depth 1 multipv {rank} score cp {win - loss} wdl {win} {draw} {loss} "
                  f"pv {item['move'].uci()}")
        self.print_bestmove(move)


if __name__ == "__main__":
    Engine(parse_args(sys.argv[1:])).run()
