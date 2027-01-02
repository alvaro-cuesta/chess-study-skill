import json
import os
import threading
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest import mock

from helpers import RawServer, TempDirTest, run
import chess.pgn
import live_board
from chesskit import ChessError

PGN = """[White "Ann"]
[Black "Bob"]

1. e4 { [%eval 0.2] [%clk 0:10:00] Best by test. [%cal Ge2e4] } 1... e5 (1... c5 2. Nf3 (2. c3)) 2. Nf3 Nc6 *
"""


class BoardTest(TempDirTest):
    def setUp(self):
        super().setUp()
        self.game = Path("data/games/lichess-game-abcd1234/source.pgn")
        self.game.parent.mkdir(parents=True)
        self.game.write_text(PGN, encoding="utf-8")


class State(BoardTest):
    """What the board holds, with no server."""

    def setUp(self):
        super().setUp()
        self.live = live_board.Live()

    def open(self, **req):
        self.live.load({"path": str(self.game), **req})

    def user(self, action, **req):
        return getattr(self.live, action)({**req, "by": "user"})

    def sans(self):
        return [m["san"] for m in self.live.page()["moves"]]

    def saved(self, path="data/games/lichess-game-abcd1234/board.pgn"):
        with open(path, encoding="utf-8") as f:
            return chess.pgn.read_game(f)

    def test_names_follow_the_main_line_and_selectors_work(self):
        self.open(at="2w")
        self.assertEqual(self.live.current, "n3")
        self.live.go({"at": "1b"})
        self.assertEqual(self.live.current, "n2")
        self.assertEqual({self.live.tree.label(n) for n in ("n5", "n6", "n7")}, {"1... c5", "2. Nf3", "2. c3"})
        with self.assertRaisesRegex(ChessError, "n99"):
            self.live.go({"at": "n99"})

    def test_a_move_already_there_is_followed_and_a_new_one_is_a_side_line(self):
        self.open()
        self.user("play", moves="e2e4")
        self.assertEqual(self.live.current, "n1")
        self.user("play", moves="d7d5")
        self.assertEqual(self.live.tree.path(self.live.current), "1. e4 d5")
        self.assertIn("(user)", self.live.show({})["text"])
        self.assertEqual([str(v.move) for v in self.saved().next().variations], ["e7e5", "c7c5", "d7d5"])

    def test_the_game_opened_is_not_changed_and_an_earlier_board_is_kept(self):
        self.open(at="end")
        self.live.play({"moves": "Bb5"})
        self.open(at="end")
        self.live.play({"moves": "Bc4"})
        self.assertEqual(self.game.read_text(encoding="utf-8"), PGN)
        self.assertEqual(self.saved().end().san(), "Bb5")
        self.assertEqual(self.saved("data/games/lichess-game-abcd1234/board-2.pgn").end().san(), "Bc4")

    def test_a_board_file_is_carried_on(self):
        self.open(at="end")
        self.live.play({"moves": "Bb5"})
        self.live.load({"path": "data/games/lichess-game-abcd1234/board.pgn", "at": "end"})
        self.live.play({"moves": "a6"})
        self.assertEqual(self.saved().end().san(), "a6")
        self.assertEqual(len(list(self.game.parent.glob("board*"))), 1)

    def test_nothing_is_saved_until_something_is_added(self):
        self.open()
        self.live.go({"at": "end"})
        self.assertEqual(list(self.game.parent.glob("board*")), [])

    def test_folders_for_positions_and_other_pgns(self):
        fen = "8/P6k/8/8/8/8/8/K7 w - - 0 1"
        self.live.load({"fen": fen})
        self.assertRegex(self.live.file.as_posix(), r"^data/games/position-[0-9a-f]{10}/board\.pgn$")
        Path("mine.pgn").write_text(PGN, encoding="utf-8")
        self.live.load({"path": "mine.pgn"})
        self.assertRegex(self.live.file.as_posix(), r"^data/games/pgn-mine-[0-9a-f]{10}/board\.pgn$")

    def test_a_line_with_an_illegal_move_adds_nothing(self):
        self.open(at="end")
        with self.assertRaises(ChessError):
            self.live.play({"moves": "Bb5 a6 Bb5"})
        self.assertEqual(self.live.current, "n4")
        self.assertEqual(self.live.tree.count, 8)

    def test_where_a_line_opens(self):
        for where, at in (("end", "3... a6"), ("start", "2... Nc6"), ("1", "3. Bb5")):
            with self.subTest(where):
                self.open(at="end")
                self.live.play({"moves": "3. Bb5 a6", "open": where})
                self.assertEqual(self.live.tree.label(self.live.current), at)
        with self.assertRaises(ChessError):
            self.live.play({"moves": "Bb5", "open": "2"})

    def test_a_note_keeps_the_clock_and_replaces_the_text_and_arrows(self):
        self.open()
        self.live.note({"at": "1w", "text": "Takes the {center}.\nGood.", "arrows": ["e4d5:red"], "marks": ["e4"]})
        node = self.saved().next()
        self.assertEqual((node.clock(), node.eval().white().score()), (600, 20))
        self.live.go({"at": "1w"})
        page = self.live.page()
        self.assertEqual(sorted(page["arrows"]), ["e4:red", "e4d5:red"])
        self.assertIn("Good.", page["note"])
        self.assertNotIn("Best by test", page["note"])
        self.live.note({"at": "1w"})
        page = self.live.page()
        self.assertEqual((page["note"], page["arrows"]), ("", []))

    def test_a_sign_is_kept_apart_from_the_note(self):
        self.open()
        self.live.note({"at": "1w", "sign": "??"})
        node = self.saved().next()
        self.assertEqual((node.nags, node.clock()), ({4}, 600))
        self.live.go({"at": "1w"})
        page = self.live.page()
        self.assertEqual((page["sign"], page["glyphs"]), ("??", [["e4", "??", 0]]))
        self.assertEqual((page["note"], page["arrows"]), ("Best by test.", ["e2e4:green"]))
        self.assertIn("Signs: ??", self.live.show({})["text"])
        self.live.note({"text": "Another note"})
        self.assertEqual((self.live.page()["sign"], self.live.page()["note"]), ("??", "Another note"))
        self.live.note({"sign": ["time-trouble", "zugzwang"]})
        self.assertEqual(self.live.page()["glyphs"], [["e4", "⨀", 0], ["e4", "⊕", 1]])
        self.assertEqual(self.live.page()["moves"][0]["signs"], "⨀⊕")
        self.live.note({"sign": ""})
        self.assertEqual((self.live.page()["sign"], self.saved().next().nags), ("", set()))
        with self.assertRaisesRegex(ChessError, "first position"):
            self.live.note({"at": "start", "sign": "?"})
        with self.assertRaisesRegex(ChessError, "bad sign"):
            self.live.note({"sign": "?? hung piece"})

    def test_a_title_belongs_to_the_note(self):
        self.open(at="1w")
        self.live.note({"text": "Why it matters.", "title": " The  center ", "sign": "!"})
        page = self.live.page()
        self.assertEqual((page["heading"], page["note"], page["sign"]), ("The center", "Why it matters.", "!"))
        self.assertIn("Title of the note: The center", self.live.show({})["text"])
        self.live.note({"sign": "?"})
        self.assertEqual(self.live.page()["heading"], "The center")
        self.live.note({"text": "Only this."})
        self.assertEqual((self.live.page()["heading"], self.live.page()["note"]), ("", "Only this."))
        self.assertEqual(self.saved().next().clock(), 600)
        for title in ("x" * 61, "a ] b"):
            with self.subTest(title), self.assertRaisesRegex(ChessError, "title"):
                self.live.note({"title": title})

    def test_pointing_is_not_saved_and_ends_with_the_position(self):
        self.open(at="1w")
        self.live.note({"text": "Look.", "arrows": ["d2d4"], "icons": ["f7:undefended"]})
        saved = self.live.file.read_bytes()
        self.live.point({"at": "1w", "arrows": ["g1f3:blue"], "marks": ["f7"], "icons": ["f7:pin"]})
        page = self.live.page()
        self.assertEqual(page["arrows"], ["d2d4:green", "g1f3:blue", "f7:red"])
        self.assertEqual(page["glyphs"], [["f7", "undefended", 0], ["f7", "pin", 1]])
        self.assertEqual(self.live.file.read_bytes(), saved)
        text = self.live.show({})["text"]
        self.assertIn("Note: Look. d2d4:green f7:undefended", text)
        self.assertIn("You point at: g1f3:blue f7:red f7:pin", text)
        self.live.go({"at": "start", "by": "user"})
        with self.assertRaisesRegex(ChessError, "by now"):
            self.live.point({"at": "1w", "marks": ["f7"]})
        self.live.go({"at": "1w"})
        self.assertEqual((self.live.page()["arrows"], self.live.page()["glyphs"]),
                         (["d2d4:green"], [["f7", "undefended", 0]]))
        self.live.point({"marks": ["f7"]})
        self.live.point({})
        self.assertEqual(self.live.page()["arrows"], ["d2d4:green"])
        self.live.note({"text": "Look."})
        self.assertEqual(self.live.page()["glyphs"], [])

    def test_checkmate_is_marked_on_the_king(self):
        self.live.load({})
        self.live.play({"moves": "f3 e5 g4 Qh4#"})
        self.assertEqual(self.live.page()["glyphs"], [["e1", "mate", 0]])

    def test_the_end_of_the_game_stays_where_it_was_when_moves_are_added(self):
        tags = '[Result "0-1"]\n[Termination "Bob won by resignation"]\n'
        self.game.write_text(PGN.replace("*", "0-1").replace("\n\n", "\n" + tags + "\n", 1), encoding="utf-8")

        def check():
            page = self.live.page()
            self.assertEqual((page["glyphs"], page["ended"]), ([["e1", "resign", 0]], "White resigned, 0-1"))
            self.assertIn("The game ended here: White resigned", self.live.show({})["text"])
            self.live.play({"moves": "Bc4"})
            self.assertEqual((self.live.page()["glyphs"], self.live.page()["ended"]), ([], ""))

        self.open(at="end")
        check()
        self.live.load({"path": "data/games/lichess-game-abcd1234/board.pgn", "at": "2b"})  # and when it's opened again
        check()

    def test_hidden_moves_are_not_sent_to_the_page(self):
        self.open(at="1w", hide=True)
        self.assertEqual(self.sans(), ["e4"])
        self.assertNotIn("n2", json.dumps(self.live.page()))
        with self.assertRaisesRegex(ChessError, "hidden"):
            self.user("go", at="n2")
        self.user("play", moves="c7c5")  # finds one of them, but not what comes after
        self.assertEqual(self.sans(), ["e4", "c5"])
        self.live.go({"at": "1w"})
        self.assertEqual(len(self.sans()), 7)

    def test_preparing_the_answer_does_not_give_it_away(self):
        self.open(at="1w", hide=True)
        self.assertTrue(self.live.play({"at": "1b", "moves": "Bc4 Nf6"})["hidden"])
        self.assertTrue(self.live.note({"at": "1b", "text": "The answer"})["hidden"])
        self.assertEqual((self.live.current, self.sans()), ("n1", ["e4"]))
        self.live.play({"moves": "a6 d4"})  # a line from what they can see is for them to see
        self.assertEqual(self.sans(), ["e4", "a6", "d4"])
        self.user("reveal")
        self.assertEqual(len(self.sans()), 11)

    def test_a_line_can_be_added_without_moving_the_users_board(self):
        self.open(at="1w")
        self.live.point({"arrows": ["e4e5"]})
        self.live.play({"at": "1b", "moves": "Bc4 Nf6", "open": "stay"})
        self.assertEqual(self.live.current, "n1")
        self.assertTrue(self.live.pointed[0])  # what they are looking at keeps its arrows
        self.assertIn("Bc4", self.sans())

    def test_the_button_stays_while_they_look_around_and_goes_when_pressed_or_left_behind(self):
        self.open(at="1w")
        self.live.confirm({"label": "Go on"})
        self.user("go", at="n0")
        self.live.play({"at": "1b", "moves": "Bc4", "open": "stay"})
        self.assertEqual(self.live.page()["confirm"], "Go on")
        self.user("confirmed")
        self.assertEqual(self.live.page()["confirm"], "")
        self.assertIn('OK at n0, the first position', self.live.events[-1]["line"])
        self.assertIn('they pressed "Go on"', self.live.events[-1]["line"])
        for action, req in (("go", {"at": "n2"}), ("play", {"moves": "Nc3"}), ("load", {})):
            with self.subTest(action):
                self.live.confirm({"label": "Got it"})
                getattr(self.live, action)(req)
                self.assertEqual(self.live.page()["confirm"], "")
        self.user("confirmed")  # a press that arrives when the button is gone says nothing
        self.assertEqual([e["kind"] for e in self.live.events].count("ok"), 1)
        with self.assertRaises(ChessError):
            self.live.confirm({"label": "x" * 99})

    def test_a_side_can_pass(self):
        self.open(at="1w")
        self.live.play({"moves": "pass d4"})
        self.assertEqual(self.live.tree.path("n8"), "1. e4 pass")
        self.assertEqual(self.live.tree.label("n8"), "1... pass")
        self.assertIn("pass", self.sans())
        self.live.load({"path": "data/games/lichess-game-abcd1234/board.pgn"})  # it's kept in the PGN
        self.assertIn("pass", self.sans())
        self.live.load({"fen": "4k3/8/8/8/8/8/4r3/4K3 w - - 0 1"})
        with self.assertRaisesRegex(ChessError, "in check"):
            self.live.play({"moves": "pass"})

    def test_pieces_can_be_changed_and_the_game_comes_back_as_it_was(self):
        self.open(at="2w")
        self.live.play({"moves": "d6"})
        self.live.confirm({"label": "Got it"})
        self.live.setup({"remove": ["e4,h1"], "put": ["Nd5", "qh4"], "turn": "white"})
        page = self.live.page()
        self.assertEqual(page["fen"], "rnbqkbnr/ppp2ppp/3p4/3Np3/7q/5N2/PPPP1PPP/RNBQKB2 w Qkq - 0 3")
        self.assertEqual((page["title"], page["behind"], page["confirm"], page["moves"]),
                         ("What if: Ann – Bob, 2... d6", True, "", []))
        self.live.play({"moves": "Nxh4"})
        self.assertEqual(self.live.current, "x1")
        self.assertEqual(self.saved("data/games/lichess-game-abcd1234/what-if.pgn").end().san(), "Nxh4")
        self.live.setup({"remove": ["e5"]})  # from the changed board, and back is still to the game
        self.assertEqual(self.live.file.name, "what-if-2.pgn")
        with self.assertRaisesRegex(ChessError, "back"):
            self.live.go({"at": "n1"})
        self.user("back")
        self.assertEqual((self.live.tree.label(self.live.current), self.live.file.name), ("2... d6", "board.pgn"))
        self.assertFalse(self.live.page()["behind"])
        self.assertIn("BACK at", self.live.events[-1]["line"])
        with self.assertRaisesRegex(ChessError, "no other board"):
            self.live.back({})

    def test_a_what_if_must_change_something_and_be_a_possible_position(self):
        self.open(at="1w")
        for req, problem in (({}, "what to change"), ({"remove": ["e5"]}, "nothing on e5"),
                             ({"put": ["xe5"]}, "xe5"), ({"remove": ["e1"]}, "king"),
                             ({"fen": "4k3/8/8/8/8/8/4R3/4K3 w - - 0 1"}, "--turn")):
            with self.subTest(req), self.assertRaisesRegex(ChessError, problem):
                self.live.setup(req)
        self.assertEqual((self.live.current, self.live.page()["behind"]), ("n1", False))
        self.live.setup({"fen": "4k3/8/8/8/8/8/4R3/4K3 w - - 0 1", "turn": "black"})
        self.assertTrue(self.live.page()["check"])

    def test_only_side_lines_and_added_moves_can_be_deleted(self):
        self.open(at="n6")
        with self.assertRaises(ChessError):
            self.user("delete", at="n1")
        self.user("delete", at="n5")
        self.assertEqual((self.live.current, self.sans()), ("n1", ["e4", "e5", "Nf3", "Nc6"]))

    def test_castling_onto_the_king_or_rook_square(self):
        self.live.load({"fen": "r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1"})
        self.assertLessEqual({"g1", "h1", "c1", "a1"}, set(self.live.page()["dests"]["e1"]))
        self.user("play", moves="e1h1")
        self.user("play", moves="e8c8")
        self.assertEqual(self.sans(), ["O-O", "O-O-O"])

    def test_promotion_and_the_end_of_the_game(self):
        self.live.load({"fen": "7k/P5pp/8/8/8/8/8/K7 w - - 0 1"})
        self.user("play", moves="a7a8q")
        page = self.live.page()
        self.assertEqual((page["ended"], page["dests"]), ("Checkmate, 1-0", {}))

    def test_what_the_user_can_paste(self):
        self.user("load", text="8/P6k/8/8/8/8/8/K7 w - - 0 1")
        self.assertEqual(self.live.page()["orientation"], "white")
        self.user("load", text=PGN)
        self.assertEqual(self.live.page()["title"], "Ann – Bob")
        self.user("load", text=" ")
        self.assertEqual(self.live.page()["fen"], chess.STARTING_FEN)
        for bad in ("hello", "1. e4 Ke4", "8/8/8/8/8/8/8/8 w - - 0 1", '[Variant "Atomic"]\n\n1. e4 *'):
            with self.subTest(bad), self.assertRaises(ChessError):
                self.user("load", text=bad)
        self.assertEqual(self.live.page()["fen"], chess.STARTING_FEN)

    def test_the_board_is_seen_from_the_users_side(self):
        Path("data/knowledge").mkdir(parents=True)
        Path("data/knowledge/profile.json").write_text('{"accounts": {"lichess": "bob"}}')
        self.open()
        self.assertEqual(self.live.orientation, "black")
        (self.game.parent / "meta.json").write_text('{"orientation": "white"}')
        self.open()
        self.assertEqual(self.live.orientation, "white")

    def test_drawings_reach_the_question_but_not_another_position(self):
        self.open(at="1w")
        self.user("draw", at="n1", shapes=["g1f3:green"])
        self.user("question", text="Why not\nthis?")
        self.assertRegex(self.live.events[-1]["line"], r"^ASK at n1, 1\. e4 \| drawn: g1f3:green \| FEN: .* \| Why not this\?$")
        self.live.go({"at": "2w"})
        self.user("draw", at="n1", shapes=["a2a4:red"])  # it was on its way when the board moved
        self.assertEqual(self.live.drawn, [])

    def test_each_thing_opened_is_another_board_for_the_page(self):
        # The names start again in each one, so the page can't tell them apart by name and position.
        self.open()
        boards = [self.live.page()["board"]]
        self.live.go({"at": "n1"})
        self.assertEqual(self.live.page()["board"], boards[0])
        self.live.go({"at": "start"})
        for change in (self.open, lambda: self.live.setup({"turn": "black"}), lambda: self.live.back({})):
            change()
            boards.append(self.live.page()["board"])
        self.live = live_board.Live()  # the page stays open when the server starts again
        self.open()
        boards.append(self.live.page()["board"])
        self.assertEqual(len(set(boards)), 5)

    def test_arrows_on_their_way_do_not_land_on_another_game(self):
        self.open()
        before = self.live.page()["board"]
        self.open()
        self.user("draw", at="n0", board=before, shapes=["e2e4:green"])
        self.assertEqual(self.live.drawn, [])
        self.user("draw", at="n0", board=self.live.page()["board"], shapes=["e2e4:green"])
        self.assertEqual(len(self.live.drawn), 1)

    def test_an_old_file_that_is_not_utf_8_can_be_opened(self):
        path = self.game.with_name("board.pgn")
        path.write_bytes('[White "Müller"]\n\n1. e4 *\n'.encode("cp1252"))
        self.live.load({"path": str(path)})
        self.assertIn("Müller", self.live.title())

    def test_steps_in_a_row_are_one_event_and_the_last_arrows_too(self):
        self.open()
        for at in ("n1", "n2", "n3"):
            self.user("go", at=at)
        self.user("draw", at="n3", shapes=["g1f3:green"])
        self.user("draw", at="n3", shapes=["g1f3:green", "e4:red"])
        self.live.go({"at": "start"})  # the agent's own don't count
        self.assertEqual([e["kind"] for e in self.live.events], ["go", "draw"])
        self.assertIn("GO at n3, 2. Nf3 (through n1 n2)", self.live.events[0]["line"])
        self.assertIn("drawn: g1f3:green e4:red", self.live.events[1]["line"])

    def test_every_other_action_is_told_too(self):
        self.open(at="1w", hide=True)
        self.user("reveal")
        self.user("flip")
        self.user("delete", at="n5")
        self.user("load", text="")
        lines = [e["line"] for e in self.live.events]
        self.assertEqual([line.split()[0] for line in lines], ["REVEAL", "FLIP", "DELETE", "LOAD"])
        self.assertIn("1... c5", lines[2])

    def test_many_events_with_nobody_watching_keep_the_questions(self):
        self.open()
        self.user("question", text="First")
        for _ in range(live_board.KEPT + 20):
            self.user("flip")
        self.assertEqual(len(self.live.events), live_board.KEPT + 1)
        self.assertEqual(self.live.events[0]["kind"], "ask")

    def test_show_prints_an_unread_question_once(self):
        self.open()
        self.user("question", text="Help")
        self.assertIn("| Help", self.live.show({})["text"])
        self.assertNotIn("| Help", self.live.show({})["text"])
        self.assertEqual(self.live.page()["ask"], "read")


class Served(BoardTest):
    """The real server, in a thread, reached as the commands and the page do."""

    def setUp(self):
        super().setUp()
        patch = mock.patch("live_board.POLL", 0.3)
        patch.start()
        self.addCleanup(patch.stop)
        self.server = live_board.Server()
        thread = threading.Thread(target=self.server.serve_forever, args=(0.01,), daemon=True)
        thread.start()

        def end():
            self.server.stop()
            thread.join(5)
            self.server.server_close()

        self.addCleanup(end)
        self.port = self.server.server_address[1]
        live_board.write_state({"port": self.port, "key": self.server.key, "pid": 1})

    def request(self, path, data=None, key=None, host=None):
        headers = {"X-Key": self.server.key if key is None else key}
        if host:
            headers["Host"] = host
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}", headers=headers,
                                     data=None if data is None else json.dumps(data).encode())
        try:
            with urllib.request.urlopen(req, timeout=5) as r:
                return r.status, r.read()
        except urllib.error.HTTPError as e:
            with e:
                return e.code, e.read()

    def cli(self, *args):
        code, out, err = run(live_board.main, *args)
        self.assertEqual(code, 0, err)
        return out

    def watch(self):
        self.server.live.watcher = None
        thread = threading.Thread(target=live_board.cmd_watch,
                                  args=(mock.Mock(minutes=5, wait=0),))
        thread.start()
        while not self.server.live.watching():
            time.sleep(0.01)
        return thread

    def test_the_page_and_its_files_are_served(self):
        for path in live_board.FILES:
            with self.subTest(path):
                self.assertEqual(self.request(path)[0], 200)
        self.assertIn(b"#b58863 0 25%, #f0d9b5 0 50%", self.request("/theme.css")[1])  # no theme: Lichess's
        page = self.request("/")[1].decode()
        for name in ("/theme.css", "/live.svg", "/board.js", "/board.css", *(f"/chessground.{n}.css" for n in ("base", "brown", "cburnett"))):
            self.assertIn(f'"{name}"', page)
        self.assertEqual(self.request("/../SKILL.md")[0], 404)

    def test_other_websites_and_programs_are_refused(self):
        self.assertEqual(self.request("/user/go", {"at": "end"}, key="x")[0], 403)
        self.assertEqual(self.request("/stream?key=x")[0], 403)
        self.assertEqual(self.request("/user/go", {"at": "end"}, host="evil.example")[0], 403)
        self.assertEqual(self.request("/", host="evil.example")[0], 403)

    def test_a_page_cannot_open_files_or_write_notes(self):
        self.request("/user/load", {"path": str(self.game.resolve())})
        self.assertEqual(self.server.live.page()["title"], "Board")
        self.assertEqual(self.request("/user/note", {"text": "x"})[0], 404)

    def test_a_page_gets_each_change(self):
        with urllib.request.urlopen(f"http://127.0.0.1:{self.port}/stream?key={self.server.key}", timeout=5) as r:
            first = json.loads(r.readline()[6:])
            r.readline()
            self.assertEqual(json.loads(self.request("/agent/ping", {})[1]), {"pages": 1})
            self.request("/user/play", {"moves": "e2e4"})
            second = json.loads(r.readline()[6:])
        self.assertEqual((first["moves"], second["moves"][0]["san"]), ([], "e4"))

    def test_close_waits_until_the_server_has_gone(self):
        """An `open` right after it failed, because both wrote the state at once."""
        live_board.write_state({"port": 1, "key": "k", "pid": 1})
        gone = threading.Timer(0.3, live_board.write_state, [{"port": 1, "key": "k", "pid": None}])
        gone.start()
        with mock.patch("live_board.call", return_value={"file": ""}):
            self.cli("close")
        self.assertIsNone(live_board.read_state()["pid"])
        gone.join()

    def test_the_commands(self):
        out = self.cli("open", self.game, "--at", "1w")
        self.assertIn(f"http://127.0.0.1:{self.port}/?key=", out)
        self.assertIn("On the board: n1, after 1. e4", out)
        self.assertIn("n8 1... e6", self.cli("play", "e6 d4"))
        self.assertIn("noted at n8", self.cli("note", "Le café ♞", "--at", "n8", "--sign", "?!"))
        self.assertIn("pointing at n9", self.cli("point", "--at", "n9", "--icon", "e4:undefended"))
        self.assertIn("Signs: ?!", self.cli("go", "n8"))
        self.assertIn("Le café ♞", self.cli("go", "n8"))
        self.assertIn("On the board: x0", self.cli("setup", "--remove", "e6,d7", "--put", "ne5", "--turn", "black"))
        self.assertIn("On the board: n8", self.cli("back"))
        code, _, err = run(live_board.main, "play", "Qh6")
        self.assertEqual((code, "illegal" in err), (1, True))
        self.assertIn("data/games/lichess-game-abcd1234/board.pgn", self.cli("close"))

    def test_watch_prints_all_that_the_user_does(self):
        with mock.patch("builtins.print") as out:
            thread = self.watch()
            self.request("/user/play", {"moves": "e2e4"})
            self.request("/user/go", {"at": "n0"})
            self.request("/user/question", {"text": "Hm"})
            self.request("/user/load", {"text": ""})
            while self.server.live.events:
                time.sleep(0.01)
            self.request("/agent/watch", {"id": "newer"})
            thread.join(5)
        self.assertFalse(thread.is_alive())  # the newer one took over
        self.assertEqual([c.args[0].split()[0] for c in out.call_args_list], ["MOVE", "GO", "ASK", "LOAD"])

    def test_moves_and_steps_wait_until_the_user_stops_but_a_question_does_not(self):
        live = self.server.live
        live.watch({"id": "a"})
        live.play({"moves": "e4 e5", "by": "user"})
        with mock.patch("live_board.SETTLE", 60):
            self.assertEqual(live.next({"id": "a"}), {"events": []})
            live.question({"text": "Now?"})
            self.assertEqual([e["kind"] for e in live.next({"id": "a"})["events"]], ["move", "ask"])

    def test_watch_can_wait_for_a_pause_in_the_moves(self):
        with mock.patch("builtins.print") as out, mock.patch("live_board.SETTLE", 0):
            self.server.live.watcher = None
            thread = threading.Thread(target=live_board.cmd_watch, args=(mock.Mock(minutes=5, wait=0.8),))
            thread.start()
            while not self.server.live.watching():
                time.sleep(0.01)
            self.request("/user/play", {"moves": "e2e4"})
            time.sleep(0.4)
            self.assertEqual(out.call_args_list, [])
            self.request("/user/play", {"moves": "e7e5"})
            while self.server.live.events:
                time.sleep(0.01)
            self.assertEqual(out.call_count, 2)
            self.request("/agent/watch", {"id": "newer"})
            thread.join(5)

    def test_a_pause_ends_by_itself_or_when_they_press_the_button_but_not_if_they_do_something(self):
        def pause(seconds, action=None, **req):
            """The pause's exit code, what it printed, and whether it ran to the end."""
            if action:
                timer = threading.Timer(0.2, self.request, (f"/user/{action}", req))
                timer.start()
                self.addCleanup(timer.join)
            start = time.time()
            code, out, _ = run(live_board.main, "pause", str(seconds))
            return code, out, time.time() - start >= seconds

        self.request("/user/play", {"moves": "e2e4"})  # before the pause, so it doesn't count
        self.assertEqual(pause(0.7), (0, "", True))  # longer than one request
        self.cli("confirm")
        code, out, whole = pause(3, "confirmed")
        self.assertEqual((code, "pressed" in out, whole), (0, True, False))
        self.assertEqual(pause(0.7, "flip")[0], 0)
        for action, req in (("play", {"moves": "e7e5"}), ("question", {"text": "Why?"}),
                            ("draw", {"at": "n2", "shapes": ["e2e4"]})):
            with self.subTest(action):
                code, out, whole = pause(3, action, **req)
                self.assertEqual((code, "CUT SHORT" in out, whole), (1, True, False))
        self.assertIn("Why?", self.cli("show"))  # the pause doesn't use up what they did

    def test_opening_and_closing_the_page_are_told(self):
        kinds = []
        for pages in (1, 0):
            self.server.pages = pages
            with mock.patch.object(self.server.stopping, "wait", side_effect=[False] * 3 + [True]):
                with mock.patch.object(self.server.live, "event", side_effect=lambda *a: kinds.append(a)):
                    self.server.tick()
        self.assertEqual(kinds, [("page", "the user opened the page")])  # tick starts from closed

    def test_a_question_that_could_not_be_printed_is_kept(self):
        """A watcher whose reader is gone must not swallow it."""
        with mock.patch("builtins.print", side_effect=OSError):
            errors = []

            def watch():
                try:
                    live_board.cmd_watch(mock.Mock(minutes=5, wait=0))
                except OSError as e:
                    errors.append(e)

            thread = threading.Thread(target=watch)
            thread.start()
            self.request("/user/question", {"text": "Still here?"})
            thread.join(5)
        self.assertEqual(len(errors), 1)
        self.assertIn("Still here?", self.cli("show"))

    def test_the_page_is_told_that_nobody_listens(self):
        self.server.live.watch({"id": "a"})
        self.assertTrue(self.server.live.page()["watching"])
        time.sleep(0.4)
        self.assertFalse(self.server.live.page()["watching"])

    def test_it_stops_when_nobody_uses_it(self):
        self.server.last_page = 0
        with mock.patch.object(self.server.stopping, "wait", side_effect=[False, True]):
            self.server.tick()
        self.assertTrue(self.server.stopping.is_set())


class Process(BoardTest):
    def test_the_state_survives_being_read_and_written_at_once(self):
        """On Windows a file can't be replaced while it's being read, nor read while it's being replaced. A board that
        met that when it closed never said that it had gone."""
        live_board.write_state({"pid": 0})
        real, calls = {"replace": os.replace, "read": Path.read_text}, {"replace": 0, "read": 0}

        def busy(name):
            def call(*args, **kwargs):
                calls[name] += 1
                if calls[name] < 3:
                    raise PermissionError(13, "in use")
                return real[name](*args, **kwargs)
            return call

        with mock.patch("os.replace", busy("replace")):
            live_board.write_state({"pid": 1})
        with mock.patch.object(Path, "read_text", busy("read")):
            self.assertEqual(live_board.read_state(), {"pid": 1})

    def test_no_board_and_another_program_on_its_port(self):
        self.assertIn("live_board.py open", run(live_board.main, "show")[2])
        with RawServer(b"HTTP/1.1 400 Bad Request\r\n\r\n") as other:
            live_board.write_state({"port": other.sock.getsockname()[1], "key": "k", "pid": 1})
            self.assertIn("live_board.py open", run(live_board.main, "show")[2])

    def test_the_real_process_comes_back_at_the_same_address(self):
        self.addCleanup(run, live_board.main, "close")  # if it fails halfway
        urls = []
        for _ in range(2):
            with mock.patch("live_board.PAGE_WAIT", 0):
                code, out, err = run(live_board.main, "open", self.game)
            self.assertEqual(code, 0, err)
            urls.append(out.splitlines()[0])
            self.assertEqual(run(live_board.main, "close")[0], 0)
            self.assertIsNone(live_board.read_state()["pid"])  # `close` waits for it
            for _ in range(100):  # the process ends a moment later, and Windows keeps its log until then
                try:
                    Path(".cache/board/log.txt").unlink(missing_ok=True)
                    break
                except PermissionError:
                    time.sleep(0.05)
        self.assertEqual(*urls)


if __name__ == "__main__":
    unittest.main()
