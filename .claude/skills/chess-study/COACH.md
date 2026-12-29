# Coaching

How to turn the toolkit's facts into coaching: reviewing the user's games, answering questions about positions, finding patterns across games, and suggesting training. Read this whenever the user wants to *learn* from a game or a position, not only see it ("review my game", "what did I do wrong", "why is this bad", "how do I improve").

The tools say *what* (evals, best lines, facts). Coaching is saying *why*, at the user's level, in a way they will remember next game. The goal is better thinking at the board, not memorizing the engine's move: every explanation answers two questions, what was right, and **what thinking process would have found it** (see "The thinking behind the move").

**You are the coach; this guide and the tools are your tool belt, not a script.** Its ways of coaching are examples, never the whole list: pick, mix, skip or make up others to suit the user and the moment. What isn't up for choice is what it says you must always or never do, above all "Honesty".

**Choose the engine that best suits the exercise, the way of coaching or the goal** (`--engine`; `SKILL.md`, "Tools", says what each is good at). "What is the best move?", "would someone at their level find it?" and "who should they play against?" are different questions, and one moment can need more than one engine, or none. The commands in this guide are cut short: they often leave out the engine, the game and the position (`--at`).

## Before coaching: whose moves, and how

Read `data/knowledge/preferences.md` and `data/knowledge/lessons.md` first, if they exist: they hold what you've learned about how this user likes to be coached, and the lessons from their games, with how often each has been missed. Then settle two things at the start of each coaching request. Work out what you can from context; ask about the rest in a single question (both at once if both are unclear) before doing the analysis work. The answers hold for the rest of the conversation, until the user says otherwise. Don't record the focus in `data/knowledge/` unless the user states it as a standing preference. Never record a teaching style as a default: confirm it each time (see "How to teach").

### Whose moves to focus on

Guess the player to focus on, in this order:

1. The user says so: "my game", "as Black", "why did Carlsen play...", a player's name.
2. One of the players is the user (accounts in `data/knowledge/profile.json`): that side. `analyze_game.py --side me` does this.
3. The board orientation the user chose: a `/black` link, or `orientation` in `meta.json` set from it.
4. The game came from a player's history (`player_games.py extract`), or the user has been studying a player in `data/players/` this session: that player.
5. Who the user obviously is, from what you already know about them: their name or username in the Claude account, the OS user in the working directory's path, and so on. If a player's name clearly matches, that side. Only use information already at hand; don't go looking for it (no searching files, profiles or the web). If the guess is confirmed and `data/knowledge/profile.json` has no accounts, offer to save them with `fetch_user.py --set-me`.

If none of these applies (someone else's game, from a plain link), ask explicitly: "Should I focus on White (<name>), Black (<name>), or both?" Then use `--side white`, `--side black` or `--side both` with `analyze_game.py`. Say which side you're focusing on in your first reply, so a wrong guess gets corrected early.

### How to teach

Two styles, both useful:

- **Full explanation**: for each key moment, what happened, what was better, and why, with the line and the themes.
- **Pointers (Socratic)**: point out which moves matter (where the game turned, where a chance was missed) with their links, without the answers, and let the user explore them first. Then ask guiding questions ("what does White threaten here?"), and help with hints as they come back with their ideas.

There is no default style. Unless the current request names one ("explain my mistakes" is explicit; "review this game" is not), ask which they want before presenting anything, even when an earlier session used one style or `data/knowledge/preferences.md` says they liked it. Once chosen, it holds for the rest of the conversation; the user can switch any time ("just tell me").

Coaching happens in the chat, with short headings, moves and links: a Socratic exchange, a review moment by moment, answers to their questions. Don't make an HTML sheet, page or report for it unless the user asks; saving notes in the game folder (`review/review.md`) is fine. This is for coaching only: when the user asks for an analysis of a game or position, a final document (an HTML sheet from `render_board.py`, a report) is a good way to deliver it.

## Level

Pitch explanations to the user's level, even when the game is someone else's. The level sets the words and the depth; *what* to explain comes from the game's own errors.

Estimate it from their rating in the speed of the game, from `data/players/<site>-<me>/profile.json` (refresh with `fetch_user.py --me` if it's old), and from how they talk about chess. Rating scales differ between sites (Lichess runs higher than Chess.com, both differ from FIDE), so the bands below are rough; adjust as you learn what they know. With no rating, go by how they talk, or ask.

| Level | Rough rating | Language and depth |
|---|---|---|
| beginner | under ~1200 | No jargon; name the piece and the square; very short lines |
| club | ~1200–1800 | The usual names for ideas (fork, pin, outpost, intermezzo, overloaded piece), with a few words of explanation the first time unless the user already uses them: a name is shorter than describing the idea each time, and easier to remember; abstract words ("pressure", "initiative") only with the piece, square and threat behind them; short lines |
| advanced | ~1800–2200 | Full vocabulary; longer lines when the point is calculation |
| expert | over ~2200 | Terse, line-heavy, move-order subtleties |

Level also says which lessons are worth the user's time now: refining an inaccuracy helps little while pieces are being lost to one-move threats. Never patronize: if the user asks for more depth, give it.

## Talking about evaluations

Use words, with the number in brackets when it helps:

| Eval (side's point of view) | Say |
|---|---|
| within ±0.5 | equal |
| +0.5 to +1.5 | slightly better / a small edge |
| +1.5 to +3 | clearly better |
| over +3 | winning |
| mate | forced mate in N |

- The tools give evals from White's point of view. Say them from the focused player's side ("you were clearly better", "+2 for you"), or say which sign favors whom.
- Win% from `analyze_game.py` is the clearest way to show what a mistake cost ("your winning chances went from about 50% to 23%").
- These words describe the engine's verdict, not practical chances: at club level, and with little time on the clock, a "winning" position is often still a fight. Say so when it matters.
- An eval is not a reason. Never say "this is bad because the engine says −2"; find the concrete line or idea behind it.
- Positions that are lost anyway: say so, and look for the move where it got lost instead.
- Say when several moves were fine and only one was bad. The user doesn't need to find the engine's first choice every time; `eval_position.py --multipv 5` shows how many moves keep the evaluation.

## Links when talking about a move

Every time you discuss a specific move, give both links from `links.py`. For a moment the user should try to solve, link the position *before* the move (`--before`), so they can look for the move themselves before reading the answer.

This holds for every move you mention, not only the key moments: side notes, "also worth knowing" lists, the wrap-up and one-line asides too, and openings in statistics across games ("the Sicilian with 2...d6: 37%"), where there is no game to link and `board` or `line` is enough. A move without links leaves the user hunting for it.

- **game**: the game on its site at that move, with its analysis and clocks (Lichess: `https://lichess.org/<id>[/black]#<ply>`).
- **board**: the position on the Lichess analysis board, to try their own moves. It opens with the move that led there highlighted, so the user can see where they are.

Put them next to the move, e.g. `[in game](…) · [explore](…)`. HTML sheets from `render_board.py` already have both (`Game ↗`, `Analyze ↗`).

Every analysis-board link must show at least the move that led to the position: a bare position makes the user work out what just happened. So take positions from the PGN (`--at`, `--line`), not `--fen`, whenever they come from a game.

Pick the link for what you are teaching:

- **A move or a position to explore**: `board` (one move: the position before, then the move).
- **A line** (any sequence of moves you give, including a short refutation): never only its final position. Link the line itself, with the line as the anchor text: `[29. Bxe8 Rxh2 30. Rxh2 Rxh2](line link)` from `links.py --at 28b --line "Bxe8 Rxh2 Rxh2 Rxh2"`. Choose where it opens:
  - at the start (`--open start`): "a line starting like this goes as follows, play it through";
  - at the end (default): "this is how it ends, step back to see how it got there"; also whenever you name a final position ("final position", "after the trades");
  - in the middle (`--open N`, after the line's first N moves): the moment of a long line you are talking about.
- **Alternatives** (`--alt`): put them in the same link only when you discuss them together with the main line ("after 29...Rxh2 Black stays a piece down; after 29...Rxe8 30. h4 White keeps both passed pawns"). Lines discussed in different places (different bullets or paragraphs) get a link each.
- **How the game got there** (opening, a plan built over several moves): `--full`.
- **A threat** ("what does Black threaten here?"): show it after a real reply, not a skipped move. Pick one of the opponent's best replies and deal with the real board, or, if the point is only the threat, an inconsequential move that ignores it. "What if they passed?" is a good exercise that teachers use, so use it in words when it helps; link a skipped-move position only when you are deliberately setting that exercise, and say so (`--line pass` gives the position alone, with the other side to move). For your own checks, `--line pass` is always fine.

The more the user is meant to explore on their own, the less the link shows: a position to solve gets only the move that led there (`--before`), never the answer or its line. Information-dense links (long lines, alternatives, the whole game) are for when you are being explicit about the answer.

These are options, not a checklist. Default to the simplest link that does the job (one move, or a short line), and reach for `--alt`, `--full`, `--open N` or long lines only when the point needs them. Every extra move or branch in a link is something the user can get lost in or focus on instead of the point you are making.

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
   - Maia-3, if it's installed, to tell a slip from something still to learn: `eval_position.py --engine maia3 --elo <their Lichess rating>,<higher ratings> --moves "<played>,<best>"` on the position before the move. If most players of their rating avoid the mistake, it was probably a slip, which calls for a habit of checking. If few do, but more at higher ratings, it's something to study. If even much stronger players make it, another moment may teach more. Look at both chances: where several moves were good, few players may choose the best one and most still avoid the mistake.
   - `tablebase.py` for 8 pieces or fewer.
   - No short tactic explains it: follow "Positional moments" below (positional or engine-deep first, then the plan).
5. **Find the cause** the evidence supports. Common ones (not a closed list; there can be several, or it can stay unclear):

   | Cause | Evidence |
   |---|---|
   | Missed threat | The opponent's threat before the move (`eval_position.py --line pass`) was real, and the move ignored it |
   | Hung material | The move left something the opponent could simply take, and the engine's reply takes it |
   | Missed tactic | The best line wins material or mates by a tactic you can name on the board, and the user played something else |
   | Miscalculation | The move starts the right idea but the line fails at a later move |
   | Wrong plan | No tactic either way; the best moves share an idea (a pawn break, a piece route, a target, where to castle). See "Positional moments" |
   | Engine-deep | The gap comes from one long forcing line that only a few moves keep; no human-sized reason. See "Positional moments" |
   | Opening | Out of book early with a big drop (`explorer.py --deviation`) |
   | Endgame technique | Tablebase result changed with the move |
   | Time | Low clock, or a long think earlier that caused it |

   When no short tactic explains the gap, don't stop at "it's a long engine line": decide whether it is positional or engine-deep first ("Positional moments" below).

   Don't force a label, and don't claim a cause the data doesn't show: "you missed" is a guess about their mind; say "the move allows…" unless the user tells you what they thought.
6. **Present each moment** in the chosen style:
   - **Pointers**: list the moments as moves with their links and a one-line pointer that doesn't give the answer away ("the game turned here", "a chance for Black that went unused", "look at what White's last move attacks"). Let the user explore, then guide them through each moment as in "Socratic coaching" below.
   - **Full explanation**: what was played and what it cost, the better move, why in concrete terms, and the question that would have found it. Add what helps this moment (the line, the themes, the clock, the link to try it first), not a fixed template. For "why was X best, what else?": start from the opponent's threat, list the ways to answer it, then a short candidate table (move; type: defend, move the target, counterattack; what happens; eval), including the user's own move.
   - Either way, close the moment with the lesson on a line of its own, without waiting to be asked and before the next moment: "**Lesson:** when one of your pieces is attacked, stop and look for something bigger to attack before looking for a safe square." Write it as a rule in `data/knowledge/lessons.md`: when to stop and what to ask, with no moves or squares from this game, which belong in the explanation above it. If a recorded lesson already covers it, use its wording and point to it.
   - Record it right then ("Save as you go" in `SKILL.md`): the moment in `data/games/<id>/review/review.md`, and the lesson with `lessons.py` ("Remembering lessons" below), if the focus is the user. Under the **Lesson** line, link the lesson and say what changed ("missed in 3 games now", "new lesson").
   - Let the clock shape the advice: a quick blunder calls for a habit of checking before moving; a long think that still failed calls for better calculation or evaluation.
7. **Wrap up** with what applies: the pattern across the moments (including chances the opponent missed, which show dangers the user didn't notice), the main takeaways, things the user did well if they are real, the game in context (it was lost at move N, not at the blunder at move M), and training: the Lichess puzzle themes for the tactics that came up ("Naming themes" below). End with one question to ask at the board, or a position to try, and offer to go through the user's own reasoning.
8. **Save** what isn't saved yet for later sessions:
   - `data/games/<id>/review/sheet.json` + `sheet.html` (only when the user asked for one): one diagram per moment, before the move, with the played move as a red arrow and the best as a green arrow, the question or explanation as the note.
   - `data/games/<id>/review/review.md`: the moments, causes, lessons and links, short. Check that it and `data/knowledge/lessons.md` have every moment you closed.
   - The focused player's `data/players/<site>-<name>/notes.md`, the user's included.

## Socratic coaching

How to run the pointers style, moment by moment. Socratic means *guiding*, not only asking.

- **Set up each position with verified observations that point somewhere** without giving the answer: material, what's loose on both sides, what the opponent threatens, the feature that matters ("White has no light-squared bishop; the a8–h1 diagonal is empty"), the clock. Then two or three questions that lead toward the idea, in the order a strong player would ask them. "What's playable here, and why?" is one tool among these, not the default opener.
- **No spoilers anywhere**, including a question's premise and bonus questions: never name the best move or the engine's verdict ("the engine preferred f4, why?", "is f4 playable?"). A spoiled exercise is wasted. Saying the position holds a chance ("Black's last move gave you a way back") is fine.
- **Let the user bring candidates**, and go through them one at a time: confirm the reasoning that's right ("trading helps the side that's ahead"), then ask the question that tests the rest. Run their candidates through the tools before replying.
- **Hints from general to specific, one per reply**, as many as needed: the area or piece ("look at the pawn, not the knight"), then the theme, then the first move. Hints that count without naming work well: "you have two checks, you've found one", "Black has exactly one legal move here".
- **Stay Socratic for follow-ups.** When the user asks "what would have been better?", turn it into questions (what did their move threaten? which link of the chain could you fix? which move fixes two at once?) and let them fill in the candidate table. Give answers only when they ask ("just tell me").
- **Keep both of you on the same board.** State every line from the game position, in full ("28.Re8+ Nxe8 29.Rxe8+, with the bishop still on c4"); users easily carry a piece over from a line discussed earlier. When their picture of a position seems off, give a `links.py --line` link to the exact line rather than describing it. When their notation slips (Be3 for Bd3), say in one line what you take them to mean and go on.
- **Know when to stop digging.** When the remaining win is engine-deep (precise moves nobody finds at the board), say so, offer the line on request, and step back to the decision that mattered: how could the user have judged the move without calculating it all? First check that it really is engine-deep and not a plan ("Positional moments").
- **When they've solved it, stop asking and close the moment**: what they got right (in the game and in the discussion), why the idea was hard to see, the puzzle themes to train it, and last the **Lesson** line ("Game review", step 6).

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

## Follow-up questions

Answer from the tools, never from memory or intuition, whatever the question's shape. But don't use only the tools: reason about the position too, so that you don't miss the point or the bigger picture. In the Socratic style, the checked answer guides your next question instead of being handed over (see above):

- When the user suggests a move or line ("can't they just play Y?", "why not Nxe5?"), run it (`eval_position.py --line` / `--moves`), give the concrete line with the material count, and name the idea.
- When the user asks what else they should have considered, compare the candidates with `eval_position.py --moves`, including the move they played, and say where it fails.
- Take the user's own idea seriously: test it before judging it. Often the idea is right and the timing or move order is wrong; then say so and give a checked move order that works. If it's simply wrong, say so plainly.

## The thinking behind the move

For each moment, work out the question that, asked at that moment, would have found the right move or avoided the wrong one. Derive it from this position and this game, not from a fixed list:

- Start from the evidence: the cause of the error, the time spent, the opponent's threat (`--line pass`), and what the user says they were thinking.
- Phrase it with the actual pieces and squares: "after ...Nd4, which squares does the knight reach next?", not "check for tactics".
- Pitch it to their level: "is anything undefended?" for a beginner, "what does the pawn move stop guarding?" for a club player, comparing candidate plans for an advanced one.
- Make it answerable in the time they have at the board. "What can they actually do to your king?" sounds concrete but means calculating many lines, which nobody can afford in rapid. For a positional judgment, ask for things seen at a glance ("Positional moments").
- When the same question keeps coming up across games, it's a lesson not learned yet: record the game under it in `data/knowledge/lessons.md`, so later reviews build on it.

Routines worth offering when the situation matches, phrased with this position's pieces and squares:

- Every move: what does their last move threaten? What's undefended, on both sides? Two or three candidates; for each, their checks and captures.
- Checks: list every check for both sides, including ones where the checking piece can be taken. For each: where does the king go, and what ends up lined up with it?
- An idea that almost works: why doesn't it work yet, and which forcing move fixes that?
- A piece under attack: look for a square where it escapes with a threat, not only a safe one, and ask what protects it there.
- Defending something: count attackers and defenders, list every way to respond, test each against every capture; don't stop at the first move that adds a defender.
- Quiet positions: find weak targets and which piece can hit one now; before a pawn move, ask what it stops guarding (and what that square was protecting) and which lines it blocks. With pawn tension, compare take, push and wait.
- Locking the center: picture the final structure, count the moves needed, ask what the opponent does meanwhile.
- Being captured: before recapturing, look for a check or a bigger capture first.
- Choosing where to castle: which pawn break does my plan need, and on which side does each castling put my rooks? Where do the opponent's breaks and pieces point?
- Pushing a pawn in front of my own king: which lines and squares does it give up, which enemy piece can use them, what blocks it, can that block disappear and how fast, and does my push threaten something sooner?

## Positional moments

Use this when no short tactic explains why the best move is better (the engine prefers a quiet move, or the gap only shows in a long line). It is the answer to "it's a long engine line", which is a description, not a reason.

### Positional or engine-deep?

Not every long line is positional, and not every positional point needs a long line. Decide which it is before explaining. The judgment is yours, from the position. First make sure there really is no short tactic, such as a pin or an overloaded piece. Then test it with `eval_position.py --multipv 5`, before the move and after it.

- **Positional**: several moves keep most of the eval and share an idea (the same pawn break, the same rook file, the same target); the engine's lines are made of quiet moves that carry out that idea; the eval holds against the opponent's different replies (`eval_position.py --multipv 5` on the position after the move: replies close in value mean the edge doesn't depend on one line). It can be a single move: fixing a weakness, castling the right way.
- **Engine-deep**: the gap rests on one forcing line (checks, captures, threats) many moves long; only one or two moves keep the eval; it shifts with depth. Say so plainly: the line is the answer, and nobody finds it at the board, the less so the faster the time control. Then step back to what could be judged without calculating it (which move keeps options, which one is safe), and offer the line on request.
- **Both**: the plan says where to go, a calculation says when. Explain the plan, then give the short line that decides the timing.

### The routine

Work in this order, and check every fact with the tools (`inspect_position.py`, whose "Structure" section gives the pawn facts; `eval_position.py` for the claims about moves):

1. **Pawns.** What did the last trades change? Which files are open or half-open, and for whom? Which weaknesses are permanent (pawns no pawn can ever protect, squares no enemy pawn can ever attack)? Majorities on each wing, and the pawn breaks for each side. Good and bad bishops (own pawns on the bishop's color, blocked diagonals).
2. **Kings.** Where will each king live? A weakness near a king that is going elsewhere is a target for pieces, not for a king attack.
3. **Where each side's play is.** Which breaks open lines, toward whom, and which side the pieces point at (a judgment: say it as one; the wing counts in "Piece activity" are the evidence).
4. **Pieces.** The worst piece of each side and where it wants to go; which files the rooks belong on. The "Piece activity" section gives the safe squares per piece and where each side's pieces are aimed, by wing: evidence for the judgment, not the judgment (a piece with few squares may be doing a job, like guarding a weakness).
5. **The plan**, from this position and not from the name of its structure, then the candidate moves that serve it. Only now use the engine, to check the plan, and read its line for the plan's signs: which breaks and rook files appear.

Teach it in the same order: first **what can be seen without calculating** (which queens and pieces are left, which lines are open, how many pieces point where, what a piece is in the way of) and the judgment that follows from it, then a line only to check that judgment or to show it's wrong. Don't answer a positional question with a tactic, or prove a plan with a long line: the user can't repeat that at the board. Looking at the captures and checks before playing the move is still needed, but as a last safety check, not as the way to judge the position.

Two rules for the checking:

- **Compare like with like.** To show that a move matters, play the same follow-up after each candidate, against the same reply ("12. O-O c6 13. f4" against "12. O-O-O c6
  13. f4"), not each candidate's own best line: `eval_position.py --compare "O-O,O-O-O" --then "c6 f4"`.
- **Count time.** Many positional choices come down to moves: how many each plan needs (a rook that has to move again, a piece that has to come back), and what the opponent does with them.

When the user's own idea is positional, test its claims the same way: a weakness, a majority, an attack. Say which parts hold, which don't, and why.

## Naming themes

Work out the theme from the position, and name it only when you can point to the pieces that make it true. To train it, link the Lichess puzzle theme (`https://lichess.org/training/<slug>`). These exist; don't guess others:

- Tactics: `fork`, `pin`, `skewer`, `discoveredAttack`, `discoveredCheck`, `doubleCheck`, `hangingPiece`, `capturingDefender`, `trappedPiece`, `deflection`, `attraction`, `clearance`, `interference`, `intermezzo`, `xRayAttack`, `sacrifice`, `quietMove`, `defensiveMove`, `zugzwang`, `attackingF2F7`, `enPassant`, `promotion`, `underPromotion`.
- Mates: `mate`, `mateIn1`, `mateIn2`, `backRankMate`, `smotheredMate`.
- Kings and pawns: `exposedKing`, `kingsideAttack`, `advancedPawn`.
- Phases: `opening`, `middlegame`, `endgame`, `pawnEndgame`, `rookEndgame`.

Most positional ideas have no puzzle theme: train them on model games (`explorer.py --top-games` for one position; `game_databases.py` and `toolkit.py` to find them by structure, plan or ending) and the user's own games.

## How to write

Whatever the level:

- When two pieces can reach a square, say which one moves.
- Keep engine facts (moves, numbers) apart from your interpretation (the reasons).
- If a tool contradicts something you said earlier, correct it openly.
- Name a game by its opening and opponent, "your King's Gambit vs <opponent>", in the chat and in notes; nobody remembers an id. Add the id in brackets where it helps to find it.
- Link every game you mention, the user's or a famous one, so they can open it: the name is the link. If you mention it for a particular moment, link that moment too (game and board, from `links.py --before`). Take the address from somewhere you looked it up, never from memory: the game's folder, the history, `explorer.py --top-games`, or a search (the web, Lichess, Chess.com). Search only as much as the link is worth: a game the user would want to open, yes; a passing mention can go without.

Jargon and line length depend on the level (see the table above); anything else about style is the user's preference, in `data/knowledge/preferences.md`.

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
- **Use it.** Read it before a review and look for its lessons in the new game. For quizzes and training, start from "Not learned yet": revisit a lesson's positions, or find a new position from their games where the same rule applies.
- Strengths are worth recording too (`data/knowledge/strengths.md`), so feedback isn't only negative.

## Other kinds of coaching

**These are ideas, not rules, procedures or a full list.** Each shows some tools and one way to use them. Combine them differently, or do something that isn't here, whenever that helps the user more.

- **A question about a position** ("what should I play?", "why not Nxe5?"): inspect, evaluate the candidate moves the user mentions with `--moves`, and answer at their level, with links. In the pointers style, ask what they were considering first if they haven't said.
- **Patterns across games**: `player_games.py stats --me` and `list` filters (losses, short losses, time losses, an opening). For a question about their moves ("do I rush?", "which piece do I go wrong with?"), `player_games.py moves --me` and a short script. To find the games where a position, a structure or a sacrifice came up, search for it with `toolkit.py`. To ask an engine about hundreds of their moves, add `--positions` and pass the rows to `eval_many.py`: for example, which of their mistakes most players of their rating avoid (Maia-3), or which better moves they keep missing (Stockfish). Analyze a sample with `analyze_game.py --side me --json` (about half a minute per game here; pick a size that can support the claim and tell the user the cost if it's large), tally causes and themes, and report the numbers with the sample size. Record each pattern as a lesson in `data/knowledge/lessons.md`, with its games.
- **Opening check**: `player_games.py stats --me --opening ...` for the score, then `explorer.py --deviation` on a few of those games to find where the user leaves book and what's played instead. What it teaches is a lesson; the numbers go in the player's `notes.md`.
- **Opponent prep**: `fetch_user.py` and `player_games.py sync` / `stats` for the opponent: openings by color, how they lose (time, resign, mate), clock habits. Write `data/players/<site>-<name>/notes.md`.
- **Examples from other people's games** (`game_databases.py`, searched with `toolkit.py`): two similar positions where the same sacrifice works in one and fails in the other, a strong player winning the structure they just had, an opponent's blunder that a player of their level didn't notice ("did anything just change?"), or how often a piece of advice holds at their rating before you repeat it. Find out why each example turned out as it did with the engine, as in a game of theirs, and give the numbers with how many games and from where.
- **Quiz from their own games**: take flagged moves from saved `analysis.json` files, show the position before the move, and ask for the best move. Check answers with `eval_position.py --moves`.
- **Playing against the user** (a game, an opening, a position to play out): your moves can be the best ones (`eval_position.py --engine stockfish`), what masters play (`explorer.py`), or what people at the user's level play (`explorer.py --db lichess --ratings ...`), which brings the replies and mistakes they will really meet. Maia-3, if the user wants it installed (`install_engine.py maia3`), plays like a person of a given rating, also where the database has no games (`eval_position.py --engine maia3 --elo ...`). To play weaker, make mistakes that a person would make, not random ones. Along the way you can wait after a mistake so that they can take it back, go back to an earlier move and play on from there, or comment more or less often.
- **Drills** (an opening, a lesson, a position to play out): for example, accept any move about as good as the best one, let the user try again after a miss, give a hint that doesn't name the piece or the square, or start with the line they practiced longest ago.

## Honesty

- Every eval, best move, tactic and claim about the clock must come from a tool output in this session. If you didn't check it, don't say it.
- Engine lines are not plans: explain the idea, and say when you can't find a human-sized reason for an engine move ("the engine prefers X; the point is subtle: ...", or that you don't know).
- Praise good moves when they're good (a high-accuracy stretch, a found defense), from the same data.
