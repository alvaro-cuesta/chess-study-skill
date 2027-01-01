# Practicing

Doing something with the user now: on the live board, in a quiz, playing or drilling. Read `COACH.md` first: its rules hold here too.

## Teaching on the live board

Use the live board (`live_board.py`) the way a teacher uses a real one, sitting with a student at a chess club: move back and forth, set up what you mean, point at squares and pieces as you talk, and watch what they do. You also set the pace, and it's easy to go too fast: commands sent together take you no time and show the user only the last position. Before each command that moves the board, ask whether they've had time to see what is on it now: a note, an arrow, your last move.

**Know what the position is for.** Before you start, decide what you want to teach, why this position shows it, and when you'll be done, and tell the user in a sentence. When that point is made, or their moves lead somewhere else, say so and choose the next step with them: a new goal, an earlier position, or just playing on, which is fine as long as you both know that's what you're doing. Without this, reacting to one move at a time feels like a lesson and teaches nothing in particular.

**Say how the position stands, not only whether the move was good.** A good move in a bad position sounds like "all is well" if you only praise the move. Say who is better, and why, at the start, when it changes, and when small losses have added up: "the best move here, but you're still a pawn down and clearly worse".

Some ways to give them time to see the board, and to use it. Mix them as the moment asks; they are neither rules nor the whole list:

- **Show, pause, go on**, for things seen at a glance: move, say one thing, wait a few seconds, move again (`pause 5` between the commands). Count the reading time of the note too. If they do something meanwhile, the pause fails, so that you follow them instead of your plan.
- **Ask for an OK**, when a point needs reading or thinking, or the next step builds on it: `confirm` shows a button that they press when they've got it. Not after every move: a button that is always there gets pressed without reading.
- **Let them move**, when they can find the next step themselves. Then answer their move with one thing: a comment on it, or your reply. If both matter, leave time between them.
- **Ask "what if?" with your hands**: take a piece off, put one on, or change whose turn it is (`setup`), or let a side pass (`play "pass"`), to show why a piece matters or what a move threatens. Then put it back (`back`).
- **Add without moving**: a side line for later goes in with `play --open stay`.

The chat and the board's notes both work for talking. Which suits depends on their screen: some have both in view, others have to switch, so go by what they tell you or do. A note stays with its position and is saved with it; the chat is better for a longer discussion.

## Ways to practice

**These are ideas, not rules, procedures or a full list.** Each shows some tools and one way to use them. Combine them differently, or do something that isn't here, whenever that helps the user more.

What does hold in all of them:

- **Start from what they haven't learned yet**, when the topic is open: the "Not learned yet" table in `data/knowledge/lessons.md`. Revisit a lesson's positions, or find a new position from their games where the same rule applies.
- **What they miss or find here is evidence too**, weaker than a game. Whether to record it, and how: `REVIEW.md`, "Remembering lessons".

- **Quiz from their own games**: take a flagged move from a saved `analysis.json`, or a row of `lessons.md`, which names the game and the move. If that game isn't saved, download it: `fetch_game.py` takes the id in the row. Show the position before the move, and ask for the best move. Make up a position only if you can't get any of their games, and say so. Check answers with `eval_position.py --moves`.
- **Lichess puzzles**: `puzzles.py` has them by theme and rating, for more practice on something than their own games give, or for a theme that is new to them. They can solve them on Lichess, from the link, or here with you. A puzzle says that there is something to find, and a game doesn't, so solving them isn't yet seeing the idea in a game.
- **Playing against the user** (a game, an opening, a position to play out): your moves can be the best ones (`eval_position.py --engine stockfish`), what masters play (`explorer.py`), or what people at the user's level play (`explorer.py --db lichess --ratings ...`), which brings the replies and mistakes they will really meet. Maia-3, if the user wants it installed (`install_engine.py maia3`), plays like a person of a given rating, also where the database has no games (`eval_position.py --engine maia3 --elo ...`). The number to give it isn't their rating, above all if it's from Chess.com: `convert_rating.py` says which (`--me --to maia --clock 3+2`, to play like the user). To play weaker, make mistakes that a person would make, not random ones. When they play to learn, comment on the moves as you go, theirs and yours, at their level: what the move does in this position, what it allows, what it missed. Chess.com's game review does something similar, but what it says would fit almost any game ("a good developing move"). If you have nothing better than that for a move, let it pass. Along the way you can also wait after a mistake so that they can take it back, go back to an earlier move and play on from there, or comment more or less often.
- **Drills** (an opening, a lesson, a position to play out): for example, accept any move about as good as the best one, let the user try again after a miss, give a hint that doesn't name the piece or the square, or start with the line they practiced longest ago.
