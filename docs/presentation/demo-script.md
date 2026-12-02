# Demonstration script (10 minutes)

Slides: the team deck in Claude ("Blackjack Decision Support – Demo Presentation"); each slide's speaker notes give its start time, speaker and lines. Clark is responsible for the presentation, rehearsal and backup recording.

## Timeline

| Time | Segment | Slides | What the audience sees |
|---|---|---|---|
| 0:00–1:00 | Problem and scope | 1–3 | What the system does, that the player decides, and the two stages |
| 1:00–2:00 | Architecture | 4–6 | The AI types and the five components |
| 2:00–6:30 | Live simulator | 7–8 | The four scripted hands below |
| 6:30–8:00 | Measured results | 9–10 | Recognition and Engine accuracy, timing, the real-table results |
| 8:00–9:00 | Repository and team | 11–12 | Branches, pull requests, test-first commits, who built what |
| 9:00–10:00 | Buffer | 13 | Questions, or the backup recording if the live demo failed |

## The four demo hands

Run each from the repository folder. `--no-others` keeps you alone at the table so the scripted cards land where they should.

| Shoe | Command | What to watch |
|---|---|---|
| 16 v 10, low count | `python -m sim.server --shoe sim/shoes/16v10_low.json --no-others` | Advice: hit (true count −0.12) |
| 16 v 10, high count | `python -m sim.server --shoe sim/shoes/16v10_high.json --no-others` | Round 2 advice changes to stand (+0.62); round 1 is a warm-up on 17 |
| Insurance | `python -m sim.server --shoe sim/shoes/insurance_tc3.json --no-others` | Round 6: dealer shows an ace at +3.86, advice is to take insurance; rounds 1–5 are warm-ups on 17 |
| Unreadable card | `python -m sim.server --shoe sim/shoes/unreadable_card.json --no-others` | Hit twice: the bubble stays at 5, then jumps to 17; two cards marked uncertain and left out of the count |

To show a shuffle by the robot dealer, run `python -m sim.server --penetration 0.1`: the cut card comes out within a few rounds.

## Before the demo

- [ ] App and Voice connected to the simulator, so spoken moves deal the next card (needs Ethan S.'s App)
- [ ] Every `[__]` placeholder on the slides filled: timing benchmark, real-table results, hours, card-detector status
- [ ] A sharp screenshot of the robot dealer on the simulator slide
- [ ] Deck shared with the team from its Share menu
- [ ] One full rehearsal, timed, with each owner speaking their part
- [ ] Backup recording of the whole demonstration (OBS), linked here: [__]
- [ ] Browser window kept in front during the live part (a hidden page stops drawing)
