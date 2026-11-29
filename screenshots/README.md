# The failure screenshot

Two pictures, taken by hand. No script can take them for you.

| File | When |
|---|---|
| `before-network-drop.png` | Pre-work. What the user sees when the network drops in the middle of a run, before you change anything |
| `after-network-drop.png` | Before the readout. The same failure, after your changes |

How to take one, for the bundled agent:

1. `python reference/web.py`, then open http://localhost:8000
2. Ask a question.
3. While it is answering, turn your network off.
4. Screenshot what the page shows. Save it here under the name above.

For your own system, do the same thing on your own page.

`python labs/lab_0_baseline.py --show` records the first one in `baseline.txt`.
`python labs/lab_3_readout.py` links both in the readout table.
