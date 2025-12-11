"""Interpreter that converts action description into Command objects.

This interpreter keeps the previous stack-based sequencing/looping
behavior but maps action dictionaries into concrete Command instances
defined in `engine.commands`. `step()` returns either a Command
instance ready to be executed by the game loop, or None.
"""

import time
from typing import List, Any, Optional

from . import commands as cmd


class Interpreter:
    def __init__(self):
        # Stack of (sequence, index, remaining_count)
        self._stack: List[Any] = []
        self._current_wait_until = 0.0

    def load(self, sequence: List[dict]):
        # Load a fresh sequence (list of action dictionaries)
        self._stack = [(sequence, 0, 1)]

    def _pop_finished(self):
        while self._stack:
            seq, idx, cnt = self._stack[-1]
            if idx >= len(seq):
                # finished this level
                self._stack.pop()
                continue
            break

    def step(self) -> Optional[cmd.Command]:
        """Advance the interpreter and return a Command or None.

        `wait` actions are handled here by delaying `step()` output.
        Loops are implemented by pushing the body onto the stack.
        """
        now = time.time()
        if now < self._current_wait_until:
            return None

        self._pop_finished()
        if not self._stack:
            return None

        seq, idx, cnt = self._stack[-1]
        action = seq[idx]

        # advance index unless loop handling modifies stack
        self._stack[-1] = (seq, idx + 1, cnt)

        typ = action.get("action")
        if typ == "move":
            dx = int(action.get("dx", 0))
            dy = int(action.get("dy", 0))
            return cmd.MoveCommand(dx, dy)
        elif typ == "forward":
            return cmd.ForwardCommand()
        elif typ == "rotateLeft":
            return cmd.RotateLeftCommand()
        elif typ == "rotateRight":
            return cmd.RotateRightCommand()
        elif typ == "wait":
            ms = int(action.get("ms", 0))
            self._current_wait_until = now + (ms / 1000.0)
            return None
        elif typ == "loop":
            count = int(action.get("count", 1))
            body = action.get("body", [])
            if count <= 0 or not isinstance(body, list):
                return None
            # push the body as a new frame
            self._stack.append((body, 0, count))
            return None
        else:
            # unknown action
            return None
