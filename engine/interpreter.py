import time
from typing import List, Any


class Interpreter:
    """Simple synchronous interpreter for action sequences.

    Supported actions:
      - {"action":"move", "dx":0, "dy":-1}
      - {"action":"wait", "ms":100}
      - {"action":"loop", "count":N, "body":[ ... ]}

    The interpreter exposes `step()` which runs a small amount of work and
    returns the next action to apply to the game (or None if idle).
    """

    def __init__(self):
        self._stack: List[Any] = []
        self._current_wait_until = 0.0

    def load(self, sequence: List[dict]):
        # sequence is a list of actions
        # we'll use a stack of (list, index, remaining_loop_count)
        # Replace the execution stack with a fresh sequence. The stack
        # representation allows nested loops to be executed by pushing
        # new (body, index, remaining) tuples.
        self._stack = [(sequence, 0, 1)]

    def _pop_finished(self):
        while self._stack:
            seq, idx, cnt = self._stack[-1]
            if idx >= len(seq):
                # finished this level
                self._stack.pop()
                continue
            break

    def step(self):
        now = time.time()
        if now < self._current_wait_until:
            return None

        self._pop_finished()
        if not self._stack:
            return None

        # Peek at the top stack frame to fetch the next action.
        seq, idx, cnt = self._stack[-1]
        action = seq[idx]

        # Advance the index in the current frame unless the action
        # itself manipulates the stack (e.g. loop pushes a new frame).
        self._stack[-1] = (seq, idx + 1, cnt)

        typ = action.get("action")
        if typ == "move":
            return action
        elif typ == "wait":
            ms = int(action.get("ms", 0))
            self._current_wait_until = now + (ms / 1000.0)
            return None
        elif typ == "loop":
            count = int(action.get("count", 1))
            body = action.get("body", [])
            if count <= 0 or not isinstance(body, list):
                return None
            # push the body `count` times as nested loops by tracking remaining
            # We'll push (body, 0, count) and execution will proceed
            # Push a new frame for the loop body. Execution will proceed
            # into this body on subsequent `step()` calls until the loop
            # finishes, at which point `_pop_finished()` will remove it.
            self._stack.append((body, 0, count))
            return None
        else:
            # unknown action: ignore
            return None
