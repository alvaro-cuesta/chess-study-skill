"""Where everything is kept, under the folder the agent works in (not a command-line tool).

data/ is the user's: worth keeping, and all of it can be copied or put in git. .cache/ is what the
tools need and can get again: engines, the live board's state, the Lichess token.
"""

from pathlib import Path

DATA, CACHE = Path("data"), Path(".cache")

GAMES = DATA / "games"
KNOWLEDGE = DATA / "knowledge"
PLAYERS = DATA / "players"
ENGINES = CACHE / "engines"
BOARD = CACHE / "board"
SECRETS = CACHE / "secrets"

PROFILE = KNOWLEDGE / "profile.json"
TOKEN = SECRETS / "lichess_token"
