# Solution Description & Results

## Component 1 — Simulator

The simulator is the team's own blackjack table. The game runs in Python, and a browser page only draws the table, so Recognition reads it from the screen the same way it would read a real table. The table is drawn in 3D with three.js (three.js authors, n.d.). Its camera was fitted to the team's recording of a live table, so the felt, seats, shoe and discard tray sit where they do in the footage. Ethan Ossowski built the first version on November 22. Clark Justine Lesigues then took the component over and added the parts below.

The shoe holds eight decks, shuffled with Python's built-in shuffle (Python Software Foundation, n.d.). The same seed always gives the same shoe, and a yellow cut card marks the end of the shoe. The other seats are played by the computer with basic strategy. Each round opens with a betting stage and a chip balance. Every card and move is written to the simulator history as JSON Lines, with the running and true count after each card. Recognition never reads this history: it is the ground truth that the team measures Recognition against.

**Scripted demo shoes.** A shoe file in `sim/shoes/` lists the cards dealt first. Those cards are taken out of a normal seeded shoe and put on top, so the shoe still holds 416 cards, counts back to zero and keeps its cut card. Four files put the demonstration's hands on cue: 16 against a dealer 10 at a low count, the same hand at a high count, an insurance offer above a true count of +3, and a card that cannot be read. The high counts come only from cards the player can see, through warm-up rounds in which the dealer draws small cards and busts.

**Moves from the Engine.** The simulator carries out the Engine's commands in the format of the team's message contract (`contracts/simulator_command.example.json`), through `POST /api/command`. It checks each command as it would a button press: the seat must be the player's, and the move must be legal for the hand being played. A refused command returns the reason.

**Late bubbles.** On the live table, two cards sometimes land before a total bubble updates. A shoe file can name a card whose bubble keeps showing the old total until the next card lands. The unreadable-card demonstration uses this: the bubble stays at 5 after a 9 lands, then jumps to 17 after a 3. The Engine cannot tell which two cards made the jump, so it marks both uncertain and leaves them out of the count.

**Robot dealer and shuffle.** A robot dealer, built from plain three.js shapes with no outside models or artwork, stands behind the table. It reaches from the shoe towards each card as it is dealt. When the cut card comes out, it shuffles on screen: it collects the discard tray, riffles, and loads the new shoe. The discard tray empties as the shuffle starts, because that is how Recognition detects a new shoe. The robot uses none of the bubble colours (grey, green, dark red or black), and its hands stay behind the dealer's side of the felt while cards are dealt. A FanDuel live blackjack video (TTN, n.d.) was the reference for how a dealer stands and works behind the table. No casino branding or artwork was copied.

**Results.** The repository has 274 automated tests, and all of them pass, including the Simulator's own tests for shoes, rules, history, scripted shoes, late bubbles, the shuffle stages and Engine commands. End-to-end tests drive the team's Engine from the simulator's bubbles through the demonstration shoes. The Engine hit 16 against 10 at a true count of −0.12, stood at +0.62, and took insurance at +3.86. In the unreadable-card shoe it marked two cards uncertain and counted +1 against the simulator's +2, leaving both cards out as intended. With the robot on screen, Recognition's own evaluation found and read all 191 bubbles on 30 saved frames and found no false bubbles. The robot and shuffle animations were checked by eye in the browser, because the drawing has no automated tests. A full-shoe count comparison through Recognition still needs an unbroken capture, because the browser stops drawing a page while it is hidden.

# Work Plan

Clark Justine Lesigues owned Component 1, Simulator. The team planned 9.5 hours from November 18 to December 4, 2026. This contribution covers the scripted demo shoes, the Engine command interface, late bubbles, the robot dealer and shuffle animation, and their tests. Actual dates and hours: [__].

# Lessons Learned

A late bubble showed a limit of reading totals alone. When two hidden cards add up to more than 10, the jump is impossible for one card, so the Engine correctly marks both uncertain. When they add up to 10 or less, the jump looks like one card, and the Engine would record one wrong card with no warning. Only the card-picture backup can catch that case, and the late-bubble feature makes it easy to test.

Writing the failing test first caught mistakes early. The new shoe option first broke five existing restart tests, and one new test read a dealer total that the simulator does not report. Both were fixed before the code was committed. Measuring Recognition on the robot's frames also needed the browser window in front: a hidden page stops drawing, so frames are missed and a count comparison has gaps.

# References

Python Software Foundation. (n.d.). *random — Generate pseudo-random numbers* [Documentation]. https://docs.python.org/3/library/random.html

three.js authors. (n.d.). *three.js documentation* [Computer software documentation]. https://threejs.org/docs/

TTN. (n.d.). *FanDuel live blackjack review (live blackjack dealer in PA)* [Video]. YouTube. https://www.youtube.com/watch?v=Gmoflv-l0Xk
