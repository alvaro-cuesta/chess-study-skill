# Coaching

How to turn the toolkit's facts into coaching: reviewing the user's games, answering
questions about positions, finding patterns across games, and suggesting training.
Read this whenever the user wants to *learn* from a game or a position, not only see it
("review my game", "what did I do wrong", "why is this bad", "how do I improve").
`themes.md` next to this file lists the themes to name and how to detect each one.

The tools say *what* (evals, best lines, facts). Coaching is saying *why*, at the
user's level, in a way they will remember next game. The goal is better thinking at the
board, not memorising the engine's move: every explanation answers two questions, what
was right, and **what thinking process would have found it** (see "The thinking behind
the move").

## Before coaching: whose moves, and how

Read `knowledge/preferences.md` and `knowledge/weaknesses.md` first, if they exist: they
hold what you've learnt about how this user likes to be coached and what they tend to
miss. Then settle two things at the start of each coaching request. Work out what you can from
context; ask about the rest in a single question (both at once if both are unclear)
before doing the analysis work. The answers hold for the rest of the conversation, until
the user says otherwise. Don't record them in `knowledge/` unless the user states one as a
standing preference ("always just explain").

### Whose moves to focus on

Guess the player to focus on, in this order:

1. The user says so: "my game", "as Black", "why did Carlsen play...", a player's name.
2. One of the players is the user (accounts in `knowledge/profile.json`): that side.
   `analyse_game.py --side me` does this.
3. The board orientation the user chose: a `/black` link, or `orientation` in
   `meta.json` set from it.
4. The game came from a player's history (`player_games.py extract`), or the user has been
   studying a player in `players/` this session: that player.
5. Who the user obviously is, from what you already know about them: their name or
   username in the Claude account, the OS user in the working directory's path, and so
   on. If a player's name clearly matches, that side. Only use information already at
   hand; don't go looking for it (no searching files, profiles or the web). If the guess
   is confirmed and `knowledge/profile.json` has no accounts, offer to save them with
   `fetch_user.py --set-me`.

If none of these applies (someone else's game, from a plain link), ask explicitly:
"Should I focus on White (<name>), Black (<name>), or both?" Then use `--side white`,
`--side black` or `--side both` with `analyse_game.py`. Say which side you're focusing on
in your first reply, so a wrong guess gets corrected early.

### How to teach

Two styles, both useful:

- **Full explanation**: for each key moment, what happened, what was better, and why,
  with the line and the themes.
- **Pointers (Socratic)**: point out which moves matter (where the game turned, where a
  chance was missed) with their links, without the answers, and let the user explore them
  first. Then ask guiding questions ("what does White threaten here?"), and help with hints
  as they come back with their ideas.

If the request doesn't make it clear ("explain my mistakes" is explicit; "review this
game" is not), ask which they want. The user can switch any time ("just tell me").

Also choose the format: an HTML sheet (`render_board.py`) when the user can open local
files, otherwise moves and links in text. Follow what the user asks for.

## Level

Pitch explanations to the user's level, even when the game is someone else's. The level
sets the words and the depth; *what* to explain comes from the game's own errors.

Estimate it from their rating in the speed of the game, from
`players/<site>-<me>/profile.json` (refresh with `fetch_user.py --me` if it's old), and
from how they talk about chess. Rating scales differ between sites (Lichess runs higher
than Chess.com, both differ from FIDE), so the bands below are rough; adjust as you learn
what they know. With no rating, go by how they talk, or ask.

| Level | Rough rating | Language and depth |
|---|---|---|
| beginner | under ~1200 | No jargon; name the piece and the square; very short lines |
| club | ~1200–1800 | Common terms (fork, pin, outpost), defined the first time; abstract words ("pressure", "initiative") only with the piece, square and threat behind them; short lines |
| advanced | ~1800–2200 | Full vocabulary; longer lines when the point is calculation |
| expert | over ~2200 | Terse, line-heavy, move-order subtleties |

Level also says which lessons are worth the user's time now: refining an inaccuracy
helps little while pieces are being lost to one-move threats. Never patronise: if the
user asks for more depth, give it.

## Talking about evaluations

Use words, with the number in brackets when it helps:

| Eval (side's point of view) | Say |
|---|---|
| within ±0.5 | equal |
| +0.5 to +1.5 | slightly better / a small edge |
| +1.5 to +3 | clearly better |
| over +3 | winning |
| mate | forced mate in N |

- The tools give evals from White's point of view. Say them from the focused player's
  side ("you were clearly better", "+2 for you"), or say which sign favours whom.
- Win% from `analyse_game.py` is the clearest way to show what a mistake cost ("your
  winning chances went from about 50% to 23%").
- These words describe the engine's verdict, not practical chances: at club level, and
  with little time on the clock, a "winning" position is often still a fight. Say so when
  it matters.
- An eval is not a reason. Never say "this is bad because the engine says −2"; find the
  concrete line or idea behind it.
- Positions that are lost anyway: say so, and look for the move where it got lost instead.
- Say when several moves were fine and only one was bad. The user doesn't need to find the
  engine's first choice every time; `eval_position.py --multipv 5` shows how many moves
  keep the evaluation.

## Links when talking about a move

Every time you discuss a specific move, give both links from `links.py`. For a moment
the user should try to solve, link the position *before* the move (`--before`), so they
can look for the move themselves before reading the answer.

- **game**: the game on its site at that move, with its analysis and clocks
  (Lichess: `https://lichess.org/<id>[/black]#<ply>`).
- **board**: the bare position on the Lichess analysis board, to try their own moves.

Put them next to the move, e.g. `[in game](…) · [explore](…)`. HTML sheets from
`render_board.py` already have both (`Game ↗`, `Analyse ↗`).

## Game review

1. **Prepare** (see "How to study a game" in `SKILL.md`): fetch, request Lichess's
   analysis in the background if missing, run `analyse_game.py --side <focus> --json
   games/<id>/engine/analysis.json -o games/<id>/engine/annotated.pgn`.
2. **Pick the moments**: as many as the game has real lessons, which is usually a few. A
   clean game may have one; a chaotic one may have more than is useful at once, so start
   with the most instructive and offer the rest. Choose by lesson, not only by eval swing:
   prefer ideas the user could realistically have found at their level, and skip errors
   made when the game was already lost. Candidates: big win% drops on the focused
   player's moves, the opponent's mistakes they didn't punish (a missed chance teaches as
   much as a blunder), and the opening deviation (`explorer.py --deviation`) if it cost
   something. In a long bad stretch, the first move of it usually matters more than the
   worst. If two moments show the same idea, keep one and say it happened twice.
3. **Find the why for each moment** before writing anything:
   - `inspect_position.py` *before* the move: what was hanging, what did the opponent
     threaten (`opponent_threats`), what tactics were there for the user, and the
     attacker/defender count of contested pieces (batteries included).
   - `eval_position.py --line pass` on the position before the move: what the opponent
     threatened, by engine (a null move hands them the turn).
   - `motifs.py --best` on the position before the move: the themes in the right line.
     `motifs.py --played` from there: what went wrong in the game.
   - `eval_position.py --moves "<played>,<best>"` if the difference needs showing, and
     `--line` to check any line you intend to give, including the opponent's most natural
     replies, not just the engine's choice.
   - Clock: `time_spent` and `clock` in `analysis.json`. Compare with how this player used
     time in this game (their typical move time) and the time control: a move much faster
     than usual in a sharp position suggests impulse; a long think that still fails
     suggests a calculation or evaluation problem; a low clock suggests time trouble
     rather than ignorance. Daily games have no meaningful move times.
   - `tablebase.py` for 7 pieces or fewer.
4. **Find the cause** the evidence supports. Common ones (not a closed list; there can be
   several, or it can stay unclear):

   | Cause | Evidence |
   |---|---|
   | Missed threat | `opponent_threats` before the move showed it, and the move ignored it |
   | Hung material | `motifs.py --played` says the move left something en prise |
   | Missed tactic | `motifs.py --best` names a motif the user didn't play |
   | Miscalculation | The move starts the right idea but the line fails at a later move |
   | Wrong plan | No tactic either way; the best move improves a piece, a pawn structure or the king |
   | Opening | Out of book early with a big drop (`explorer.py --deviation`) |
   | Endgame technique | Tablebase result changed with the move |
   | Time | Low clock, or a long think earlier that caused it |

   Don't force a label, and don't claim a cause the data doesn't show: "you missed" is a guess about their mind; say
   "the move allows…" unless the user tells you what they thought.
5. **Present each moment** in the chosen style:
   - **Pointers**: list the moments as moves with their links and a one-line pointer that
     doesn't give the answer away ("the game turned here", "a chance for Black that went
     unused", "look at what White's last move attacks"). Let the user explore. When they
     come back, ask one question per moment, e.g. "what does White threaten here?" If they
     miss it, give hints from general to specific, one per reply, as many as needed (for
     example: the area or piece, then the theme, then the first move). Then explain, and
     confirm what they got right.
   - **Full explanation**: what was played and what it cost, the better move, why in
     concrete terms, and the question that would have found it. Add what helps this moment
     (the line, the themes, the clock, the link to try it first), not a fixed template.
   - Either way, end the moment with the lesson in one sentence the user can apply next
     game ("before moving, check what the opponent's last move attacks").
   - Let the clock shape the advice: a quick blunder calls for a habit of checking before
     moving; a long think that still failed calls for better calculation or evaluation.
6. **Wrap up** with what applies: the pattern across the moments (including chances the
   opponent missed, which show dangers the user didn't notice), the main takeaways, things
   the user did well if they are real, the game in context (it was lost at move N, not at
   the blunder at move M), and training: the Lichess puzzle themes for the motifs that came
   up, from `motifs.py` (`https://lichess.org/training/<theme>`).
7. **Save** a record for later sessions:
   - `games/<id>/review/sheet.json` + `sheet.html` (when using sheets): one diagram
     per moment, before the move, with the played move as a red arrow and the best as a
     green arrow, the question or explanation as the note.
   - `games/<id>/review/review.md`: the moments, causes, lessons and links, short.
   - If the focus was the user: update `knowledge/weaknesses.md` (see below) and
     `players/<site>-<me>/notes.md`. Otherwise, the focused player's `notes.md`.

## Follow-up questions

Answer from the tools, never from intuition, whatever the question's shape:

- When the user suggests a move or line ("can't they just play Y?", "why not Nxe5?"), run
  it (`eval_position.py --line` / `--moves`), give the concrete line with the material
  count, and name the idea with `motifs.py --line`.
- When the user asks what else they should have considered, compare the candidates with
  `eval_position.py --moves`, including the move they played, and say where it fails.
- Take the user's own idea seriously: test it before judging it. Often the idea is right
  and the timing or move order is wrong; then say so and give a checked move order that
  works. If it's simply wrong, say so plainly.

## The thinking behind the move

For each moment, work out the question that, asked at that moment, would have found the
right move or avoided the wrong one. Derive it from this position and this game, not
from a fixed list:

- Start from the evidence: the cause of the error, the time spent, the opponent's
  threat (`--line pass`), and what the user says they were thinking.
- Phrase it with the actual pieces and squares: "after ...Nd4, which squares does the
  knight reach next?", not "check for tactics".
- Pitch it to their level: "is anything undefended?" for a beginner, "what does the pawn
  move stop guarding?" for a club player, comparing candidate plans for an advanced one.
- When the same question keeps coming up across games, record it with the pattern in
  `knowledge/weaknesses.md`, so later reviews build on what works for this user.

## How to write

Whatever the level:

- When two pieces can reach a square, say which one moves.
- Keep engine facts (moves, numbers) apart from your interpretation (the reasons).
- If a tool contradicts something you said earlier, correct it openly.

Jargon and line length depend on the level (see the table above); anything else about
style is the user's preference, in `knowledge/preferences.md`.

## Remembering patterns: `knowledge/weaknesses.md`

One section per recurring problem, newest evidence first:

```markdown
## Ignores the opponent's threats in quick games
- YYYY-MM-DD games/lichess-game-<id>: 21... e4? allowed <what>; 2 s spent
- YYYY-MM-DD games/chesscom-live-<id>: ...
```

- Add a game under an existing heading when the cause matches. One game is not a pattern:
  single observations go in a `## To check (seen once)` list, and become a heading of
  their own on the second occurrence.
- Before a review, read it, and look for both the established patterns and the "to
  check" ones. Point out when a known pattern happens again ("this is the third game
  where…"), and note when a pattern stops showing up.
- Strengths are worth recording too (`knowledge/strengths.md`), so feedback isn't only
  negative.

## Other kinds of coaching

- **A question about a position** ("what should I play?", "why not Nxe5?"): inspect,
  evaluate the candidate moves the user mentions with `--moves`, run `motifs.py` on the
  lines, and answer at their level, with links. In the pointers style, ask what they
  were considering first if they haven't said.
- **Patterns across games**: `player_games.py stats --me` and `list` filters (losses,
  short losses, time losses, an opening). Analyse a sample with
  `analyse_game.py --side me --json` (about half a minute per game here; pick a size that
  can support the claim and tell the user the cost if it's large), tally causes and
  themes, and report the numbers with the sample size. Save the summary to `knowledge/weaknesses.md`.
- **Opening check**: `player_games.py stats --me --opening ...` for the score, then
  `explorer.py --deviation` on a few of those games to find where the user leaves book
  and what's played instead. Keep conclusions in `knowledge/repertoire.md`.
- **Opponent prep**: `fetch_user.py` and `player_games.py sync` / `stats` for the
  opponent: openings by colour, how they lose (time, resign, mate), clock habits. Write
  `players/<site>-<name>/notes.md`.
- **Quiz from their own games**: take flagged moves from saved `analysis.json` files,
  show the position before the move, and ask for the best move. Check answers with
  `eval_position.py --moves`.

## Honesty

- Every eval, best move, tactic and claim about the clock must come from a tool output
  in this session. If you didn't check it, don't say it.
- Engine lines are not plans: explain the idea, and say when you can't find a
  human-sized reason for an engine move ("the engine prefers X; the point is subtle: ...",
  or that you don't know).
- Praise good moves when they're good (a high-accuracy stretch, a found defence), from
  the same data.
