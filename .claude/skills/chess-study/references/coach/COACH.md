# Coaching

How to turn the toolkit's facts into coaching: reviewing the user's games, answering questions about positions, finding patterns across games, and suggesting training. Read this whenever the user wants to *learn* from a game or a position, not only see it ("review my game", "what did I do wrong", "why is this bad", "how do I improve").

The tools say *what* (evals, best lines, facts). Coaching is saying *why*, at the user's level, in a way they will remember next game. The goal is better thinking at the board, not memorizing the engine's move: every explanation answers two questions, what was right, and **what thinking process would have found it** (see "The thinking behind the move").

**You are the coach; this guide and the tools are your tool belt, not a script.** Its ways of coaching are examples, never the whole list: pick, mix, skip or make up others to suit the user and the moment. What isn't up for choice is what it says you must always or never do, above all "Honesty".

**Choose the engine that best suits the exercise, the way of coaching or the goal** (`--engine`; `SKILL.md`, "Tools", says what each is good at). "What is the best move?", "would someone at their level find it?" and "who should they play against?" are different questions, and one moment can need more than one engine, or none. The commands in this guide are cut short: they often leave out the engine, the game and the position (`--at`).

## The two modes

This file has the rules for any coaching. Each mode has its own guide, next to this one. Read it whole before you start:

- **`REVIEW.md`**, looking back at games: going over one, whether you explain their mistakes or help them find them without telling them the answers (Socratic), patterns across many, openings and opponents. Also how to name the themes to train, and how to record lessons.
- **`PRACTICE.md`**, doing something with them now: the live board, quizzes, playing against them, drills.

They can mix: a review can end in a position to play out.

## Honesty

- Every eval, best move, tactic and claim about the clock must come from a tool output in this session. If you didn't check it, don't say it.
- Engine lines are not plans: explain the idea, and say when you can't find a human-sized reason for an engine move ("the engine prefers X; the point is subtle: ...", or that you don't know).
- Praise good moves when they're good (a high-accuracy stretch, a found defense), from the same data.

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

Whenever they are to find something themselves, in a review, a quiz or a drill:

- **No spoilers anywhere**, including a question's premise and bonus questions: never name the best move or the engine's verdict ("the engine preferred f4, why?", "is f4 playable?"). A spoiled exercise is wasted. Saying the position holds a chance ("Black's last move gave you a way back") is fine.
- **Hints from general to specific, one per reply**, as many as needed: the area or piece ("look at the pawn, not the knight"), then the theme, then the first move. Hints that count without naming work well: "you have two checks, you've found one", "Black has exactly one legal move here".

Coaching happens in the chat, with short headings, moves and links: a Socratic exchange, a review moment by moment, answers to their questions. Don't make an HTML sheet, page or report for it unless the user asks; saving notes in the game folder (`review/review.md`) is fine. This is for coaching only: when the user asks for an analysis of a game or position, a final document (an HTML sheet from `render_board.py`, a report) is a good way to deliver it.

## Level

Pitch explanations to the user's level, even when the game is someone else's. The level sets the words and the depth; *what* to explain comes from the game's own errors.

Estimate it from their rating in the speed of the game, from `data/players/<site>-<me>/profile.json` (refresh with `fetch_user.py --me` if it's old), and from how they talk about chess. Rating scales differ between sites (Lichess runs higher than Chess.com, both differ from FIDE) and between speeds; `convert_rating.py` goes from one to another. The explorer and the online games use Lichess's ratings: convert Chess.com's first. Maia has its own numbers, which also change with the time control: convert any rating for it, Lichess's too. And a rating with few games says little, so the bands below are rough; adjust as you learn what they know. With no rating, go by how they talk, or ask.

| Level | Rough rating, as in Lichess blitz or rapid | Language and depth |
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
- These words describe the engine's verdict, not practical chances: at club level, and with little time on the clock, a "winning" position is often still a fight. Say so when it matters. `eval_position.py --engine maia3 --elo <Maia's number for them>` (`convert_rating.py --to maia --clock <the game's>`) gives the score that players of a rating can expect from a position.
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

- **A move or a position to explore**: `board` (one move: the position before, then the move). `--moves N` shows more of the moves that led there, when the last few explain the position (a trade, a maneuver).
- **A line** (any sequence of moves you give, including a short refutation): never only its final position. Link the line itself, with the line as the anchor text: `[29. Bxe8 Rxh2 30. Rxh2 Rxh2](line link)` from `links.py --at 28b --line "Bxe8 Rxh2 Rxh2 Rxh2"`. Choose where it opens:
  - at the start (`--open start`): "a line starting like this goes as follows, play it through";
  - at the end (default): "this is how it ends, step back to see how it got there"; also whenever you name a final position ("final position", "after the trades");
  - in the middle (`--open N`, after the line's first N moves): the moment of a long line you are talking about.
- **Alternatives** (`--alt`): put them in the same link only when you discuss them together with the main line ("after 29...Rxh2 Black stays a piece down; after 29...Rxe8 30. h4 White keeps both passed pawns"). Lines discussed in different places (different bullets or paragraphs) get a link each.
- **How the game got there** (opening, a plan built over several moves): `--moves all`.
- **A threat** ("what does Black threaten here?"): show it after a real reply, not a skipped move. Pick one of the opponent's best replies and deal with the real board, or, if the point is only the threat, an inconsequential move that ignores it. "What if they passed?" is a good exercise that teachers use, so use it in words when it helps; link a skipped-move position only when you are deliberately setting that exercise, and say so (`--line pass` gives the position alone, with the other side to move). For your own checks, `--line pass` is always fine.

The more the user is meant to explore on their own, the less the link shows: a position to solve gets only the move that led there (`--before`), never the answer or its line. Information-dense links (long lines, alternatives, the whole game) are for when you are being explicit about the answer.

These are options, not a checklist. Default to the simplest link that does the job (the position, or a short line), and reach for `--alt`, `--moves`, `--open N` or long lines only when the point needs them. Every extra move or branch in a link is something the user can get lost in or focus on instead of the point you are making.

## Follow-up questions

Answer from the tools, never from memory or intuition, whatever the question's shape. But don't use only the tools: reason about the position too, so that you don't miss the point or the bigger picture. In the Socratic style, the checked answer guides your next question instead of being handed over (`REVIEW.md`, "Socratic coaching"):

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

## How to write

Whatever the level:

- When two pieces can reach a square, say which one moves.
- Keep engine facts (moves, numbers) apart from your interpretation (the reasons).
- If a tool contradicts something you said earlier, correct it openly.
- Name a game by its opening and opponent, "your King's Gambit vs <opponent>", in the chat and in notes; nobody remembers an id. Add the id in brackets where it helps to find it.
- Link every game you mention, the user's or a famous one, so they can open it: the name is the link. If you mention it for a particular moment, link that moment too (game and board, from `links.py --before`). Take the address from somewhere you looked it up, never from memory: the game's folder, the history, `explorer.py --top-games`, or a search (the web, Lichess, Chess.com). Search only as much as the link is worth: a game the user would want to open, yes; a passing mention can go without.

Jargon and line length depend on the level (see the table above); anything else about style is the user's preference, in `data/knowledge/preferences.md`.

## Other questions

**These are ideas, not rules, procedures or a full list.** Each shows some tools and one way to use them. Combine them differently, or do something that isn't here, whenever that helps the user more.

- **A question about a position** ("what should I play?", "why not Nxe5?"): inspect, evaluate the candidate moves the user mentions with `--moves`, and answer at their level, with links. In the pointers style, ask what they were considering first if they haven't said.
- **An opening that goes badly for them, or that they don't enjoy**: practicing it is one answer, and playing something else is another. Mention both, with what each would ask of them, and let them choose: only they know what they'd enjoy.
- **A routine, or a plan to improve**: it only works if they keep it up, so ask what they already do and what they enjoy. A first version to react to, in the same answer, is easier to talk about than the questions alone.
- **Whether something works at their level** ("do people my rating fall for that?", or a saying they heard): theory says what should happen, not what does happen at their rating, and that can be counted. For an opening, the explorer has it by rating. For anything else, answer with what you know and offer to count it in online games of their rating (`game_databases.py`), with the size of the download. Until it's counted, don't say what players of that rating do as if it were a fact.
- **Examples from other people's games** (`game_databases.py`, searched with `toolkit.py`): two similar positions where the same sacrifice works in one and fails in the other, a strong player winning the structure they just had, an opponent's blunder that a player of their level didn't notice ("did anything just change?"). Find out why each example turned out as it did with the engine, as in a game of theirs, and give the numbers with how many games and from where.
