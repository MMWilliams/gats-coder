"""Replay and cross-check a completed browser Go run without website/model calls."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import statistics

from experiments.browser_speed_go import MODEL, URL, check_chess, coord, terminal
from experiments.go_rules import GoPosition


def audit_saved_game(directory):
    directory = Path(directory)
    def read(name):
        return json.loads((directory / name).read_text(encoding="utf-8"))
    report = read("verification.json")
    saved = read("position.json")
    actions = read("moves.json")
    decisions = [json.loads(line) for line in (directory / "model-decisions.jsonl").read_text(encoding="utf-8").splitlines()]
    sgf = (directory / "game.sgf").read_text(encoding="utf-8")
    page = saved["page"]
    assert report["verified"] and report["model"] == MODEL and report["url"] == URL
    assert report["time_control"] == "untimed fast decisions"
    assert page["url"] == URL and terminal(page)
    assert check_chess(Path(report["after_chess"]))["completed"] == 10
    assert len(actions) == len(decisions) == report["model_moves"] == report["trusted_clicks"]
    assert actions, "A completed demonstration must contain actual model moves"
    assert f"SZ[{report['size']}]" in sgf and "KM[7.5]" in sgf
    assert "AB[" not in sgf and "AW[" not in sgf and "PL[" not in sgf
    sgf_moves = re.findall(r";(B|W)\[([a-z]{0,2})\]", sgf)
    assert len(sgf_moves) == len(saved["history"]) == report["plies"]
    replay = GoPosition(report["size"], 7.5)
    cursor = 0
    all_events = []
    for number, (action, decision) in enumerate(zip(actions, decisions), 1):
        assert replay.turn == 1 and not replay.game_over
        assert action["turn"] == number and decision["ply"] == replay.ply
        assert decision["model"] == MODEL and decision["seconds"] >= 0
        move = action["index"]
        assert move in replay.legal_moves(), "Saved Black move is illegal"
        assert decision["index"] == move
        assert json.loads(decision["response"])["move"] == decision["choice"] == action["model_move"] == coord(move, replay.size)
        assert action["decision_seconds"] == decision["seconds"]
        assert f"Ply: {replay.ply}." in decision["prompt"]
        assert decision["prompt"].split("Legal choices: ", 1)[1] == ", ".join(coord(i, replay.size) for i in replay.legal_moves())
        events = action["events"]
        assert len(events) == 1 and events[0]["trusted"] is True, "Each model action needs exactly one trusted click"
        if move is None:
            assert events[0]["pass"] is True and events[0]["index"] is None
        else:
            assert events[0]["pass"] is False and events[0]["index"] == str(move)
        all_events.extend(events)
        stop = action["ply_after"]
        assert stop - cursor in (1, 2)
        for ply in range(cursor, stop):
            entry = saved["history"][ply]
            color, point = sgf_moves[ply]
            decoded = None if not point else (ord(point[1]) - 97) * replay.size + ord(point[0]) - 97
            assert color == ("B" if replay.turn == 1 else "W")
            assert decoded == entry["move"]
            if ply == cursor:
                assert decoded == move
            actual = replay.play(decoded)
            assert actual == entry, "Saved capture history differs from independent replay"
        cursor = stop
        assert replay.board == action["board_after"]
        assert replay.turn == 1 or replay.game_over
    assert cursor == len(saved["history"])
    assert replay.game_over and replay.passes == 2
    assert replay.board == page["board"] and replay.size == page["size"]
    assert all_events == page["events"], "Terminal event stream differs from the recorded actions"
    for color, key in ((1, "black_captures"), (2, "white_captures")):
        assert sum(len(m["captured"]) for m in replay.history if m["color"] == color) == page[key]
    score = replay.score()
    assert report["score"] == score and report["result"] == score["result"]
    assert f"RE[{score['result']}]" in sgf
    numbers = [float(n) for n in re.findall(r"\d+(?:\.\d+)?", page["status"])]
    assert numbers == [score["margin"], max(score["black"], score["white"]), min(score["black"], score["white"])]
    assert page["status"].startswith("You win" if score["winner"] == 1 else "The AI wins")
    assert report["median_model_seconds"] == round(statistics.median(d["seconds"] for d in decisions), 3)
    assert report["elapsed_seconds"] >= sum(d["seconds"] for d in decisions) - .001
    assert (directory / "final.png").read_bytes().startswith(b"\x89PNG\r\n\x1a\n")
    return {"verified": True, "plies": replay.ply, "model_moves": len(decisions),
            "trusted_clicks": len(all_events), "score": score, "sgf_replayed": True,
            "model_responses_matched": True, "capture_history_matched": True,
            "chess_sequence_gate": True}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    result = audit_saved_game(args.directory)
    (args.directory / "artifact-checks.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(result), flush=True)


if __name__ == "__main__":
    main()
