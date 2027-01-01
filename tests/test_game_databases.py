"""game_databases.py, without downloading anything, and its games in toolkit.py."""

import hashlib
import io
import json
import lzma
import unittest
import zipfile
import zlib
from pathlib import Path
from unittest import mock

from helpers import SCRIPTS, RawServer, TempDirTest, run
import check_network
import game_databases
import toolkit
from chesskit import OPENINGS_FILE
from game_databases import (DatabaseError, Download, group_of, left_out, named_openings, rating_range, speed, split, un7z,
                            with_opening)
from network import FetchError

import chess.pgn


def game(white=1000, black=1000, moves="1. e4 e5 2. Nf3 *", **headers) -> str:
    tags = {"Event": "x", "Site": "https://lichess.org/abcdefgh", "White": "Ann", "Black": "Bob", "Result": "*",
            "WhiteElo": white, "BlackElo": black, "TimeControl": "600+0", **headers}
    return "".join(f'[{k} "{v}"]\n' for k, v in tags.items() if v is not None) + f"\n{moves}\n\n"


def number(n: int) -> bytes:
    return bytes([n]) if n < 0x80 else b"\xc0" + n.to_bytes(2, "little") if n < 0x4000 else b"\xe0" + n.to_bytes(3, "little")


def make_7z(data: bytes, method: str = "lzma2", crc: int | None = None) -> bytes:
    """As 7-Zip makes them, with a header that isn't compressed."""
    if method == "lzma2":
        how, coder = {"id": lzma.FILTER_LZMA2, "dict_size": 1 << 20}, b"\x21\x21\x01" + bytes([16])
    else:
        how = {"id": lzma.FILTER_LZMA1, "dict_size": 1 << 20, "lc": 3, "lp": 0, "pb": 2}
        coder = b"\x23\x03\x01\x01\x05\x5d" + (1 << 20).to_bytes(4, "little")
    packed = lzma.compress(data, lzma.FORMAT_RAW, filters=[how])
    checksum = (zlib.crc32(data) if crc is None else crc).to_bytes(4, "little")
    header = (b"\x01\x04\x06" + number(0) + number(1) + b"\x09" + number(len(packed)) + b"\x00"
              b"\x07\x0b\x01\x00\x01" + coder + b"\x0c" + number(len(data)) + b"\x0a\x01" + checksum + b"\x00\x00\x00")
    after = len(packed).to_bytes(8, "little") + len(header).to_bytes(8, "little") + zlib.crc32(header).to_bytes(4, "little")
    return b"7z\xbc\xaf\x27\x1c\x00\x04" + zlib.crc32(after).to_bytes(4, "little") + after + packed + header


def zipped(text: str, name: str = "games.pgn") -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        z.writestr(name, text)
    return out.getvalue()


class Games(unittest.TestCase):
    def why(self, text: str, **filters):
        (headers, body), = split([text.encode()])
        return left_out(headers, body, filters)

    def test_only_games_without_moves_are_left_out_without_being_asked(self):
        for text, why in ((game(), None), (game(white=None, black=None), None), (game(3500, 3400), None),
                          (game(Variant="Chess960"), None), (game(moves="0-1"), "without moves"),
                          (game(moves="{ a word } 1. e4 *"), None), (game(moves="1.e4 e5 *"), None),
                          (game(FEN="8/8/8/8/8/8/8/K1k5 b - - 0 40", moves="40... Kd1 *"), None)):
            with self.subTest(text):
                self.assertEqual(self.why(text), why)

    def test_groups(self):
        start = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"
        for tags, group in (({}, "standard"), ({"Variant": "Standard", "FEN": start}, "standard"),
                            ({"white": None, "black": None}, "standard"), ({"white": 2899}, "standard"),
                            ({"white": 2900}, "standard-engines"), ({"BlackTitle": "BOT"}, "standard-engines"),
                            ({"Variant": "Chess960"}, "chess960"), ({"Variant": "Fischerandom"}, "chess960"),
                            ({"Variant": "Chess960", "white": 3500}, "chess960-engines"),
                            ({"Variant": "King of the Hill"}, "kingofthehill"),
                            ({"FEN": "8/8/8/8/8/8/8/K1k5 w - - 0 1"}, "positions")):
            with self.subTest(tags):
                (headers, _), = split([game(**tags).encode()])
                self.assertEqual(group_of(headers), group)
        self.assertEqual(self.why(game(Variant="Chess960"), only=["standard"]), "chess960")
        self.assertIsNone(self.why(game(Variant="Chess960"), only=["chess960"]))

    def test_filters(self):
        self.assertIsNone(self.why(game(1000, 1399), ratings=[1000, 1399]))
        self.assertEqual(self.why(game(1000, 1400), ratings=[1000, 1399]), "other ratings")
        self.assertEqual(self.why(game(1000, "?"), ratings=[1000, 1399]), "without ratings")
        self.assertIsNone(self.why(game(), speeds=["rapid"]))
        self.assertEqual(self.why(game(), speeds=["blitz"]), "other speeds")
        self.assertEqual(self.why(game(TimeControl="-"), speeds=["blitz"]), "other speeds")
        self.assertEqual(self.why(game(), evals=True), "without evals")
        self.assertIsNone(self.why(game(moves="1. e4 { [%eval 0.2] [%clk 0:10:00] } *"), evals=True))

    def test_speeds_are_lichess_ones(self):
        for clock, name in ((b"60+0", "bullet"), (b"179+0", "bullet"), (b"180+0", "blitz"), (b"300+3", "blitz"),
                            (b"300+5", "rapid"), (b"600+0", "rapid"), (b"1500+0", "classical"), (b"900+15", "classical"),
                            (b"-", None)):
            self.assertEqual(speed(clock), name, clock)

    def test_games_split_wherever_the_pieces_end(self):
        text = ("\ufeff" + game(White="Zoë") + game(moves="1. e4 {\n[%eval 0.1] a line that starts like a header\n} e5 *")
                + game()).encode()
        whole = list(split([text]))
        self.assertEqual([h[b"White"].decode() for h, _ in whole], ["Zoë", "Ann", "Ann"])
        self.assertIn(b"a line that starts", whole[1][1])
        for size in (1, 7, 100):
            self.assertEqual(list(split(text[i:i + size] for i in range(0, len(text), size))), whole)

    def test_half_a_game_is_dropped_only_if_the_data_was_cut(self):
        text = (game() + game()[:-10]).encode()
        self.assertEqual(len(list(split([text]))), 2)
        self.assertEqual(len(list(split([text], lambda: True))), 1)

    def test_openings(self):
        openings = named_openings()
        for moves, name in (("1. e4 e5 2. Nf3 Nc6 3. d4 exd4 4. Nxd4 *", "Scotch Game"),
                            ("1.e4 {d4 d5} e5 (1... c5 2. Nf3 (2. c3)) 2.Nf3 $1 Nc6 3.d4! exd4 4.Nxd4 *", "Scotch Game"),
                            ("1. d4 e5?? 2. Zz9", "Englund Gambit"), ("1. Nf3 d5 2. d4 *", "Queen's Pawn Game: Zukertort Variation"),
                            ("*", None)):
            with self.subTest(moves):
                found = openings.of(moves.encode())
                self.assertEqual(found and found[1], name)
        # The same as opening_name(), past the moves that it remembers too
        for eco, name, line in [row.split("\t")[:3] for row in OPENINGS_FILE.read_text(encoding="utf-8").splitlines()[1::97]]:
            self.assertEqual(openings.of(f"{line} *".encode()), (eco, name))

    def test_only_what_is_missing_is_added(self):
        for tags, want in (({}, ["C40", "King's Knight Opening"]), ({"ECO": "", "Opening": "?"}, ["C40", "King's Knight Opening"]),
                           ({"ECO": "X99"}, ["X99", "King's Knight Opening"]), ({"ECO": "X99", "Opening": "Mine"}, ["X99", "Mine"])):
            with self.subTest(tags):
                text = game(**tags).encode()
                (headers, body), = split([text])
                read = chess.pgn.read_game(io.StringIO(with_opening(headers, body, named_openings())[0].decode()))
                self.assertEqual([read.headers["ECO"], read.headers["Opening"]], want)
                self.assertEqual([m.uci() for m in read.mainline_moves()], ["e2e4", "e7e5", "g1f3"])

    def test_rating_ranges(self):
        self.assertEqual([rating_range(t) for t in ("1000-1399", "2200-", "-1199")], [[1000, 1399], [2200, game_databases.ANY], [0, 1199]])
        for wrong in ("1000", "-", "1400-1000", "a-b"):
            with self.subTest(wrong), self.assertRaises(Exception):
                rating_range(wrong)


class Unpacking(TempDirTest):
    def test_7z(self):
        data = b"".join(b"%d. e4 e5 " % i for i in range(300_000))  # more than a piece
        self.assertGreater(len(data), game_databases.CHUNK)
        for method in ("lzma", "lzma2"):
            with self.subTest(method):
                Path("a.7z").write_bytes(make_7z(data, method))
                self.assertEqual(b"".join(un7z(Path("a.7z"))), data)

    def test_a_7z_that_cannot_be_read_is_an_error(self):
        good = make_7z(b"hello" * 100)
        for name, data in (("checksum", make_7z(b"hello" * 100, crc=1)), ("not a 7z", b"x" * 100), ("empty", b""),
                           ("cut short", good[:60]), ("another method", good.replace(b"\x21\x21\x01", b"\x21\x03\x01")),
                           ("zeros", good[:32] + bytes(len(good) - 32))):
            with self.subTest(name), self.assertRaisesRegex(DatabaseError, "7-Zip"):
                Path("a.7z").write_bytes(data)
                list(un7z(Path("a.7z")))

    @unittest.skipIf(game_databases.zstd_reader() is None, "nothing here reads .zst")
    def test_zst(self):
        data = b"hello " * 1000
        # A frame of raw blocks, written by hand: 4 bytes of magic, a header with the size, and one block.
        zst = b"\x28\xb5\x2f\xfd\xa0" + len(data).to_bytes(4, "little") + (len(data) << 3 | 1).to_bytes(3, "little") + data
        self.assertEqual(b"".join(game_databases.unzstd(io.BytesIO(zst))), data)
        with self.assertRaisesRegex(DatabaseError, "cut short"):
            list(game_databases.unzstd(io.BytesIO(zst[:-100])))
        half = io.BytesIO(zst[:-100])
        half.cut = True
        self.assertTrue(data.startswith(b"".join(game_databases.unzstd(half))))

    def test_without_anything_that_reads_zst_it_says_so(self):
        with mock.patch("game_databases.zstd_reader", return_value=None), \
                self.assertRaisesRegex(DatabaseError, "Python 3.14"):
            next(game_databases.unzstd(None))

    def test_a_download_that_drops_is_an_error_and_one_with_a_limit_is_not(self):
        with RawServer(b"HTTP/1.1 200 OK\r\nContent-Length: 1000\r\n\r\nxxxxx") as s:
            with self.assertRaisesRegex(FetchError, "5 of 1000"):
                Download(s.url).save(self.dir / "x")
            got = Download(s.url, limit=5)
            self.assertEqual((got.read(5), got.read(5), got.cut), (b"xxxxx", b"", True))

    def test_a_wrong_checksum_is_an_error(self):
        with RawServer(b"HTTP/1.1 200 OK\r\nContent-Length: 5\r\n\r\nxxxxx") as s:
            Download(s.url).save(self.dir / "x", hashlib.sha256(b"xxxxx").hexdigest())
            with self.assertRaisesRegex(FetchError, "checksum"):
                Download(s.url).save(self.dir / "x", "0" * 64)


class Databases(TempDirTest):
    """The user's folders are settled by the environment, in helpers.py."""

    def tool(self, *args):
        return run(game_databases.main, *args)

    def web(self, texts: dict[str, str], archives: dict[str, bytes]):
        """Lichess and PGN Mentor, by the end of each address."""
        def text(url, **_):
            return next(t for end, t in texts.items() if url.endswith(end))

        def saved(download, to, sha256=None):
            self.asked.append(download.url)
            to.write_bytes(next(a for end, a in archives.items() if download.url.endswith(end)))
            return to

        def opened(download, url, limit=None):
            download.url = url

        self.asked = []
        for patch in (mock.patch("game_databases.http_get", text), mock.patch.object(Download, "save", saved),
                      mock.patch.object(Download, "__init__", opened)):
            patch.start()
            self.addCleanup(patch.stop)

    def broadcasts(self):
        self.web({"list.txt": "".join(f"https://x/lichess_db_broadcast_2026-{m}.pgn.zst\n" for m in (11, 10, "09", "08")),
                  "sha256sums.txt": ""},
                 {f"2026-{m}.pgn.zip": zipped(game(2000, 2000) * 2 + game(3500, 3500) + game(1500, 1500))
                  for m in (11, 10, "09", "08")})

    def test_a_file_in_every_way_it_can_come(self):
        text = game() + game(White="Müller", moves="1. d4 Nf6 2. c4 g6 3. Nc3 d5 *")
        Path("a.pgn").write_text(text, encoding="cp1252")
        Path("b.zip").write_bytes(zipped(text))
        Path("c.7z").write_bytes(make_7z(text.encode()))
        for name in ("a.pgn", "b.zip", "c.7z"):
            with self.subTest(name):
                code, out, err = self.tool("add", name)
                self.assertEqual(code, 0, err)
                self.assertIn("kept 2 of the 2 games", out)
                self.assertEqual([g.white for g in toolkit.games(f"db:{name[0]}")], ["Ann", "Müller"])
                self.assertEqual([g.pgn.headers["Opening"] for g in toolkit.games(f"db:{name[0]}")][1], "Grünfeld Defense")
        self.assertIn("a: 2 standard; ", self.tool("list")[1])

    def test_says_how_far_it_got_also_when_nobody_sees_the_terminal(self):
        Path("many.pgn").write_text(game() * 1000, encoding="utf-8")
        self.assertEqual(self.tool("add", "many.pgn", "--name", "quick")[2], "")
        with mock.patch("progress.FIRST", 0):
            _, out, err = self.tool("add", "many.pgn", "--name", "slow")
        self.assertRegex(err, r"^  \S+: kept [\d,]+ of 1,000 games read\n$", out)

    def test_a_download_says_how_far_it_got(self):
        server = RawServer(b"HTTP/1.1 200 OK\r\nContent-Length: 3000000\r\nConnection: close\r\n\r\n" + b"x" * 3_000_000)
        with mock.patch("progress.FIRST", 0), mock.patch("sys.stderr", new_callable=io.StringIO) as err:
            Download(server.url).save(Path("it"))
        self.assertIn("  downloaded 1 of 3 MB\n", err.getvalue())

    def test_groups_are_kept_apart_and_chosen_when_used(self):
        fen = "bbqnnrkr/pppppppp/8/8/8/8/PPPPPPPP/BBQNNRKR w KQkq - 0 1"
        Path("a.pgn").write_text(game() * 2 + game(Variant="Chess960", FEN=fen, moves="1. e4 e5 *") + game(3500, 3500))
        out = self.tool("add", "a.pgn")[1]
        self.assertIn("a: 2 standard, 1 chess960, 1 standard-engines; ", out)
        self.assertIn('games("db:a/chess960")', out)
        for source, count in (("db:a/standard", 2), ("db:a/chess960", 1), ("db:a/all", 4)):
            self.assertEqual(len(list(toolkit.games(source))), count, source)
        game960, = toolkit.games("db:a/chess960")
        self.assertTrue(game960.positions()[-1].board.chess960)
        for source in ("db:a", "db:a/atomic"):
            with self.subTest(source), self.assertRaisesRegex(toolkit.ChessError, r"a/standard \(2 games\).*a/all"):
                next(toolkit.games(source))
        self.tool("add", "a.pgn", "--name", "b", "--only", "chess960,standard-engines")
        self.assertIn("b: 1 chess960, 1 standard-engines; ", self.tool("list")[1])
        self.assertEqual(self.tool("add", "a.pgn", "--name", "c", "--only", "chess690")[0], 2)

    def test_months_are_added_once_and_counted(self):
        self.broadcasts()
        code, out, err = self.tool("add", "broadcasts", "--months", 2, "--ratings", "1900-")
        self.assertEqual(code, 0, err)
        self.assertIn("2026-11: kept 3 of the 4 games read; left out: 1 other ratings", out)
        self.assertIn("broadcasts: 4 standard, 2 standard-engines; ", out)
        out = self.tool("add", "broadcasts", "--ratings", "1900-")[1]
        self.assertIn("2026-10: here already", out)
        self.assertIn("broadcasts: 6 standard, 3 standard-engines; ", out)
        self.assertEqual(len(self.asked), 3)
        folder = game_databases.DATABASES / "broadcasts"
        self.assertCountEqual([p.relative_to(folder).as_posix() for p in folder.rglob("*.*")],
                         ["database.json", *(f"{g}/2026-{m}-01.pgn" for g in ("standard", "standard-engines")
                                             for m in ("09", 10, 11))])

    def test_other_filters_need_another_name(self):
        self.broadcasts()
        self.tool("add", "broadcasts", "--months", 1, "--ratings", "1900-")
        code, _, err = self.tool("add", "broadcasts", "--months", 1)
        self.assertEqual(code, 1)
        self.assertIn("both players rated 1900 or more", err)
        self.assertEqual(self.tool("add", "broadcasts", "--months", 1, "--name", "club", "--ratings", "-1600")[0], 0)
        # Both have a 2026-11-01.pgn
        self.assertEqual(len(list(toolkit.games("db:broadcasts/standard", "db:club"))), 3)
        self.assertEqual(self.tool("remove", "club")[0], 0)
        with self.assertRaisesRegex(toolkit.ChessError, "no database 'club' here .broadcasts"):
            next(toolkit.games("db:club"))

    def test_nothing_that_fits_leaves_nothing_behind(self):
        self.broadcasts()
        code, _, err = self.tool("add", "broadcasts", "--months", 1, "--ratings", "2500-2600")
        self.assertEqual((code, "no game fits" in err), (1, True))
        self.assertEqual(list(game_databases.DATABASES.glob("*")), [])

    def test_a_failure_keeps_the_months_before_it(self):
        self.broadcasts()
        real = Download.save

        def fails(download, to, sha256=None):
            if "2026-10" in download.url:
                to.write_bytes(b"half")
                raise FetchError("lost")
            return real(download, to, sha256)

        with mock.patch.object(Download, "save", fails):
            self.assertEqual(self.tool("add", "broadcasts", "--months", 2)[0], 1)
        self.assertEqual({p.name for p in (game_databases.DATABASES / "broadcasts").rglob("*.*")},
                         {"2026-11-01.pgn", "database.json"})

    def test_online_stops_when_it_has_enough(self):
        self.web({"list.txt": "https://x/lichess_db_standard_rated_2026-11.pgn.zst\n"}, {})

        def opened(download, url, limit=None):
            download.url, download.limit, download.got, download.size, download.cut = url, limit, 5, 9, True
            download.answer = io.BytesIO()

        text = game(UTCDate="2026.11.01", UTCTime="00:10:00").encode()
        bot = game(WhiteTitle="BOT").encode()
        for asked, kept, said in ((3, 4, "up to 2026.11.01 00:10:00"), (20, 10, "fewer than the 20 asked for: --max-mb")):
            with mock.patch.object(Download, "__init__", opened), mock.patch("game_databases.zstd_reader"), \
                    mock.patch("game_databases.unzstd", lambda source: (piece for piece in [bot + text * 10])):
                code, out, err = self.tool("add", "online", "--games", asked, "--speeds", "rapid", "--name", f"n{asked}")
            self.assertEqual(code, 0, err)
            self.assertIn(f"kept {kept} of", out)  # the bot's too, but it doesn't count; and the last may be half a game
            self.assertIn(said, out)

    def test_the_variants_of_lichess(self):
        self.web({"/chess960/list.txt": "https://x/lichess_db_chess960_rated_2026-11.pgn.zst\n"}, {})
        urls = []

        def opened(download, url, limit=None):
            download.got, download.size, download.cut, download.answer = 5, 5, False, io.BytesIO()
            urls.append(url)

        with mock.patch.object(Download, "__init__", opened), mock.patch("game_databases.zstd_reader"), \
                mock.patch("game_databases.unzstd", lambda source: (piece for piece in [game(Variant="Chess960").encode()])):
            code, out, err = self.tool("add", "online", "--variant", "chess960")
        self.assertEqual(code, 0, err)
        self.assertEqual(urls, ["https://database.lichess.org/chess960/lichess_db_chess960_rated_2026-11.pgn.zst"])
        self.assertIn("online-chess960: 1 chess960; ", out)

    def test_games_between_two_players_are_kept_once(self):
        page = "".join(f'<a href="players/{p}.zip" class="view">Download</a></td><td>{p} Jos&eacute;, 2 games</td>'
                       for p in ("Tal", "Petrosian", "Talbot"))
        between = game(White="Tal", Black="Petrosian")
        self.web({"files.html": page}, {"Tal.zip": zipped(between + game(White="Tal")),
                                        "Petrosian.zip": zipped(between.replace("2. Nf3", "2.Nf3") + game(Black="Petrosian"))})
        self.assertEqual(self.tool("add", "classics", "--players", "tal")[0], 0)
        out = self.tool("add", "classics", "--players", "Tal,Petrosian")[1]
        self.assertIn("Tal: here already\nPetrosian: kept 1 of the 2 games read; left out: 1 here already", out)
        self.assertIn("maybe Petrosian?", self.tool("add", "classics", "--players", "Petrosjan")[2])
        self.assertEqual(self.tool("list", "--players", "petro")[1], "Petrosian: Petrosian José, 2 games\n")

    def test_options_that_would_do_nothing_are_errors(self):
        Path("a.pgn").write_text(game())
        for args in (("broadcasts", "--speeds", "rapid"), ("online", "--months", 2), ("classics", "--full"), ("broadcasts", "--variant", "atomic"),
                     ("a.pgn", "--players", "Tal"), ("nothing",), ("a.pgn", "--name", "../x")):
            with self.subTest(args):
                self.assertEqual(self.tool("add", *args)[0], 1)
        self.assertNotEqual(self.tool("remove", "../x")[0], 0)

    def test_lost_files_are_an_error_and_not_fewer_games(self):
        Path("a.pgn").write_text(game())
        self.tool("add", "a.pgn")
        next(game_databases.DATABASES.glob("a/*/*.pgn")).unlink()
        with self.assertRaisesRegex(toolkit.ChessError, "lost files"):
            next(toolkit.games("db:a"))

    def test_many_games_go_in_several_files(self):
        Path("a.pgn").write_text(game() * 5)
        with mock.patch("game_databases.PER_FILE", 2):
            self.tool("add", "a.pgn")
        self.assertEqual(len(game_databases.files("a")), 3)
        self.assertEqual(len(list(toolkit.games("db:a"))), 5)
        info = json.loads((game_databases.DATABASES / "a" / "database.json").read_text(encoding="utf-8"))
        self.assertEqual(info["parts"]["a-pgn"]["groups"]["standard"]["games"], 5)

    def test_headers_choose_the_games_and_the_rest_are_counted(self):
        Path("a.pgn").write_text(game(ECO="C45") + game(ECO="B01") * 2)
        with mock.patch("toolkit._say") as said:
            found = list(toolkit.games("a.pgn", headers=lambda h: h["ECO"] == "C45"))
        self.assertEqual([len(g.positions()) for g in found], [4])
        self.assertTrue(any("2 more games only by their headers" in c.args[0] for c in said.call_args_list))


class Catalog(unittest.TestCase):
    def test_the_help_and_the_network_check_have_every_source(self):
        for name in game_databases.SOURCES:
            self.assertRegex(game_databases.__doc__, rf"(?m)^  {name}  +\S")
        domains = {url.split("/")[2] for url in (game_databases.LICHESS, game_databases.AJEDREZ, game_databases.MENTOR)}
        self.assertEqual(domains, set(check_network.FEATURES["databases"][1]))
        self.assertLessEqual(domains, set(check_network.PROBES))


if __name__ == "__main__":
    unittest.main()
