Pac-Man Sprite Assets
======================

This folder holds PNG sprite images for ghosts and Pac-Man.
All image files are optional. If any file is missing, invalid, or corrupted,
the game falls back gracefully to procedural vector shapes.

Expected files:
- ghost_blinky.png        : Normal Blinky (drawn without eyes in the image)
- ghost_pinky.png         : Normal Pinky  (drawn without eyes in the image)
- ghost_inky.png          : Normal Inky   (drawn without eyes in the image)
- ghost_clyde.png         : Normal Clyde  (drawn without eyes in the image)
- ghost_white.png         : Shared white body for Hicky and Dicky (eyes are drawn by code)
- ghost_scared.png        : Frightened blue ghost body
- ghost_scared_flash.png  : Flashing ghost body at end of power period
- pacman_0.png .. 3.png   : Optional Pac-Man frames facing right (closed to wide)
- sprites.json            : Eye geometry calibration config

Format requirements:
- Square PNG with alpha channel (transparency)
- Minimum 64x64 px (128x128 or 256x256 recommended)
