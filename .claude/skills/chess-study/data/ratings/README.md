# Ratings: Maia-3, Lichess and Chess.com

**An approximation of our own, made in December 2026.** Neither site nor Maia's authors publish one. Ratings drift, so it will need new measurements from time to time. How it was made, how far to trust it and how to make it again: `METHOD.md`.

Each row is one person: the Maia-3 rating that stands for their skill, and the rating they would usually have in each place.

| Maia-3 | Lichess bullet | Lichess blitz | Lichess rapid | Chess.com bullet | Chess.com blitz | Chess.com rapid |
|---|---|---|---|---|---|---|
| **800** | 700 | 760 | 930 | under 400 | under 400 | 470 |
| **900** | 790 | 860 | 1030 | under 400 | under 400 | 570 |
| **1000** | 870 | 950 | 1120 | under 400 | under 400 | 680 |
| **1100** | 970 | 1040 | 1220 | 480 | 490 | 790 |
| **1200** | 1060 | 1140 | 1320 | 610 | 620 | 900 |
| **1300** | 1160 | 1230 | 1410 | 740 | 750 | 1010 |
| **1400** | 1260 | 1330 | 1500 | 870 | 880 | 1120 |
| **1500** | 1370 | 1420 | 1590 | 1010 | 1010 | 1240 |
| **1600** | 1480 | 1520 | 1680 | 1140 | 1150 | 1350 |
| **1700** | 1590 | 1620 | 1770 | 1280 | 1300 | 1470 |
| **1800** | 1710 | 1720 | 1860 | 1420 | 1440 | 1590 |
| **1900** | 1830 | 1820 | 1940 | 1560 | 1590 | 1720 |
| **2000** | 1950 | 1920 | 2030 | 1710 | 1740 | 1850 |
| **2100** | 2080 | 2020 | 2110 | 1850 | 1900 | 1980 |
| **2200** | 2210 | 2130 | 2190 | 2000 | 2060 | 2110 |
| **2300** | 2350 | 2230 | 2270 | 2150 | 2230 | 2250 |
| **2400** | 2490 | 2340 | 2350 | 2300 | 2400 | 2390 |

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
| 10+5, 15+10 | +150 to +200 |

For example, a 1010 in Chess.com blitz is about Maia 1500: give it 1500 for 3+2, and about 1250 for 1+0.

3. Play the move that Maia draws at random, not its likeliest one, which is stronger than the person. The same number does for its three networks (from 2000 up, about 50 more for 23m and 79m).

**To go between Lichess and Chess.com:** read across the row. 1500 in Lichess blitz is about 1120 in Chess.com blitz.

**To guess a rating that somebody doesn't have:** read across too, but say that it's a guess. Some people are simply better at one speed, and at both ends the table exaggerates: most people with 800 in blitz have more in bullet than it says.

## How far off it can be

| From one to the other | Half of the people are within |
|---|---|
| Blitz and rapid, on the same site | 80 points |
| Lichess and Chess.com, blitz or rapid | 85 |
| Lichess and Chess.com, bullet | 115 |
| Bullet and another speed, on the same site | 100 to 150 |

The rest are further off, a few by 300 or more. It's weakest in bullet and at both ends, above all under 700 on Chess.com. It says nothing about FIDE, classical, daily games or variants, nor about new accounts, whose rating hasn't settled.
