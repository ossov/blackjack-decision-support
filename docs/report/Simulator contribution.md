# Solution Description & Results

## Component 1 — Simulator

The simulator is our own blackjack table. The rest of the system needs it for two reasons. First, Recognition can read it from the screen exactly as it would read a real live-dealer table. Second, the simulator records every card it deals, so we can measure how accurate Recognition and the Engine really are. The game runs in Python, and a browser page only draws the table in 3D with three.js (three.js authors, n.d.). The camera was fitted to the team's recording of a live table, so the felt, seats, shoe and discard tray sit where they do in the footage.

Ethan Ossowski built the first version and committed it on November 22. It had the eight-deck shoe, the game rules, computer players in the other seats, betting with a chip balance, the history file and the export of labelled card pictures. I took the component over from him and added the four parts described below.

The shoe is shuffled with Python's built-in shuffle (Python Software Foundation, n.d.), and the same seed always gives the same game. A yellow cut card marks the end of the shoe. Every card and move is written to the simulator history as JSON Lines, with the running and true count after each card. Recognition never reads this history: it is the ground truth we measure against.

**Scripted demo shoes.** A shoe file in `sim/shoes/` lists the cards to deal first. Those cards are taken out of a normal seeded shoe and put on top, so the shoe still holds 416 cards, still counts back to zero and keeps its cut card. Four files put the demonstration's hands on cue: 16 against a dealer 10 at a low count, the same hand at a high count, an insurance offer above a true count of +3, and a card that cannot be read. The high counts come only from cards the player can see. Warm-up rounds have the dealer draw small cards and bust, which raises the count by 5 or 6 each round.

**Moves from the Engine.** The simulator accepts the Engine's commands in the format of our message contract (`contracts/simulator_command.example.json`) through `POST /api/command`. It checks each command the same way as a button press: the seat must be the player's and the move must be legal for the hand being played. A refused command comes back with the reason, for example "it is not your turn".

**Late bubbles.** On the live table, two cards sometimes land before a hand's total bubble updates. A shoe file can now name a card whose bubble keeps showing the old total until the next card lands. The unreadable-card demonstration uses this (Figure 1): a 9 lands but the bubble stays at 5, then a 3 lands and the bubble jumps to 17. No single card adds 12, so the Engine knows two cards arrived but cannot tell which. It marks both uncertain and leaves them out of the count instead of guessing.

*Figure 1. The unreadable-card demonstration: the player holds 2, 3 and 9, but the bubble still shows 5. The robot dealer stands behind the table. (`figures/sim-late-bubble.jpg`)*

**Robot dealer and shuffle.** A robot dealer stands behind the table (Figure 2). It is built only from plain three.js shapes, with no outside models or artwork. It reaches from the shoe towards each card as it is dealt, blinks, and turns its head to the hand being played. When the cut card comes out, it shuffles on screen in three stages: it collects the discard tray, riffles the two halves together, and loads the new shoe. The discard tray empties as soon as the shuffle starts, because that is how Recognition detects a new shoe. The robot uses none of the bubble colours (grey, green, dark red or black), and while cards are dealt its hand only moves between the shoe and the middle of the table, clear of every bubble. A FanDuel live blackjack video (TTN, n.d.) was our reference for how a dealer stands and works behind the table. We copied no casino branding or artwork.

*Figure 2. The robot dealer riffling the two halves of the shoe after the cut card came out. The discard tray (left) and the shoe (right) are empty until it loads the new shoe. (`figures/sim-shuffle.jpg`)*

**Results.**

- **Tests.** The repository has 274 automated tests and all of them pass. They include the simulator's own tests for shoes, rules, history, scripted shoes, late bubbles, the shuffle stages and Engine commands. For each new feature, the failing test was committed before the code that makes it pass.
- **Engine on the demo shoes.** End-to-end tests run Liam's Engine on the simulator's bubbles through the demonstration shoes. It hit 16 against 10 at a true count of −0.12, stood at +0.62 and took insurance at +3.86. In the unreadable-card shoe it marked two cards uncertain and counted +1 where the simulator counted +2, so both cards were left out as intended.
- **Recognition with the robot on screen.** Ethan O.'s Recognition evaluation found and read all 191 bubbles on 29 saved frames, and it found no false bubbles.

**What is not yet measured.** The robot and shuffle animations were checked by eye in the browser, because the drawing has no automated tests. A full-shoe count comparison through Recognition still needs one unbroken capture with the browser window in front, because a hidden browser page stops drawing.

# Work Plan

Clark Justine Lesigues owned Component 1, Simulator. The team planned 9.5 hours from November 18 to December 4, 2026. This contribution covers the scripted demo shoes, the Engine command interface, late bubbles, the robot dealer and shuffle animation, and their tests. The actual time was about 3.5 hours, from November 24 to December 6, 2026: planning on November 24, building on December 2, and the documentation on December 6. That is less than planned because Claude Code wrote most of the code, while I set the requirements, reviewed the work and tested it in the browser. Team meetings, the proposals and the presentation are counted in their own rows.

# Lessons Learned

The late-bubble test showed a real limit of reading totals alone. When two hidden cards add up to more than 10, the jump is impossible for one card, so the Engine correctly marks both uncertain. When they add up to 10 or less, the jump looks like a single card, and the Engine would record one wrong card with no warning. Only the card-picture backup can catch that case, and the late-bubble feature now makes it easy to test.

Writing the failing test first caught mistakes before they were committed. The new shoe option first broke five existing restart tests, and one of my new tests checked a dealer total that the simulator does not report. Both were fixed before the code went in. Measuring Recognition with the robot on screen also taught us to keep the browser window in front: a hidden page stops drawing, so frames are missed and a count comparison has gaps.

# References

Python Software Foundation. (n.d.). *random — Generate pseudo-random numbers* [Documentation]. https://docs.python.org/3/library/random.html

three.js authors. (n.d.). *three.js documentation* [Computer software documentation]. https://threejs.org/docs/

TTN. (n.d.). *FanDuel live blackjack review (live blackjack dealer in PA)* [Video]. YouTube. https://www.youtube.com/watch?v=Gmoflv-l0Xk
