# Reviewing games

Going over games so that the player learns from them, and keeping what they teach. Read `COACH.md` first: its rules hold here too.

## Game review

1. **Prepare** (see "How to study a game" in `SKILL.md`): fetch, request Lichess's analysis in the background if missing, run `analyze_game.py --engine <engine> --side <focus> --verify --json data/games/<id>/engine/analysis.json -o data/games/<id>/engine/annotated.pgn` in the background.
2. **Place the game**: how each phase went, in two or three sentences, before the moments. Without it the user sees separate mistakes and not whether the opening, the middlegame or the ending decided the game.
   - **Opening**: its name, where the game left the book (`explorer.py --deviation`, in masters and at the user's rating), and the eval there and once the pieces are out. Being out of book isn't a mistake: say which it was, "off book but fine" or "off book and it cost you", and by whose move. A known line can still be the problem, if the user didn't know the plan that goes with it.
   - **Ending**, if there was one: what they entered it with (winning, equal, losing) and what came out of it. If none, say where the game was decided instead.
   - With pointers, leave out what would give a moment away.
   - What the opening or the ending teaches is a lesson like any other, or it stays in the review: no separate file for openings. The lesson's rows name each game's opening, so the same trouble coming back in one opening shows there.
3. **Pick the moments**: as many as the game has real lessons, which is usually a few. A clean game may have one; a chaotic one may have more than is useful at once, so start with the most instructive and offer the rest. Choose by lesson, not only by eval swing: prefer ideas the user could realistically have found at their level, and skip errors made when the game was already lost. Candidates: big win% drops on the focused player's moves, the opponent's mistakes they didn't punish (a missed chance teaches as much as a blunder), and the move that left the book if it cost something. The flagged moves are only a start: go through the whole game yourself for chances, plans and habits that no mark shows. In a long bad stretch, the first move of it usually matters more than the worst. If two moments show the same idea, keep one and say it happened twice.
4. **Find the why for each moment** before writing anything:
   - **Think first, then check.** No tool here looks for tactics or plans: if you haven't looked, nobody has. Look at the position (render it if that helps) and work out your own explanation: each side's checks, captures and threats, what is undefended or doing two jobs, what each side wants. Then use the tools to test it. When a tool contradicts you, find out which of you is wrong.
   - `inspect_position.py` *before* the move, to catch what you overlooked: undefended and lined-up pieces, attackers and defenders, checks and captures for both sides, and in its Structure section the pawn facts for a positional moment.
   - `eval_position.py --line pass` on the position before the move: what the opponent threatened, by engine (a null move hands them the turn).
   - `eval_position.py --moves "<played>,<best>"` if the difference needs showing, and `--line` to check any line you intend to give.
   - **Read every line as the user will, not as the engine does.** The engine shows the best moves and stays silent about the obvious ones it rejected; those are what the user will ask about. At each move, the last one included, ask "what would they want to play here, for either side?" If the line doesn't answer that, check the move with `--line` and say in a few words why it fails. An eval proves a claim is true; it doesn't explain it.
   - Clock: `time_spent` and `clock` in `analysis.json`. Compare with how this player used time in this game (their typical move time) and the time control: a move much faster than usual in a sharp position suggests impulse; a long think that still fails suggests a calculation or evaluation problem; a low clock suggests time trouble rather than ignorance. Daily games have no meaningful move times.
   - Maia-3, if it's installed, to tell a slip from something still to learn: `eval_position.py --engine maia3 --elo <their rating>,<higher ratings> --moves "<played>,<best>"` on the position before the move, with their rating turned into Maia's by `convert_rating.py --to maia --clock <the game's time control>`. The higher ones are Maia's numbers too, such as 200 and 400 more. If most players of their rating avoid the mistake, it was probably a slip, which calls for a habit of checking. If few do, but more at higher ratings, it's something to study. If even much stronger players make it, another moment may teach more. Look at both chances: where several moves were good, few players may choose the best one and most still avoid the mistake. In the last 10 seconds or so, don't conclude a slip from it: Maia doesn't see the clock, and there people play the moves that it gives little chance nearly twice as often.
   - `tablebase.py` for 8 pieces or fewer.
   - No short tactic explains it: follow `COACH.md`, "Positional moments" (positional or engine-deep first, then the plan).
5. **Find the cause** the evidence supports. Common ones (not a closed list; there can be several, or it can stay unclear):

   | Cause | Evidence |
   |---|---|
   | Missed threat | The opponent's threat before the move (`eval_position.py --line pass`) was real, and the move ignored it |
   | Hung material | The move left something the opponent could simply take, and the engine's reply takes it |
   | Missed tactic | The best line wins material or mates by a tactic you can name on the board, and the user played something else |
   | Miscalculation | The move starts the right idea but the line fails at a later move |
   | Wrong plan | No tactic either way; the best moves share an idea (a pawn break, a piece route, a target, where to castle). See `COACH.md`, "Positional moments" |
   | Engine-deep | The gap comes from one long forcing line that only a few moves keep; no human-sized reason. See `COACH.md`, "Positional moments" |
   | Opening | Out of book early with a big drop (`explorer.py --deviation`) |
   | Endgame technique | Tablebase result changed with the move |
   | Time | Low clock, or a long think earlier that caused it |

   When no short tactic explains the gap, don't stop at "it's a long engine line": decide whether it is positional or engine-deep first (`COACH.md`, "Positional moments").

   Don't force a label, and don't claim a cause the data doesn't show: "you missed" is a guess about their mind; say "the move allows…" unless the user tells you what they thought.
6. **Present each moment** in the chosen style:
   - **Pointers**: list the moments as moves with their links and a one-line pointer that doesn't give the answer away ("the game turned here", "a chance for Black that went unused", "look at what White's last move attacks"). Let the user explore, then guide them through each moment as in "Socratic coaching" below.
   - **Full explanation**: what was played and what it cost, the better move, why in concrete terms, and the question that would have found it. Add what helps this moment (the line, the themes, the clock, the link to try it first), not a fixed template. For "why was X best, what else?": start from the opponent's threat, list the ways to answer it, then a short candidate table (move; type: defend, move the target, counterattack; what happens; eval), including the user's own move.
   - Either way, close the moment with the lesson on a line of its own, without waiting to be asked and before the next moment: "**Lesson:** when one of your pieces is attacked, stop and look for something bigger to attack before looking for a safe square." Write it as a rule in `data/knowledge/lessons.md`: when to stop and what to ask, with no moves or squares from this game, which belong in the explanation above it. If a recorded lesson already covers it, use its wording and point to it.
   - Record it right then ("Save as you go" in `SKILL.md`): the moment in `data/games/<id>/review/review.md`, and the lesson with `lessons.py` ("Remembering lessons" below), if the focus is the user. Under the **Lesson** line, link the lesson and say what changed ("missed in 3 games now", "new lesson").
   - Let the clock shape the advice: a quick blunder calls for a habit of checking before moving; a long think that still failed calls for better calculation or evaluation.
7. **Wrap up** with what applies: the pattern across the moments (including chances the opponent missed, which show dangers the user didn't notice), the main takeaways, things the user did well if they are real (for example, the only good move, when Maia-3 says that few people of their level find it: that is rare, so don't force it), the game in context (it was lost at move N, not at the blunder at move M), and training: the Lichess puzzle themes for the tactics that came up ("Naming themes" below). End with one question to ask at the board, or a position to try, and offer to go through the user's own reasoning.
8. **Save** what isn't saved yet for later sessions:
   - `data/games/<id>/review/sheet.json` + `sheet.html` (only when the user asked for one): one diagram per moment, before the move, with the played move as a red arrow and the best as a green arrow, the question or explanation as the note.
   - `data/games/<id>/review/review.md`: the moments, causes, lessons and links, short. Check that it and `data/knowledge/lessons.md` have every moment you closed.
   - The focused player's `data/players/<site>-<name>/notes.md`, the user's included.

## Socratic coaching

How to run the pointers style, moment by moment. Socratic means *guiding*, not only asking. The rules on spoilers and hints are in `COACH.md`, "How to teach".

- **Set up each position with verified observations that point somewhere** without giving the answer: material, what's loose on both sides, what the opponent threatens, the feature that matters ("White has no light-squared bishop; the a8–h1 diagonal is empty"), the clock. Then two or three questions that lead toward the idea, in the order a strong player would ask them. "What's playable here, and why?" is one tool among these, not the default opener.
- **Let the user bring candidates**, and go through them one at a time: confirm the reasoning that's right ("trading helps the side that's ahead"), then ask the question that tests the rest. Run their candidates through the tools before replying.
- **Stay Socratic for follow-ups.** When the user asks "what would have been better?", turn it into questions (what did their move threaten? which link of the chain could you fix? which move fixes two at once?) and let them fill in the candidate table. Give answers only when they ask ("just tell me").
- **Keep both of you on the same board.** State every line from the game position, in full ("28.Re8+ Nxe8 29.Rxe8+, with the bishop still on c4"); users easily carry a piece over from a line discussed earlier. When their picture of a position seems off, give a `links.py --line` link to the exact line rather than describing it. When their notation slips (Be3 for Bd3), say in one line what you take them to mean and go on.
- **Know when to stop digging.** When the remaining win is engine-deep (precise moves nobody finds at the board), say so, offer the line on request, and step back to the decision that mattered: how could the user have judged the move without calculating it all? First check that it really is engine-deep and not a plan (`COACH.md`, "Positional moments").
- **When they've solved it, stop asking and close the moment**: what they got right (in the game and in the discussion), why the idea was hard to see, the puzzle themes to train it, and last the **Lesson** line ("Game review", step 6).

## Naming themes

Work out the theme from the position, and name it only when you can point to the pieces that make it true. To train it, link the Lichess puzzle theme (`https://lichess.org/training/<slug>`). These exist; don't guess others:

- Tactics: `fork`, `pin`, `skewer`, `discoveredAttack`, `discoveredCheck`, `doubleCheck`, `hangingPiece`, `capturingDefender`, `trappedPiece`, `deflection`, `attraction`, `clearance`, `interference`, `intermezzo`, `xRayAttack`, `sacrifice`, `quietMove`, `defensiveMove`, `zugzwang`, `attackingF2F7`, `enPassant`, `promotion`, `underPromotion`.
- Mates: `mate`, `mateIn1`, `mateIn2`, `backRankMate`, `smotheredMate`.
- Kings and pawns: `exposedKing`, `kingsideAttack`, `advancedPawn`.
- Phases: `opening`, `middlegame`, `endgame`, `pawnEndgame`, `rookEndgame`.

Most positional ideas have no puzzle theme: train them on model games (`explorer.py --top-games` for one position; `game_databases.py` and `toolkit.py` to find them by structure, plan or ending) and the user's own games.

## Remembering lessons: `data/knowledge/lessons.md`

One file for what the user should do differently, and for how often they haven't yet. Each lesson is a rule for the board, with every game where it came up. A lesson missed in more than one game is a weakness: the user hasn't learned it yet. A lesson they apply in later games is being learned.

Edit it with `lessons.py`, not by hand: `lessons.py add --lesson <title> --game data/games/<id> --at 16w --missed|--applied --what "..."` builds the row from the game (date, color, speed, the move with its judgment, the clock, both links) and recounts; `lessons.py new --title ... --rule ... --training ...` adds a lesson; `lessons.py recount` after any hand edit (a rule's wording, a note). `lessons.py list` shows the counts. The format it keeps:

```markdown
# Lessons

## Not learned yet

| Lesson | Missed | Applied | Last missed |
|---|---|---|---|
| [<lesson title>](#<anchor>) | 3 | 1 | YYYY-MM-DD |

## <lesson title>
> <the rule in one sentence, as a question or habit for the board>

**Missed 3 · Applied 1** · first YYYY-MM-DD · last YYYY-MM-DD · gap ~2 months ·
Training: [<theme>](https://lichess.org/training/<theme>)

| Date | | Game | Move | Clock | What happened | Links |
|---|---|---|---|---|---|---|
| YYYY-MM-DD | Missed | [<opening> vs <opponent>](../games/<game-id>/review/review.md) (<id>), White, rapid | 23. f4?? | 2 s, 7:48 left | <what happened and the better move, with the short line> | [game](<link at the move>) · [explore](<board before the move>) |
| YYYY-MM-DD | Applied | ... | 31... Qd8 | ... | <what they saw> | ... |
```

- **One heading per lesson**: the rule, then a summary line (missed and applied counts, first and last dates, the gap between misses, so frequent and rare slips stand apart, and the puzzle themes), then a table with one row per game, newest first. The game date is the date the game was played, not the review date. Links: `links.py --before` for the move (game at that move, board before it).
- **Rules general enough to recur.** "List every check, both sides, even where the piece can be taken", not "play Re8+". Before adding a lesson, check whether an existing rule already covers the mistake; if so, add the game under it. The positions under a lesson are its examples.
- **The table counts games, not moves.** One row per game per lesson. *Missed*: asking the rule at that moment would have found the right move or avoided the wrong one (the user's or a chance the opponent gave). *Applied*: the user got it right in a game, not in the review. Note the clock, so time trouble isn't counted as a missed lesson.
- **What happens outside a game is evidence too**, only weaker: on the live board, in a quiz, or what the user says about themselves. A real game says most. Seeing them miss or find something elsewhere says less, because nothing is at stake and they may be exploring or not taking care; what they report about themselves is one more data point, not a diagnosis: they can be wrong about their own weaknesses, as about anything else in chess, so look for it in their games before treating it as one. Judge each time whether it's worth recording. If it is, write it with its date in the text after the lesson's counts, saying where it comes from ("on the live board", "in their words"), then run `lessons.py recount`, which keeps that text. Weigh it with the games when you choose what to work on: a lesson missed in one game and again on the board deserves attention, even though the "Not learned yet" table only looks at games.
- **Say it when a lesson comes up again**: "this is the third game where…, so it isn't learned yet", and when it's applied: "you found it this time". Keep the "Not learned yet" table at the top: every lesson missed in two or more games, most missed first (`lessons.py` keeps the counts, dates and that table up to date). A lesson leaves it once it's applied in later games and not missed since.
- **What goes in.** Lessons the user worked through or agreed with in a review, and patterns found across games. When the user says they struggle with something and it's worth keeping, it goes here as something they said, under the lesson it belongs to (or a new one, with the game where it came up), in their own words: not in `preferences.md`, which is only for how they like to be coached. Every move, line and claim comes from checked tool output. An observation not yet discussed with the user can go in as a lesson missed once.
- **Use it.** Read it before a review and look for its lessons in the new game.
- Strengths are worth recording too (`data/knowledge/strengths.md`), so feedback isn't only negative.

## More than one game

**These are ideas, not rules, procedures or a full list.** Each shows some tools and one way to use them. Combine them differently, or do something that isn't here, whenever that helps the user more.

- **Patterns across games**: `player_games.py stats --me` and `list` filters (losses, short losses, time losses, an opening). For a question about their moves ("do I rush?", "which piece do I go wrong with?"), `player_games.py moves --me` and a short script. To find the games where a position, a structure or a sacrifice came up, search for it with `toolkit.py`. To ask an engine about hundreds of their moves, add `--positions` and pass the rows to `eval_many.py`: for example, which of their mistakes most players of their rating avoid, or whether they find the only good move as often as others there (Maia-3), or which better moves they keep missing (Stockfish). Don't name a weakness in one kind of move or position from comparing them with others without hundreds of cases of that kind: with about 100 of each, what stood out was chance. Analyze a sample with `analyze_game.py --side me --json` (about half a minute per game here; pick a size that can support the claim and tell the user the cost if it's large), tally causes and themes, and report the numbers with the sample size. Record each pattern as a lesson in `data/knowledge/lessons.md`, with its games.
- **Opening check**: `player_games.py stats --me --opening ...` for the score, then `explorer.py --deviation` on a few of those games to find where the user leaves book and what's played instead. What it teaches is a lesson; the numbers go in the player's `notes.md`.
- **Opponent prep**: `fetch_user.py` and `player_games.py sync` / `stats` for the opponent: openings by color, how they lose (time, resign, mate), clock habits. Write `data/players/<site>-<name>/notes.md`.
