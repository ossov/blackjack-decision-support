# AI use: Clark (Simulator)

## Tools

- Claude Code (desktop app, Claude Opus 5.5), working in this repository with the
  project's `CLAUDE.md` rules and the pytest hook in `.claude/settings.json`.

## What I asked for

1. Cloning the repository and explaining the project, the proposal and what each
   member had pushed, then turning my own list of simulator ideas (NPC players,
   realism, automatic shuffling, FanDuel as a reference, a robot dealer, a link to
   the Engine) into an ordered plan.
2. Checking whether the assignment allows using Claude for Git work. It does not
   forbid it, the proposal says AI tools are used openly, and the other members'
   commits already credit AI tools, so Claude made my commits. Every commit it
   made carries a `Co-Authored-By: Claude` line.
3. Scripted demo shoes (`sim/shoes/`, `python -m sim.server --shoe <file>`): a
   shoe file lists the cards dealt first, and the rest of a normal seeded 8-deck
   shoe follows, so it still holds 416 cards and counts back to 0. Three demo
   shoes: 16 against a 10 at a low count (hit), the same at a high count (stand),
   and insurance at a true count above +3.
4. Carrying out the Engine's commands in Liam's format from
   `contracts/simulator_command.example.json` (`Table.command`,
   `POST /api/command`, `sim.client.send_command`). I chose Liam's format over
   the simulator's own so the Engine did not have to change.
5. A late bubble for the unreadable-card demo (`"late_bubble"` in a shoe file):
   a card's bubble keeps the old total until the next card lands, as on the live
   table, so the Engine sees two cards at once and marks both uncertain.
6. The robot dealer and the shuffle animation (`sim/web/dealer.js`), using the
   FanDuel live blackjack video (TTN on YouTube) as a reference for how a dealer
   stands and works behind the table. Only ideas were taken from it: no casino
   branding, artwork or page code.

## How the output was checked

- Test-first, as `CLAUDE.md` asks: each feature's failing tests were committed
  before the code that passes them (see the `sim:` commits on `dev/clark`).
- The end-to-end tests in `tests/test_sim_engine_loop.py` drive Liam's real
  Engine from the simulator's bubbles: it hits 16 against 10 at a true count of
  -0.12, stands at +0.62 and takes insurance at +3.86, and its running count
  matches the simulator's. These passed on their first run because they check
  existing code working together, which the commit message says.
- Corrections made along the way: the new `--shoe` option first broke five
  existing restart tests (fixed in the code, not the tests), and one new test
  read a dealer total the simulator does not report (fixed before it was
  committed).
- The robot and shuffle were checked by eye in the browser (the drawing has no
  automated tests; two tests only check the page loads the robot's script).
  With the robot on screen, Recognition's own evaluation found and read all 191
  bubbles on 30 saved frames and found no false bubbles.

## Not done by AI

- Agreeing with Ethan O. that I take over the simulator, and choosing Liam's
  message format and solo-table demo shoes.
- <!-- TODO Clark: add anything you did or decided yourself, and your hours. -->
