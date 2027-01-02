# How the table of ratings was made

Measured on 2026-12-30. On 2027-01-01, Chess.com's bullet and rapid were corrected from the same measurements, and then every time control from 1+0 to 15+10 was measured again with many more games, Lichess's puzzles were added, and Chess.com's bullet was corrected once more with many more people. Last, what each clock adds became columns of the same table. You don't need this file to convert a rating: `convert_rating.py` does it, and its `--help` says how far to trust it. This is for whoever wants to check the table, correct it or make it again.

The tool reads its numbers from three files here, so correct them there:

- `ratings.csv`: the table. Each row is one person, with the rating they would usually have in each place. The `level` only names the row: it's Maia-3's number for all of Lichess's blitz together, so **it isn't the number to give Maia**. Empty means under 200, where few people were found. There are no games from under 400, so there Maia's number is only a guess. The columns `from-lichess-puzzle` and `from-chesscom-daily` are only for starting from those ratings ("Puzzles", "Classical and daily").
  The columns that start with `maia-` are the numbers to give Maia: the one that plays like that person at each time control of each site (`maia-lichess-3+2`). Empty where fewer than 50 games were found near their rating or beyond it, and for numbers that Maia doesn't have (under 600 or over 2600). The tool uses the site that the rating comes from, and takes from the other one what was only measured there, moved by what the sites differ at the other time controls of that speed (5+3 on Chess.com, by 3+0, 3+2 and 5+0), and says that it's a rough guess. A time control that isn't there goes between two that are (3+1, between 3+0 and 3+2; 7+1, between 5+3 and 10+5), or as the nearest. From 25+0 to 30+20 are classical on Lichess.
- `margins.csv`: how many points half of the people are within, going from one rating to another (`within`), and how far Maia's number is for half of them when it will play in the second one's speed (`maia`). Each direction has its own row. Where it changes with the rating there are more rows, with the rating (`at`), and it goes in a straight line between them; the one without it is for everybody, and serves for adding up several steps.
- `corrections.csv`: how much more or less people usually have than the table says (`more`), from each rating (`at`), in a straight line between two of them and the same beyond the last. The tool adds it to the number ("What is corrected").

`chessgoals.csv` isn't for the tool: it compares the table with another one ("What others have published").

The table is our own approximation, not an official conversion: neither Lichess, Chess.com nor the authors of Maia publish one. It describes the ratings of late 2026. Both sites' ratings drift (ChessGoals saw Lichess blitz move by about 30 points against Chess.com's in a year), so it will need new measurements from time to time.

## What it's for

1. **Giving Maia-3 the right rating** to play like a given person, from their rating, their site and the time control. This is the main goal: with a Chess.com rating as it is, Maia plays too weakly.
2. **Going between Lichess and Chess.com**, whose ratings are spread differently.
3. **Guessing a rating that somebody doesn't have**, such as their blitz from their rapid. It's always a guess: some people are simply better at one speed.

It should cover the whole ladder, in rows as fine as the measurements deserve and no finer.

## The idea

**One table, with Maia as the common scale of skill.** Each row is one person, named by their level on that scale, with their usual rating in each speed on each site and the Maia that plays like them at each time control. So any rating finds the row, and the row has all the rest. Maia has a single scale from 600 to 2600, learned only from Lichess blitz (games from January 2023 to July 2025, by its paper), and no time controls, so the same person is a different Maia at each one.

How we got there (the user's idea, 2026-12-30):

- **A table for each time control** (Lichess, Chess.com, Maia) was the first plan. One is easier to read, and Maia's scale is the same in all of them.
- **Rows that mean "plays as well as this Maia at that speed"** don't work for the third goal. The same person plays worse in bullet, so 1500 in Lichess blitz (Maia 1580) would share a row with a bullet player of about 1770, when people with 1500 in blitz usually have about 1440 in bullet. We tried it again on 1 January 2027, with 3,000 people of Lichess for each case. From blitz to bullet, half of them were within 114 points by the rows that are a person, and within 474 by the rows that play equally well (3+2 and 1+0). From rapid (10+0) to bullet it was 160 and 473, and from blitz to rapid (10+5), 77 and 106.
- **Two tables**, one for how well they play and one for the same person at other speeds, would be exact, but aren't needed if a row is a person and Maia has a column for each time control.
- **What each clock adds to the row's number,** at four levels and rounded to 50 (`clocks.csv`), is what we had until 1 January 2027. The columns of now come from the same curves, and are easier to read and correct. They are also closer to the games that made them (3 points off on average, and 28 before), but that is mostly the rounding: on games held back, a curve for each clock was 34 points off and the old form 36. A formula from the minutes and the increment was 53.

**Why the ratings have a column for each speed, and not for each time control:** each site gives a person one rating for all their blitz, 3+0 or 5+0, so there is no "3+2 rating" to look up. What does change with the time control is how well they play, and that's in Maia's columns. The price is that somebody who only plays one time control may not fit, above all in bullet.

That one number is enough to describe a person is a guess, so we tested it (see "Is one number enough?"). If it had failed, there would be two tables.

**Several signals, because each one has its own bias:** the moves people play, compared through Maia; and the ratings of the same people in several speeds and on both sites. What others have published only served to check the result.

## What we measured

### Which Maia rating plays like the people of each rating

For each group of players, we took positions after move 10 from their rated games of November 2026, up to 5 from each game, with the 7 moves before. We asked Maia-3 (the 5m network) for the chance of every move at 11 ratings, from 600 to 2600, and kept the rating that gave the moves really played the best chances (maximum likelihood). The result is a smooth curve (second degree) from the players' ratings to Maia's, and the margins come from repeating the fit with whole games drawn at random.

- Lichess: 23,940 positions, from the start of the [open database](https://database.lichess.org) (CC0).
- Chess.com: 26,394 positions, through its public API: random players from the lists of 12 countries, then their opponents, until every rating had enough.

**The groups are 200 points wide, and it makes no difference.** They only make sure that every level has enough games: the curve is fitted to each player's own rating, not to the group's. We tried 200, 100 and 50 with the new games, in the 17 combinations of site and time control (1 January 2027). Choosing 600 games, the curve was 38, 37 and 37 points from the one with every game. And correcting the curve group by group made it predict other games worse in all 17, the more so the narrower the groups: there is no finer detail to find with these games, only chance. More games would help more, above all at both ends. For the time controls, the first games were only from every other group (800 to 999, 1200 to 1399...), to ask for less, and the new ones are from all of them.

The Maia rating that fits each group, with all its time controls together:

| Rating there | Lichess bullet | Lichess blitz | Lichess rapid | Chess.com bullet | Chess.com blitz | Chess.com rapid |
|---|---|---|---|---|---|---|
| 500 | | 510 | under 600 | 670 | 920 | 870 |
| 900 | 820 | 950 | 870 | 1020 | 1320 | 1230 |
| 1300 | 1220 | 1370 | 1320 | 1310 | 1660 | 1570 |
| 1700 | 1530 | 1780 | 1730 | 1560 | 1930 | 1880 |
| 2100 | 1770 | 2170 | 2120 | 1760 | 2140 | 2170 |
| 2500 | 1940 | 2550 | | 1910 | 2280 | 2430 |

The margin (95%) is usually 30 to 60 points, and 100 or more at both ends.

![Maia-3's rating against the rating on each site, in bullet, blitz and rapid](each-rating.svg)

The lines are the curves, and each dot is a group of 200 points by itself. On Lichess, blitz and rapid stay close to the same number. On Chess.com, Maia's number is well above the rating in blitz and rapid, until they meet at the top. Bullet flattens out on both sites: up there, people play worse with so little time than their rating suggests.

### The clock

The same for each time control on Lichess (78,604 positions). Each one has 7,300 to 9,600 positions there, from 1,470 to 1,930 games, and 12,800 to 14,000 on Chess.com, from 2,540 to 2,800. The first 500 to 600 games of each were too few, so on 1 January 2027 we added games of October 2026 on Lichess and of December on Chess.com. On Lichess only the new ones count, without the players whose rating hadn't settled ("Classical and daily"), because the first ones weren't saved with what they moved it.

| Lichess rating | 1+0 | 2+1 | 3+0 | 5+0 | 3+2 | 5+3 | 10+0 | 10+5 | 15+10 |
|---|---|---|---|---|---|---|---|---|---|
| 900 | 820 | 1290 | 920 | 1000 | 1020 | 1090 | 880 | 930 | 930 |
| 1300 | 1160 | 1570 | 1300 | 1410 | 1450 | 1520 | 1290 | 1360 | 1400 |
| 1700 | 1470 | 1850 | 1690 | 1800 | 1840 | 1920 | 1710 | 1790 | 1850 |
| 2100 | 1770 | 2130 | 2060 | 2160 | 2180 | 2300 | 2150 | 2220 | 2290 |

An increment matters more than the minutes: 2+1 is 360 to 470 above 1+0, and 3+2 is 100 to 150 above 3+0, with 5+0 in between. The margin is about 30 to 60 points, and more at both ends.

The same on Chess.com (108,819 positions):

| Chess.com rating | 1+0 | 2+1 | 3+0 | 5+0 | 3+2 | 10+0 | 10+5 | 15+10 |
|---|---|---|---|---|---|---|---|---|
| 500 | 810 | 1130 | 1050 | 990 | 1100 | 850 | 950 | 920 |
| 900 | 1090 | 1420 | 1340 | 1400 | 1450 | 1200 | 1300 | 1330 |
| 1300 | 1350 | 1700 | 1610 | 1730 | 1760 | 1530 | 1630 | 1700 |
| 1700 | 1590 | 1970 | 1860 | 1990 | 2030 | 1850 | 1950 | 2030 |
| 2100 | 1800 | 2230 | 2090 | 2180 | 2260 | 2150 | 2250 | 2320 |

In the three clocks of rapid, people of the same row play alike on both sites within 100 points from level 1400 up, and at 1000 they are worth 150 to 200 less on Chess.com. With the first games, 15+10 seemed to be worth 120 to 160 less there up to 1800, which from 1400 up was mostly chance: 500 games for a clock are too few to tell such things.

The Maia of each time control, less the level of the row, on each site (2+1 on Lichess as its games say, before the table takes off 80: "Who plays 2+1"):

![What each time control changes on Lichess, by its increment](each-clock-lichess.svg)

![What each time control changes on Chess.com, by its increment](each-clock-chesscom.svg)

**Each site has its own figures** since 1 January 2027. Before, there was one for both, the average, which was wrong for both wherever they differ: in 1+0, Maia's number came out 35 to 150 too high for a Chess.com rating. We made the figures in both ways from the first games, and judged them with the new ones, which hadn't been used: with the average, Maia's number in bullet was 58 points off on average, and with each site's own, 39. The worst was the same (164 and 163). In the same way, with 12,599 new games of rapid, the average was 68 points off and each site's own figures 54. Nearly all the gain is on Lichess (30 instead of 53): on Chess.com both were about as good, because the first games were too few. In blitz, with 14,653 new games, each site's own figures were even worse than the average, 38 against 31, for the same reason. So we tried once more with all the games, making the figures from half of them and judging them on the other half (8 times), and there each site's own are better at every speed:

| Points off on average | Each site's own | One for both |
|---|---|---|
| bullet | 30 | 59 |
| blitz | 28 | 33 |
| rapid | 35 | 48 |

Part of what separates the sites at the same clock is chance, above all at the bottom.

**Is a number for each time control needed?** (2 January 2027.) Half of the games made Maia's numbers and the other half judged them, 12 times. They were this many points off on average, starting from a rating in the same speed:

| | One for each time control | One with increment and one without | One for the whole speed |
|---|---|---|---|
| Lichess bullet | 43 | 43 | 203 |
| Chess.com bullet | 35 | 35 | 179 |
| Lichess blitz | 34 | 50 | 68 |
| Chess.com blitz | 29 | 36 | 56 |
| Lichess rapid | 33 | 34 | 48 |
| Chess.com rapid | 38 | 42 | 66 |

In bullet it is, because 1+0 and 2+1 are 330 to 490 apart. In blitz and rapid, the increment is what matters most. They stay as they are because the games are there already, the tool chooses the column, and merging them would only make it a bit less exact.

### Classical and daily

Measured the same evening, after the rest. Each belongs to a rating that only one of the sites has: Chess.com counts long games as rapid, and Lichess's correspondence is another crowd (see below).

**The columns** come from the people who also play rapid on the same site, matching ranks:

| From, to | People | Half are within | 80% are within | With the same number |
|---|---|---|---|---|
| Lichess rapid, classical | 912 | 64 | 123 | 105 |
| Chess.com rapid, daily | 196 | 119 | 233 | 248 |

Half of the people made the curve and the other half tested it, 60 times. They had 30 games or more in rapid and 20 in the other. On Lichess, 344 came from 15,600 names of its open database, and 568 more from the ones asked for their puzzles, all of them without engine accounts ("Engine accounts"). For the same Lichess rapid rating, ChessGoals gives a classical rating within 20 points of ours from 1500 to 2100, and 50 to 60 higher at 1300 and 2300.

**Daily was corrected on 2 January 2027,** because those 196 people were found by their daily games, and they are better at it than others with the same rapid. We take them for the ones who play a lot of it, without having counted their games. Two groups found in other ways agree on that: people of every blitz and rapid rating, from the search of `speeds`, and those who link their accounts on both sites. We had asked for their daily rating, and not used it. Against the first column, they usually had:

| From | Found by their daily games | By their blitz or rapid | On both sites |
|---|---|---|---|
| Chess.com rapid | +7 (196 people) | -224 (43) | -163 (33) |
| Chess.com blitz | | -257 (46) | -196 (33) |
| Lichess rapid | | | -129 (28) |
| Lichess blitz | | | -169 (33) |

One column can't suit both, so now it's half by each, whatever the number of people in them. Half of each group made it and the other half tested it, 60 times. Half of them were within:

| From, to | Who | First column | Half and half | Only the others |
|---|---|---|---|---|
| Chess.com rapid, daily | Found by their daily games | 117 | 124 | 154 |
| Chess.com rapid, daily | The others | 219 | 176 | 154 |
| Chess.com blitz, daily | The others | 238 | 177 | 164 |
| Lichess rapid, daily | The others | 201 | 154 | 132 |
| Lichess blitz, daily | The others | 224 | 139 | 129 |
| Daily, Chess.com rapid | Found by their daily games | 176 | 260 | |
| Daily, Chess.com rapid | The others | 389 | 329 | |
| Daily, Lichess rapid | The others | 220 | 199 | |

The price is the way from daily to rapid for who plays a lot of it. With only the others, the lowest rows would have nearly the same daily, so that way can't be worked out.

**From daily there is another column** since later that day, `from-chesscom-daily`, for the same reason as in puzzles: daily has less to do with the other speeds (a correlation of 0.8 with rapid), and the first column is flatter, so reading it backwards went wild at the top (1700 in daily was 2380 in blitz, and 2200 was 3880). It's the rapid that people with each daily rating usually have, halfway between both groups. They are so different (at the same daily, who was found in other ways has about 430 more in rapid) that it's still a poor start: half of the people are within about 300 points, like before, and only the numbers at both ends make more sense. The tool says so and asks for another rating. The Maia that plays like them in daily games doesn't go through it.

Under 1200 in Chess.com rapid the column is too low for both: people usually have about 50 more daily than it says, but only 21 of the others are that low.

**What they add to the level, by the first games and with the first column of daily:** from games of November 2026 on Chess.com and each player's last ones on Lichess, with the 95% margin:

| | Positions | Maia 1000 | 1400 | 1800 | 2200 |
|---|---|---|---|---|---|
| Classical without increment (mostly 30+0, 25+0) | 2,945 | +160 (±60) | +145 (±60) | +155 (±80) | +190 (±140) |
| Classical with 10 seconds or more (30+20, 20+10) | 1,340 | +250 (±190) | +265 (±130) | +285 (±140) | +295 (±270) |
| Daily on Chess.com | 2,010 | +105 (±80) | +135 (±100) | +110 (±90) | +25 (±150) |

As in the shorter games, the increment matters more than the minutes: 30+0 adds about what 10+5 does.

**Checked with new games on 1 January 2027,** from any player and not only from those who play these often:

- **Classical** (3,462 games of October 2026 on Lichess): with all of them, the tool's number was 65 points off on average without increment and 93 with it, and the increment seemed to add nothing. But in more than a third of those games the player's rating moved by more than 12 points, so it hadn't settled and said little about how they play, which flattens the curve. In the 2,115 others, the tool is 31 and 41 points off, and the increment adds about 70 points at 1500. Drawing the line at 8 or 20 points gives much the same. So the first figures held.
- **Daily** (1,852 games of December 2026 on Chess.com): 31 points off on average, and 113 too high for a rating of 1800.
- **The shorter clocks on Lichess** have fewer unsettled ratings: 5 to 10% of the new games in bullet and blitz, and 14 to 25% in rapid. Without them, Maia's number moves by less than 50 points, except in 2+1, where it goes up by 70 to 95 for ratings of 800 to 1000. So Maia's columns are made without them, like the tables and graphs of "The clock".

With the first games and these together, Maia's columns have this much more than the level at 1000, 1400, 1800 and 2200: +140, +130, +140 and +140 in classical without increment, +190, +200, +250 and +320 with it, and, with the daily column of now, +100, 0, -90 and -190 in daily. It went down with that column: from a daily rating, Maia's number is the same as before.

Chess.com's games don't say how much they moved a rating, so there we can't tell.

**Does Maia play like people who have days to think?** Nearly. It predicts their moves about as well as in 10+0, except under 800, where it's worse. But it blunders more than they do on Chess.com (see "Does Maia err like them?"). The opening books that daily games allow hardly count here, because the positions are from after move 10.

**Lichess's correspondence has no column,** because only 70 people had both that rating and a settled one in blitz, and half of them were 146 points away or more from what the curve said.

### Puzzles

Measured on 1 January 2027, so that the coach can choose puzzles for somebody from their game rating. People have much more in puzzles than in games, above all at the bottom.

**Lichess.** We asked for the ratings of 30,000 random names from its games of October 2026. 5,252 of them were active, with 30 games or more in blitz, 50 puzzles or more, and a deviation under 90 in both. Half of them made the curve and the other half tested it, 30 times:

| From, to | Half are within | 80% are within | Half, matching ranks |
|---|---|---|---|
| Lichess blitz, puzzle | 139 | 263 | 146 |
| Lichess puzzle, blitz | 157 | 302 | 164 |

- **These columns don't match ranks.** They give the usual puzzle rating of the people with each blitz rating. Puzzles have less to do with blitz than the other speeds do (a correlation of 0.75), so matching ranks goes much too far at both ends: people with 800 to 1000 in blitz usually have 140 more in puzzles than it says, and those with 2200 to 2400, 130 less. With the usual rating, no group of 200 points from 800 up is off by more than about 25.
- **So the way back needs its own column,** `from-lichess-puzzle`: the puzzle rating whose people usually have the blitz of that row. Reading the first one backwards, half of the people would be within 205 points, and those with 1200 to 1400 in puzzles would have 370 more in blitz than it says.
- **Blitz is enough for the other speeds.** Through the table, half of the people are within 128 points from rapid to puzzles (123 with a curve of its own) and within 147 from bullet (150). `margins.csv` has those figures, and the ones of the way back (144 to rapid and 200 to bullet), because adding up the steps gives others. From rapid it leans at both ends: under 1000 people usually have about 90 less in puzzles than it says, and over 2000 about 80 more. From classical, people of 1600 or more usually have 120 more. Both are corrected ("What is corrected"). From bullet, correcting it didn't help.
- **From a low puzzle rating, it gives too much rapid and classical:** usually by 130 to 230 points under 1500. The tool takes it into account ("What is corrected").
- **How many puzzles hardly matters:** asking for 20, 50, 100 or 300 changes the curve by 30 points at most. With 1500 in blitz, people usually have 1720 after 50 to 500 puzzles and 1790 after more than 2,000. Only 37 people had between 10 and 50 and a settled rating, so we can't say much about who hardly does any.

**Chess.com has no column,** because its official API only gives the highest puzzle rating and its date, not the current one or how many puzzles they did. We asked for 100 people of every blitz rating. In the 55 whose highest was from the last 30 days, it had nothing to do with their blitz (a correlation of 0.01): 15 of the 23 with 1600 or more had a highest under 800, probably because they had hardly done any. The website uses an address that does give both, but its `robots.txt` asks programs to stay out of it, so we didn't use it.

### Engine accounts

Lichess lets engines play, with the title BOT and ratings like anybody else's. The names come from its games, so some were among our people, and nobody noticed until a review on 2 January 2027 found ratings of over 3000. We asked again about the 30,000 names of "Puzzles", this time for their title: 193 of the 29,305 active ones are engines. They are few, but not at the top. Among settled ratings of 2600 and up:

| | Engines | People |
|---|---|---|
| bullet | 64 | 134 |
| blitz | 65 | 30 |
| rapid | 58 | 3 |
| classical | 35 | 0 |

- **What was made again without them:** the classical column, with the Maia of its time controls (up to 40 points lower at both ends, and up to 70 in Maia's), and everything in `corrections.csv` and `margins.csv` that is between two ratings of Lichess.
- **What wasn't:** the bullet and rapid columns, which would move by 10 points at most, and the trials of "Is one number enough?" and "Several ratings", where they hardly count.
- `measure.py` now leaves them out.

**On Chess.com the problem is closed accounts,** most of them for cheating. Its official API says which ones are. On 2 January 2027 we asked about 350 of the people who had played our bullet games: under 2400 in their best speed, 9 of 275 were closed, and over that, 9 of 75. Then we asked about all 607 with 2200 or more in some speed: 42 were closed, 39 of them for cheating. They are left out of what is corrected there and of its margins, which hardly changes either (20 points at most, at the very top). The other groups of people weren't checked.

### Is one number enough?

We took 6,158 active Lichess players with at least two ratings in bullet, blitz and rapid (30 games or more in each, and a deviation under 90). Half of them gave the usual rating in one speed for each rating in another, matching ranks, and the other half tested it:

- For the 1,660 with the three ratings, one number explains 93% of the differences between people. The rest is mostly each one's own strengths, about 45 to 75 points.
- Going from bullet to rapid directly or through blitz gives the same within 30 points.

| From, to | Half of the people are within | 80% are within |
|---|---|---|
| blitz, rapid | 73 | 150 |
| rapid, blitz | 82 | 165 |
| bullet, blitz | 98 | 193 |
| blitz, bullet | 114 | 226 |
| bullet, rapid | 122 | 253 |
| rapid, bullet | 152 | 309 |

Below 1200 it's worse. Bullet is the weak spot everywhere: guessing it from blitz is hardly better than using the same number (within 114 instead of 118).

![Bullet and rapid ratings of the people of each blitz rating](each-speed.svg)

At both ends, the line leaves the middle of the band, because it matches ranks (see "Why it's done like this"). Somebody with 800 in blitz more often has a bullet rating above the table's than below it.

**On Chess.com it's less exact,** and at first the table made it worse: each of its columns came only from the same speed on Lichess, so nothing checked that they fit each other. On 1 January 2027 we looked at 623 people with several ratings there (30 games or more in each and a deviation under 90): those active on both sites, those found by their daily games, and the random players of "Why not percentiles". In the rows from 1400 to 2200, they usually had 120 to 150 less bullet than the table said from their blitz. So half of the bullet and rapid columns came from them, and since the next day three quarters in bullet (see "How the signals become the table"). Half of the people made it and the other half tested it, 12 times:

| From, to, on Chess.com | People | Half were within, before | With half by them |
|---|---|---|---|
| blitz, rapid | 490 | 136 | 112 |
| rapid, blitz | 490 | 140 | 102 |
| bullet, blitz | 353 | 113 | 113 |
| blitz, bullet | 353 | 115 | 109 |
| bullet, rapid | 326 | 173 | 162 |
| rapid, bullet | 326 | 185 | 147 |

**Another 522 people** were found the same day with `measure.py speeds`, after the table was made: as many of each rating as we could, half by their blitz and half by their rapid. By matching ranks, both groups give the same rapid and bullet for a blitz rating within about 40 points from 500 to 2300, so the table stayed as it was. Later, the bullet of 317 of them was added to its column, which moved it by about 10 points.

**But both groups have too many strong people,** and agreeing doesn't rule that out. A review found it on 2 January 2027. There are fewer and fewer people going up, so if as many of each rating are picked, somebody of 1500 in blitz who has a high rapid is more likely to be among them than somebody with a low one. So they seemed to have more rapid than people with that blitz do. Two things take it away:

- **Who is picked by the rating that the guess starts from** has no such problem, however many of each there are. 2,216 people who had played our bullet games have another settled rating.
- **For the rest, each person counts by how common their rating is** among 1,000 random players ("Why not percentiles"), over how common it is among the ones that we found.

Seen like this, the table gives too much rapid to people on Chess.com for their blitz or bullet, by 70 to 180 points in most of the ladder. The other pairs lean too, above all from rapid to bullet, which has too little at the bottom and too much at the top ("What is corrected"). Both groups say so, each by itself. The table itself stays: it's also read the other way, and Maia's numbers hang from it. What is missing is added when guessing ("What is corrected").

**It also holds between the sites**, by two tests:

- 137 people are active on both: 22 link to their Chess.com account from their Lichess profile, and the rest have the same long name on both, so a few may be two different people. From Chess.com to Lichess, half are within 84 points of the table in blitz (81 people), 71 in rapid (50) and 88 in bullet (45). The other way it's 129, 107 and 114, because Chess.com's ratings are more spread out. They were used to make it too, so the real figure is a bit worse. This was before bullet was corrected (below).
- For a given person and clock, the Maia rating found from Lichess's games and the one found from Chess.com's should be the same. In blitz and rapid, from 1400 to 2200 they differ by about 100 points at most, and at 1000 by up to 200. In bullet it's about 150 on average since it was corrected (below). The correction with the people of Chess.com made these differences larger: they say that its bullet and its lowest rapid are worth more than the moves do.

**Another 52 people, who surely are the same on both sites, agree with the table** in blitz and rapid. We found them later on 1 January 2027, and hadn't used them yet. They link to their Chess.com account from their Lichess profile, among 30,000 names of its open database taken at random, whatever their rating. From Chess.com to Lichess:

| | People | Half are within | They usually have |
|---|---|---|---|
| blitz | 27 | 54 | -18 |
| rapid | 26 | 70 | -26 |
| bullet | 23 | 83 | +54 |

- **In bullet, the table gave too little Lichess rating at the bottom,** so we looked for more people there.
- **Some of those with the same name are probably somebody else.** In blitz, their ratings on both sites go together much less (a correlation of 0.77) than those of the linked ones (0.98), and by themselves they give a higher Lichess rating at the bottom. But the table made without them is no better for linked people held back: in blitz half are within 62 points instead of 61, and in rapid 74 instead of 63. So they stay.
- **Half for the people and half for the moves stays in blitz and rapid,** also now that each site has its own clocks: no other weight that we tried was clearly better.
- To find more people, look for links: they are certain. Names from Chess.com don't help, because only 23 of 1,500 were active on Lichess, nearly all of them strong.

**Bullet was corrected with 101 more,** found the same day among 60,000 people who had played bullet on Lichess with under 2000. They link their accounts too. With the earlier ones, that makes 46 linked people under 1100 in Chess.com bullet, and they usually had 91 points more on Lichess than the table said (74 to 126, with 95% confidence). So we tried again how much each signal should count. Half of the people made the column and the other half tested it, 20 times, and this is how far half of them were from it:

| From, to | Before: half people, half moves, then half by Chess.com's blitz | Now: only people, then three quarters by Chess.com's blitz |
|---|---|---|
| Chess.com bullet, Lichess bullet | 87 | 72 |
| Lichess bullet, Chess.com bullet | 111 | 89 |
| Chess.com blitz, bullet | 113 | 112 |
| Chess.com bullet, blitz | 117 | 118 |
| Chess.com rapid, bullet | 171 | 173 |
| Chess.com bullet, rapid | 170 | 177 |

- **The column went down by 50 to 80 points.** That also took away most of what it missed from Chess.com's blitz: people with 1000 to 2200 there usually had 80 to 120 less bullet than it said, and now 0 to 45 less.
- **The price** is that the moves and the people disagree more. For the same person in bullet, the Maia rating found from each site's games now differs by about 150 points on average (108 before). It doesn't change Maia's number for a bullet rating, because Maia's columns of 1+0 and 2+1 were made again with it.
- **Nothing else changed.** The new people only count for bullet, and only under 1300 on Chess.com, because that search stopped at 2000 on Lichess.
- **The rows now go down to 200** on Chess.com. About 200 people there are under 400, and without those rows the tool went on in a straight line, which was 89 points too low for the bullet of people under 600 in blitz. Now it's 54.

**The low end of blitz and rapid stays as it was.** A last search, on 2 January 2027, asked about 60,000 people who had played one of them on Lichess with under 1600, and found 51 who link both accounts. With the linked ones from the other two searches, nearly none of whom made these two columns, people usually have this much more or less than the table says (between brackets, with 95% confidence):

| From, to | People | Usual miss |
|---|---|---|
| Chess.com blitz under 900, Lichess blitz | 40 | +5 (-40 to +61) |
| Lichess blitz under 1300, Chess.com blitz | 32 | +34 (-20 to +84) |
| Chess.com rapid under 900, Lichess rapid | 23 | -4 (-51 to +46) |
| Lichess rapid under 1120, Chess.com rapid | 8 | +231 (+44 to +371) |

- **From a low Lichess rapid, Chess.com's comes out too low.** The 6 people that low who did make the table say the same, and with them it's +192 for 14 people (+84 to +329), 12 of whom have more than it says. From 1120 to 1220 it's about 75, which could be chance, and above that nothing shows. The column isn't corrected, because the other way it's right, and one column can't serve both: the tool adds it only in that direction.
- **In blitz something similar may happen** under 950 on Lichess (+150, but only 9 people, and it could be chance).
- **The moves and the people still disagree down there** ("How the signals become the table"). The column is halfway between both, and these people say that it's about the right place.

### Who plays 2+1

On Lichess, the lower rows had a higher Maia in 2+1 than in 3+2 (1340 and 1180 at level 1100), which is hard to believe for the same person. On 2 January 2027 we found most of the reason: **who plays 2+1 is stronger than others with the same bullet rating**, which is one for both 1+0 and 2+1. These are the usual blitz ratings of about 2,400 people who only played 1+0 in our sample, and as many who only played 2+1:

| Lichess bullet | Blitz of who plays 1+0 | Blitz of who plays 2+1 | Blitz in the table |
|---|---|---|---|
| 1000 to 1100 | 1146 | 1216 | 1130 |
| 1100 to 1200 | 1222 | 1327 | 1220 |
| 1200 to 1300 | 1262 | 1391 | 1320 |
| 1500 to 1700 | 1532 | 1686 | 1630 |

So we asked Lichess for the other ratings of who played our games, and judged Maia's number by their moves from each rating. Each game counts by how common its player's rating is, because ours are spread evenly over the ladder. This is how far the right number was from the table's, between brackets with 90% confidence, as in all of this section:

| From Lichess blitz | 1+0 | 2+1 |
|---|---|---|
| 950 to 1200 | -50 (-150 to +85) | -120 (-250 to -20) |
| 1200 to 1600 | +40 (-80 to +150) | -120 (-205 to -30) |
| 1600 to 2130 | +50 (-40 to +120) | -30 (-80 to +30) |

- **The 2+1 column on Lichess is 80 points lower than its games say** up to level 1600, and less and less until 2000. From a bullet rating the games ask for about 40 less, and from blitz for 120, so one column has to go in between. `measure.py table` does it.
- **It helps on other games too:** the first 2+1 games, from before, which hadn't been used for this. With 80 less, Maia predicts the moves better from a blitz rating (344 games) and from a rapid one (90), beyond chance, and probably from a bullet one (546).
- **In the lowest rows 2+1 is still above 3+2,** by 80 at level 1100 and 160 at 900. Few games were found there.
- **Chess.com's 2+1 isn't too high:** see below.

**In bullet, the moves follow a player's blitz more than their bullet rating.** Of two people with the same average of both, the one with 200 more bullet than blitz plays like a Maia 100 points lower in 1+0 (give or take 50), and 115 in 2+1 (70). So we took the table's number from each of their two ratings, and from every mix of both, and looked at which one predicts their moves best (2 January 2027):

| Maia will play | Games | Best share of the other rating | Between |
|---|---|---|---|
| 1+0, from bullet or blitz | 986 | 100% blitz | 80% and 100% |
| 2+1, from bullet or blitz | 853 | 90% blitz | 60% and 100% |
| 1+0, in the first games | 317 | 100% blitz | 70% and 100% |
| 2+1, in the first games | 344 | 90% blitz | 30% and 100% |
| 3+0, 3+2, 5+0 and 5+3, from blitz or bullet | 292 to 711 | 0 to 10% bullet | 0% and 40% |

- **On Lichess, the tool starts from blitz for 1+0 and 2+1** if that rating has settled, also when there is a bullet one. Blitz alone is better than bullet alone by more than chance in the first three rows; in the fourth it's likely. That blitz alone is better than a mix with a bit of bullet isn't shown for 2+1. The result is the same if each column may be a bit too high or low.
- **We think that** a bullet rating depends more on how fast somebody is, which Maia doesn't imitate. We haven't checked it.
- **On Chess.com it's different:** see below.
- **Without blitz, rapid would help too** in 1+0 and 2+1, with a share of half or more, but only some 300 games say so. The tool doesn't use it.

**On Chess.com, it's best halfway between bullet and blitz** (2 January 2027). Our games there didn't say who played them, and its API can't look up one game. So we asked again for the lists of games where we had found them, and for the ratings of who played: 1,562 games of 1+0 and 1,404 of 2+1 are from people with settled bullet and blitz ratings. Each mix of the two numbers was judged as above:

| Maia will play | Games | Best share of blitz | Between |
|---|---|---|---|
| 1+0, from bullet or blitz | 1,562 | 50% | 40% and 70% |
| 2+1, from bullet or blitz | 1,404 | 60% | 20% and 100% |

- **If both have settled, the tool uses the average** in 1+0 and 2+1. It beats bullet alone beyond chance in 1+0, where most of the gain is under a Maia of 1100. In 2+1 it's only just beyond chance if every game counts the same, and not if the commonest ratings count more. Blitz alone is no better than bullet alone in either.
- **It's less sure than on Lichess.** With the people split in two halves, the average was clearly better in one, and in the other it could be chance. The first games couldn't be used, because we didn't save who played them.
- **With a blitz rating of 600 to 1400 the average was too low in 1+0,** by about 80, because the blitz half was. That half is corrected since then (below).
- **Rapid doesn't help:** the best share of it is 0 to 30%, and the gain could be chance.

This is how far the right number was from the table's, starting from each rating alone:

| From Chess.com | 1+0 | 2+1 |
|---|---|---|
| Bullet, at every rating | -20 (-60 to 0) | +20 (-20 to +40) |
| Blitz from 600 to 1400 | +140 (+100 to +180) | +20 (-60 to +80) |
| Rapid under 1400 | +180 (+120 to +240) | +60 (0 to +120) |

So the columns stay, because from bullet they're right, and the tool adds 140 and 180 for 1+0, and 60 from rapid to 2+1, where people's ratings say the same. From blitz it's the whole 140 from 800 to 1200, and less at both sides (60 at 500, and nothing from 1500). From 1400 up there is no clear miss, and under 600 in blitz it isn't clear either (-141 to +120, 154 games).

### How far off it can be

`margins.csv` has the distance that half of the people are within, in round numbers. We measured it on 1 January 2027: half of everybody made a table, the other half was converted with it, and so 24 times. On 2 January, once the corrections were in the number ("What is corrected"), we measured again the ones between the speeds of a site, and those between the sites that had become too wide. Those come from everybody and the finished tool, not from people held back. Each person counts once, with their average error. It includes the people found on both sites after the table was made, in every speed they have. A few people are off by 300 points or more.

**Each direction has its own,** because Chess.com's ratings are more spread out: the same difference between two people is more points there. Before, one figure served both ways, and only 41% of the people were within it from Lichess's rapid and bullet to Chess.com's, where it should be half.

| From, to, between the sites | Lichess to Chess.com | Chess.com to Lichess |
|---|---|---|
| blitz, blitz | 105 | 80 |
| rapid, rapid | 110 | 75 |
| bullet, bullet | 105 | 80 |
| blitz, rapid | 125 | 115 |
| rapid, blitz | 155 | 85 |
| blitz, bullet | 155 | 120 |
| bullet, blitz | 175 | 115 |
| rapid, bullet | 225 | 180 |
| bullet, rapid | 235 | 130 |

Each comes from 63 to 172 people, so it's sure within 20 to 60 points. In 80% of the people it's about twice as much. Many of them were found because they play bullet, so they may have more of it than most.

- **On Chess.com it changes a lot with the rating,** so those six have a figure for each height. They were measured again with everybody, counted as in "Is one number enough?", after correcting: 45% to 65% of the people are inside at nearly every height, where it should be half. From blitz to rapid over 2200 it's fewer, but it rests on few people:

  | From, to, on Chess.com | About 250 | 600 | 1100 | 1700 | 2200 |
  |---|---|---|---|---|---|
  | rapid, blitz | 75 | 90 | 130 | 150 | 140 |
  | rapid, bullet | 100 | 110 | 155 | 190 | 180 |
  | blitz, bullet | 85 | 90 | 135 | 145 | 135 |
  | blitz, rapid | 75 | 120 | 135 | 140 | 110 |
  | bullet, blitz | 85 | 125 | 145 | 145 | 115 |
  | bullet, rapid | 130 | 180 | 215 | 175 | 130 |
- **On Lichess it changes less,** and it gets smaller towards the top, where people's ratings at each speed are closer:

  | From, to, on Lichess | 1000 | 1400 | 1800 | 2200 |
  |---|---|---|---|---|
  | rapid, blitz | 95 | 95 | 80 | 65 |
  | rapid, bullet | 155 | 155 | 170 | 130 |
  | blitz, bullet | 120 | 130 | 120 | 85 |
  | blitz, rapid | 100 | 80 | 70 | 55 |
  | bullet, blitz | 120 | 110 | 95 | 70 |
  | bullet, rapid | 155 | 130 | 105 | 90 |

  Classical has one figure for everybody, from 234 to 561 people for each pair.
- **Where fewer than 14 people were found,** the tool goes through a third rating and adds up both steps as independent errors (the root of the sum of their squares). It's usually too little: between the sites and at another speed, it gave 120 to 165 where the people say 105 to 235.
- **Daily depends on how much somebody plays it** ("Classical and daily"), and the tool says so. Its margins were measured again with the new column, on 2 January 2027, and who was found by their daily games counts as much as the rest in the ones with Chess.com's rapid. The others come only from the rest: 73 to 79 people on Chess.com and 28 to 33 with Lichess, so these are the least sure. They came out smaller than the ones of Chess.com's own speeds (120 from Lichess blitz to daily, and 185 from Chess.com's), which can't be: they are other people. For the 26 who had everything, from daily it was 190 to Lichess blitz and 253 to Chess.com's. So with Lichess the tool uses the one of the same speed on Chess.com if it's larger. From daily to the other speeds, half of the people are only within 300 to 410.
- **Between Lichess's puzzles and Chess.com** there were 16 to 41 people. From puzzles the tool says that it's a rough guess: 48 and 43 people usually had about 200 less blitz and 250 less rapid there than it says. But they came from searches for low ratings on Lichess, and for blitz that seems to be most of it (2 January 2027). Going through their real Lichess blitz, the jump between the sites is right, and what is off is the first one, which rests on 5,252 other people:

  | Found by, to | People | Their Lichess blitz, less the usual for their puzzles | Their Chess.com rating, less the usual for that blitz |
  |---|---|---|---|
  | a low bullet, to blitz | 31 | -12 | -2 |
  | a low bullet, to rapid | 23 | -92 | +21 |
  | a low blitz or rapid, to blitz | 13 | -184 | -66 |
  | a low blitz or rapid, to rapid | 15 | -184 | +31 |

  Without people, going through Lichess blitz proves little, because the table already links puzzles to the rest through it. Through Lichess rapid, it gives 65 to 125 less Chess.com blitz from 1200 to 2000 in puzzles, and the same from 2200. So the blitz number stays, and so does the mark: two reasonable ways differ by that much, and nobody was found without looking for low ratings.

  **The rapid number is corrected,** by up to 220 points less, to what going through Lichess rapid gives. What was missing is the correction from puzzles to Lichess rapid, which comes from 3,044 other people and wasn't passed on to Chess.com's. The 43 people agree: half are within 198 points instead of 287, and it's also closer in each half of them. They still have about 115 less than it says.

**Maia's number** is usually within 50 to 100 points, by the margins of the fits above, for the average person with a rating in the speed that Maia will play. We can't measure it for each person, because nobody has enough games here to fit a Maia to them alone. When the rating is from another speed, people differ more, and that can be measured: how far the number is from the one that their own rating in that speed gives. That is what `margins.csv` has. The tool adds to it the 75 that the average person is off by, as independent errors, also when it goes from a Maia to a rating at another speed. For that it first takes the rating that the Maia plays like, and goes on as from that rating. From Lichess blitz to 1+0 and 2+1 it has no margin of that kind, because their bullet rating isn't surer there ("Who plays 2+1"). Half of them are within 80 to 90 points between blitz and the other two on Lichess and 75 to 110 on Chess.com, within 110 or 115 from rapid to bullet, and within 130 and 165 from bullet to rapid. For the classical time controls it's 95 from rapid, 125 from blitz, 140 from puzzles and 185 from bullet. It's less than between the ratings themselves in bullet, because Maia's number changes less there, and more in classical.

**Every pair of one site has this figure, and it's needed to choose.** Until the fourth review (2 January 2027) the ones to classical and to daily lacked it, except from rapid, and the tool took the distance between the ratings instead. So a settled blitz rating (80) seemed surer than a rapid one (90) for 30+0. From Lichess to daily they come from 28 to 33 people, so they are never less than from the same speed on Chess.com, which has the rating.

**Guesses at another speed go too far at both ends,** because matching ranks keeps the spread of the ratings, and the same person is seldom as extreme at every speed. By the finished table, before correcting anything, people on Lichess usually have this much more or less than it says (without engine accounts). Chess.com is in the next section:

| From, to | Lichess, rows under 1000 | 1000 to 2200 | 2200 and up |
|---|---|---|---|
| blitz, rapid | +34 | -6 | -16 |
| rapid, blitz | +76 | +4 | -53 |
| bullet, blitz | +141 | +13 | -27 |
| blitz, bullet | +103 | -8 | -49 |
| bullet, rapid | +158 | -9 | -52 |
| rapid, bullet | +229 | +10 | -103 |

To repeat this on Chess.com, count also the people whose other rating is under 400: without them, everybody at the bottom seemed to have more than the table says.

### What is corrected

Since 2 January 2027 the tool adds to its number what people with that rating usually have more (`corrections.csv`). Before, it only said which way the number missed and by about how much, which left the reader with two numbers, and the warning got lost when two ratings were combined.

**How each one was made,** except within Chess.com and the last three rows with puzzles: for every pair of ratings, and each end, a straight line from nothing in the middle to its whole amount. Half of the people chose where it starts, where it ends and how much, and the other half judged it, 20 times. It stays if there are 30 people or more at that end, if they usually miss by 30 or more beyond chance (90%), and if the people held back don't come out worse by more than 2%. Between the sites it takes three quarters of what came out, and they must come out 5 points better, because there are few people. Everybody counts once, and engine accounts don't. This is how far half of the people held back are, over the whole stretch where something is added. Between puzzles and Lichess's rapid, classical and bullet it goes along the whole ladder too, chosen by half of the people and judged by the other half:

| From, to | At | Nothing added | Corrected |
|---|---|---|---|
| Lichess bullet, blitz | the bottom | 120 | 115 |
| Lichess bullet, rapid | the bottom, the top | 163, 103 | 148, 103 |
| Lichess bullet, classical | the bottom, the top | 156, 104 | 132, 102 |
| Lichess blitz, bullet | the bottom, the top | 116, 103 | 114, 100 |
| Lichess blitz, rapid | the bottom | 101 | 94 |
| Lichess blitz, classical | the bottom, the top | 109, 79 | 101, 75 |
| Lichess rapid, bullet | the bottom, the top | 165, 142 | 158, 135 |
| Lichess rapid, blitz | the bottom, the top | 110, 71 | 99, 68 |
| Lichess classical, bullet | the bottom, the top | 235, 150 | 220, 128 |
| Lichess classical, blitz | the top | 109 | 102 |
| Lichess puzzle, blitz | the bottom | 185 | 179 |
| Lichess puzzle, rapid | the bottom | 151 | 133 |
| Lichess puzzle, classical | the bottom, the top | 116, 104 | 109, 88 |
| Lichess rapid, puzzle | everywhere | 127 | 122 |
| Lichess classical, puzzle | everywhere | 145 | 124 |
| Lichess puzzle, bullet | everywhere, 40 more | 204 | 201 |
| Chess.com bullet, Lichess bullet | the top | 89 | 58 |
| Chess.com blitz, Lichess bullet | the bottom, the top | 150, 121 | 126, 66 |
| Chess.com rapid, Lichess bullet | the bottom, the top | 240, 168 | 182, 153 |
| Chess.com rapid, Lichess blitz | the top | 84 | 70 |
| Lichess rapid, Chess.com blitz | the bottom | 163 | 114 |

Trying this many, the rule would keep about 4 of 40 by chance alone: 1 or 2 within Lichess and 1 or 2 between the sites.

**Within Chess.com it goes along the whole ladder,** because the table is off there in the middle too ("Is one number enough?"). "Usually" is how much more or less people have than the table says, near each rating and with each person counted as explained there. The tool adds the smaller of what two groups say by themselves, the 2,216 found by their bullet and the 802 others, and nothing where they disagree on which way. It can be a bit more than "usually", because the two are worked out apart. There are three exceptions:

- **From bullet to rapid at 1700 and 2000,** they disagree between levels where they agree: there it's half of what everybody says.
- **From bullet to blitz from 2300 up,** it's what the people found by their bullet say, who were picked by the rating that the guess starts from: -44 (-79 to -24, 145 people) up to 2500, and -112 above (-241 to -62, 50 people).
- **From rapid to blitz between 1400 and 2000,** it takes off 40 more than that. The people picked by their rapid (265 of the ones of `speeds`) usually had 70 to 130 less than it said from 1200 to 2100, the ones found by their bullet had about what it said, and the random ones are too few to tell. So it's between both, which makes the number lean less, but brings hardly anybody closer.

This is the result:

| From, to, on Chess.com | | 300 | 500 | 800 | 1100 | 1400 | 1700 | 2000 | 2300 | 2500 |
|---|---|---|---|---|---|---|---|---|---|---|
| bullet, blitz | usually | -30 | -50 | -60 | -60 | -40 | -20 | 0 | -10 | -60 |
| | added | -30 | -40 | -50 | -60 | -40 | 0 | 0 | -40 | -90 |
| bullet, rapid | usually | -140 | -150 | -170 | -180 | -150 | -80 | -70 | -120 | -130 |
| | added | -120 | -130 | -160 | -170 | -140 | -40 | -40 | -80 | -110 |
| blitz, bullet | usually | +100 | +50 | 0 | -30 | -70 | -120 | -100 | -50 | -20 |
| | added | +50 | +40 | 0 | -10 | -50 | -110 | -110 | -80 | -20 |
| blitz, rapid | usually | -70 | -80 | -90 | -100 | -110 | -80 | -60 | -80 | -120 |
| | added | -70 | -80 | -80 | -80 | -80 | -60 | -30 | -50 | -90 |
| rapid, bullet | usually | +210 | +180 | +100 | +10 | -50 | -100 | -150 | -180 | -200 |
| | added | +140 | +130 | +100 | +10 | -40 | -90 | -120 | -150 | -160 |
| rapid, blitz | usually | +100 | +80 | +50 | +10 | -30 | -50 | -40 | -50 | -130 |
| | added | +70 | +60 | +30 | 0 | -50 | -70 | -70 | -50 | -70 |

Against the corrections from before, which were only at both ends and came from people picked evenly, the usual miss at each level went down in both groups and in every pair: on average from 65 points to 30 among who was found by their bullet, and from 62 to 36 among the rest. How far half of the people are changed less (from 125 points to 122 from bullet to blitz, and from 195 to 185 to rapid), because most of that is that people differ.

- **It matters for who is far from the middle.** From Lichess rapid of 600 to 1000 to bullet, half are within 148 points instead of 235, and from 1300 to 1900 nothing changes. In some pairs hardly anybody comes out closer, but the number stops leaning to one side.
- **Some were decided by hand,** because the rule needs more people than we have there, or because of how they were found:
  - **From Chess.com rapid to Lichess bullet** in the middle it's less than the rule says, because who wasn't found by their bullet said less.
  - **From a low Lichess rapid to Chess.com's** it stays (+200 at 800) although this time the people held back came out only 4 points better: 12 of 14 have more than the table says ("Is one number enough?").
  - **From a low Lichess blitz to Chess.com's blitz and rapid** it adds 80, and people there usually have that or more, but they are few.
  - **From a high Chess.com bullet to Lichess blitz** it takes off up to 90: people of 1500 to 1800 usually have 90 less (34 to 120), but the people held back came out no better.
  - **From Chess.com bullet to Lichess rapid** it takes off 60 from 1000 to 1800. The people usually had 76 less at 800 to 1200 (23) and 154 less at 1200 to 1600 (26), and each half of them says so. Under 700 there is none: the few people there don't agree.
  - **Two that the rule keeps were left out,** because they could be chance: from a high Lichess bullet to Chess.com's, and from a high Lichess blitz to Chess.com's rapid.
  - **None**  from Lichess rapid to Chess.com bullet, where it could be how they were found.
- **ChessGoals doesn't agree with some of them.** From Chess.com blitz to a low Lichess bullet, we now give up to 100 more than it does. Before, we gave 20 to 90 less. Each of our three groups of people with a low blitz there says the same (+127 to +152). And from a Chess.com blitz under 1000 we give 80 to 180 less rapid there, and from any of them 60 to 130 less bullet. Before correcting the middle, bullet was within 30 points of it from 900 up. Our two groups of people say less, each by itself, and we don't know which is right.
- **From a low Lichess bullet** it's probably too much for who only plays 1+0: they usually have 80 less blitz and 140 less rapid than it says. Random people with that rating support it as it is.
- **Daily has none,** because it depends on how much they play it.
- **In blitz from both bullet and rapid, half of each.** Each correction is for somebody who is only known by that rating, and who is low in both is low for sure. With half, 1,168 people of Lichess were 81.5 points off on average and with the whole 82.6, and the ones at the top usually 10 too low instead of 28. On Chess.com (1,702 people), half of them were within 78 points with none of it, 76 with half and 77 with all.

**Maia's number** from another speed is the one of the corrected rating in the speed that it will play. The people agree: from a low Lichess bullet, the number that their own blitz and rapid give was 80 to 190 higher, and from a low Chess.com bullet, 110 to 155 lower for rapid. **In bullet it goes by the moves instead** ("Who plays 2+1"), because people's moves don't follow their bullet rating so closely:

| From a rating in | Maia will play | Correction |
|---|---|---|
| Lichess blitz | 1+0, 2+1 | none: at the bottom the right number was 70 lower in 1+0 (-400 to +90, 67 games) |
| Lichess rapid, low | 1+0, 2+1 | none: 140 lower (-400 to +95, 33 games), when their ratings say 150 to 180 higher |
| Lichess rapid, from 2000 | 2+1 | down to -100 at 2400, by the moves, which don't say it of 1+0 |
| Lichess classical | 1+0, 2+1 | none: we have no moves of people with a classical rating in bullet |
| Chess.com blitz, 800 to 1200 | 1+0 | +140, and less at each side |
| Chess.com rapid, under 1800 | 1+0, 2+1 | +180 and +60 up to 1300, and less above |

**A curve made only for guessing** was tried first (the median of the people with that rating; half of the people made it and the other half tested it, 60 times). It was hardly better than the table: from blitz to bullet, half were within 113 points instead of 114, and within 1 to 7 of the table's figure in the other five. Correcting leaves what was right as it was and changes what was wrong.

### Several ratings, and how settled they are

Somebody may have several ratings, and not all of them settled. We tested what to do with them on the active Lichess people of the 30,000 names asked for their puzzles, with each rating's games and its deviation (`rd`), which is how unsure the site is of it: low with many recent games, high with few or old ones.

**The deviation and the number of games say how much less a rating is worth.** Half of the people are within this, from their blitz rating to a settled rapid one:

| Deviation of the blitz rating | Under 30 games | 30 to 100 | 100 to 300 | 300 to 1,000 | Over 1,000 |
|---|---|---|---|---|---|
| 65 to 80 | | 108 | 89 | 86 | 79 |
| 80 to 110 | 118 | 114 | 102 | 77 | 80 |
| 110 to 150 | 153 | 133 | 124 | 91 | 111 |
| 150 to 220 | 172 | 125 | 132 | 105 | 107 |

So somebody who played a lot long ago is worth more than the deviation says, and a new player less. The tool adds both to the margin, as independent errors: 0.8 times what the deviation has above 50 (the usual one of a settled rating, which the margins already include), divided by 1.48 to go from a deviation to where half are; and 500 divided by the square root of the games plus 5. Half of the people chose those three numbers, for the six pairs of bullet, blitz and rapid together, and this is how many of the other half are inside the margin, where it should be 50%:

| | The margin alone | With the deviation | With both |
|---|---|---|---|
| Everybody | 40% | 48% | 50% |
| Deviation under 80, under 100 games | 45% | 47% | 53% |
| Deviation under 80, over 1,000 games | 50% | 51% | 51% |
| 80 to 150, under 100 games | 37% | 43% | 49% |
| 80 to 150, over 1,000 games | 47% | 53% | 51% |
| 150 and up, under 30 games | 22% | 41% | 47% |
| 150 and up, over 1,000 games | 41% | 60% | 55% |

If the games aren't known, it only adds the deviation, whole. What isn't corrected is that an unsettled rating is usually low for that person, often by 50 to 100 points and by more with very few games.

**Each answer starts from the rating with the smallest margin,** not from an average of all. The exception is Maia's number for 1+0 and 2+1, which starts from Lichess blitz and not from its bullet, and on Chess.com from the average of both ("Who plays 2+1"). For a classical time control on Lichess it starts from classical if that has settled, and if not, from the surer one of classical and rapid. Averaging the two others only helped for blitz, which is between them. Half of the people were within (from both, 69 points on Lichess, where independent errors would give 65: that is the 1.06 of the tool):

| | People | From the nearest one | From both |
|---|---|---|---|
| Lichess blitz | 3,222 | 88 | 69 |
| Lichess bullet | 3,222 | 117 | 129 |
| Lichess rapid | 3,222 | 76 | 82 |
| Chess.com blitz | 590 | 115 | 89 |
| Chess.com bullet | 590 | 110 | 111 |
| Chess.com rapid | 590 | 121 | 128 |

Even with the best weights, bullet was no closer (116) and neither was rapid (77). Between the sites, adding the other speeds made no clear difference (80 to 161 people).

**What counts as settled:** a deviation under 90 and 30 games or more (50 puzzles), as in everything measured here. If a rating hasn't, its own unsureness is the same sum as above, also for its own speed. So a blitz rating after 12 games gives way to a settled rapid one, and the tool says that it was left out.

**One that hasn't settled is averaged with what the others say,** in its own speed, if it counts for 40% or more of the average by how sure each is. Until the fourth review the surer of the two was taken whole, so one more game could move Maia's number by 360 points. We tried it on people of Lichess with an unsettled rating and two settled ones, 12,996 times: one settled rating and the unsettled one say how strong they are in that speed, and the third judges it. Half were within:

| The unsettled one counts for | Cases | Itself | The other | The surer one | Both |
|---|---|---|---|---|---|
| over 60% | 5,155 | 118 | 107 | 118 | 103 |
| 40% to 60% | 3,874 | 155 | 112 | 128 | 115 |
| 10% to 40% | 3,863 | 200 | 111 | 111 | 119 |

Puzzles and daily aren't averaged like this, because they say too little. A jump remains where the rating settles, of about half of what the two differ by with few games, and much less if only the deviation is high.

**The finished tool,** guessing a settled rating from all the others of the same person, 8,172 times and without engine accounts: in bullet, blitz, rapid and classical, 49%, 53%, 54% and 57% are inside the range that it prints. Starting from the nearest speed without looking at how settled it is, it would be 47%, 37%, 45% and 50%. The guesses themselves are only closer in blitz, where half are within 85 points instead of 119, thanks to averaging (also with a rating that hasn't settled, which counts for less): for the rest, what improves is knowing how sure each one is.

**On Chess.com it had only been assumed** to work the same, until 2 January 2027. The people who played our bullet games have their real deviations and games. Guessing each settled rating from their others, 45% (bullet), 50% (blitz) and 54% (rapid) are inside the range. If the one used has a deviation of 90 to 150, it's 36%, 41% and 60%. It's only a first look, because they were picked by their bullet: as many of each rating, so their bullet is above what their other ratings say.

**Not tested:** Maia's number when both sites have a settled rating in the speed that it will play: nothing says which one is right, so the tool shows both, and each counts by how settled it is: halfway if both are as settled, and closer to the surer one if not.

### How the signals become the table

1. **Lichess blitz gives Maia's number**, by the curve above: level 1580 is somebody with 1500 there.
2. **Lichess bullet and rapid** are the usual ratings of the people with that blitz rating, matching ranks.
3. **Each Chess.com speed comes from the same speed on Lichess**, half by each of two signals in blitz and rapid, and only by the second one in bullet. One is the moves: which Lichess rating fits the same Maia with the same clock, the average of 1+0 and 2+1 in bullet; 3+0, 3+2 and 5+0 in blitz; and 10+0, 10+5 and 15+10 in rapid. The other is the people active on both sites, matching ranks. The clock has to be the same because bullet on Lichess is mostly 1+0, and Chess.com has much more 2+1: with all of them together, the same bullet rating seemed to be worth far more on Chess.com. Below about 1900 the people always give the higher Lichess rating: in blitz by only 10 to 55 points from 1100 up, 80 at 900 and 155 at 500; in rapid by 95 to 140 from 1100 up, 170 at 900 and 235 at 500; in bullet by 160 at 1500, 275 at 900 and 375 at 500. In bullet it isn't chance: with the new games, the moves alone are sure within about 50 points from 500 to 1900 (before, 80 to 300), and the two signals are still that far apart. The people found later, whose accounts are surely the same, agree with the people and not with the moves, so bullet goes only by them ("Is one number enough?"). In blitz and rapid we don't know which one is right there, so the table is weakest at the bottom.

   ![From Chess.com to Lichess, by each signal and in the table](each-site.svg)

   At first, rapid only had 10+0. Adding 10+5 and 15+10 brought the two signals closer at the bottom (from 360 points apart to 220, at 500), and the people on both sites closer to the table (half within 73 points instead of 85).
4. **Chess.com bullet and rapid** are then moved to the usual ratings of the people with that Chess.com blitz, matching ranks: halfway in rapid, and three quarters of the way in bullet. At first it was half for both. Going all the way fits those people a bit better (half within 94 points from rapid to blitz instead of 102), but then the Maia rating found from the moves of each site differs more for the same person and clock: by 135 points on average in bullet, against 114 halfway and 93 before, and by 97, 82 and 69 in rapid. We tried again with the new 522 people (half of everybody made the curves and the other half tested them, 30 times), and halfway is still where most of the gain is: from blitz to bullet, half are within 121 points without them, 111 halfway and 107 all the way, and from rapid to blitz, 156, 123 and 106. All this was before the new games of every clock, which then moved Chess.com's blitz down by 10 to 30 points in most rows, its bullet by 20 at most up to the row of Maia 2000 and by up to 70 above, and its other columns by 10 or 20.
5. **Lichess classical and Chess.com daily** are the usual ratings of the people with that rapid rating on the same site. In daily, half by who was found by their daily games and half by the rest.
6. **Lichess puzzles** are the usual puzzle rating of the people with that blitz rating, without matching ranks, and `from-lichess-puzzle` is the way back.
7. **The Maia of each time control** (the columns with `maia-`) is the one that fits the person's rating in that speed on that site, by the curves of "The clock", except 2+1 on Lichess, which is lower ("Who plays 2+1").

The rows go by 100 because the curves are smooth and it saves working out what is in between, not because they are that exact.

### Why it's done like this

- **Blitz is the reference** (the level is Maia's number for Lichess blitz) because Maia learned only from blitz. That's also where its number and the Lichess rating are closest.
- **Fitting the moves, not counting mistakes,** to choose Maia's number. Every move says something about who plays like whom, and mistakes are few. Counting them then serves as a separate check ("Does Maia err like them?").
- **Only positions after move 10,** because before that many people play from memory. Maia's authors do the same in their tests.
- **Matching ranks,** the best quarter with the best quarter, instead of the average rapid of the people with some blitz. Averages pull towards the middle, so going there and back wouldn't give the same rating, and one table has to be read both ways. Puzzles are the exception ("Puzzles").
- **Half and half for the two signals between the sites,** except in bullet, because each has a bias that we can't measure. The moves depend on Maia being right about both sites, and the people found on both are few and may not be typical. Nothing says which one to trust more.
- **Groups 200 points wide,** because narrower ones gave the same ("Which Maia rating plays like the people of each rating").
- **A column of Maia for each time control and site,** not a figure to add nor a formula ("The idea"), and not one for both sites ("The clock").

### Why not percentiles

Another way to convert would be to pair the ratings with the same percentile: the best 10% of one place with the best 10% of the other. It only works if both places have the same kind of people. We tried it twice on 30 December 2026, and it didn't work either time.

**Between Lichess and Chess.com.** Lichess [publishes how many players have each rating](https://lichess.org/stat/rating/distribution/blitz), among those who played that week. Chess.com only shows each player's percentile on their own page, so we asked for the ratings of 1,000 random players from its public lists of 18 countries, and also counted those who had played that week: 231 in bullet, 385 in blitz and 651 in rapid.

(The figures of the table are from before its last change, which moved them by 10 points at most.)

| Chess.com blitz | Percentile there | Same percentile on Lichess | The table | Percentile of that on Lichess |
|---|---|---|---|---|
| 490 | 57% | 1510 | 1040 | 17% |
| 750 | 82% | 1820 | 1230 | 33% |
| 1010 | 91% | 2000 | 1420 | 49% |
| 1300 | 96% | 2150 | 1620 | 66% |

The same percentile gives a Lichess rating about 450 to 600 points above the table's in blitz, 640 to 800 in bullet (before its correction, which takes off about 80), and 240 to 380 in rapid. For the people who play on both sites, it was usually 470 too high in blitz, 690 in bullet and 330 in rapid, and the table was within 20 of the usual one in all three. They helped to make the table, but that can't explain so much. Chess.com simply has many more beginners: its middle blitz player of the week has about 440, which is near the bottom 15% on Lichess.

How far off it is also changes with the rating, so it can't be corrected by taking away a fixed number, nor settle what is right below 700 on Chess.com. The sample has its own limits: the lists of the United States and India came back empty, and each country counts the same. But the middle rapid rating of nearly every country was between 325 and 575, too close to change the result, and the average of the sample in rapid (598) is near the 614 that [a player read on the site](https://www.chess.com/forum/view/general/comparing-percentile-ratings-between-sites) in November 2025.

**Between the speeds of Lichess,** where it can be checked against the ratings of the same people. From somebody's blitz rating, the same percentile gives a bullet rating about 100 points too high, and a rapid rating about 220 too low. A 1420 in blitz is in the middle (49%), and so is a 1340 in rapid, but the people with 1420 in blitz usually have 1590. The people who play each speed in a week aren't the same crowd.

In bullet, that difference stays between 94 and 115 points in the rows from Maia 800 to 2200, so there the table and the percentiles bend alike.

### Maia's three networks

The table was made with 5m: it's the default, so it's what most people have, and the quickest for so many positions. Do 23m and 79m need other numbers? With the same 5,730 positions, from both sites and every speed, each one's fit against 5m's:

| Where 5m fits | 800 | 1200 | 1600 | 2000 | 2400 |
|---|---|---|---|---|---|
| 23m | 0 (±35) | +10 (±30) | +20 (±30) | +40 (±35) | +60 (±95) |
| 79m | 0 (±50) | +10 (±35) | +25 (±35) | +55 (±35) | +100 (±105) |

So the same number does for all of them, except perhaps at the top. The larger ones guess the move played a little more often.

### Does Maia err like them?

With the table's numbers, the clock included, yes. In 1,500 positions from different games (809 from Lichess and 691 from Chess.com), Stockfish (100,000 nodes) judged the move played and Maia's:

| | Loses 15 points of win% or more | Loses on average |
|---|---|---|
| The people | 10.5% | 5.4 points |
| Maia, a move at random by its chances | 11.3% | 5.4 |
| Maia, its likeliest move | 5.9% | 3.2 |

The difference between the first two is between -1.1 and +2.5 (95%), and none is clear by site, by clock or by level. These positions had also been used for the clock's figures, which could help Maia a little. The likeliest move is far better than the people it copies.

Giving Maia the Chess.com rating as it is was worse, above all at the bottom: where the table says less than 1500 (213 positions), it lost 7.9 points on average, against 5.9 for the people and 6.2 for Maia with the table's number.

**In longer games, also yes, except in daily ones.** The same check, with 250 positions of each long time control and 300 of each kind with days for each move. Here, Maia had the number that fits those very games best:

| | People blunder | Maia, at random | Maia, its likeliest |
|---|---|---|---|
| 10+5 and 15+10 on Chess.com, classical on Lichess (1,000) | 8.8% | 9.8% | 6.1% |
| Correspondence on Lichess (300) | 9.3% | 10.3% | 7.0% |
| Daily on Chess.com (300) | 6.0% | 10.0% | 6.3% |

Only in daily is the difference clear (1 to 7.5 points more for Maia). There, its likeliest move also loses about the same on average as the people's (3.2 points against 3.3).

An earlier trial, with 1,629 positions of one player's opponents, says the same, and also compared Stockfish limited to their rating. It blundered less than they did (13.4% against 16.6%), and differently: in 17% of the positions it chose a move that Maia gave less than 1%, which people do about 3.5% of the time. There, a Chess.com rating given to Maia as it is made it blunder far more, in 25.9%: most of those opponents were under 800, where the two scales are furthest apart.

## What others have published

- [ChessGoals](https://chessgoals.com/rating-comparison/) (July 2026): the same people's ratings on both sites and in several speeds, almost 20,000 players in all. We only compare ours with its tables, and don't use them to make ours: once mixed in, they could no longer serve as an independent check. They aren't copied here either, because they have no license.
  - **It's one more signal, not the truth.** Its people aren't a random sample either, and we don't know how it makes its curves. Where it agrees with ours, both are more believable. Where it doesn't, that doesn't say which is wrong, so don't move our numbers to match it: look for more people or games.
  - `chessgoals.csv` has the differences, ours less theirs, for the person with each Chess.com blitz rating. `compare.py` makes it, and compares from other ratings too. Most are within 40 points, less than what people differ from each other. The two disagree most on Chess.com's rapid: ours is 120 to 180 lower than theirs under 800 in blitz, and 80 higher from 1900 up. In bullet there, ours is 60 to 130 lower. In Lichess's bullet, ours is 60 to 100 higher from 700 to 1300 ("What is corrected").
- [lucb3](https://lichess.org/@/lucb3/blog/converting-chesscom-to-lichess-ratings-a-new-data-driven-method/Ww3v70WB) (April 2025): 75,000 games at 10+0, matched by how accurate the moves are. In rapid it agrees with the comparison through Maia within about 60 points from 500 to 2300.
- Maia-3: [its code](https://github.com/CSSLab/maia3), and [its paper](https://arxiv.org/abs/2605.19091).

## Making it again

It's worth doing if a site changes how it rates, if a new Maia comes out, or if the table stops matching the people it's used for. The steps, in order. The ones without a name of a script here are in `.cache/ratings/2027-01-01/`, on the computer where it was made, and its `README.md` has the commands:

1. **Games:** `measure.py games`, for both sites, and with `--by clock` and `--by long`. Each Lichess file then goes through a script that takes out the players whose rating hadn't settled.
2. **Maia's answers** to those positions: `eval_many.py`.
3. **People:** `measure.py people` and `speeds`. The ones who link both accounts came from searches of their own, and Chess.com's bullet depends on them. So do the people of the classical, daily and puzzle columns.
4. **`ratings.csv`:** `measure.py table`. Then `graphs.py`, which also needs the answers to the first games of Chess.com (`cc-maia.jsonl`), and `compare.py --save`.
5. **`corrections.csv`**, in this order: within Lichess, between the sites, within Chess.com, and what the last review changed. Each needs the table of the step before.
6. **`margins.csv`**, last, because it depends on the rest. The scripts print the figures, and **nothing writes them in the file**: that is by hand, in round numbers.

**What was set by hand,** to look at again with new numbers:

- In `measure.py`: the 80 points of 2+1 on Lichess, and how much the people count in each column of Chess.com (`BY_BLITZ`, and half and half between the sites).
- In `corrections.csv`: everything between the sites, which starts from what the rule gives but isn't the same, and the exceptions of "What is corrected".
- In `convert_rating.py`: the constants at the top. "Several ratings" says where the ones about unsettled ratings come from.

`measure.py` was tidied from the scripts that made these measurements. Its `--by long` made the check of 1 January 2027, and those games are in the table too, but the first classical and daily games came from other scripts. Nobody has run it from start to finish. Allow most of a day: each search stops after 20 to 60 minutes, and Chess.com refuses to go on if asked too much, so leave it time in between. `games`, `people` and `speeds` save each answer, and the same command goes on from there, which also serves to add more. Lichess publishes each month's games some days after it ends. The check with Stockfish isn't in the script either: it was `eval_many.py --played` on the moves of both.

## Known limits

- Bullet mixes 1+0 and 2+1, which are very different, and each site has its own mix. Somebody who only plays one of them may not fit.
- 5+3 was only measured on Lichess, so for a Chess.com rating it's less sure. The same goes for the classical clocks, and for daily with a Lichess rating.
- Few people were found on both sites at the bottom, above all in rapid: 10 linked ones under 700 on Chess.com. To find more, ask only about who plays that speed on Lichess at those ratings: 60,000 names took an hour and a half and gave 38 linked people under 1100 in Chess.com bullet, and another 60,000 gave 17 under 900 in blitz and 11 in rapid. 30,000 taken at random had given 5 in bullet.
- In bullet, the people found on Chess.com and the ones who link both accounts don't quite agree: these have more Lichess bullet for their Chess.com blitz. The column is between both.
- People who play on both sites, or at several speeds, may not be like the rest.
- Ratings that hadn't settled are left out of Lichess's games by time control ("Classical and daily"), but not of the first ones, which made the curve of its blitz, nor of Chess.com's, where they can't be seen.
- In the lowest rows, 2+1 on Lichess still has a higher Maia than 3+2, and who only plays 2+1 or 1+0 doesn't quite fit their bullet rating ("Who plays 2+1"). The same may happen in other speeds, which also mix time controls.
- At the top of Lichess there are few people once the engine accounts are out: 3 with a settled rapid of 2600 or more, and none in classical. So from about 2400 up it goes on in a straight line.
- It's weakest at both ends, above all under 700 on Chess.com and in bullet. Daily varies the most from person to person.
- Puzzle ratings are only Lichess's, and only of people who have done 50 or more.
- To guess a rating that somebody doesn't have, the table exaggerates at both ends, and on Chess.com it's also off in the middle. `corrections.csv` takes away most of it, but between the sites it comes from 30 to 90 people for each end.
- Between speeds on Chess.com, rapid is further off than on Lichess. Its rapid and bullet columns were made in part with people picked evenly, who have too much of both ("Is one number enough?"). The tool makes up for it when guessing one rating from another, but the rows themselves don't.
- Nothing was measured in FIDE or other federations, in variants, or in games below 400.
- Few games were found from daily players over 2200, and from classical ones under 800 or over 2400. With an increment, the margin in classical is still 110 points or more in most of the ladder, and about 250 at 2100.
- In daily, who plays a lot of it and who doesn't are very different, and the column is between both, so it's off for each: too low for the first and too high for the second, above all over 1500 in rapid.
- UltraBullet is left out because Chess.com has no rating to match it.
- A Maia rating under 600 or over 2600 can't be used, so the curves there are only a guess.
