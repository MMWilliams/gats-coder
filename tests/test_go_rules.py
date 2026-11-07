"""Independent, hand-constructed Go rule fixtures (not browser snapshots).

Acceptance matrix, established before implementation:
| Requirement/source | Check | Pass criterion |
| Capture/liberties/no suicide: LK Forge published rules | capture/suicide tests | Exact captured stones and unchanged illegal position |
| Simple ko: LK Forge published rules | ko shape and distant exchange | Immediate recapture refused; recapture after intervening moves allowed |
| Two passes end: LK Forge published rules | pass sequence | Placement resets pass count; terminal position refuses further moves |
| Area+7.5 scoring: LK Forge published rules | enclosed/mixed/empty boards | Hand-counted area totals; captures not double-counted |
| Untrusted move input, inferred integrity risk | invalid-input/atomicity tests | Reject malformed input without changing state |
| Durable game record, parent task | SGF coordinate/pass tests | Exact top-left coordinates and complete pass sequence |

Run: C:\\Users\\reese\\miniconda3\\python.exe -m pytest -q tests/test_go_rules.py
"""
import copy

import pytest

from experiments.go_rules import GoPosition


def stones(*rows):
    assert len(rows) == len(rows[0]) and all(len(r) == len(rows) for r in rows)
    return [{".": 0, "B": 1, "W": 2}[c] for row in rows for c in row]


def ko_position():
    return GoPosition(5, board=stones(
        ".BW..",
        "BW.W.",
        ".BW..",
        ".....",
        ".....",
    ))


def test_multi_stone_capture_and_prisoners_are_not_extra_area_points():
    game = GoPosition(5, board=stones(
        ".....",
        ".BB..",
        "BWW..",
        ".BB..",
        ".....",
    ))
    move = game.play(13)
    assert move == {"color": 1, "move": 13, "captured": [11, 12]}
    assert game.board[11:14] == [0, 0, 1]
    assert sum(x == 1 for x in game.board) == 6
    assert sum(x == 2 for x in game.board) == 0
    assert game.score()["black"] == 25
    assert game.score()["white"] == 7.5


def test_diagonal_stones_are_not_one_group():
    game = GoPosition(3, board=stones("WB.", ".W.", "..."))
    assert game.play(3)["captured"] == [0]
    assert game.board[4] == 2


def test_capture_can_make_an_otherwise_surrounded_placement_legal():
    game = ko_position()
    assert game.play(7)["captured"] == [6]
    assert game.board[7] == 1 and game.board[6] == 0


def test_suicide_is_rejected_without_state_changes():
    game = GoPosition(3, board=stones(".W.", "W.W", ".W."))
    before = copy.deepcopy(vars(game))
    with pytest.raises(ValueError, match="suicide"):
        game.play(4)
    assert vars(game) == before


def test_simple_ko_forbids_immediate_recapture_but_allows_later_recapture():
    game = ko_position()
    game.play(7)
    before = copy.deepcopy(vars(game))
    with pytest.raises(ValueError, match="ko"):
        game.play(6)
    assert vars(game) == before
    game.play(19)
    game.play(24)
    assert game.play(6)["captured"] == [7]
    assert game.board[6] == 2 and game.board[7] == 0


def test_pass_keeps_board_placement_resets_pass_count_two_passes_end():
    game = GoPosition(9)
    game.play(0)
    before = game.board
    assert game.play(None) == {"color": 2, "move": None, "captured": []}
    assert game.board == before and game.passes == 1
    game.play(2)
    assert game.passes == 0
    game.play(None)
    game.play(None)
    assert game.game_over and game.passes == 2 and game.ply == 5
    assert game.legal_moves() == []
    for move in (None, 3):
        with pytest.raises(ValueError, match="over"):
            game.play(move)


def test_legal_moves_include_pass_and_do_not_mutate_state():
    game = ko_position()
    game.play(7)
    before = copy.deepcopy(vars(game))
    legal = game.legal_moves()
    assert None in legal and 19 in legal
    assert 6 not in legal and 7 not in legal
    assert vars(game) == before


@pytest.mark.parametrize("move", [-1, 81, True, False, "0", 1.0, [], {}])
def test_untrusted_move_types_or_bounds_are_rejected_atomically(move):
    game = GoPosition(9)
    before = copy.deepcopy(vars(game))
    with pytest.raises(ValueError):
        game.play(move)
    assert vars(game) == before


def test_occupied_point_is_rejected_and_observation_copies_cannot_mutate_game():
    game = GoPosition(9)
    game.play(0)
    before = copy.deepcopy(vars(game))
    with pytest.raises(ValueError, match="occupied"):
        game.play(0)
    external_board = game.board
    external_board[0] = 2
    external_history = game.history
    external_history[0]["captured"].append(20)
    assert vars(game) == before


def test_empty_board_is_neutral_and_score_is_not_a_game_end_claim():
    game = GoPosition(9)
    score = game.score()
    assert score["black"] == 0 and score["white"] == 7.5
    assert score["neutral"] == 81 and score["result"] == "W+7.5"
    assert not game.game_over


def test_enclosed_eye_counts_as_territory_plus_stones():
    game = GoPosition(3, board=stones("BBB", "B.B", "BBB"))
    score = game.score()
    assert (score["black_stones"], score["black_territory"], score["black"]) == (8, 1, 9)
    assert score["white"] == 7.5 and score["result"] == "B+1.5"


def test_mixed_boundary_region_is_neutral_and_edges_enclose_area():
    game = GoPosition(5, board=stones(*([".B.W."] * 5)))
    score = game.score()
    assert score["black_stones"] == score["white_stones"] == 5
    assert score["black_territory"] == score["white_territory"] == 5
    assert score["neutral"] == 5
    assert (score["black"], score["white"], score["margin"], score["winner"]) == (10, 17.5, 7.5, 2)


def test_zero_komi_tie_and_board_size_19_supported():
    game = GoPosition(19, komi=0)
    assert len(game.board) == 361
    assert game.score()["result"] == "0" and game.score()["winner"] == 0
    game.play(360)
    assert game.board[-1] == 1


@pytest.mark.parametrize("kwargs", [
    {"size": 0}, {"size": True}, {"size": 9.0},
    {"komi": float("nan")}, {"komi": float("inf")}, {"komi": "7.5"},
    {"board": [0]}, {"board": [3] * 81}, {"turn": 0}, {"turn": True},
])
def test_malformed_initial_position_is_rejected(kwargs):
    with pytest.raises(ValueError):
        GoPosition(**kwargs)


def test_sgf_uses_top_left_coordinates_passes_and_result_only_when_known():
    game = GoPosition(9)
    assert "RE[" not in game.to_sgf()
    for move in (20, None, 0, None, None):
        game.play(move)
    sgf = game.to_sgf()
    assert "SZ[9]" in sgf and "KM[7.5]" in sgf
    assert ";B[cc];W[];B[aa];W[];B[]" in sgf
    assert "RE[B+73.5]" in sgf


def test_sgf_preserves_initial_setup_and_white_to_play():
    game = GoPosition(3, board=stones("B..", "...", "..W"), turn=2)
    sgf = game.to_sgf(result="W+T")
    assert "AB[aa]" in sgf and "AW[cc]" in sgf and "PL[W]" in sgf
    assert "RE[W+T]" in sgf
