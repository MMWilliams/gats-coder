"""Independent rules verifier for browser Go games, without move selection.

Flat boards use top-left row-major indexes: 0=empty, 1=Black, 2=White.
Rules match https://lkforge.com/games/go/: no suicide, simple ko, two passes,
and Chinese area scored exactly as the board stands (no dead-stone removal).
This intentionally is not a positional-superko or Japanese-scoring engine.
"""
from __future__ import annotations

import math


class GoPosition:
    def __init__(self, size=9, komi=7.5, *, board=None, turn=1):
        if type(size) is not int or not 2 <= size <= 25:
            raise ValueError("board size must be an integer from 2 through 25")
        if type(komi) not in (int, float) or not math.isfinite(komi):
            raise ValueError("komi must be a finite number")
        if type(turn) is not int or turn not in (1, 2):
            raise ValueError("turn must be 1 (Black) or 2 (White)")
        board = [0] * (size * size) if board is None else list(board)
        if len(board) != size * size or any(type(v) is not int or v not in (0, 1, 2) for v in board):
            raise ValueError("board must contain exactly size squared values of 0, 1 or 2")
        self.size = size
        self.komi = float(komi)
        self.turn = turn
        self.passes = 0
        self._board = board
        self._initial_board = tuple(board)
        self._initial_turn = turn
        self._history = []
        self._ko_forbidden = None

    @property
    def board(self):
        return self._board.copy()

    @property
    def history(self):
        return [dict(entry, captured=entry["captured"].copy()) for entry in self._history]

    @property
    def ply(self):
        return len(self._history)

    @property
    def game_over(self):
        return self.passes >= 2

    def _neighbors(self, point):
        row, col = divmod(point, self.size)
        if row:
            yield point - self.size
        if row + 1 < self.size:
            yield point + self.size
        if col:
            yield point - 1
        if col + 1 < self.size:
            yield point + 1

    def _group(self, board, point):
        color = board[point]
        members, liberties = {point}, set()
        pending = [point]
        while pending:
            for neighbor in self._neighbors(pending.pop()):
                if not board[neighbor]:
                    liberties.add(neighbor)
                elif board[neighbor] == color and neighbor not in members:
                    members.add(neighbor)
                    pending.append(neighbor)
        return members, liberties

    def _candidate(self, point):
        if type(point) is not int or not 0 <= point < self.size * self.size:
            raise ValueError("move must be an in-bounds integer index or None for pass")
        if self._board[point]:
            raise ValueError("point is occupied")
        board = self._board.copy()
        board[point] = self.turn
        captured = set()
        checked = set()
        for neighbor in self._neighbors(point):
            if board[neighbor] != 3 - self.turn or neighbor in checked:
                continue
            group, liberties = self._group(board, neighbor)
            checked.update(group)
            if not liberties:
                captured.update(group)
                for stone in group:
                    board[stone] = 0
        if not self._group(board, point)[1]:
            raise ValueError("suicide is forbidden")
        if tuple(board) == self._ko_forbidden:
            raise ValueError("simple ko forbids immediate position repetition")
        return board, sorted(captured)

    def play(self, point):
        """Apply a legal move atomically; None is a pass. Return a move record."""
        if self.game_over:
            raise ValueError("game is over after two passes")
        previous = tuple(self._board)
        if point is None:
            captured = []
            self.passes += 1
        else:
            board, captured = self._candidate(point)
            self._board = board
            self.passes = 0
        entry = {"color": self.turn, "move": point, "captured": captured}
        self._ko_forbidden = previous
        self._history.append(entry)
        self.turn = 3 - self.turn
        return dict(entry, captured=captured.copy())

    def legal_moves(self):
        """Return all legal point indexes plus pass; never rank or choose moves."""
        if self.game_over:
            return []
        result = []
        for point, color in enumerate(self._board):
            if color:
                continue
            try:
                self._candidate(point)
            except ValueError:
                continue
            result.append(point)
        result.append(None)
        return result

    def score(self):
        """Count present stones and singly bordered empty areas, not dead groups.

        This may be called on an ongoing game; it does not declare termination
        or predict the result. Captured stones do not add extra area points.
        """
        stones = {1: self._board.count(1), 2: self._board.count(2)}
        territory = {1: 0, 2: 0}
        neutral = 0
        visited = set()
        for point, color in enumerate(self._board):
            if color or point in visited:
                continue
            region = {point}
            visited.add(point)
            bordering = set()
            pending = [point]
            while pending:
                for neighbor in self._neighbors(pending.pop()):
                    if self._board[neighbor]:
                        bordering.add(self._board[neighbor])
                    elif neighbor not in visited:
                        visited.add(neighbor)
                        region.add(neighbor)
                        pending.append(neighbor)
            if len(bordering) == 1:
                territory[next(iter(bordering))] += len(region)
            else:
                neutral += len(region)
        black = stones[1] + territory[1]
        white = stones[2] + territory[2] + self.komi
        winner = 1 if black > white else 2 if white > black else 0
        margin = abs(black - white)
        result = f"{'B' if winner == 1 else 'W'}+{margin:g}" if winner else "0"
        return {"black": black, "white": white,
                "black_stones": stones[1], "white_stones": stones[2],
                "black_territory": territory[1], "white_territory": territory[2],
                "neutral": neutral, "winner": winner, "margin": margin,
                "result": result}

    def to_sgf(self, result=None):
        """Export an SGF record. A caller may provide an observed timeout result."""
        def point(index):
            row, col = divmod(index, self.size)
            return chr(97 + col) + chr(97 + row)

        def escape(value):
            return str(value).replace("\\", "\\\\").replace("]", "\\]").replace("\r", "")

        if result is None and self.game_over:
            result = self.score()["result"]
        root = f"(;GM[1]FF[4]CA[UTF-8]SZ[{self.size}]KM[{self.komi:g}]RU[Chinese]"
        root += "C[Simple ko. Area scored as the board stands; no dead-stone adjudication.]"
        if result is not None:
            root += f"RE[{escape(result)}]"
        for color, prop in ((1, "AB"), (2, "AW")):
            setup = [point(i) for i, value in enumerate(self._initial_board) if value == color]
            if setup:
                root += prop + "".join(f"[{p}]" for p in setup)
        if self._initial_turn == 2:
            root += "PL[W]"
        for entry in self._history:
            value = "" if entry["move"] is None else point(entry["move"])
            root += f";{'B' if entry['color'] == 1 else 'W'}[{value}]"
        return root + ")\n"
