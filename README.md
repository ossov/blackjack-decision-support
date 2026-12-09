# Blackjack Decision Support

A human-in-the-loop blackjack decision-support system, built for CST8327 (AI in Software Development), Algonquin College, Fall 2026.

The system reads a blackjack table from the screen, keeps a Hi-Lo count, suggests a bet size, recommends the best move, explains it out loud, and listens for the player's spoken move. The player makes every decision.

- **Stage 1 (committed):** works on our own browser-based table simulator, with every model running locally.
- **Stage 2 (attempted):** reads a real live-dealer table shown on screen. Advice only: on a real table the system never bets or clicks.

## Components

| # | Component | Folder | Owner |
|---|---|---|---|
| 1 | Simulator | `sim/` | Clark |
| 2 | Recognition | `bjds/recognise/` | Ethan O. |
| 3 | Engine | `bjds/engine/` | Liam |
| 4 | App (overlay) | `bjds/app/` | Ethan S. |
| 5 | Voice | `bjds/voice/` | Ayham |

## Working in this repository

1. Work only on your own branch, `dev/<your-name>`. Nobody commits directly to `main`.
2. Merge `main` into your branch before you start, and at least every two days.
3. Write the failing test first (see `CLAUDE.md`), then the code that passes it.
4. Commit small changes, naming the component first, for example `engine: add 12 v 3 count change`.
5. Push your branch and open a pull request into `main`. Another member reviews it, and GitHub Actions runs the tests.

## Setup

```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
pytest
```

## Running on Windows

On Windows the whole system runs: the simulator, Recognition, the Engine, Llama 3.2 and Voice. The one difference is how the advice is shown. The macOS overlay sits on the table; on Windows the App opens an ordinary window instead, with the same information: the count, the move in its button's colour, the advice sentence, your cards and the dealer's, the backup buttons for the moves allowed now (and their keys), the seat picker, Vision, History and Restart. **Keep the window beside the table, not over it**: unlike the overlay, it is in the screen capture Recognition reads. (On macOS, `--window` gives the same window.) The Windows steps have not been tried on a Windows PC yet.

1. Install [Python 3.12](https://www.python.org/downloads/) (tick "Add python.exe to PATH") and [Tesseract OCR](https://github.com/UB-Mannheim/tesseract/wiki) (Recognition's backup reader; add its install folder to PATH). For the generated advice, install [Ollama](https://ollama.com/download) and run `ollama pull llama3.2:3b`; without it the App uses its template sentences.
2. In PowerShell, in the repository folder (the `voice` extra downloads PyTorch and Whisper; leave it out, and add `--no-voice` below, to use the buttons only):
   ```powershell
   py -3.12 -m venv .venv
   .venv\Scripts\python -m pip install -e ".[dev,recognise,voice]"
   ```
3. **The simulator** opens the table in your browser:
   ```powershell
   .venv\Scripts\python -m sim.server --decision-seconds 20
   ```
4. **Everything else**, in a second PowerShell window:
   ```powershell
   .venv\Scripts\python -m bjds.app
   ```
   Pick your seat (4 unless you started the simulator with `--seat`), bet on the table (4 is the $10 chip, Enter deals), and on your turn say the move after the beep or use the window's buttons. If Windows display scaling is not 100%, the first run asks you to drag a box around the table (saved in `config/capture.json`). Windows' own speech voice says the move unless a Piper voice is in `models/piper/`. Close the window or press Ctrl+C to stop.
5. **Recognition on its own**, as a check: `.venv\Scripts\python -m bjds.recognise.live --check http://127.0.0.1:8765` shows each bubble boxed with the text read and the Engine's count beside the simulator's (green when they agree). **The Engine on its own**: `.venv\Scripts\python -m bjds.engine.demo --rounds 300`. **The tests**: `.venv\Scripts\python -m pytest -q`.

## Running the simulator

```bash
python -m sim.server              # play by hand, or let the Engine send moves
python -m sim.server --script     # default test script: same bet every round, plays itself
python -m sim.server --dataset    # also saves labelled card pictures to datasets/sim/
python -m sim.server --shoe sim/shoes/16v10_low.json --no-others   # a scripted demo shoe
```

- A shoe file in `sim/shoes/` lists the cards dealt first (`"first": ["10", "10", "6", ...]`) and a `"seed"`. Those cards are taken out of a normal seeded 8-deck shoe and put on top, so the shoe still holds 416 cards, counts back to 0 and keeps its cut card. Each file's `"about"` says what it shows and how to run it. Restart replays the same shoe.
- `"late_bubble": [4]` makes the bubble stay at the old total when the card at that place in `"first"` (counted from 0) lands, as on the live table when two cards land before the bubble updates. It catches up with the hand's next card, or when the hand finishes, and each late bubble is written to the history. `unreadable_card.json` uses it for the demo's card that cannot be read.
- The dealer is a robot drawn from plain three.js shapes (`sim/web/dealer.js`). It reaches from the shoe towards each card as it is dealt, its hand moving only between the shoe and the middle of the table, clear of every bubble, and when the cut card comes out it shuffles on screen: it collects the discard tray, riffles, then loads the shoe (the snapshot's `"shuffle"` gives the stage and progress). The tray empties as the shuffle starts, which is how Recognition spots a new shoe. The robot uses none of the bubble colours; with it on screen, Recognition found and read all 191 bubbles on 29 saved frames and found no false bubbles.
- The Engine's commands (`contracts/simulator_command.example.json`) are carried out with `POST /api/command`; `sim.client.send_command(command)` sends one from Python.
- Demo shoes: `16v10_low.json` (hit), `16v10_high.json` (stand), `insurance_tc3.json` (take insurance), `unreadable_card.json` (two uncertain cards left out of the count).

Open http://127.0.0.1:8765. Keys: Space pause, H/S/D/P hit/stand/double/split, Y/N insurance, 1–8 chips, Enter deal, T truth panel. The Restart button (click twice) starts a new game with a new random seed and history file, and saves the report for the shoe in progress.

- The table is a 3D scene drawn at 1920×1080. Its camera was fitted to the team's 1440p table recording, so the felt, seats, shoe and discard tray sit where they do in the footage (felt edge within about 20 px). All positions are in `config/layout_sim.json`, which Recognition also reads. The page shows the whole 16:9 video frame with the same margins as the live page, so the table lines up when you switch tabs; if your window differs, adjust the margins with `?inset=left,right,top,bottom` (CSS pixels).
- The Engine sends moves with `POST /api/action` and `{"action": "hit", "source": "engine"}`; `GET /api/state` returns the table.
- Each launch uses a new random shoe; the seed is printed and saved, and `--seed N` replays that exact game.
- Every card and move is written to the simulator history in `sim/history/` as JSON Lines (one event per line), with the running and true count after each card.
- When a shoe ends (or the simulator stops), a shoe report is written next to the history: `...-shoe01.json`. It holds the final running and true count, the highest and lowest true count, every rank seen, the cut card and penetration, the player's results, a count check, and one entry per round (count at the start and end, bet, cards, result).
- The left margin shows the simulator's true count (running count, true count, decks left, last card). It sits outside the table so Recognition can never read it; press T to hide it. Only face-up cards are counted, so the dealer's face-down card counts when it is turned over.
- Card pictures are saved in YOLO format with 10 classes: 2–9, 10 (10/J/Q/K) and A.

## Recognition (Component 2): reading the total bubbles

```bash
pip install -e ".[recognise]"      # and: brew install tesseract
python -m bjds.recognise.evaluate datasets/sim --unseen    # accuracy on frames saved by --dataset
python -m bjds.recognise.glyphs train datasets/sim --half   # rebuild the character classifier
```

- Bubbles are found by their measured colours (grey, green for the hand being played, dark red for a bust, black for the dealer) and given to the nearest seat; a split's right-hand bubble is hand 0.
- The text is read by a small character classifier trained on the simulator's labelled bubbles (`bjds/recognise/models/glyphs_sim.npz`); Tesseract is the backup when the classifier is unsure. Only bubbles whose pixels changed are read again.
- Measured on a fresh simulator session the classifier never saw (801 frames, 3,315 bubbles): 100% found and 100% read exactly, about 24 ms per frame; through a simulated Retina screen capture, 99.9%. Tesseract alone read 91.6% (it misses lone digits).
- Recognition + Engine together, replayed over 759 frames: all 556 dealt cards identified correctly and the running count matched the simulator's after every frame.
- Live view: `python -m bjds.recognise.live --check http://127.0.0.1:8765` opens a window showing each bubble found and the text read. The readings go through the Engine, and the window shows the Engine's running and true count; with `--check` it also shows the simulator's count (green when they agree, red when not) and marks misread bubbles. The first run asks you to drag a box around the video area (saved in `config/capture.json`).
- `python -m bjds.recognise.evaluate datasets/sim --count` replays saved frames through Recognition and the Engine and reports how often the Engine's count matches the simulator's.

## App (Component 4): the overlay, and everything with one command

Start the simulator on its own, then the whole system with one command (Recognition, the Engine,
the overlay and Voice):

```bash
pip install -e ".[recognise,app,voice]"                 # and: brew install ffmpeg portaudio
python -m sim.server --decision-seconds 20                # terminal 1; opens the table page
python -m bjds.app                                        # terminal 2: everything else
python -m bjds.app --no-voice                             # buttons and keys only
python -m bjds.app --no-llm                               # template sentences only (no language model)
python -m bjds.app.results                                # results tables for the last session
python -m bjds.app --autoplay --no-voice                  # simulator only: takes the advice itself (testing)
python -m bjds.app --real                                 # real table: advice only, nothing is ever sent
python -m bjds.app --visible                              # screenshots and recordings (OBS) see the overlay
python -m bjds.app --window                               # an ordinary window instead of the overlay (always on Windows)
```

- At launch the overlay asks which seat you are at: buttons 1-7 (or keys 1-7). The App advises and checks moves for that seat only, and gives no advice until you pick. The simulator is not told: start it in the same seat (`python -m sim.server --seat N`, default 4). `--autoplay` keeps seat 4.
- The App waits for the simulator if it is not running yet. In the simulator it reads the table wherever the page is (the page reports its position); on a real table it uses the saved area in `config/capture.json`.
- Voice loads Silero VAD and Whisper `base.en` at start-up (the model downloads once, about 145 MB). On your turn it speaks the advice, beeps, listens for hit, stand, double or split (yes or no for insurance), and the overlay shows what it heard. Piper speaks when its voice is in `models/piper/`; otherwise macOS `say` does. Speaking and listening take a few seconds, so `--decision-seconds 20` gives the simulator's timer more time.
- Each frame: screen capture -> Recognition (bubbles) -> Engine (cards, count, move) -> advice -> overlay (and Voice). The player's choice goes to the Engine, which checks it; in the simulator the Engine's command is then sent to the simulator. With `--real` nothing is sent and the simulator is never asked.
- The overlay is two floating panels in the top corners of the table, behind the dealer, clear of every bubble, seat, card, the timer and the stage text (`bjds/app/placement.py`). The left panel (count, bankroll, cards read, advice, "You chose: Hit") lets clicks pass through. The right panel holds the backup buttons, showing only what is allowed now; click it once and the keys work too (H S D P, Y N). There are no bet buttons: bet on the table; the card shows the suggested bet. Both panels are hidden from screen capture, so Recognition never reads them (measured: 0% of the overlay in an `mss` capture). For screenshots and recordings, `--visible` lets captures see both panels (not the Vision boxes, which sit on the bubbles); the App then paints the panels' area plain grey in its own capture before Recognition reads it. Measured on 300 saved simulator frames with the overlay drawn in: all 1,250 bubbles read exactly as without it.
- The advice sentence starts with the Engine's move. Llama 3.2 3B, run locally by Ollama (`ollama pull llama3.2:3b`; `--llm MODEL` for another, `--no-llm` for none), words move and insurance advice (bets keep the template): the template sentence shows at once and the model's sentence (about 0.2 s) replaces it only if it passes the check. A sentence that does not start with the move, names another move, contradicts the insurance answer, is not about insurance, uses a number the Engine did not give, leaves out the hand or swaps the hand and the dealer's card is rejected, and the template stays (logged with the sentence and why). The big bar always shows the Engine's move; the model's sentence is the line below it. Every sentence gives the true count as the overlay shows it ("true count is -0.40"); the Engine's own reason uses it rounded down, for its strategy tables. Voice says only the move ("Hit."), at once. Uncertain cards are not shown, only counted ("1 uncertain card (not counted)").
- **Simulator only:** Recognition does not read the game stage, discard tray or cut card from the screen yet, so in the simulator the App takes them from `GET /api/state` (`bjds/app/sim_hints.py`). Bubbles and cards always come from the screen. On a real table the stage comes from the screen only, so insurance and shuffles are not detected there yet.
- Session log: `logs/app-<date-time>.jsonl` (the Engine's events plus `app_advice`, `app_choice`, `app_voice_fallback` and an `app_summary` with frame timing and, in a fresh simulator, how often the count matched the simulator's). Ctrl+C prints the summary.
- Results tables: `python -m bjds.app.results [LOG]` (default: the newest session) compares the session with the simulator's history in `sim/history/` (found by time): cards read correctly, wrong, marked uncertain or missed, and the running count at each round start; plus frame time, how much advice the model worded and how fast (rejected sentences and model errors counted apart), and the player's choices (voice, button, refused, Voice fallbacks). Printed and saved as `logs/results-<session>.md`. `--no-sim` for a real table.

## Licence

This project is licensed under the GNU Affero General Public License v3.0 (see `LICENSE`).

### Third-party licences

| Library | Licence | Used for |
|---|---|---|
| Ultralytics YOLO | AGPL-3.0 | Card detector |
| Piper | GPL-3.0 | Text-to-speech |
| Whisper weights and `mlx-whisper` | MIT | Voice: hearing the move |
| `faster-whisper` (Windows) | MIT | Voice: hearing the move on Windows |
| Silero VAD | MIT | Voice: knowing when the player stopped talking |
| `sounddevice` | MIT | Voice: microphone and beeps |
| three.js (r170, in `sim/web/vendor/`) | MIT | 3D drawing of the simulated table |
| OpenCV (`opencv-python`) | Apache-2.0 | Recognition: finding bubbles; the live viewer window |
| NumPy | BSD-3-Clause | Image arrays and the character classifier |
| Tesseract 5 and `pytesseract` | Apache-2.0 | Recognition: backup text reader |
| `mss` | MIT | Recognition: screen capture |
| PyObjC (`pyobjc-framework-Cocoa`) | MIT | App: the overlay windows on macOS |
| tkinter (comes with Python; Tcl/Tk) | PSF, Tcl/Tk BSD-style | App: the window on Windows (or `--window`) |
| Ollama | MIT | App: runs the local model that words the advice |
| Llama 3.2 3B (downloaded by Ollama, not in this repository) | Llama 3.2 Community License | App: wording the advice sentence |

Any further library is added here, with its licence, before it is used.

## AI use

This project is built with Claude Code. Project instructions are in `CLAUDE.md`, and each member records the AI tools and prompts they used in `docs/ai_usage/`.
