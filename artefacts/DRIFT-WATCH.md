# Drift Watch — one page, every line a number

`python labs/lab_2_drift.py report` prints this with your numbers in it.
Fill the blanks. Your pair signs that they watched the planted run fire.

```
DRIFT WATCH · <your name> · <pair>

Judge        audit passed: yes/no · agreement with my 20 labels: __/20 (__%)
             disagreements were about: ______________________
Canary       10 ids, frozen <date> · runs on: <cron / by hand / CI>
Monitor      window __ · threshold __ · false alarms in a clean 40-request run: __
Regression   planted: <what, where> at request __  ->  caught at __  ->  N = __
Flywheel     __ complaints -> __ frozen fb- cases
             fb- score before __ -> after __ · whole suite before __ -> after __
Cost         judge cost per scored request: $____
One thing I would change before trusting this on real traffic: ______
```

## Done when
- `results/golden_baseline.json` is committed
- a clean monitor run with no alert
- a planted run with an N (plant at least two different regressions)
- ten `fb-` rows with a before and after
- this page filled in, including the last line

## The regressions the monitor missed
The honest version includes the ones it never caught. List them here.

## Which score would this monitor have in production?
Replaying golden rows lets you score both correct and grounded, because each row
has a reference answer. Real traffic has no reference. Say which score your
monitor would really have.
