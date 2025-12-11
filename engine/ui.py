"""Simple block-based UI panel for building action sequences.

The UI provides a right-hand panel with draggable/selectable blocks
that represent actions (move, rotate, loop, run, clear). The panel
tracks hover state and stores the current sequence that the player
constructs via pinch interactions.
"""

import pygame
from typing import List, Dict, Optional


class Block:
    def __init__(self, id: str, label: str, payload: dict):
        self.id = id
        self.label = label
        self.payload = payload
        self.rect = None
        self.raised = False


class UI:
    def __init__(self, screen_size, font=None):
        self.w, self.h = screen_size
        self.font = font or pygame.font.SysFont(None, 20)
        # define blocks on right side
        self.panel_width = 220
        self.panel_x = self.w - self.panel_width

        # available blocks
        self.blocks: List[Block] = [
            Block("forward", "Move Forward", {"action": "forward"}),
            Block("left", "Rotate Left", {"action": "rotateLeft"}),
            Block("right", "Rotate Right", {"action": "rotateRight"}),
            Block("rewind", "Rewind", {"action": "rewind"}),
            Block("repeat3", "Repeat x3", {"action": "loop", "count": 3}),
            Block("run", "Run Sequence", {"action": "run"}),
            Block("clear", "Clear Sequence", {"action": "clear"}),
        ]

        # layout block rects
        self._layout_blocks()

        # current constructed sequence
        self.sequence: List[dict] = []

        # Memento stacks for undo/redo while building the sequence
        self._undo_stack: List[List[dict]] = []
        self._redo_stack: List[List[dict]] = []

        # hovered block id
        self.hovered: Optional[str] = None

    def _layout_blocks(self):
        margin = 10
        x = self.panel_x + margin
        y = margin
        h = 40
        for b in self.blocks:
            b.rect = pygame.Rect(x, y, self.panel_width - margin * 2, h)
            y += h + 8

    def draw(self, win):
        # panel background
        panel_rect = pygame.Rect(self.panel_x, 0, self.panel_width, self.h)
        pygame.draw.rect(win, (30, 30, 30), panel_rect)

        # draw blocks
        for b in self.blocks:
            rect = b.rect
            color = (80, 80, 80)
            # Visual feedback: raise the block when hovered so users know
            # which block will be selected by a pinch.
            if b.raised or (self.hovered == b.id):
                rect_draw = rect.move(0, -6)
                pygame.draw.rect(win, (120, 120, 120), rect_draw)
            else:
                rect_draw = rect
                pygame.draw.rect(win, color, rect_draw)

            txt = self.font.render(b.label, True, (255, 255, 255))
            win.blit(txt, (rect_draw.x + 8, rect_draw.y + 10))

        # draw current sequence at bottom of panel
        seq_y = self.h - 120
        title = self.font.render("Sequence:", True, (255, 255, 255))
        win.blit(title, (self.panel_x + 10, seq_y))
        seq_y += 24
        for i, s in enumerate(self.sequence[-6:]):
            txt = self.font.render(f"{i+1}. {s.get('action')}", True, (200, 200, 200))
            win.blit(txt, (self.panel_x + 12, seq_y))
            seq_y += 18

    def update_hover(self, pos_norm):
        if pos_norm is None:
            self.hovered = None
            for b in self.blocks:
                b.raised = False
            return
        # Convert normalized pointer coordinates into screen pixels and
        # detect whether the pointer is over any of the blocks. This
        # method is called each frame with the primary cursor position.
        xn, yn = pos_norm
        x = self.w * xn
        y = self.h * yn
        found = None
        for b in self.blocks:
            if b.rect.collidepoint(x, y):
                found = b.id
                b.raised = True
            else:
                b.raised = False
        self.hovered = found

    def handle_pinch(self):
        # pinch while hovering: add block or clear
        if self.hovered is None:
            return None
        # Save state for undo before mutating the sequence
        self._save_state_for_undo()

        b = next((bb for bb in self.blocks if bb.id == self.hovered), None)
        if b is None:
            return None
        if b.id == "clear":
            self.sequence.clear()
            return {"type": "ui", "action": "cleared"}
        if b.id == "run":
            return {"type": "ui", "action": "run"}
        if b.id == "rewind":
            # Rewind is an immediate UI action (do not add to sequence)
            return {"type": "ui", "action": "rewind"}
        # add a shallow copy of payload
        self.sequence.append(b.payload.copy())
        # Clear redo stack on new action
        self._redo_stack.clear()
        return {"type": "ui", "action": "added", "block": b.id}

    def _save_state_for_undo(self):
        # push a shallow copy of current sequence to undo stack
        self._undo_stack.append([s.copy() for s in self.sequence])
        # bound undo history to reasonable size
        if len(self._undo_stack) > 50:
            self._undo_stack.pop(0)

    def undo(self):
        if not self._undo_stack:
            return False
        # save current state to redo stack
        self._redo_stack.append([s.copy() for s in self.sequence])
        self.sequence = self._undo_stack.pop()
        return True

    def redo(self):
        if not self._redo_stack:
            return False
        # save current state to undo stack
        self._undo_stack.append([s.copy() for s in self.sequence])
        self.sequence = self._redo_stack.pop()
        return True

    def clear_sequence(self):
        self.sequence.clear()

    def get_sequence(self):
        # return a deep-ish copy ready for interpreter (expand loops as blocks)
        return [s.copy() for s in self.sequence]
