import json
import pytest
from experiments.browser_speed_go import infer_reply, check_chess, coord
from experiments.audit_speed_go import audit_saved_game
from experiments.go_rules import GoPosition


def page(game):
    return {"board":game.board,"status":"Your move",
            "black_captures":sum(len(m["captured"]) for m in game.history if m["color"]==1),
            "white_captures":sum(len(m["captured"]) for m in game.history if m["color"]==2)}


def test_infer_actual_opponent_placement_and_pass():
    expected=GoPosition(9);observed=GoPosition(9)
    expected.play(40);observed.play(40);observed.play(20)
    infer_reply(expected,page(observed))
    assert expected.board==observed.board and expected.ply==2
    expected.play(50);observed.play(50);observed.play(None)
    infer_reply(expected,page(observed))
    assert expected.passes==1 and expected.turn==1


def test_end_requires_real_website_result():
    game=GoPosition(9);game.play(None);game.play(None)
    with pytest.raises(AssertionError): infer_reply(game,page(game))
    state=page(game)|{"status":"The AI wins by 7.5 — 7.5 to 0"}
    infer_reply(game,state)


def test_multiple_opponent_moves_and_bad_capture_count_rejected():
    game=GoPosition(9);game.play(40)
    state=page(game);state["board"][20]=state["board"][21]=2
    with pytest.raises(AssertionError):infer_reply(game,state)
    state=page(game);state["board"][20]=2;state["white_captures"]=10
    with pytest.raises(AssertionError):infer_reply(game,state)


def test_chess_sequence_gate_requires_ten_completed_results(tmp_path):
    path=tmp_path/"summary.json"
    games=[{"verified":True,"result":"1-0"} for _ in range(10)]
    path.write_text(json.dumps({"completed":9,"games":games[:9]}))
    with pytest.raises(AssertionError):check_chess(path)
    path.write_text(json.dumps({"completed":10,"games":games}))
    assert check_chess(path)["completed"]==10
    games[-1]["result"]="*"
    path.write_text(json.dumps({"completed":10,"games":games}))
    with pytest.raises(AssertionError):check_chess(path)


def test_go_coordinate_mapping_skips_i_and_preserves_top_left():
    assert coord(0,9)=="A9"
    assert coord(80,9)=="J1"
    assert coord(None,9)=="pass"


@pytest.fixture
def completed_artifacts(tmp_path):
    """Hand-counted empty-board two-pass fixture, not evidence of a real run."""
    chess = tmp_path / "chess.json"
    chess.write_text(json.dumps({"completed":10,"games":[{"verified":True,"result":"1-0"} for _ in range(10)]}))
    event = {"trusted":True,"index":None,"pass":True}
    score = {"black":0,"white":7.5,"black_stones":0,"white_stones":0,
             "black_territory":0,"white_territory":0,"neutral":81,
             "winner":2,"margin":7.5,"result":"W+7.5"}
    page = {"url":"https://lkforge.com/games/go/","size":9,"board":[0]*81,
            "status":"The AI wins by 7.5 — 7.5 to 0","black_captures":0,
            "white_captures":0,"events":[event]}
    records = {
        "verification.json":{"verified":True,"model":"huihui_ai/qwen3-abliterated:8b",
            "url":page["url"],"time_control":"untimed fast decisions","after_chess":str(chess),
            "model_moves":1,"trusted_clicks":1,"plies":2,"size":9,"score":score,
            "result":"W+7.5","median_model_seconds":.4,"elapsed_seconds":2},
        "position.json":{"page":page,"history":[{"color":1,"move":None,"captured":[]},{"color":2,"move":None,"captured":[]}]},
        "moves.json":[{"turn":1,"index":None,"model_move":"pass","decision_seconds":.4,
                      "events":[event],"ply_after":2,"board_after":[0]*81}],
    }
    for name, value in records.items():
        (tmp_path/name).write_text(json.dumps(value),encoding="utf-8")
    choice = {"ply":0,"model":"huihui_ai/qwen3-abliterated:8b","choice":"pass","index":None,
              "seconds":.4,"response":'{"move":"pass"}',
              "prompt":"Ply: 0.\nLegal choices: "+", ".join([coord(i,9) for i in range(81)]+["pass"])}
    (tmp_path/"model-decisions.jsonl").write_text(json.dumps(choice)+"\n",encoding="utf-8")
    (tmp_path/"game.sgf").write_text("(;GM[1]FF[4]SZ[9]KM[7.5]RU[Chinese]RE[W+7.5];B[];W[])\n")
    (tmp_path/"final.png").write_bytes(b"\x89PNG\r\n\x1a\nfixture")
    return tmp_path


def test_complete_saved_artifacts_replay(completed_artifacts):
    result = audit_saved_game(completed_artifacts)
    assert result["verified"] and result["sgf_replayed"]
    assert result["plies"] == 2 and result["score"]["white"] == 7.5


@pytest.mark.parametrize("file,path,value", [
    ("model-decisions.jsonl", ["response"], '{"move":"A9"}'),
    ("model-decisions.jsonl", ["ply"], 2),
    ("moves.json", [0,"events",0,"trusted"], False),
    ("moves.json", [0,"board_after",0], 1),
    ("position.json", ["history",0,"captured"], [0]),
    ("position.json", ["page","events"], []),
    ("position.json", ["page","status"], "Your move"),
    ("verification.json", ["score","black"], 81),
    ("verification.json", ["model_moves"], 0),
    ("chess.json", ["completed"], 9),
])
def test_artifact_audit_rejects_corrupted_evidence(completed_artifacts, file, path, value):
    artifact = completed_artifacts/file
    contents = json.loads(artifact.read_text())
    current = contents
    for key in path[:-1]:
        current = current[key]
    current[path[-1]] = value
    artifact.write_text(json.dumps(contents),encoding="utf-8")
    with pytest.raises(AssertionError):
        audit_saved_game(completed_artifacts)


def test_artifact_audit_rejects_sgf_that_does_not_match_history(completed_artifacts):
    path = completed_artifacts/"game.sgf"
    path.write_text(path.read_text().replace(";W[]", ";W[aa]"))
    with pytest.raises(AssertionError):
        audit_saved_game(completed_artifacts)
