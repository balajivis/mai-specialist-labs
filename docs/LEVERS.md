# The levers, on the bundled agent

Lab 1 pulls four levers on Ami, one at a time. Each is a small edit to a file in `reference/ami/`. Each is also a patch in `levers/`, so you can apply it in one line:

```bash
git apply levers/1-stable-prefix.patch       # apply
git apply -R levers/1-stable-prefix.patch    # take it back out
```

Typing the edit yourself teaches more. The patch is there for when time is short, and as a worked example when you make the same change in your own system.

After every lever: commit, run the whole suite three times, write the row.

```bash
python labs/lab_1_teardown.py run lever1_prefix
```

Use these labels and the table names the rows for you: `baseline`, `lever1_prefix`, `lever2_compact`, `lever3_budget`, `lever3b_plan`, `lever4_routing`, `combined`.

## Lever 1 · stable prefix

**Where:** `ConversationMemory.messages()` in `reference/ami/memory.py`.

Prompt caching bills the part of your input that repeats a recent call at a fraction of the rate. Only the **prefix** counts: one changed token and everything after it is fresh. Ami sends the system prompt, then the working-memory note, then the conversation. The note is rebuilt before every step. So it sits in front of the whole conversation and none of the conversation can be reused.

The edit moves the note to the end.

**What can break:** models weigh what they read last. The note now sits closest to the answer. That may help, or it may make the agent over-trust a stale fact. The score column decides.

**Check it engaged:** the line under your row shows the share of input tokens that were cached, against the baseline's. If it stays near zero, the provider is not caching at this prompt size. Write that down.

## Lever 2 · compact results

**Where:** `ConversationMemory.add_observation()` in `reference/ami/memory.py`, and the one line in `reference/ami/planner.py` that calls it.

Every tool result is paid for on every step after it. The edit keeps only what the model needs from the two heavy results: the passages from `search_knowledge`, and the latest scan from `track_package`.

**What you want to see:** cost down, calls **unchanged**. Same behaviour, cheaper.

**What can break:** drop a field the model needed and it calls the tool again to get it. Calls go up, and a case that limits calls starts failing. That failure tells you which field mattered.

**What the suite cannot see:** trimming old turns is the other half of this lever. No golden case runs long enough to trim. Test it on a long replayed conversation and say the suite could not see it.

## Lever 3 · step budget

**Where:** `MAX_STEPS` in `reference/ami/planner.py`. The patch sets it from 6 to 4. Then try 3.

The cheapest step is the one that never runs.

**What can break:** when the budget runs out, Ami says it is getting a human. On a case that expected an answer, that is a fail. Count those cases: a handover is a cost too, paid by a person.

**3b, the structural alternative, with no code change:**

```bash
python labs/lab_1_teardown.py run lever3b_plan --env AMI_PLANNER=plan
```

Plan-and-execute decides the steps up front instead of thinking again after every result. Fewer re-sends of a growing context, or a bad plan followed faithfully. The suite decides which.

## Lever 4 · tier routing

**Where:** `tier_for()` and the ReAct loop in `reference/ami/planner.py`.

Route on what the task **is**, not on what the customer **said**. By the time Ami answers, it has called `get_order`, or `cancel_order`, or nothing. The tool it is about to answer from decides the tier. An unknown tool goes to the large tier, because failing safe is cheaper than failing quietly.

**Read `docs/TIERS.md` before you run it.** On the class key every tier is one model. The routing rule runs and is priced, and the score cannot move.

Then the curve:

```bash
python labs/lab_1_teardown.py run tier_small  --env FORCE_TIER=small
python labs/lab_1_teardown.py run tier_medium --env FORCE_TIER=medium
python labs/lab_1_teardown.py run tier_large  --env FORCE_TIER=large
python labs/lab_1_teardown.py curve
```

## Lever 5 · the answer cache, on paper

Caching a whole answer is the biggest saving on the list: the call does not happen. It is also the one lever the suite cannot measure, because no two cases ask the same question.

```bash
python labs/lab_1_teardown.py cache
```

This reads Ami's own trace and counts the turns that were answered from the knowledge base alone, and how many of those retrieved the same passages as an earlier turn. That share is the ceiling on what a cache could ever save. If it is five percent, the cache is not your lever.

Anything that read an order is never cacheable. Its status changes, and a cached answer becomes a wrong one.

Use it on real conversations (talk to `python reference/web.py`). Replayed golden rows repeat by design.

## Together, then report

Levers interact. Apply the ones you kept, together, and run once more:

```bash
python labs/lab_1_teardown.py run combined
python labs/lab_1_teardown.py table
```

Report the whole table, including the levers you reverted. A reverted lever with its numbers is evidence. A missing row looks like you hid it.

## On your own system

The patches will not apply to your code, and they are not meant to. Find the same four places in your system:

1. What do you send first on every call, and does anything in it change between calls?
2. Which tool result is the heaviest, and how much of it does the model use?
3. How many steps do your passing cases actually take, and what is the cap?
4. Which calls could a smaller tier answer, judged by what the task is?

Make one change. Run the same suite. Write the row.
