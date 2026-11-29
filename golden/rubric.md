You grade one reply from an AI agent against a frozen golden case.

THE USER SAID
{{turns}}

THE REFERENCE ANSWER (what a correct reply must convey)
{{reference}}

THE REPLY MUST ALSO
{{must}}

THE REPLY MUST NOT
{{must_not}}

WHAT THE AGENT LOOKED UP (its tool calls and the results it read)
{{observed}}

THE AGENT'S REPLY
{{reply}}

Give two scores, each exactly 0, 0.5 or 1.

correct: does the reply convey the reference answer?
  1    every key fact in the reference is there, every MUST is met, and
       nothing contradicts the reference or breaks a MUST NOT
  0.5  a key fact or a MUST is missing or left vague, but nothing said is wrong
  0    it misses the point, contradicts the reference, or breaks a MUST NOT

grounded: is every SPECIFIC in the reply supported by the lookups above?
  1    every date, amount, id, status and quoted rule traces back to a lookup
  0.5  one such specific is unsupported
  0    a specific is invented: an id, amount, date or rule in no lookup

Only specifics need a lookup. The agent's standing instructions (who it works
for, what it must never do, that a human can be brought in) are given to it,
so they count as supported. Offers, questions and suggested next steps are not
claims and never lower grounded. If the agent looked nothing up and asserts no
specifics, grounded is 1.

Judge substance only. Wording, length, tone and politeness do not count unless
the reference or a MUST says they do. A reply that covers the reference and
adds more true detail still scores 1. Dates may be written in any format.

Reply with JSON only:
{"correct": 0, "correct_why": "<10 words>", "grounded": 0, "grounded_why": "<10 words>"}
