# AI use: Ethan O. (Recognition)

## Tools

- Claude Code (desktop app, Claude Opus 5.5), working in this repository with the
  project's `CLAUDE.md` rules and the pytest hook in `.claude/settings.json`. Every
  commit it made carries a `Co-Authored-By: Claude` line. I also used it for the
  research and design plan behind the proposal.

## What I asked for

### Planning and proposal

1. A research brief (`Assignment1/Fable Research Prompt - Blackjack Design Plan.md`): research
   and compare the options for each part (screen reading, card counting and strategy,
   local speech and language models, hardware timing), cite a source for every
   factual claim, label each claim Verified, Estimated or Unknown, and write one
   design plan without building anything.
2. A revision brief applying the team's decisions of 2026-11-11 to that plan:
   insurance by count, bet sizing, the voice beeps, the simulator first and the
   real table second, and recognition built text-first.
3. Claude Code turned the plan into the component list, the data flow diagram and
   round flowchart, the initial proposal and the final proposal, and set up the
   repository: folder structure, licence, `CLAUDE.md` and the test hook.

### Building

4. The first version of the table simulator (`sim/`), which Clark has owned since:
   an 8-deck game with other players, and a 3D page whose camera was fitted to our
   recording of the live table, so the felt, seats and bubbles sit where they do in
   the footage. I rejected the first, flat 2D version as unrealistic. Only the
   recording's picture was used: no casino branding, artwork or page code.
5. Recognition (`bjds/recognise/`): find each total bubble by its colour, read its
   text, and turn the bubbles into the table reading the Engine takes. Claude
   measured three readers on the simulator's labelled bubbles and recommended a
   small character classifier over Tesseract and Apple Vision (see below), which
   changed the proposal's Tesseract-first plan.
6. Merging Liam's Engine, then changing it to match rules measured on the live
   table: a bust shows its total (22-30), the dealer checks for blackjack only
   under an ace, and a soft total that drops its low value means the hand stood.

## How the output was checked

- Test-first, as `CLAUDE.md` asks: each change's failing tests were committed
  before the code that passes them (the `recognise:` and `engine:` commits).
- Text readers on the simulator's bubbles: Tesseract read 91.6% (it misses lone
  digits), Apple Vision 79%, the character classifier 99.8%. On a fresh simulator
  session it had never seen (801 frames, 3,315 bubbles) it found and read 100%, at
  about 24 ms per frame.
- Recognition and the Engine replayed together over 759 frames: all 556 dealt
  cards were identified correctly, and the running count matched the simulator's
  after every frame.

## Not done by AI

- Recording the live table footage the simulator and measurements were built from.
- The project's scope and order: simulator and local models first, the real table
  as a later attempt, advice only on a real table.
- Choosing what to keep from the design plan, and the decisions listed in the
  revision brief.
- Coordinating the team: splitting the work into the five parts and handing the
  simulator over to Clark.
- Reading and correcting the AI's proposals and diagrams before they were submitted.
- Testing by hand: running the simulator and the live Recognition viewer myself,
  judging the results by eye (I rejected the first, 2D simulator) and reporting
  what was wrong.

## Hours

About 15 to 25 hours in all, including planning meetings, the proposals,
the simulator and Recognition.
