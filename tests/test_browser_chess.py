import copy

import pytest

from experiments.browser_chess import validate_move, result_json


def position():
    return {"fen": "initial-observed-fen", "position_ply": 0, "turn": "w", "game_over": False,
            "legal": [{"uci": "e2e4"}, {"uci": "g1f3"}],
            "squares": [f + r for f in "abcdefgh" for r in "12345678"]}


def test_legal_choice_uses_exact_observed_position_without_changing_it():
    state = position()
    original = copy.deepcopy(state)
    validate_move("e2e4", state["position_ply"], state)
    assert state == original


@pytest.mark.parametrize("move", ["e2e5", "a9a1", "e4", "e7e8n", None, "e2e4;alert(1)"])
def test_illegal_or_unrepresentable_move_is_rejected(move):
    with pytest.raises(ValueError):
        validate_move(move, position()["position_ply"], position())


@pytest.mark.parametrize("change", [{"turn": "b"}, {"game_over": True},
    {"squares": []}, {"squares": ["a1"] * 64}])
def test_wrong_turn_finished_or_malformed_board_cannot_move(change):
    state = position() | change
    with pytest.raises(ValueError):
        validate_move("e2e4", state["position_ply"], state)


@pytest.mark.parametrize("version", [1, -1, None, "0", False])
def test_stale_or_malformed_position_version_cannot_move(version):
    with pytest.raises(ValueError, match="Stale"):
        validate_move("e2e4", version, position())


def test_failed_observation_is_not_treated_as_game_state():
    with pytest.raises(RuntimeError):
        result_json({"text": "TOOL ERROR: page missing"})
    assert result_json({"text": '### Result\n{"turn":"w"}\n### More'}) == {"turn": "w"}
