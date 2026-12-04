import json

from engine.persistence import HistoryStore


def test_history_round_trip_backup_hash_reset_and_decay(tmp_path):
    path = tmp_path / "markov_history.json"
    backup = tmp_path / "markov_history.bak"
    store = HistoryStore(path, backup, "maze-a", decay=0.98)
    store.load()
    store.model.observe(7, "up", "left", 3)
    store.mark_changed()
    assert store.save()
    assert not list(tmp_path.glob("*.tmp"))

    store.model.observe(7, "up", "left", 3)
    store.mark_changed()
    store.save()
    path.write_text("{corrupt", encoding="utf-8")
    recovered = HistoryStore(path, backup, "maze-a")
    recovered.load()
    assert recovered.model.first_order[(7, "up")]["left"] == 1

    changed = HistoryStore(path, backup, "maze-b")
    changed.load()
    assert (tmp_path / "markov_history_old.json").exists()
    assert changed.games_played == 0
    changed.model.observe(1, "right", "down")
    changed.finish_game()
    assert changed.games_played == 1
    assert changed.model.first_order[(1, "right")]["down"] == 0.98
    changed.save()
    contents = json.loads(path.read_text(encoding="utf-8"))
    assert contents["games_played"] == 1
    assert set(tmp_path.glob("markov_history*.json")) == {path, tmp_path / "markov_history_old.json"}
    changed.reset()
    assert not backup.exists()
    assert changed.model.first_order == {}

