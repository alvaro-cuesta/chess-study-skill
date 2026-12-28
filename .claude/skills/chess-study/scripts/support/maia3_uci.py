"""Runs Maia-3 for the engine tools, with the Python that install_engine.py set up (not a tool).

Maia-3's own program says which moves are likely and in what order, but not how likely. This
one adds a line for each: "info string policy e2e4 0.412".
"""

import sys

from maia3.uci import Maia3UCIEngine, parse_args


class Engine(Maia3UCIEngine):
    def cmd_go(self, line: str) -> None:
        self.ensure_model_loaded()
        move, top = self.score_moves()
        for item in top:
            print(f"info string policy {item['move'].uci()} {item['policy']:.5f}")
        for rank, item in enumerate(top, 1):
            win, draw, loss = item["wdl"]
            print(f"info depth 1 multipv {rank} score cp {win - loss} wdl {win} {draw} {loss} "
                  f"pv {item['move'].uci()}")
        self.print_bestmove(move)


if __name__ == "__main__":
    Engine(parse_args(sys.argv[1:])).run()
