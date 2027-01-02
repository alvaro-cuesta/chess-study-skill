# How the table of ratings was made

You don't need this file to convert a rating: `convert_rating.py` does it, and its `--help` says how far to trust it. This is for whoever wants to check the table, correct it or make it again. Measured between 30 December 2026 and 2 January 2027. A longer version, with the figures of every step and of what was replaced, is this same file in commit `3354a53`.

The table is our own approximation, not an official conversion: neither Lichess, Chess.com nor the authors of Maia publish one. Both sites' ratings drift (ChessGoals saw Lichess blitz move by about 30 points against Chess.com's in a year), so it will need new measurements from time to time.

## The files

The tool reads its numbers from three, so correct them there:

- **`ratings.csv`: the table.** Each row is one person, with the rating they would usually have in each place. Empty means under 200, where few people were found.
  - `level` only names the row: it's Maia-3's number for all of Lichess's blitz together, so **it isn't the number to give Maia**.
  - The columns that start with `maia-` are: the Maia that plays like that person at each time control of each site (`maia-lichess-3+2`). They are empty where fewer than 50 games were found near their rating or beyond it, and for numbers that Maia doesn't have (under 600 or over 2600).
  - `from-lichess-puzzle` and `from-chesscom-daily` are only for starting from those ratings.
- **`margins.csv`: how far off it can be.** Half of the people are within `within` points going from one rating to another. `maia` is the same for Maia's number, when it will play in the second one's speed. Where it changes with the rating there are more rows, each with its rating (`at`), and a straight line between them. The one without `at` is for everybody.
- **`corrections.csv`: what the tool adds.** How much more or less people usually have than the table says (`more`) near each rating (`at`), in a straight line between two of them and the same beyond the last.

`chessgoals.csv` isn't for the tool: it compares the table with another one ("What others have published").

The tool uses Maia's columns of the site that the rating comes from. What was only measured on the other one (5+3 and the classical time controls on Chess.com, daily on Lichess) it moves by what the sites differ at the other time controls of that speed, and says that it's a rough guess. A time control that isn't there goes between two that are, or as the nearest.

## What it's for

1. **Giving Maia-3 the right rating** to play like a given person, from their rating, their site and the time control. This is the main goal: with a Chess.com rating as it is, Maia plays too weakly.
2. **Going between Lichess and Chess.com**, whose ratings are spread differently.
3. **Guessing a rating that somebody doesn't have**, such as their blitz from their rapid. It's always a guess: some people are simply better at one speed.

## The idea

**One table, with Maia as the common scale of skill** (the user's idea). Each row is one person, named by their level on that scale, so any rating finds the row and the row has all the rest. Maia has a single scale from 600 to 2600, learned only from Lichess blitz, and no time controls, so the same person is a different Maia at each one.

**A row is a person, not "plays as well as this Maia".** People play worse in bullet, so somebody with 1500 in Lichess blitz would share a row with a bullet player of about 1770, when people with 1500 in blitz usually have about 1440 in bullet. With 3,000 people for each case, half of them were within 114 points from blitz to bullet by rows that are a person, and within 474 by rows that play equally well.

**Ratings have a column for each speed, and Maia one for each time control.** Each site gives a person one rating for all their blitz, 3+0 or 5+0, so there is no "3+2 rating" to look up. What does change is how well they play. The price is that somebody who only plays one time control may not fit, above all in bullet.

**Several signals, because each one has its own bias:** the moves people play, compared through Maia, and the ratings of the same people in several speeds and on both sites. What others have published only served to check the result.

## How the signals become the table

1. **Lichess blitz gives the level,** by the curve of "Which Maia rating plays like the people of each rating": level 1580 is somebody with 1500 there.
2. **Lichess bullet and rapid** are the usual ratings of the people with that blitz rating, matching ranks.
3. **Each Chess.com speed comes from the same speed on Lichess,** by two signals:
   - **The moves:** which Lichess rating fits the same Maia at the same time control, on average for the ones of that speed. It has to be the same one, because Chess.com has much more 2+1 than Lichess.
   - **The people** active on both sites, matching ranks.

   Blitz and rapid are half by each. Bullet goes only by the people.
4. **Chess.com bullet and rapid** are then moved towards the usual ratings of the people with that Chess.com blitz, matching ranks: halfway in rapid, and three quarters of the way in bullet.
5. **Lichess classical and Chess.com daily** are the usual ratings of the people with that rapid rating on the same site. Daily is half by who was found by their daily games and half by the rest.
6. **Lichess puzzles** are the usual puzzle rating of the people with that blitz rating, without matching ranks.
7. **Maia's columns** are the one that fits the person's rating in that speed on that site, by the curves of "The clock", except 2+1 on Lichess, which is lower ("Who plays 2+1").

![From Chess.com to Lichess, by each signal and in the table](each-site.svg)

Below about 1900 on Chess.com the people always give a higher Lichess rating than the moves: in blitz by 10 to 55 points from 1100 up and 155 at 500, in rapid by 95 to 140 from 1100 up and 235 at 500, and in bullet by 160 at 1500 and 375 at 500. In bullet it isn't chance, and people found later, with linked accounts, agreed with the people. In blitz and rapid we don't know which one is right there, so the table is weakest at the bottom.

## Why it's done like this

- **Blitz is the reference** because Maia learned only from blitz. That's also where its number and the Lichess rating are closest.
- **Fitting the moves, not counting mistakes,** to choose Maia's number. Every move says something about who plays like whom, and mistakes are few. Counting them then serves as a separate check ("Does Maia err like them?").
- **Only positions after move 10,** because before that many people play from memory. Maia's authors do the same in their tests.
- **Matching ranks,** the best quarter with the best quarter, instead of the average rapid of the people with some blitz. Averages pull towards the middle, so going there and back wouldn't give the same rating, and one table has to be read both ways. Puzzles are the exception.
- **Half and half for the two signals,** except in bullet, because each has a bias that we can't measure. The moves depend on Maia being right about both sites, and the people found on both are few and may not be typical. In blitz and rapid no other weight was clearly better. In bullet, the more the moves counted, the worse the column did on people held back.
- **Not all the way to the people of Chess.com** in step 4, because the Maia found from the moves of each site would then differ more for the same person: by 135 points on average in bullet against 93 with none of it, and by 97 against 69 in rapid.
- **Rows by 100** because the curves are smooth and it saves working out what is in between, not because they are that exact.

## How far off it can be

**Half of the people are within the margins,** and a few are off by 300 points or more. They go from 55 points (between blitz and rapid on Lichess, at the top) to over 300 (from daily). They were measured in two ways:

- **Between the sites and for daily:** half of everybody made a table, the other half was converted with it, and so 24 times.
- **Within each site,** and where a correction had made one too wide: the finished tool on everybody. On Chess.com, 45% to 65% of the people are inside at nearly every height.

Each direction has its own, because Chess.com's ratings are more spread out: the same difference between two people is more points there. Between the sites each comes from 28 to 172 people, so it's sure within 20 to 60 points. Many were found because they play bullet, so they may have more of it than most. Where fewer than 14 people were found, the tool goes through a third rating and adds up both steps as independent errors, which is usually too little.

**Maia's number** is usually within 50 to 100 points for the average person with a rating in the speed that it will play. We can't measure it for each person, because nobody has enough games here to fit a Maia to them alone. From another speed it can be measured: how far the number is from the one that their own rating in that speed gives. That is the `maia` column, and the tool adds to it the 75 that the average person is off by, as independent errors.

**Every pair of one site needs that column, because the tool compares them to choose where to start.** Without some of them, it took the distance between the ratings instead, and a settled blitz rating seemed surer than a rapid one for 30+0. From Lichess to daily they come from 28 to 33 people, so they are never less than from the same speed on Chess.com, which has the rating.

### What is corrected

Matching ranks keeps the spread of the ratings, and the same person is seldom as extreme at every speed. So guesses at another speed go too far at both ends: people with a low Lichess rapid usually have about 230 more bullet than the table says, and those with a high one 100 less. The table stays as it is, because it's also read the other way and Maia's numbers hang from it. The tool adds what is missing when it guesses. Before, it only said which way the number missed, which left the reader with two numbers.

**The rule, for each pair of ratings and each end:** a straight line from nothing in the middle to its whole amount. Half of the people chose where it starts, where it ends and how much, and the other half judged it, 20 times. It stays if there are 30 people or more at that end, if they usually miss by 30 or more beyond chance (90%), and if the people held back don't come out worse by more than 2%. Between the sites it takes three quarters of what came out, and they must come out 5 points better, because there are few people. Trying this many, it would keep about 4 of 40 by chance alone.

It matters for who is far from the middle: from Lichess rapid of 600 to 1000 to bullet, half are within 148 points instead of 235. In some pairs hardly anybody comes out closer, but the number stops leaning to one side.

**Within Chess.com it goes along the whole ladder,** because the table is off there in the middle too: it gives 70 to 180 points too much rapid for a blitz or bullet rating ("Is one number enough?"). The tool adds the smaller of what two groups say by themselves, the 2,216 people found by their bullet and the 802 others, and nothing where they disagree on which way. At each level, the usual miss went down from 65 points to 30 in the first group and from 62 to 36 in the second. How far half of the people are hardly changed, because most of that is that people differ. Between puzzles and Lichess's rapid, classical and bullet it also goes along the whole ladder.

**Decided by hand:**

- **Chess.com bullet to rapid, at 1700 and 2000:** the two groups disagree between levels where they agree, so it's half of what everybody says.
- **Chess.com bullet to blitz, from 2300 up:** what the people found by their bullet say. The guess starts from that same rating, so how they were picked doesn't matter.
- **Chess.com rapid to blitz, from 1400 to 2000:** 40 less than the smaller of the two. The people picked by their rapid usually had 70 to 130 less than it said, and the ones found by their bullet about what it said. Hardly anybody comes out closer.
- **Chess.com bullet to Lichess rapid:** 60 less from 1000 to 1800. 49 people say 76 to 154 less, and each half of them agrees. Under 700 the few there are don't, so there is none.
- **Chess.com rapid to Lichess bullet,** in the middle: less than the rule says, because who wasn't found by their bullet said less.
- **A low Lichess rapid to Chess.com's** (+200 at 800): it stays although the people held back came out only 4 points better, because 12 of 14 have more than the table says.
- **A low Lichess blitz to Chess.com's blitz and rapid** (+80): the few people there usually have that or more.
- **A high Chess.com bullet to Lichess blitz** (down to -90): people of 1500 to 1800 usually have 90 less, but the ones held back came out no better.
- **Lichess puzzles to Chess.com rapid** (down to -220): "Puzzles".
- **Left out although the rule keeps them,** because they could be chance: a high Lichess bullet to Chess.com's, and a high Lichess blitz to Chess.com's rapid. Lichess rapid to Chess.com bullet has none either, because it could be how they were found.
- **Daily has none,** because it depends on how much they play it.

**For blitz from both bullet and rapid, half of each.** Each correction is for somebody who is only known by that rating, and who is low in both is low for sure. On both sites half was as good as all or none, and it leans less at the top of Lichess.

**Maia's number** from another speed is the one of the corrected rating in the speed that it will play. In bullet it goes by people's moves instead, which don't follow their bullet rating so closely ("Who plays 2+1"): from a low Chess.com blitz up to +140 in 1+0, from a low Chess.com rapid +180 in 1+0 and +60 in 2+1, and from Lichess rapid down to -100 in 2+1 at the top.

### Several ratings, and how settled they are

Tested on the active Lichess people of "Puzzles", with each rating's games and its deviation (`rd`), which is how unsure the site is of it: low with many recent games, high with few or old ones.

**Both say how much less a rating is worth.** The tool adds them to the margin as independent errors:

- 0.8 times what the deviation has above 50 (the usual one of a settled rating, which the margins already include), divided by 1.48 to go from a deviation to where half of the people are. If the games aren't known, it's the whole deviation and not 0.8 of it.
- 500 divided by the square root of the games plus 5.

Half of the people chose those three numbers. Of the other half, 50% are inside the margin with both, 48% with the deviation alone and 40% with neither. An unsettled rating is also usually low for that person, often by 50 to 100 points, which isn't corrected: the tool says it.

**A rating counts as settled** with a deviation under 90 and 30 games or more (50 puzzles), as in everything measured here.

**Each answer starts from the rating with the smallest margin, not from an average of all.** Averaging two others only helped for blitz, which is between bullet and rapid: on Lichess half are within 69 points instead of 88, and on Chess.com within 89 instead of 115. Independent errors would give 65 on Lichess, and that difference is the 1.06 of the tool. For bullet and rapid it was worse, even with the best weights, and between the sites it made no clear difference.

**A rating that hasn't settled is averaged with what the others say,** in its own speed, if it counts for 40% or more by how sure each is. One settled rating and the unsettled one say how strong somebody is, and a third one judges. Half were within:

| The unsettled one counts for | Cases | Itself | The other | The surer one | Both |
|---|---|---|---|---|---|
| over 60% | 5,155 | 118 | 107 | 118 | 103 |
| 40% to 60% | 3,874 | 155 | 112 | 128 | 115 |
| 10% to 40% | 3,863 | 200 | 111 | 111 | 119 |

Puzzles and daily aren't averaged like this, because they say too little. Where the rating settles there is still a jump, of about half of what the two differ by with few games.

**The finished tool,** guessing a settled rating from all the others of the same person, 8,172 times: 49% (bullet), 53% (blitz), 54% (rapid) and 57% (classical) are inside the range that it prints. On Chess.com it's 45%, 50% and 54%, but those people were picked by their bullet, so it's only a first look.

**Not tested:** Maia's number when both sites have a rating in the speed that it will play. Nothing says which one is right, so each counts by how settled it is, and the tool shows both.

## Evidence

### Which Maia rating plays like the people of each rating

For each group of players, we took positions after move 10 from their rated games, up to 5 from each game, with the 7 moves before. We asked Maia-3 (the 5m network) for the chance of every move at 11 ratings, from 600 to 2600, and kept the rating that gave the moves really played the best chances (maximum likelihood). The result is a smooth curve (second degree) from the players' ratings to Maia's.

The games are from the [open database](https://database.lichess.org) of Lichess (CC0) and from Chess.com's public API: random players from the lists of 12 countries, then their opponents, until every rating had enough. Here, with all the time controls of each speed together (23,940 and 26,394 positions):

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

The groups are 200 points wide, but the curve is fitted to each player's own rating, so it makes no difference: with 100 or 50 it was as far from the one with every game.

### The clock

The same for each time control, with 7,300 to 9,600 positions each on Lichess and 12,800 to 14,000 on Chess.com:

| Lichess rating | 1+0 | 2+1 | 3+0 | 5+0 | 3+2 | 5+3 | 10+0 | 10+5 | 15+10 |
|---|---|---|---|---|---|---|---|---|---|
| 900 | 820 | 1290 | 920 | 1000 | 1020 | 1090 | 880 | 930 | 930 |
| 1300 | 1160 | 1570 | 1300 | 1410 | 1450 | 1520 | 1290 | 1360 | 1400 |
| 1700 | 1470 | 1850 | 1690 | 1800 | 1840 | 1920 | 1710 | 1790 | 1850 |
| 2100 | 1770 | 2130 | 2060 | 2160 | 2180 | 2300 | 2150 | 2220 | 2290 |

| Chess.com rating | 1+0 | 2+1 | 3+0 | 5+0 | 3+2 | 10+0 | 10+5 | 15+10 |
|---|---|---|---|---|---|---|---|---|
| 500 | 810 | 1130 | 1050 | 990 | 1100 | 850 | 950 | 920 |
| 900 | 1090 | 1420 | 1340 | 1400 | 1450 | 1200 | 1300 | 1330 |
| 1300 | 1350 | 1700 | 1610 | 1730 | 1760 | 1530 | 1630 | 1700 |
| 1700 | 1590 | 1970 | 1860 | 1990 | 2030 | 1850 | 1950 | 2030 |
| 2100 | 1800 | 2230 | 2090 | 2180 | 2260 | 2150 | 2250 | 2320 |

An increment matters more than the minutes: on Lichess, 2+1 is 360 to 470 above 1+0, and 3+2 is 100 to 150 above 3+0, with 5+0 in between. The 2+1 here is as the games say, before the table takes off 80 ("Who plays 2+1"). The Maia of each time control, less the level of the row, also before that:

![What each time control changes on Lichess, by its increment](each-clock-lichess.svg)

![What each time control changes on Chess.com, by its increment](each-clock-chesscom.svg)

- **Leave out the Lichess players whose rating moved by more than 12 points in that game.** It hadn't settled, so it says little about how they play. They are 5% to 10% in bullet and blitz, and over a third in classical, where with them the increment seemed to add nothing. Chess.com's games don't say how much they moved a rating.
- **500 or 600 games for a time control are too few:** differences of 120 to 160 points between the sites turned out to be mostly chance.
- **Each site has its own columns.** Made from half of the games and judged on the other half, they were 30, 28 and 35 points off on average in bullet, blitz and rapid, and one for both sites 59, 33 and 48.
- **Each time control has its own.** In bullet it's needed: with one number for the whole speed it was 180 to 200 points off, instead of 35 to 43. In blitz and rapid, one with increment and one without would be nearly as good (34 to 50 points off, instead of 29 to 38), but the games are there already and the tool chooses the column.

### Is one number enough?

**On Lichess, yes.** Of 1,660 people with settled ratings in bullet, blitz and rapid, one number explains 93% of the differences. The rest is mostly each one's own strengths, about 45 to 75 points. Going from bullet to rapid directly or through blitz gives the same within 30 points. Bullet is the weak spot: guessing it from blitz is hardly better than using the same number (half within 114 points instead of 118).

![Bullet and rapid ratings of the people of each blitz rating](each-speed.svg)

At both ends, the line leaves the middle of the band, because it matches ranks.

**On Chess.com it's less exact.** With its columns made only from Lichess's, people with 1400 to 2200 in blitz had 120 to 150 less bullet than the table said. That is why step 4 is there: with half of it, half of 490 people were within 102 points from rapid to blitz instead of 140.

**Picking as many people of each rating puts in too many strong ones,** and this mistake is easy to repeat. There are fewer and fewer people going up, so somebody of 1500 in blitz who has a high rapid is more likely to be picked than somebody with a low one. They seemed to have more rapid than people with that blitz do, and two groups found in different ways agreed on it. Two things take it away:

- **Who is picked by the rating that the guess starts from** has no such problem, however many of each there are. But which speed they mostly play still moves it, by 50 to 100 points.
- **For the rest, each person counts by how common their rating is** among 1,000 random players, over how common it is among the ones that we found. Above 1400 few of the random ones are left (5 in bullet, 12 in blitz and 35 in rapid), so up there it rests on how we suppose that the ratings thin out.

Also count the people whose other rating is under 400: without them, everybody at the bottom seemed to have more than the table says.

### People on both sites

137 people active on both made the table: 22 link to their Chess.com account from their Lichess profile, and the rest have the same long name on both. Of the later ones, all linked, only the bullet of those under 1300 on Chess.com made a column.

- **The table agrees with linked people who didn't make it,** found among 30,000 names taken at random. From Chess.com to Lichess, half were within 54 points in blitz (27 people) and 70 in rapid (26).
- **Look for links, not names.** Some with the same name are probably somebody else: their blitz ratings on both sites go together less (a correlation of 0.77, and 0.98 for the linked ones). The table without them was no better, so they stay. Names from Chess.com don't help: only 23 of 1,500 were active on Lichess.
- **Bullet had too little Lichess rating at the bottom:** 46 linked people under 1100 on Chess.com usually had 91 more than it said. Going only by the people, and three quarters by Chess.com's blitz, took half of them from within 87 points to within 72. The price is that the Maia found from each site's games differs by about 150 for the same person in bullet.
- **The low end of blitz and rapid is about right,** by 51 more linked people who were searched for there. The exception is from a Lichess rapid under about 1120 to Chess.com's: 14 people usually have 192 more than it says. The other way it's right, so it's only corrected in that direction.

### Who plays 2+1

**Who plays 2+1 is stronger than others with the same bullet rating.** Of people with 1200 to 1300 in Lichess bullet, those who played 1+0 in our sample usually have 1262 in blitz, and those who played 2+1, 1391. So the lower rows had a higher Maia in 2+1 than in 3+2, which is hard to believe for one person. Judged by the moves of who played those games, the right number for 2+1 was about 40 lower from a bullet rating and 120 lower from blitz.

- **The 2+1 column on Lichess is 80 points lower than its games say** up to level 1600, and less and less until 2000. It also predicts other games better, beyond chance. `measure.py table` does it. In the lowest rows 2+1 is still above 3+2, where few games were found.

**In bullet, the moves follow a player's blitz more than their bullet rating.** We took the table's number from each of their two ratings, and from every mix of both, and looked at which one predicts their moves best:

| Maia will play | Games | Best share of blitz | Between (90%) |
|---|---|---|---|
| Lichess 1+0 | 986 | 100% | 80% and 100% |
| Lichess 2+1 | 853 | 90% | 60% and 100% |
| Chess.com 1+0 | 1,562 | 50% | 40% and 70% |
| Chess.com 2+1 | 1,404 | 60% | 20% and 100% |

- **On Lichess, the tool starts from blitz for 1+0 and 2+1** if it has settled, also when there is a bullet rating. Other games, which hadn't been used, say the same. In the time controls of blitz, bullet adds nothing.
- **On Chess.com, it uses the average of both.** It's less sure than on Lichess: with the people split in two halves, the average was clearly better in one, and in the other it could be chance.
- **We think that** a bullet rating depends more on how fast somebody is, which Maia doesn't imitate. We haven't checked it.
- **From one rating alone on Chess.com,** the number is right from bullet, but in 1+0 it was 140 too low from a blitz of 600 to 1400 (100 to 180), and 180 from a rapid under 1400 (120 to 240). The tool adds that.
- **From Lichess rapid, classical or a low blitz** to bullet there is no correction at the bottom, because there are too few games to say anything.

### Classical and daily

Each belongs to a rating that only one of the sites has. Both columns come from people who also play rapid there, matching ranks.

- **Classical** is close to rapid: of 912 people, half are within 64 points. Without increment (30+0 and 25+0), Maia's number is about 140 above the level of the row, and with it (30+20 and 20+10) 190 to 320.
- **Daily depends on how much somebody plays it.** The 196 people found by their daily games are better at it than others with the same rapid. Two groups found in other ways (43 and 33 people) had 224 and 163 less. One column can't suit both, so it's half by each. From rapid, half of the first are within 124 points and half of the others within 176 (219 before).
- **From daily there is another column,** because daily has less to do with the other speeds (a correlation of 0.8 with rapid), and reading the first one backwards went wild at the top: 1700 in daily was 2380 in blitz. It's still a poor start, with half of the people within 300 to 410 points, so the tool asks for another rating.
- **Under 1200 in Chess.com rapid** the daily column is about 50 points too low, by few people.
- **Maia plays nearly like people who have days to think.** It predicts their moves about as well as in 10+0, except under 800, but it blunders more ("Does Maia err like them?"). The opening books that daily games allow hardly count, because the positions are from after move 10.

### Puzzles

People have much more in puzzles than in games, above all at the bottom. We asked Lichess for the ratings of 30,000 random names from its games. 5,252 were active and had settled ratings in blitz and puzzles. Half of them are within 139 points from blitz to puzzles and within 157 the other way, on people held back.

- **These columns don't match ranks.** Puzzles have less to do with blitz than the other speeds do (a correlation of 0.75), so matching ranks goes much too far at both ends: people with 800 to 1000 in blitz have 140 more in puzzles than it says.
- **So the way back needs its own column,** `from-lichess-puzzle`. Reading the first one backwards, half of the people would be within 205 points.
- **Blitz is enough for the other speeds,** with what is corrected.
- **How many puzzles hardly matters:** asking for 20, 50, 100 or 300 changes the curve by 30 points at most.
- **Between Lichess's puzzles and Chess.com it's a rough guess,** from 43 to 50 people, all from searches for low ratings. They usually have about 200 less Chess.com blitz than it says. Most of that is who they are: the jump from their real Lichess blitz to Chess.com's is right, and the one that misses is from their puzzles to that blitz, which rests on 5,252 other people. So the blitz number stays.
- **Rapid there is corrected, by up to 220 less,** to what going through Lichess rapid gives. The correction from puzzles to Lichess rapid, which comes from 3,044 other people, wasn't passed on. Half of those 43 are now within 198 points instead of 287, and they still have about 115 less than it says.

**Chess.com's have no column,** because its official API only gives the highest puzzle rating and its date. In 55 people whose highest was recent, it had nothing to do with their blitz (a correlation of 0.01). The website uses an address that does give the current one, but its `robots.txt` asks programs to stay out of it, so we didn't use it.

### Engine accounts

**Leave them out: they are few, but not at the top.** Lichess lets engines play, with the title BOT and ratings like anybody else's. They were 193 of 29,305 active accounts, but 58 of the 61 with a settled rapid of 2600 or more, and all 35 in classical. What is corrected at the top described engines until a review noticed ratings of over 3000. `measure.py` leaves them out now. The bullet and rapid columns weren't made again, because they would move by 10 points at most.

**On Chess.com the problem is closed accounts,** most of them for cheating, and its official API says which ones are. Of the 607 people with 2200 or more in some speed who had played our bullet games, 42 were closed, 39 of them for cheating. They are left out of what is corrected there, which hardly changes (20 points at most). The other groups weren't checked.

### Maia's three networks

The table was made with 5m, the default and the quickest. With the same 5,730 positions, each one's fit against 5m's:

| Where 5m fits | 800 | 1200 | 1600 | 2000 | 2400 |
|---|---|---|---|---|---|
| 23m | 0 (±35) | +10 (±30) | +20 (±30) | +40 (±35) | +60 (±95) |
| 79m | 0 (±50) | +10 (±35) | +25 (±35) | +55 (±35) | +100 (±105) |

So the same number does for all of them, except perhaps at the top.

### Does Maia err like them?

With the table's numbers, yes, except in daily games. Stockfish (100,000 nodes) judged the move played and Maia's, in 1,500 positions from different games. The long games had the number that fits those very games best:

| Loses 15 points of win% or more | People | Maia, at random by its chances | Maia, its likeliest move |
|---|---|---|---|
| Bullet, blitz and rapid (1,500) | 10.5% | 11.3% | 5.9% |
| 10+5 and 15+10 on Chess.com, classical on Lichess (1,000) | 8.8% | 9.8% | 6.1% |
| Daily on Chess.com (300) | 6.0% | 10.0% | 6.3% |

Only in daily is the difference clear, and there its likeliest move is the one that errs like the people. Giving Maia the Chess.com rating as it is was worse: where the table says less than 1500, it lost 7.9 points of win% on average, against 5.9 for the people and 6.2 with the table's number.

## What others have published

- **[ChessGoals](https://chessgoals.com/rating-comparison/)** (July 2026): the same people's ratings on both sites and in several speeds, almost 20,000 players in all. We only compare ours with its tables. Once mixed in, they could no longer serve as an independent check. They aren't copied here either, because they have no license.
  - **It's one more signal, not the truth.** Its people aren't a random sample either, and we don't know how it makes its curves. Where it agrees with ours, both are more believable. Where it doesn't, that doesn't say which is wrong, so don't move our numbers to match it: look for more people or games.
  - `chessgoals.csv` has the differences, ours less theirs, for the person with each Chess.com blitz rating, and `compare.py` makes it. Most are within 40 points. We disagree most on Chess.com: in rapid ours is 80 to 180 lower under 1000 in blitz and about 80 higher from 1900 up, and in bullet 60 to 130 lower. Our two groups of people there say less bullet, each by itself. In Lichess's bullet, ours is 60 to 100 higher from 700 to 1300, and three groups of people agree with ours.
- **[lucb3](https://lichess.org/@/lucb3/blog/converting-chesscom-to-lichess-ratings-a-new-data-driven-method/Ww3v70WB)** (April 2025): 75,000 games at 10+0, matched by how accurate the moves are. In rapid it agrees with the comparison through Maia within about 60 points from 500 to 2300.
- **Maia-3:** [its code](https://github.com/CSSLab/maia3), and [its paper](https://arxiv.org/abs/2605.19091).

## Tried and turned down

- **Pairing the same percentile of both sites:** it gives a Lichess rating 450 to 600 points too high in blitz, because Chess.com has many more beginners: its middle blitz player of the week has about 440, which is near the bottom 15% on Lichess. Between the speeds of Lichess it's also off, by 100 to 220, because the people who play each speed in a week aren't the same crowd.
- **Rows that play equally well:** "The idea".
- **A table for each time control,** or two tables, one for how well they play and one for the same person at other speeds: not needed if a row is a person and Maia has a column for each time control.
- **One figure to add for each time control,** at four levels: as exact, but harder to read and correct. A formula from the minutes and the increment was worse (53 points off on average, instead of 34).
- **One set of columns for both sites,** and one number for each speed: "The clock".
- **Correcting the curves group by group,** in groups of 200, 100 or 50 points: it predicted other games worse in all 17 combinations, the more so the narrower they were.
- **A second table only for guesses:** hardly better than the table in the middle, where half were within 113 points instead of 114 from blitz to bullet.
- **Averaging every rating that somebody has:** "Several ratings".
- **Chess.com's puzzles:** "Puzzles".
- **Lichess's correspondence:** only 70 people had both that rating and a settled one in blitz, and half of them were 146 points away or more from the curve.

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
- In `corrections.csv`: everything between the sites, which starts from what the rule gives but isn't the same, and the list of "What is corrected".
- In `convert_rating.py`: the constants at the top. "Several ratings" says where the ones about unsettled ratings come from.

`measure.py` was tidied from the scripts that made these measurements, and nobody has run it from start to finish. The first classical and daily games came from other scripts. Allow most of a day: each search stops after 20 to 60 minutes, and Chess.com refuses to go on if asked too much, so leave it time in between. `games`, `people` and `speeds` save each answer, and the same command goes on from there, which also serves to add more. Lichess publishes each month's games some days after it ends. The check with Stockfish was `eval_many.py --played` on the moves of both.

**To find people on both sites,** ask only about who plays that speed on Lichess at the ratings that are missing. 60,000 names took an hour and a half and gave 38 linked people under 1100 in Chess.com bullet, and 30,000 taken at random had given 5.

## Known limits

- **It's weakest at both ends,** above all under 700 on Chess.com and in bullet. Few people on both sites are that low (10 linked ones in rapid). At the top of Lichess there are 3 people with a settled rapid of 2600 or more, and none in classical, so from about 2400 up it goes on in a straight line.
- **There are no games from under 400,** so there Maia's number is only a guess. So are the curves under 600 and over 2600.
- **Bullet mixes 1+0 and 2+1,** and each site has its own mix, so who only plays one of them may not fit. From a low Lichess bullet, the tool probably gives too much to who only plays 1+0: they usually have 80 less blitz and 140 less rapid. The same may happen in other speeds.
- **Chess.com's columns were made in part with people picked evenly.** For the people of each blitz rating, its rapid is 25 to 95 points too high, and its bullet 30 to 80 too low up to 1100 and 60 to 100 too high from 1700 up. The tool makes up for it when guessing one rating from another, but the rows themselves don't. Maia's number from a rating in the same speed isn't affected, because that rating goes in and out by the same column.
- **People who play on both sites,** or at several speeds, may not be like the rest. Between the sites, what is corrected comes from 14 to 90 people for each end.
- **Daily** is off for everybody: too low for who plays a lot of it and too high for the rest, above all over 1500 in rapid. Few games were found from daily players over 2200.
- **Classical:** few games under 800 or over 2400. With an increment, its margin is 110 points or more in most of the ladder.
- **Some games are from ratings that hadn't settled:** the first ones of Lichess, which made the curve of its blitz, and Chess.com's, where it can't be seen.
- **Not measured:** FIDE and other federations, variants, UltraBullet, correspondence on Lichess, and the puzzle ratings of Chess.com or of who has done fewer than 50.
