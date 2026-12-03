# Pac-Man

A Pac-Man style game built with Python and Pygame, where each ghost uses a different search algorithm.

## Contents

- [The story](#the-story)
- [History of Pac-Man](#history-of-pac-man)
- [How the game works](#how-the-game-works)
- [Installation](#installation)
- [Run the game](#run-the-game)
- [Troubleshooting](#troubleshooting)

## The story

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
