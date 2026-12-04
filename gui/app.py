"""
gui/app.py – The pygame event loop and main window.

Contains zero game rules. Advances Game via fixed-timestep accumulator,
reads GameState, and renders smoothly with interpolation.
"""

from __future__ import annotations
import math
import sys
import pygame

from engine.game import Game
from engine.maze import Maze
from engine.metrics import bfs_distances
from engine.types import (
    DifficultyChanged, Direction, FrightenedEnded, FrightenedStarted, GameOver, GameWon,
    GhostSpeedCapped,
    GhostEaten, GhostReleased, LifeLost, PelletEaten, PowerPelletEaten,
    Status, TakeoverEnd, TakeoverStart, TakeoverSkipped, ZoneEntered,
)
from gui.animation import lerp_tile, move_progress
from gui.alerts import AlertManager
from gui.assets import AssetStore
from gui.background import draw_alignment_overlay, load_background
from gui.hud import HUD
from gui.input_tracker import InputTracker
from gui.layout import compute_layout, window_size
from gui.music import AdaptiveMusic
from gui.phases import PhaseStateMachine
from gui.prediction_visuals import PredictionVisuals
from gui.render import (
    GHOST_COLORS, build_wall_surface, draw_attack_zones, draw_debug_overlay,
    draw_door, draw_ghost, draw_message, draw_pacman, draw_paths,
    draw_pellets, draw_checkpoint_overlay, draw_model_overlay,
)

_KEY_TO_DIR: dict[int, Direction] = {
    pygame.K_UP:    Direction.UP,
    pygame.K_DOWN:  Direction.DOWN,
    pygame.K_LEFT:  Direction.LEFT,
    pygame.K_RIGHT: Direction.RIGHT,
    pygame.K_w:     Direction.UP,
    pygame.K_s:     Direction.DOWN,
    pygame.K_a:     Direction.LEFT,
    pygame.K_d:     Direction.RIGHT,
}

FPS = 60
HUD_RATIO = 7.5


def _init_windows_dpi() -> None:
    """Set Windows DPI awareness to prevent system scaling."""
    if sys.platform == "win32":
        try:
            import ctypes
            try:
                ctypes.windll.shcore.SetProcessDpiAwareness(2)
            except Exception:
                try:
                    ctypes.windll.shcore.SetProcessDpiAwareness(1)
                except Exception:
                    ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


def _get_desktop_size() -> tuple[int, int]:
    """Return primary desktop display resolution."""
    try:
        sizes = pygame.display.get_desktop_sizes()
        if sizes:
            return sizes[0]
    except Exception:
        pass
    info = pygame.display.Info()
    w = info.current_w if info.current_w > 0 else 1920
    h = info.current_h if info.current_h > 0 else 1080
    return w, h


def run(
    game: Game,
    maze: Maze,
    requested_tile_size: int | None = None,
    tick_rate: int = 32,
    animate: bool = True,
    auto_fit: bool = True,
    force_shapes: bool = False,
    plain_walls: bool = False,
    bg_mode: str = "auto",
    turn_buffer_ms: int = 300,
    autostart: bool = False,
    panel_mode: str = "auto",
    windowed: bool = False,
) -> None:
    """Run the Pac-Man game with pygame GUI."""
    _init_windows_dpi()
    pygame.init()

    # Configure engine turn buffer ticks
    game.config.turn_buffer_ticks = round(turn_buffer_ms / 1000.0 * tick_rate) if turn_buffer_ms > 0 else 0

    desk_w, desk_h = _get_desktop_size()

    # Window creation & layout
    if requested_tile_size is not None:
        # Override with fixed tile size
        tile_size = requested_tile_size
        win_w, win_h = window_size(tile_size, maze.rows, maze.cols, HUD_RATIO)
        screen = pygame.display.set_mode((win_w, win_h), pygame.RESIZABLE)
        is_fullscreen = False
    elif windowed:
        win_h = max(600, desk_h - 100)
        win_w = min(desk_w - 60, int(win_h * 1.5))
        screen = pygame.display.set_mode((win_w, win_h), pygame.RESIZABLE)
        is_fullscreen = False
    else:
        # Default: Fullscreen at desktop resolution
        win_w, win_h = desk_w, desk_h
        screen = pygame.display.set_mode((win_w, win_h), pygame.FULLSCREEN | pygame.RESIZABLE)
        is_fullscreen = True

    pygame.display.set_caption("Pac-Man AI – Adaptive Interceptors")
    clock = pygame.time.Clock()
    music = AdaptiveMusic(game.config)

    layout = compute_layout(win_w, win_h, maze.rows, maze.cols, panel_mode=panel_mode)
    tile_size = layout.tile
    print(f"Window: {win_w}x{win_h} (Fullscreen: {is_fullscreen}), Panel: {layout.panel_mode}, Tile size: {tile_size}px")

    # Assets & Background
    assets = AssetStore(tile=tile_size, force_shapes=force_shapes)
    if plain_walls:
        bg_surf = build_wall_surface(maze, tile_size)
        bg_label = "plain"
    else:
        bg_surf = load_background(maze, tile_size, bg_mode=bg_mode)
        bg_label = "image" if bg_mode == "image" else "procedural"

    # HUD renderer
    hud = HUD(tile_size)
    hud.update_layout(layout)

    font_debug = pygame.font.SysFont("monospace", layout.font_debug_size)
    font_big = pygame.font.SysFont("monospace", layout.big_font_size, bold=True)
    font_small = pygame.font.SysFont("monospace", layout.font_small_size)

    # State variables
    phase_machine = PhaseStateMachine(autostart=autostart)
    debug_on = False
    paths_on = False
    align_on = False
    zones_on = game.config.SHOW_ATTACK_ZONES
    checkpoints_on = False
    predictions_on = game.config.PREDICTION_VISUALS_ENABLED
    model_on = False
    tracker = InputTracker()
    if phase_machine.is_ready():
        tracker.clear()

    # Fixed timestep accumulator
    tick_interval = 1.0 / max(1, tick_rate)
    accumulator = 0.0

    recently_eaten_pellets: set[tuple[int, int]] = set()
    recent_events: list[str] = []
    alert_manager = AlertManager(game.config)
    prediction_visuals = PredictionVisuals(game.config)
    history = getattr(game, "history_store", None)
    if getattr(game, "history_message", None):
        alert_manager.push_alert(game.history_message, {"color": (255, 230, 120)})
    if getattr(game.checkpoints, "regenerated", False):
        alert_manager.push_alert("Checkpoints regenerated", {"color": (170, 205, 255)})
    history_save_elapsed = 0.0
    history_alert_elapsed = 60.0
    observed_retarget_serial = game.retarget_serial
    frame_elapsed = 0.0
    finished_game_saved = False
    released_ghosts: set[int] = set()

    # Visual eye direction easing per ghost: {ghost_id: (cur_x, cur_y)}
    ghost_eye_cur: dict[int, tuple[float, float]] = {i: (0.0, -1.0) for i in range(4)}
    ghost_eye_tgt: dict[int, tuple[float, float]] = {i: (0.0, -1.0) for i in range(4)}

    # Death freeze state
    death_freeze_active = False
    death_timer = 0.0
    death_total_time = 0.9
    death_snapshot_pacman: tuple[int, int] = (0, 0)
    death_snapshot_ghosts: tuple[tuple[int, int], ...] = ()

    # Cached maze distance map
    cached_dist_tick = -1
    cached_dist_map: dict[tuple[int, int], int] = {}

    def process_events(events: list) -> None:
        nonlocal death_freeze_active, death_timer, death_snapshot_pacman, death_snapshot_ghosts, finished_game_saved, observed_retarget_serial
        for ev in events:
            if isinstance(ev, PelletEaten):
                recently_eaten_pellets.add(ev.tile)
            elif isinstance(ev, PowerPelletEaten):
                recently_eaten_pellets.add(ev.tile)
                recent_events.append(f"t={game.state.tick} power pellet eaten")
                alert_manager.push_alert(
                    "Power pellet eaten",
                    {"color": (255, 220, 100), "center": True},
                )
            elif isinstance(ev, FrightenedStarted):
                recent_events.append(f"t={game.state.tick} ghosts frightened!")
                alert_manager.push_alert("Ghosts are frightened", {"color": (80, 200, 255)})
            elif isinstance(ev, FrightenedEnded):
                recent_events.append(f"t={game.state.tick} frightened ended")
                alert_manager.push_alert("Ghosts back to chase", {"color": (235, 235, 245)})
            elif isinstance(ev, GhostEaten):
                ghost = game.state.ghosts[ev.ghost_id]
                gname = ghost.name.capitalize()
                recent_events.append(f"t={game.state.tick} {gname} eaten +{ev.score}")
                alert_manager.push_alert(f"{gname} eaten (+{ev.score})", {"color": GHOST_COLORS[ev.ghost_id]})
                if ev.ghost_id in (4, 5):
                    prediction_visuals.clear_ghost(ev.ghost_id)
            elif isinstance(ev, GhostReleased):
                ghost = game.state.ghosts[ev.ghost_id]
                gname = ghost.name.capitalize()
                if ev.ghost_id in released_ghosts:
                    alert_manager.push_alert(f"{gname} returned from pen", {"color": GHOST_COLORS[ev.ghost_id]})
                    recent_events.append(f"t={game.state.tick} {gname} returned")
                else:
                    released_ghosts.add(ev.ghost_id)
                    alert_manager.push_alert(f"{gname} released", {"color": GHOST_COLORS[ev.ghost_id]})
                    recent_events.append(f"t={game.state.tick} {gname} released")
            elif isinstance(ev, ZoneEntered):
                ghost = game.state.ghosts[ev.ghost_id]
                alert_manager.push_alert(
                    f"{ghost.name.capitalize()} entered close zone",
                    {"color": GHOST_COLORS[ev.ghost_id]},
                )
            elif isinstance(ev, DifficultyChanged):
                music.adjust_for_difficulty(ev.direction)
                message = (
                    f"Difficulty up: level {game.state.difficulty_level} "
                    f"({ev.attack_events} entries)"
                )
                recent_events.append(f"t={game.state.tick} {message}")
                alert_manager.push_alert(
                    message,
                    {"color": (255, 190, 90), "center": True},
                )
            elif isinstance(ev, GhostSpeedCapped):
                recent_events.append(f"t={game.state.tick} {ev.ghost_name} at max speed")
                alert_manager.push_alert(
                    f"{ev.ghost_name.capitalize()} at max speed",
                    {"color": GHOST_COLORS[ev.ghost_id]},
                )
            elif isinstance(ev, TakeoverStart):
                recent_events.append(
                    f"EVOLVE: {ev.victim_name} {ev.victim_algo.upper()} -> "
                    f"{ev.donor_algo.upper()} from {ev.donor_name}"
                )
                alert_manager.push_alert(
                    f"{ev.victim_name.capitalize()} took {ev.donor_algo.upper()} from {ev.donor_name.capitalize()}",
                    {"color": GHOST_COLORS[ev.victim_id], "center": True},
                )
                alert_manager.push_alert(
                    f"{ev.victim_name.capitalize()} flicker started",
                    {"color": GHOST_COLORS[ev.victim_id]},
                )
            elif isinstance(ev, TakeoverEnd):
                gname = ev.victim_name.capitalize()
                recent_events.append(f"t={game.state.tick} {gname} flicker ended")
                alert_manager.push_alert(f"{gname} flicker ended", {"color": GHOST_COLORS[ev.victim_id]})
            elif isinstance(ev, TakeoverSkipped):
                recent_events.append(f"t={game.state.tick} evolution skipped: {ev.reason}")
                short_reason = ev.reason.replace("eligible ", "").replace("ghosts", "ghosts")
                alert_manager.push_alert(f"Evolution skipped: {short_reason[:22]}", {"color": (245, 190, 95)})
            elif isinstance(ev, LifeLost):
                gname = (
                    game.state.ghosts[ev.ghost_id].name.capitalize()
                    if ev.ghost_id is not None and 0 <= ev.ghost_id < len(game.state.ghosts)
                    else "Ghost"
                )
                recent_events.append(f"t={game.state.tick} life lost ({gname})")
                alert_manager.push_alert(
                    "Pac-Man lost a life",
                    {"color": (255, 120, 120), "center": True},
                )
                tracker.clear()
                prediction_visuals.clear()
                observed_retarget_serial = game.retarget_serial
                death_freeze_active = True
                death_timer = death_total_time
                death_snapshot_pacman = ev.pacman_pos or game.state.pacman.pos
                death_snapshot_ghosts = ev.ghost_positions or tuple(g.pos for g in game.state.ghosts)
                break
            elif isinstance(ev, GameWon):
                recent_events.append(f"t={game.state.tick} YOU WIN!")
                alert_manager.push_alert(
                    "Level complete!",
                    {"color": (100, 245, 150), "center": True},
                )
                if history is not None and not finished_game_saved:
                    history.finish_game()
                    history.save(force=True)
                    finished_game_saved = True
            elif isinstance(ev, GameOver):
                recent_events.append(f"t={game.state.tick} GAME OVER")
                alert_manager.push_alert(
                    "Game over",
                    {"color": (255, 120, 120), "center": True},
                )
                if history is not None and not finished_game_saved:
                    history.finish_game()
                    history.save(force=True)
                    finished_game_saved = True

    def _apply_layout(w: int, h: int) -> None:
        nonlocal layout, tile_size, bg_surf, font_debug, font_big, font_small
        layout = compute_layout(w, h, maze.rows, maze.cols, panel_mode=panel_mode)
        tile_size = layout.tile
        assets.rescale(tile_size)
        hud.update_layout(layout)
        font_debug = pygame.font.SysFont("monospace", layout.font_debug_size)
        font_big = pygame.font.SysFont("monospace", layout.big_font_size, bold=True)
        font_small = pygame.font.SysFont("monospace", layout.font_small_size)
        if plain_walls:
            bg_surf = build_wall_surface(maze, tile_size)
        else:
            bg_surf = load_background(maze, tile_size, bg_mode=bg_mode)

    while True:
        frame_dt = min(0.1, clock.tick(FPS) / 1000.0)
        frame_elapsed += frame_dt
        history_save_elapsed += frame_dt
        history_alert_elapsed += frame_dt

        step_once = False
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                if history is not None:
                    history.save()
                music.stop()
                pygame.quit()
                sys.exit()

            elif event.type == pygame.VIDEORESIZE and not is_fullscreen:
                win_w, win_h = event.w, event.h
                screen = pygame.display.set_mode((win_w, win_h), pygame.RESIZABLE)
                _apply_layout(win_w, win_h)

            elif event.type == pygame.KEYDOWN:
                if event.key == pygame.K_ESCAPE:
                    if history is not None:
                        history.save()
                    music.stop()
                    pygame.quit()
                    sys.exit()
                elif event.key == pygame.K_F11:
                    is_fullscreen = not is_fullscreen
                    if is_fullscreen:
                        desk_w, desk_h = _get_desktop_size()
                        screen = pygame.display.set_mode((desk_w, desk_h), pygame.FULLSCREEN | pygame.RESIZABLE)
                        win_w, win_h = desk_w, desk_h
                    else:
                        desk_w, desk_h = _get_desktop_size()
                        win_h = max(600, desk_h - 100)
                        win_w = min(desk_w - 60, int(win_h * 1.5))
                        screen = pygame.display.set_mode((win_w, win_h), pygame.RESIZABLE)
                    _apply_layout(win_w, win_h)
                elif event.key == pygame.K_p:
                    if phase_machine.is_running() or phase_machine.is_paused():
                        if history is not None:
                            history.save()
                        phase_machine.on_pause_toggle()
                        tracker.clear()
                        if phase_machine.is_running():
                            accumulator = 0.0
                            recent_events.append("Game resumed")
                            alert_manager.push_alert("Game resumed", {"color": (130, 225, 255)})
                        else:
                            recent_events.append("Game paused")
                            alert_manager.push_alert("Game paused", {"color": (130, 225, 255)})
                elif event.key == pygame.K_r:
                    if history is not None:
                        history.save()
                    game.reset()
                    music.restart()
                    prediction_visuals.clear()
                    observed_retarget_serial = game.retarget_serial
                    finished_game_saved = False
                    phase_machine.on_restart()
                    tracker.clear()
                    accumulator = 0.0
                    death_freeze_active = False
                    recently_eaten_pellets.clear()
                    recent_events.clear()
                    released_ghosts.clear()
                    alert_manager.clear()
                    alert_manager.push_alert("Game restarted", {"color": (130, 225, 255)})
                elif event.key == pygame.K_g:
                    debug_on = not debug_on
                elif event.key == pygame.K_t:
                    paths_on = not paths_on
                elif event.key == pygame.K_b:
                    align_on = not align_on
                elif event.key == pygame.K_z:
                    zones_on = not zones_on
                elif event.key == pygame.K_c:
                    checkpoints_on = not checkpoints_on
                elif event.key == pygame.K_v:
                    predictions_on = not predictions_on
                elif event.key == pygame.K_m:
                    model_on = not model_on
                elif event.key == pygame.K_u:
                    muted = music.toggle_mute()
                    music_status = "muted" if muted else "on"
                    recent_events.append(f"Music {music_status}")
                    alert_manager.push_alert(f"Music {music_status}", {"color": (170, 220, 255)})
                elif event.key == pygame.K_n and phase_machine.is_paused():
                    step_once = True
                elif event.key in _KEY_TO_DIR:
                    if phase_machine.is_ready():
                        tracker.press(_KEY_TO_DIR[event.key])
                        phase_machine.on_direction_pressed()
                    elif phase_machine.is_running() and not death_freeze_active:
                        tracker.press(_KEY_TO_DIR[event.key])

            elif event.type == pygame.KEYUP:
                if event.key in _KEY_TO_DIR:
                    tracker.release(_KEY_TO_DIR[event.key])

        alert_manager.update(
            frame_dt,
            paused=phase_machine.is_paused() or phase_machine.is_ready() or death_freeze_active,
        )

        if history is not None and history_save_elapsed >= game.config.HISTORY_SAVE_INTERVAL:
            history_save_elapsed = 0.0
            if history.save() and history_alert_elapsed >= 60.0:
                alert_manager.push_alert("History saved", {"color": (185, 225, 255)})
                history_alert_elapsed = 0.0

        # Handle death freeze
        if death_freeze_active:
            death_timer -= frame_dt
            if death_timer <= 0.0:
                death_freeze_active = False
                phase_machine.on_death_freeze_complete()
                tracker.clear()
                accumulator = 0.0

        # Step game physics
        if phase_machine.is_running() and not death_freeze_active:
            accumulator += frame_dt
            while accumulator >= tick_interval:
                accumulator -= tick_interval
                recently_eaten_pellets.clear()
                dir_to_step = tracker.next_direction()
                evts = game.step(dir_to_step)
                process_events(evts)
                if death_freeze_active:
                    phase_machine.on_life_lost()
                    tracker.clear()
                    break

        elif step_once and not death_freeze_active:
            # Section 3.4: advance until Pac-Man moves, at most pacman_move_every ticks
            max_steps = max(1, game.config.pacman_move_every)
            old_pos = game.state.pacman.pos
            for _ in range(max_steps):
                recently_eaten_pellets.clear()
                dir_to_step = tracker.next_direction()
                evts = game.step(dir_to_step)
                process_events(evts)
                if game.state.pacman.pos != old_pos or death_freeze_active:
                    if death_freeze_active:
                        phase_machine.on_life_lost()
                        tracker.clear()
                    break

        if game.retarget_serial != observed_retarget_serial:
            observed_retarget_serial = game.retarget_serial
            checkpoint_id = game.last_prediction_checkpoint
            if checkpoint_id is not None:
                center = tuple(game.checkpoints.checkpoints[checkpoint_id]["center"])
                prediction_visuals.on_checkpoint(center)
            for ghost_id in (4, 5):
                path = game.interceptor_paths.get(ghost_id, [])
                target = game.interceptor_targets.get(ghost_id)
                info = game.interceptor_prediction_info.get(ghost_id)
                if path and target is not None and info is not None:
                    prediction_visuals.on_prediction(ghost_id, path, target, info)

        visuals_paused = phase_machine.is_paused() or phase_machine.is_ready() or death_freeze_active
        prediction_visuals.update(0.0 if visuals_paused else frame_dt, game.state.ghosts)
        music.update(
            paused=(
                phase_machine.is_paused()
                or death_freeze_active
                or game.state.status != Status.RUNNING
            ),
        )

        # Alpha fraction
        if not animate:
            alpha = 1.0
        elif phase_machine.is_ready() or phase_machine.is_paused() or death_freeze_active:
            alpha = 1.0 if step_once else 0.0
        else:
            alpha = min(0.999, max(0.0, accumulator / tick_interval))

        # Update eye easing targets
        for ghost in game.state.ghosts:
            gid = ghost.id
            dr = ghost.pos[0] - ghost.move_from[0]
            dc = ghost.pos[1] - ghost.move_from[1]
            if dr != 0 or dc != 0:
                mag = math.hypot(dc, dr)
                ghost_eye_tgt[gid] = (dc / mag, dr / mag)
            # Ease towards target
            cx, cy = ghost_eye_cur.get(gid, (0.0, -1.0))
            tx, ty = ghost_eye_tgt.get(gid, (0.0, -1.0))
            ease_rate = min(1.0, frame_dt / 0.15)
            ghost_eye_cur[gid] = (cx + (tx - cx) * ease_rate, cy + (ty - cy) * ease_rate)

        # Recompute distance map on tick change
        if game.state.tick != cached_dist_tick:
            cached_dist_map = bfs_distances(maze, game.state.pacman.pos)
            cached_dist_tick = game.state.tick

        # --- RENDERING ---
        state = game.state
        screen.fill((0, 0, 0))

        maze_sub = screen.subsurface(pygame.Rect(layout.maze_rect.x, layout.maze_rect.y, layout.maze_rect.w, layout.maze_rect.h))

        # 1. Base walls / Background
        maze_sub.blit(bg_surf, (0, 0))

        if zones_on:
            draw_attack_zones(
                maze_sub,
                state.pacman.pos,
                game.config.ATTACK_RANGE_TILES,
                tile_size,
            )

        # 2. Door line (if plain walls)
        if plain_walls:
            draw_door(maze_sub, maze, tile_size)

        if checkpoints_on:
            draw_checkpoint_overlay(maze_sub, game.checkpoints, tile_size, font_debug)

        # 3. Path overlay
        if paths_on and not death_freeze_active:
            draw_paths(maze_sub, game.brains, state, tile_size)

        # 4. Pellets
        pac_period = max(1, state.pacman.last_move_period)
        if animate and not death_freeze_active:
            pac_prog = move_progress(state.pacman.last_move_tick, state.tick, alpha, pac_period)
        else:
            pac_prog = 1.0
        draw_pellets(maze_sub, state, recently_eaten_pellets, pac_prog, tile_size)

        if predictions_on:
            prediction_visuals.draw_under(
                maze_sub, tile_size, state.pacman.pos, state.ghosts, game.brains,
                {
                    ghost_id: game.target_for_ghost(ghost_id)
                    for ghost_id in (4, 5)
                    if ghost_id < len(state.ghosts) and state.ghosts[ghost_id].released
                },
            )
        if model_on:
            draw_model_overlay(
                maze_sub, game.markov_model, game._active_checkpoint,
                game._active_arrival, game._previous_checkpoint, font_small,
            )

        # 5. Ghosts
        # Flash state check (Prompt 3 Section 5.4)
        is_flash = (
            state.power_ticks_left > 0
            and state.power_ticks_left <= game.config.power_flash_ticks
            and ((state.power_ticks_left // 8) % 2 == 1)
        )

        flash_ticks = max(1, round(game.config.FLICKER_INTERVAL * game.config.ticks_per_second))

        if death_freeze_active:
            for i, pos in enumerate(death_snapshot_ghosts):
                if i < len(state.ghosts):
                    draw_ghost(
                        maze_sub,
                        state.ghosts[i],
                        (float(pos[0]), float(pos[1])),
                        tile_size,
                        assets,
                        (0.0, -1.0),
                        False,
                        engine_tick=state.tick,
                        flash_ticks=flash_ticks,
                    )
        else:
            for ghost in state.ghosts:
                period = max(1, ghost.last_move_period)
                if animate:
                    g_prog = move_progress(ghost.last_move_tick, state.tick, alpha, period)
                else:
                    g_prog = 1.0
                g_interp = lerp_tile(ghost.move_from, ghost.pos, g_prog)
                eye_vec = ghost_eye_cur.get(ghost.id, (0.0, -1.0))
                draw_ghost(
                    maze_sub,
                    ghost,
                    g_interp,
                    tile_size,
                    assets,
                    eye_vec,
                    is_flash,
                    engine_tick=state.tick,
                    flash_ticks=flash_ticks,
                )

        # 6. Pac-Man
        if death_freeze_active:
            death_frac = 1.0 - (death_timer / death_total_time)
            draw_pacman(
                maze_sub,
                (float(death_snapshot_pacman[0]), float(death_snapshot_pacman[1])),
                Direction.UP,
                1.0,
                False,
                tile_size,
                assets,
                death_fraction=death_frac,
            )
        else:
            pac_interp = lerp_tile(state.pacman.move_from, state.pacman.pos, pac_prog)
            is_moving = (state.pacman.pos != state.pacman.move_from) and (pac_prog < 1.0)
            draw_pacman(
                maze_sub,
                pac_interp,
                state.pacman.direction,
                pac_prog,
                is_moving,
                tile_size,
                assets,
            )

        # 7. Alignment overlay (toggle B)
        if align_on:
            draw_alignment_overlay(maze_sub, maze, tile_size)

        # 9. Debug overlay (toggle G)
        if debug_on:
            draw_debug_overlay(maze_sub, state, maze, tile_size, font_debug, game.brains, clock.get_fps())

        if predictions_on:
            prediction_visuals.draw_over(maze_sub, tile_size, state.pacman.pos, state.ghosts)

        # Toasts render above every in-grid layer and never intercept input.
        alert_manager.draw(maze_sub, tile_size)

        # 10. Monospace HUD
        pacman_speed_rate = game._pacman_speed_rate(state)
        ghost_speed_rate = max(
            (
                game._rate_at_difficulty(state, ghost, state.difficulty_level)
                for ghost in state.ghosts
            ),
            default=0,
        )
        hud.draw(
            surface=screen,
            state=state,
            maze=maze,
            brains=game.brains,
            hud_height=layout.panel_rect.h,
            paused=phase_machine.is_paused() or phase_machine.is_ready(),
            paths_on=paths_on,
            debug_on=debug_on,
            anim_on=animate,
            align_on=align_on,
            sprites_on=not force_shapes,
            bg_mode_label=bg_label,
            recent_events=recent_events,
            tick_rate=tick_rate,
            config=game.config,
            dist_map=cached_dist_map,
            layout=layout,
            zones_on=zones_on,
            prediction_info=game.interceptor_prediction_info,
            prediction_visuals_on=predictions_on,
            music_rate=music.playback_rate,
            music_enabled=music.is_playing_enabled,
            ghost_speed_rate=ghost_speed_rate,
            pacman_speed_rate=pacman_speed_rate,
        )

        # 11. Won / Lost / Ready banner overlay
        if phase_machine.is_ready():
            blink = ((pygame.time.get_ticks() // 450) % 2) == 0
            if blink:
                draw_message(
                    screen,
                    "READY!",
                    "PRESS AN ARROW KEY OR WASD TO START",
                    win_w,
                    win_h,
                    font_big,
                    font_small,
                )
        elif phase_machine.is_paused():
            draw_message(screen, "PAUSED", "Press P to resume, R to restart", win_w, win_h, font_big, font_small)
        elif state.status == Status.WON:
            draw_message(screen, "YOU WIN!", "Press R to restart", win_w, win_h, font_big, font_small)
        elif state.status == Status.LOST and not death_freeze_active:
            draw_message(screen, "GAME OVER", "Press R to restart", win_w, win_h, font_big, font_small)

        pygame.display.flip()
