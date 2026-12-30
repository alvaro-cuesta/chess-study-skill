# Ratings: Maia-3, Lichess and Chess.com

**An approximation of our own, made in December 2026.** Neither site nor Maia's authors publish one. Ratings drift, so it will need new measurements from time to time. How it was made, how far to trust it and how to make it again: `METHOD.md`.

Each row is one person: the Maia-3 rating that stands for their skill, and the rating they would usually have in each place.

| Maia-3 | Lichess bullet | Lichess blitz | Lichess rapid | Lichess classical | Chess.com bullet | Chess.com blitz | Chess.com rapid | Chess.com daily |
|---|---|---|---|---|---|---|---|---|
| **800** | 700 | 760 | 930 | 1190 | under 400 | under 400 | under 400 | 640 |
| **900** | 790 | 860 | 1030 | 1260 | under 400 | under 400 | 500 | 730 |
| **1000** | 870 | 950 | 1120 | 1330 | under 400 | under 400 | 630 | 820 |
| **1100** | 970 | 1040 | 1220 | 1390 | 480 | 490 | 760 | 910 |
| **1200** | 1060 | 1140 | 1320 | 1460 | 610 | 620 | 880 | 990 |
| **1300** | 1160 | 1230 | 1410 | 1530 | 740 | 750 | 1010 | 1080 |
| **1400** | 1260 | 1330 | 1500 | 1600 | 870 | 880 | 1140 | 1160 |
| **1500** | 1370 | 1420 | 1590 | 1670 | 1010 | 1010 | 1260 | 1240 |
| **1600** | 1480 | 1520 | 1680 | 1740 | 1140 | 1150 | 1390 | 1310 |
| **1700** | 1590 | 1620 | 1770 | 1810 | 1280 | 1300 | 1510 | 1390 |
| **1800** | 1710 | 1720 | 1860 | 1870 | 1420 | 1440 | 1640 | 1460 |
| **1900** | 1830 | 1820 | 1940 | 1940 | 1560 | 1590 | 1760 | 1530 |
| **2000** | 1950 | 1920 | 2030 | 2010 | 1710 | 1740 | 1880 | 1590 |
| **2100** | 2080 | 2020 | 2110 | 2080 | 1850 | 1900 | 2010 | 1660 |
| **2200** | 2210 | 2130 | 2190 | 2140 | 2000 | 2060 | 2130 | 1720 |
| **2300** | 2350 | 2230 | 2270 | 2210 | 2150 | 2230 | 2250 | 1780 |
| **2400** | 2490 | 2340 | 2350 | 2270 | 2300 | 2400 | 2370 | 1830 |

## Using it

**To make Maia-3 play like somebody:**

1. Find their rating in its column, and read Maia's. Between two rows, take something in between. If they have several ratings, start with the speed they will play, if they play it often.
2. Maia has no clock, and the row is for blitz. For another time control, add:

| Clock | Add |
|---|---|
| 1+0 | -150 at Maia 1000, -250 at 1400, -350 at 1800, -400 at 2200 |
| 3+0 | nothing at 1000, -50 to -100 from 1400 up |
| 2+1, 3+2, 5+0 | nothing |
| 10+0 | +50 |
| 5+3 | +50 at 1000, +100 at 1400, +150 at 1800, +200 at 2200 |
| 10+5, 15+10 | +150 (+250 for 15+10 at 2200) |
| Classical without increment (25+0, 30+0) | +150 |
| Classical with 10 seconds or more (20+10, 30+20) | +250 to +300 |
| Daily | +150 up to 1400, +100 at 1800, nothing at 2200 |

For example, a 1010 in Chess.com blitz is about Maia 1500: give it 1500 for 3+2, and about 1250 for 1+0.

3. Play the move that Maia draws at random, not its likeliest one, which is stronger than the person. The same number does for its three networks (from 2000 up, about 50 more for 23m and 79m). Daily games are the exception: with days to think, people blunder less than those random moves (6% against 10%), and the likeliest one came closer.

**To go between Lichess and Chess.com:** read across the row. 1500 in Lichess blitz is about 1120 in Chess.com blitz.

**To guess a rating that somebody doesn't have:** read across too, but say that it's a guess. Some people are simply better at one speed, and at both ends the table exaggerates: most people with 800 in blitz have more in bullet than it says.

## How far off it can be

| From one to the other | Half of the people are within |
|---|---|
| Blitz and rapid, on the same site | 80 points |
| Lichess and Chess.com, blitz or rapid | 80 |
| Rapid and classical, on Lichess | 60 |
| Rapid and daily, on Chess.com | 120 |
| Lichess and Chess.com, bullet | 115 |
| Bullet and another speed, on the same site | 100 to 150 |

The rest are further off, a few by 300 or more. It's weakest in bullet and at both ends, above all under 700 on Chess.com. Daily varies the most from person to person. The table says nothing about FIDE, correspondence ratings on Lichess or variants, nor about new accounts, whose rating hasn't settled.
