# The Cost & Latency Teardown — <system name> — <your name>

Suite: <N> cases, frozen <date>, id <suite id>. Three runs per row.
Rates: <your rates, or "the kit's placeholder rates">.

| lever               | cost/run | calls | p50 ms | p95 ms | score | kept? |
|---------------------|----------|-------|--------|--------|-------|-------|
| baseline            |          |       |        |        |       |  —    |
| 1 stable prefix     |          |       |        |        |       |       |
| 2 compact results   |          |       |        |        |       |       |
| 3 step budget       |          |       |        |        |       |       |
| 3b plan-and-execute |          |       |        |        |       |       |
| 4 tier routing      |          |       |        |        |       |       |
| all kept, together  |          |       |        |        |       |       |

S1 target: score = baseline score, cost/run ≤ 0.40 × baseline

`python labs/lab_1_teardown.py table` prints the filled rows. The kept? column is yours.

## The S1 line
Combined cost per run as a share of baseline, at what score. Hit or miss, one sentence.

## The one lever that hurt quality
Name it, name the cases it broke, and say why you think it broke them.

## What the suite could not see
History trimming on short cases. The answer cache. Tiers on the class key.

## p95, not just p50
Did any lever cut the median and stretch the tail?

## The quality-per-dollar curve
The table from `python labs/lab_1_teardown.py curve`, by kind of case.
Where the knee is. Where your routing rule sits. Say whether the tiers were real
models or the kit's simulation.

## The answer cache, on paper
Share of turns answered from knowledge alone, and how many of those repeat.
