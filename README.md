<<<<<<< HEAD
# Pac-Man AI

## What this is

A Python and pygame maze game with six ghosts, four selectable search strategies, adaptive ghost features, and a graphical HUD.
The engine, AI, display, assets, and persistent game data are kept in separate folders.

## What you need and how to install

Use Python 3.13 or newer. This project was checked with Python 3.15.2 and pygame-ce 2.5.8.
The dependency file currently lists `pygame` and `pytest`; install them with:

```powershell
python -m pip install -r requirements.txt
```

The tested runtime reported pygame-ce 2.5.8. If the `pygame` install resolves to another pygame build, use `python -m pip install pygame-ce==2.5.8`.

## How to run

From this folder, run `python main.py`. Use `python main.py --windowed` to start resizable.
Use `python main.py --reset-history` to clear the learned Markov history at startup.
The game saves learned history periodically and when it exits.

Useful launch options include `--seed N`, `--tick-rate N`, `--tile-size N`, `--panel auto|side|bottom`, `--autostart`, `--no-anim`, `--no-fit`, `--shapes`, `--plain-walls`, and `--bg auto|procedural|image`. The tick rate also sets the timing used by the evolution and difficulty intervals.
Run `python main.py --help` for the current full option list.

## Controls

| Key | Action |
| --- | --- |
| Arrow keys or WASD | Start from READY and steer Pac-Man |
| P | Pause or resume |
| N | Advance while paused until Pac-Man moves |
| R | Restart the game |
| Esc | Quit |
| F11 | Toggle fullscreen |
| G | Toggle debug information |
| T | Toggle planned ghost paths |
| B | Toggle alignment overlay |
| Z | Toggle attack-zone display |
| C | Toggle checkpoint overlay |
| V | Toggle prediction visuals |
| M | Toggle Markov model overlay |
| U | Mute or unmute music |

## How the game works

### Ghosts and search

The first four ghosts are Blinky, Pinky, Inky, and Clyde. Their default strategies are BFS, DFS, UCS, and A* respectively. BFS and DFS search by step count; UCS and A* account for tile cost. Ghost 5 (Hicky) and Ghost 6 (Dicky) use the interceptor brain. Strategies are selected in `engine/config.py` and registered in `ai/registry.py`.

### Attack zones and takeover

The three square-distance zones are 5, 10, and 15 tiles, weighted 3, 2, and 1. Active released, non-frightened ghosts accumulate zone ticks; a 5-tile entry is counted once when a ghost crosses into that range. Interceptors are excluded from takeovers. Every 30 seconds, the game ranks eligible ghosts by weighted zone score and may let the lowest-scoring ghost use the highest-scoring ghost's search algorithm. If the strategy is already the same or the scores tie, no transfer occurs. An active takeover lasts for its configured flicker duration; the transferred ghost runs at 0.9 times its original speed during the takeover. The HUD shows the countdown and donor.

A separate 20-second difficulty check counts new entries into the 5-tile zone. If the interval count exceeds the threshold, difficulty increases by one level and ghosts gain a small speed increment. The interval count resets after every check; the timer advances only while the simulation is running. Normal ghost speed is capped against Pac-Man's current speed after the takeover multiplier and difficulty increment are applied. Frightened movement remains unchanged. The panel shows the interval count, threshold, remaining seconds, difficulty level, and fastest normal ghost speed against Pac-Man's speed. Speed-cap alerts appear once per ghost per run.

### Interceptor ghosts and prediction

Hicky and Dicky use checkpoints generated from maze junctions and a first/second-order Markov model trained on Pac-Man's observed turns. They predict up to 7 tiles ahead, route toward the predicted target with A*, then wander without immediately reversing when they reach it. Their learned history is stored in `data/markov_history.json`. They do not participate in the four-ghost takeover ranking.

### Alerts, panel, and prediction visuals

Important game events appear as brief text alerts over the grid. The HUD panel shows score, lives, ghost strategy and state, distances, search information, attack-zone information, difficulty, takeover status, events, and controls. Predicted paths use single yellow guide lines with animated pulses and target markers when prediction visuals are enabled.

## Settings you can change

The main settings are fields on `GameConfig` in `engine/config.py`.

| Setting | Default | Purpose |
| --- | --- | --- |
| `ghost_brains` | Blinky BFS, Pinky DFS, Inky UCS, Clyde A* | Initial search assignment |
| `ghost_speed_percent` | 70 | Normal ghost speed as a percent of Pac-Man |
| `ATTACK_RANGE_TILES` | `[5, 10, 15]` | Nested zone radii |
| `ZONE_WEIGHTS` | `[3, 2, 1]` | Zone score weights |
| `EVOLUTION_INTERVAL` | 30 seconds | Takeover evaluation interval |
| `FLICKER_DURATION` | 12 seconds | Takeover duration and transformation effect |
| `FLICKER_INTERVAL` | 0.2 seconds | Takeover color toggle interval |
| `TRANSFERRED_SPEED_MULTIPLIER` | 0.9 | Speed factor while taken over |
| `DIFFICULTY_CHECK_INTERVAL` | 20 seconds | Automatic difficulty evaluation interval |
| `ATTACK_EVENT_THRESHOLD` | 8 entries | Increase difficulty when an interval count exceeds this value |
| `GHOST_SPEED_INCREMENT` | 3 rate units | Difficulty increment per level |
| `DIFFICULTY_MAX_SPEED_RATIO` | 1.0 | Maximum ghost speed as a fraction of Pac-Man speed |
| `DIFFICULTY_AFFECTS_INTERCEPTORS` | `True` | Apply difficulty speed increase to Hicky and Dicky |
| `DIFFICULTY_RESET_ON_LEVEL_CHANGE` | `False` | Keep the level when starting a new level |
| `PREDICTION_HORIZON_TILES` | 7 | Interceptor prediction length |
| `PREDICTION_VISUALS_ENABLED` | `True` | Enable prediction animations |
| `MUSIC_ENABLED` / `MUSIC_VOLUME` | `True` / 0.45 | Music playback and volume |

Other animation, alert, learning, and persistence settings are listed in the same config class.

## Data files

| File | Purpose | Safe to delete? |
| --- | --- | --- |
| `data/checkpoints.json` | Generated maze checkpoint locations; regenerated if missing or stale | Yes, it is regenerated |
| `data/markov_history.json` | Learned Pac-Man turn history | Only if you want to erase learning; use `--reset-history` |
| `data/markov_history.bak` | Previous saved history copy | Keep as a recovery copy |
| `data/markov_history_old.json` | Older history copy | Keep unless you intentionally discard it |

## Folder layout

`engine/` contains game rules, state, maze logic, configuration, persistence, and metrics. `ai/` contains brains and search.
`gui/` contains pygame display and input. `maze/`, `assets/`, and `data/` contain layouts, media, and runtime data.
`tools/` contains standalone inspection and simulation utilities; `tests/` contains the project tests. See `PROJECT_MAP.txt` for every file.

## Troubleshooting

- **pygame is missing:** run `python -m pip install -r requirements.txt` in this folder.
- **The game does not start:** run `python --version` and `python -m pip show pygame-ce`; install pygame-ce 2.5.8 if needed.
- **Learned behavior seems old:** use `python main.py --reset-history` to reset it.
- **The window is too large:** launch with `--windowed`; use `--tile-size N` to set tile size.
- **Checkpoints regenerate:** the saved maze hash differs, or the checkpoint file is missing or invalid. The game regenerates it automatically.

## Developer checks

Run `pytest -q` for the existing tests. The command `python tools/check_maze.py maze/maze.txt` checks maze structure.
`python tools/search_demo.py` compares search strategies, and `python tools/plan_timing.py` measures planning time.
Use `python tools/check_log.py PATH` to inspect a session CSV produced by the session logger.

### Complete `GameConfig` defaults

All settings are defined in `engine/config.py`.

| Setting | Default | Purpose |
| --- | --- | --- |
| `lives` | `3` | Lives setting. |
| `pellet_score` | `10` | Pellet score setting. |
| `pacman_move_every` | `4` | Pacman move every setting. |
| `ghost_speed_percent` | `70` | Ghost speed percent setting. |
| `ghost_move_every` | `5` | Ghost move every setting. |
| `frightened_ghost_move_every` | `8` | Frightened ghost move every setting. |
| `release_ticks` | `[0, 80, 160, 240, 320, 400]` | Release ticks setting. |
| `power_pellet_score` | `50` | Power pellet score setting. |
| `power_duration_ticks` | `224` | Power duration ticks setting. |
| `power_flash_ticks` | `64` | Power flash ticks setting. |
| `ghost_respawn_ticks` | `96` | Ghost respawn ticks setting. |
| `ghost_eat_scores` | `[200, 400, 800, 1600]` | Ghost eat scores setting. |
| `ghosts_edible` | `True` | Ghosts edible setting. |
| `flee_radius` | `10` | Flee radius setting. |
| `frightened_brain` | `'frightened'` | Frightened brain setting. |
| `ghost_brains` | `{'blinky': 'bfs', 'pinky': 'dfs', 'inky': 'ucs', 'clyde': 'astar'}` | Ghost brains setting. |
| `seed` | `42` | Seed setting. |
| `ticks_per_second` | `32` | Ticks per second setting. |
| `replan_every_tiles` | `5` | Replan every tiles setting. |
| `replan_jitter_tiles` | `1` | Replan jitter tiles setting. |
| `strict_brains` | `False` | Strict brains setting. |
| `turn_buffer_ticks` | `10` | Turn buffer ticks setting. |
| `ATTACK_RANGE_TILES` | `[5, 10, 15]` | Attack range tiles setting. |
| `ZONE_WEIGHTS` | `[3, 2, 1]` | Zone weights setting. |
| `EVOLUTION_INTERVAL` | `30.0` | Evolution interval setting. |
| `DIFFICULTY_CHECK_INTERVAL` | `20.0` | Seconds between checks; simulation ticks pause with the game. |
| `ATTACK_EVENT_THRESHOLD` | `8` | Raise the difficulty when interval entries exceed this count. |
| `ATTACK_EVENT_LOW_THRESHOLD` | `4` | Legacy setting; the current difficulty check does not use it. |
| `ATTACK_EVENT_HIGH_THRESHOLD` | `12` | Legacy setting; the current difficulty check does not use it. |
| `GHOST_SPEED_INCREMENT` | `3.0` | Normal chase speed added per difficulty level. |
| `DIFFICULTY_MAX_SPEED_RATIO` | `1.0` | Clamped maximum speed relative to Pac-Man. |
| `DIFFICULTY_AFFECTS_INTERCEPTORS` | `True` | Whether difficulty speed changes include Hicky and Dicky. |
| `DIFFICULTY_RESET_ON_LEVEL_CHANGE` | `False` | Whether a level transition resets difficulty level. |
| `MIN_GHOST_SPEED_PERCENT` | `35.0` | Legacy setting; the current difficulty check does not lower speed. |
| `MUSIC_ENABLED` | `True` | Music enabled setting. |
| `MUSIC_VOLUME` | `0.45` | Music volume setting. |
| `MUSIC_DIFFICULTY_SLOW_MULTIPLIER` | `0.992` | Music difficulty slow multiplier setting. |
| `MUSIC_DIFFICULTY_SPEED_MULTIPLIER` | `1.012` | Music difficulty speed multiplier setting. |
| `MUSIC_MIN_PLAYBACK_RATE` | `0.75` | Music min playback rate setting. |
| `MUSIC_MAX_PLAYBACK_RATE` | `1.25` | Music max playback rate setting. |
| `MUSIC_CHUNK_SECONDS` | `0.25` | Music chunk seconds setting. |
| `FLICKER_DURATION` | `12.0` | Flicker duration setting. |
| `FLICKER_INTERVAL` | `0.2` | Flicker interval setting. |
| `TRANSFERRED_SPEED_MULTIPLIER` | `0.9` | Transferred speed multiplier setting. |
| `evolution_enabled` | `True` | Evolution enabled setting. |
| `ALERT_DURATION` | `2.5` | Alert duration setting. |
| `ALERT_STACK_WINDOW` | `2.0` | Alert stack window setting. |
| `ALERT_MAX_VISIBLE` | `4` | Alert max visible setting. |
| `ALERT_IN_DURATION` | `0.3` | Alert in duration setting. |
| `ALERT_OUT_DURATION` | `0.25` | Alert out duration setting. |
| `SHOW_ATTACK_ZONES` | `False` | Show attack zones setting. |
| `PREDICTION_HORIZON_TILES` | `7` | Prediction horizon tiles setting. |
| `CHECKPOINT_MIN_SPACING` | `5` | Checkpoint min spacing setting. |
| `CHECKPOINT_MIRROR` | `True` | Checkpoint mirror setting. |
| `INTERCEPTOR_FALLBACK_MIN_DISTANCE` | `3` | Interceptor fallback min distance setting. |
| `HISTORY_SAVE_INTERVAL` | `10.0` | History save interval setting. |
| `HISTORY_DECAY` | `0.98` | History decay setting. |
| `INTERCEPTOR_COLOR` | `(255, 255, 255)` | Interceptor color setting. |
| `PREDICTION_VISUALS_ENABLED` | `True` | Prediction visuals enabled setting. |
| `PRED_LINE_COLOR_G5` | `(255, 214, 64)` | Pred line color g5 setting. |
| `PRED_LINE_COLOR_G6` | `(255, 214, 64)` | Pred line color g6 setting. |
| `PRED_LINE_THICKNESS` | `2` | Pred line thickness setting. |
| `PRED_DRAW_ON_DURATION` | `0.35` | Pred draw on duration setting. |
| `PRED_HOLD_DURATION` | `1.2` | Pred hold duration setting. |
| `PRED_FADE_DURATION` | `0.6` | Pred fade duration setting. |
| `CHECKPOINT_PULSE_DURATION` | `0.5` | Checkpoint pulse duration setting. |
| `PRED_TRAIL_ENABLED` | `True` | Pred trail enabled setting. |
| `PRED_LABEL_ENABLED` | `False` | Pred label enabled setting. |
| `PRED_REFERENCE_TILE_SIZE` | `16` | Pred reference tile size setting. |
| `PRED_GLOW_MULTIPLIER` | `2.8` | Pred glow multiplier setting. |
| `PRED_OVERLAP_OFFSET` | `2.5` | Pred overlap offset setting. |
| `PRED_ARROW_SPACING_TILES` | `2` | Pred arrow spacing tiles setting. |
| `PRED_GUESS_ALPHA` | `210` | Pred guess alpha setting. |
| `PRED_LEARNED_MIN_ALPHA` | `140` | Pred learned min alpha setting. |
| `PRED_REPLACEMENT_FADE_DURATION` | `0.2` | Pred replacement fade duration setting. |
| `PRED_MARKER_PULSE_DURATION` | `0.8` | Pred marker pulse duration setting. |
| `PRED_RETARGET_FLASH_DURATION` | `0.25` | Pred retarget flash duration setting. |
| `PRED_TRAIL_ALPHA` | `65` | Pred trail alpha setting. |
| `PRED_LABEL_FONT_SCALE` | `0.68` | Pred label font scale setting. |
| `PRED_PULSE_MAX_RADIUS_TILES` | `1.25` | Pred pulse max radius tiles setting. |
| `PRED_DASH_LENGTH_TILES` | `0.42` | Pred dash length tiles setting. |
| `PRED_DASH_GAP_TILES` | `0.28` | Pred dash gap tiles setting. |
| `PRED_PULSE_ALPHA` | `190` | Pred pulse alpha setting. |
| `PRED_PULSE_INNER_ALPHA_SCALE` | `0.35` | Pred pulse inner alpha scale setting. |
| `PRED_GLOW_ALPHA_SCALE` | `0.35` | Pred glow alpha scale setting. |
| `PRED_DRAW_ON_ALPHA` | `0.92` | Pred draw on alpha setting. |
| `PRED_HEAD_ALPHA_BOOST` | `55` | Pred head alpha boost setting. |
| `PRED_HOLD_ALPHA_BASE` | `0.85` | Pred hold alpha base setting. |
| `PRED_HOLD_ALPHA_SWING` | `0.15` | Pred hold alpha swing setting. |
| `PRED_PULSE_ALPHA_BASE` | `0.5` | Pred pulse alpha base setting. |
| `PRED_PULSE_ALPHA_SWING` | `0.5` | Pred pulse alpha swing setting. |
| `PRED_MARKER_RADIUS_TILES` | `0.24` | Pred marker radius tiles setting. |
| `PRED_MARKER_RADIUS_SWING_TILES` | `0.08` | Pred marker radius swing tiles setting. |
| `PRED_TARGET_ALPHA_BASE` | `160` | Pred target alpha base setting. |
| `PRED_TARGET_ALPHA_SWING` | `95` | Pred target alpha swing setting. |
| `PRED_RETARGET_FLASH_ALPHA` | `220` | Pred retarget flash alpha setting. |
| `PRED_WANDER_DOT_COUNT` | `8` | Pred wander dot count setting. |
| `PRED_WANDER_RADIUS_TILES` | `0.48` | Pred wander radius tiles setting. |
| `PRED_CHEVRON_SIZE_TILES` | `0.12` | Pred chevron size tiles setting. |
| `PRED_LABEL_BACKGROUND_COLOR` | `(9, 12, 24)` | Pred label background color setting. |
| `PRED_LABEL_BACKGROUND_ALPHA` | `180` | Pred label background alpha setting. |
| `PRED_LABEL_MIN_FONT_SIZE` | `10` | Pred label min font size setting. |
| `PRED_LABEL_GHOST_OFFSET_TILES` | `0.75` | Pred label ghost offset tiles setting. |
| `DATA_DIR` | `'data'` | Data dir setting. |
| `CHECKPOINTS_FILE` | `'checkpoints.json'` | Checkpoints file setting. |
| `HISTORY_FILE` | `'markov_history.json'` | History file setting. |
| `HISTORY_BACKUP` | `'markov_history.bak'` | History backup setting. |
=======
# Pac-Man

A Pac-Man style game built with Python and Pygame, where each ghost uses a different search algorithm.

## Contents

- [The story](#the-story)
- [History of Pac-Man](#history-of-pac-man)
- [How the game works](#how-the-game-works)
- [Installation](#installation)
- [Run the game](#run-the-game)
- [Troubleshooting](#troubleshooting)

## Story behind the game

Pac-Man wakes up inside a maze with no memory of how he got there. The corridors are lined with pellets, and the only way forward is to eat every one of them.

He is not alone. Four ghosts patrol the maze, and each one hunts in its own way. Blinky checks every nearby path before looking farther. Pinky picks a route and follows it to the end before trying another. Inky counts the cost of every step. Clyde makes an educated guess about which way is closest.

A few power pellets are hidden in the maze. When Pac-Man eats one, the ghosts turn blue and the hunters become the hunted. It does not last long.

## History of Pac-Man

Pac-Man is an arcade game made by the Japanese company Namco and designed by Toru Iwatani. It was released in Japan in 1980 under the name *Puck Man*. Midway released it in North America as *Pac-Man*.

Iwatani wanted a non-violent game that would appeal to women as well as men, at a time when shooting games such as *Space Invaders* were popular. He has said that a pizza with a slice missing inspired the character's shape.

The four original ghosts are Blinky (red), Pinky (pink), Inky (blue) and Clyde (orange). The game became one of the most successful and recognisable arcade games ever made.

This project is a fan-made version for learning purposes and is not affiliated with Bandai Namco.

## How the game works

### Goal

Move Pac-Man through the maze and eat all the pellets without getting caught by a ghost.

### Maze

The maze is a grid. Each cell is a wall or an open path, and Pac-Man and the ghosts move from cell to cell.

### Ghosts

Each ghost treats the maze as a graph and searches it for a path to Pac-Man.

| Ghost | Algorithm | How it searches |
|---|---|---|
| Blinky | Breadth-First Search (BFS) | Explores level by level and finds the path with the fewest steps |
| Pinky | Depth-First Search (DFS) | Follows one branch as far as possible, so its path is often long |
| Inky | Uniform Cost Search (UCS) | Expands the cheapest path so far |
| Clyde | A* Search | Combines the cost so far with an estimate of the remaining distance |

These differ from the ghost behaviour in the original arcade game.

### Power pellets

Eating a power pellet turns the ghosts blue for a short time. They wander randomly and flee when Pac-Man is close.

## Installation

### 1. Install Python

Download Python 3 from [python.org/downloads](https://www.python.org/downloads/). On Windows, tick **Add Python to PATH** during setup.

Check the installation:

```bash
python --version
```

### 2. Download the project

Click **Code > Download ZIP** on this repository and extract it, or clone it with Git.

### 3. Install Pygame

```bash
python -m pip install pygame
```

## Run the game

Open a terminal in the project folder and run:

```bash
python main.py
```

On macOS or Linux, use `python3` instead of `python`.

## Troubleshooting

- **`python` is not recognized:** reinstall Python with **Add Python to PATH** ticked, or use `py` instead of `python` on Windows.
- **`No module named pygame`:** run `python -m pip install pygame` with the same Python command you use to start the game.
- **Pygame fails to install:** your Python version may be too new for the available Pygame builds. Use a slightly older Python 3 release.
>>>>>>> f1e4fc6085acaac71329187b255a4fb304b26edc
