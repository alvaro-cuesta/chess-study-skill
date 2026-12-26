- Try the coaching flow on real games and tune COACH.md
- Allow to render position with additional info like clocks, sidebar with moves, evaluation bar, taken pieces... like on an online board
- Interactive board: the shared board works (`live_board.py`). Still to do:
  - Practise openings on it (try the Scotch first, to see what it needs)
  - Play against me and explain at the same time
    - Offer to take back a blunder
    - Opponent: the moves people at my level play while Lichess has enough games, then an engine. No random moves to make it weaker
  - Practise my own mistakes: show the position from my game with the next moves hidden, the least recently practised lesson first
  - Rules for drills: accept any move about as good as the best one; let me try again after a miss, and offer a hint after two; a hint never names the piece or the square; in openings, the least practised line first
  - Maybe also make it Claude-chat ready with an interface that allows interactive coaching like e.g. widgets or whatever...
    - Explore the options before building one. A page (artifact) can hold a board to play on, as ChessDrive's do, but pages can feel awkward and Claude doesn't see what happens in them
  - Or maybe just render boards inline, have a way to render via unicode or whatever, maybe illustrate images and tell the coach to use them more...
- Engines other than Stockfish: each has different strengths, so compare them on real positions before adding one
  - Maia (plays like people at a given rating): as my opponent, and to tell which mistakes are normal at my level
  - Leela (a neural network, known for positional play, slow without a graphics card): a second opinion on quiet positions
- Render more like Lichess with e.g. marks like "checkmate" and "blunder", etc.
- Render themes
- Setup helper for initializing the skill and its dependencies
  - README: a prompt to paste into the agent that installs the skill
  - Make the repo installable as a Claude plugin, so that updating doesn't mean copying the folder again
- README: a picture of the live board
- Ensure stuff like Lichess login works in Claude Chat
- Help the SKILL understand if it's running on a persistent or ephemeral environment and behave differently

---

Do you think we should reorganize the skill for token saving and/or improving efficiency and context dirtiness? Or would it be counter-productive because it makes you have less context?

---

Online persistence: my games, notes and preferences should follow me to other computers and to Claude chat

- Simplest start: a private git repo only for the study data, separate from the skill. Claude chat would need something more
- Maybe the folder shouldn't be the same as the skill development folder? Or maybe yes?

---

Review competitors:

- https://github.com/atomic14/chess-tutor
- https://encroissant.org/
- https://lichess.org/insights/<username>
- https://gadycosteff.com/cql/index.html
- https://github.com/philphilphil/blunderbase
