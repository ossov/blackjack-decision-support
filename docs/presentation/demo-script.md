# Demonstration script (10 minutes)

Slides: the team deck in Claude ("Blackjack Decision Support – Demo Presentation"); each slide's speaker notes give its start time, speaker and lines. Clark is responsible for the presentation, rehearsal and backup recording.

## Timeline

| Time | Segment | Slides | What the audience sees |
|---|---|---|---|
| 0:00–1:00 | Problem and scope | 1–3 | What the system does, that the player decides, and the two stages |
| 1:00–2:00 | Architecture | 4–6 | The AI types and the five components |
| 2:00–6:30 | Live demo | 7–8 | The four scripted hands below, played by voice |
| 6:30–8:00 | Measured results | 9–10 | The numbers below |
| 8:00–9:00 | Repository and team | 11–12 | Branches, test-first commits, who built what |
| 9:00–10:00 | Buffer | 13 | Questions, or the backup recording if the live demo failed |

## Set up before class (10 minutes before)

1. Microphone: System Settings → Sound → Input → MacBook Pro Microphone. Volume up.
2. Terminal 1, from the repository folder, the first demo shoe:
   ```bash
   .venv/bin/python -m sim.server --shoe sim/shoes/16v10_low.json --no-others --decision-seconds 20
   ```
3. Terminal 2, everything else (`--visible` so screen sharing and recordings show the overlay):
   ```bash
   .venv/bin/python -m bjds.app --visible
   ```
   Wait for "Overlay running", then click **4** on the overlay (your seat).
4. Put the browser in front and leave it there: a hidden page stops drawing.

To bet each round, click the table page, press **4** (the $10 chip; 1 is only $1, below the table minimum), then **Enter** to deal. The App never bets for you.

## The live demo (2:00–6:30)

Each hand: bet, wait for your green bubble, look at the overlay, say the move after the high beep.

| Time | Hand | Do | Point out |
|---|---|---|---|
| 2:00 | **16 v 10, low count** (already loaded) | Bet. On your turn the overlay shows **HIT**, true count **−0.12**. Say "hit". | The count, the Engine's move in the button's colour, Llama's sentence under it, Voice saying the move, "You chose: Hit (voice)" and History |
| 3:00 | **16 v 10, high count** | Ctrl+C terminal 1, run `.venv/bin/python -m sim.server --shoe sim/shoes/16v10_high.json --no-others --decision-seconds 20`; on the overlay press **R** twice (count reset). Round 1: stand on 17. Round 2: the overlay shows **STAND** at **+0.62**. | Same hand, different advice: the count changes the move |
| 4:15 | **Unreadable card** | Restart terminal 1 with `sim/shoes/unreadable_card.json`, press **R** twice. Say "hit" twice: the bubble stays at 5, then jumps to 17. | "2 cards unreadable (not counted)": the system never guesses. Press **V** to show the Vision boxes |
| 5:15 | **Insurance** (skip if behind time; Figure 3 of the report shows the split instead) | Restart with `sim/shoes/insurance_tc3.json`, press **R** twice. Stand on 17 in rounds 1–5; in round 6 the dealer shows an ace at **+3.86**: say "yes". | Insurance by count |

If Voice does not catch a move, use the buttons on the right (or H, S, D, P, Y, N after clicking the panel): that is the planned backup.

## Numbers for the results slides (6:30–8:00)

| Measure | Result |
|---|---|
| Live sessions: cards read correctly | 397 of 405 (98.0%), none wrong |
| Running count matched the simulator | 30 of 30 rounds |
| Frame time, screen to overlay | 74 ms median |
| Recognition on 801 unseen simulator frames | 3,315 of 3,315 bubbles read exactly |
| Llama 3.2 sentence | 177 ms median; only shown if it passes the move check |
| Voice | 13 of 14 live choices spoken |
| Tests | 438, all passing |
| Real table (Stage 2) | Recognition read a 2:20 recorded live table; advice and Voice not measured there |
| Card detector | Not built: reading the totals alone met the accuracy target |

## Before the demo

- [x] App and Voice connected to the simulator, so spoken moves deal the next card
- [ ] Results slides filled from the table above, and the hours from the report's Work Plan
- [ ] One full rehearsal, timed, with each owner speaking their part
- [ ] Backup recording of the whole demonstration with OBS (App started with `--visible`), linked here: [__]
