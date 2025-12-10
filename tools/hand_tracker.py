"""Hand tracker that uses MediaPipe Hands + OpenCV and sends pointer/pinch events
to the game WebSocket server at ws://localhost:8765.

Usage:
  python tools\hand_tracker.py

Notes:
 - Ensure `mediapipe`, `opencv-python` and `websockets` are installed (see `requirements.txt`).
 - The script opens your default camera (device 0). Pass `--camera N` to change.
 - It sends messages of the form:
    {"type":"pointer","hand":1,"x":0.42,"y":0.73,"pinch":false}

This file is designed to be simple to run on Windows for development and
can be adapted for Raspberry Pi (lower resolution, smaller models) later.
"""
import argparse
import asyncio
import json
import math
from collections import deque, Counter
import statistics
import threading
import time
from typing import Optional

import cv2
import mediapipe as mp
import websockets


def parse_args():
    p = argparse.ArgumentParser()
    p.add_argument("--uri", default="ws://localhost:8765", help="WebSocket URI for game server")
    p.add_argument("--camera", type=int, default=0, help="Camera device index")
    p.add_argument("--pinch-threshold", type=float, default=0.25, help="Normalized distance threshold for pinch detection")
    p.add_argument("--smooth-frames", type=int, default=5, help="Number of frames to median-smooth the pinch score")
    p.add_argument("--dynamic-factor", type=float, default=0.6, help="Factor for adaptive threshold relative to baseline")
    p.add_argument("--debounce-frames", type=int, default=3, help="Number of consecutive frames required to confirm pinch start/end")
    p.add_argument("--focus-primary", action="store_true", help="When set, only the primary (nearest) hand will be sent to the game")
    p.add_argument("--primary-mode", choices=["closest", "center"], default="closest", help="How to choose primary hand: closest (largest hand size) or center (closest to frame center)")
    p.add_argument("--primary-history", type=int, default=5, help="Number of frames to smooth primary selection (hysteresis)")
    p.add_argument("--show", action="store_true", help="Show debug camera window with overlays")
    return p.parse_args()


def _norm_dist(a, b):
    return math.hypot(a.x - b.x, a.y - b.y)


def _pixel_dist(a_x, a_y, b_x, b_y):
    return math.hypot(a_x - b_x, a_y - b_y)


def capture_loop(cam_index: int, queue: "asyncio.Queue[dict]", stop_event: threading.Event, pinch_threshold: float, show: bool, loop: Optional[asyncio.AbstractEventLoop], smooth_frames: int = 5, dynamic_factor: float = 0.6, debounce_frames: int = 3, focus_primary: bool = False, primary_mode: str = "closest", primary_history: int = 5):
    mp_hands = mp.solutions.hands
    hands = mp_hands.Hands(static_image_mode=False, max_num_hands=2, min_detection_confidence=0.5, min_tracking_confidence=0.5)
    cap = cv2.VideoCapture(cam_index)
    if not cap.isOpened():
        print("Failed to open camera", cam_index)
        stop_event.set()
        return

    fps_time = time.time()
    # per-hand history (keyed by handedness label 'Left'/'Right')
    histories = {}
    # dynamic non-pinch baseline per hand
    baselines = {}
    # per-hand debounce counters and stable states
    pinch_counters = {}
    stable_pinch_state = {}

    try:
        # Main capture loop: read frames, run MediaPipe to detect hands,
        # compute pinch scores, debounce pinch events and enqueue pointer
        # and pinch_event messages onto the asyncio queue for the sender.
        while not stop_event.is_set():
            ret, frame = cap.read()
            if not ret:
                print("Camera read failed")
                break

            # Correct mirrored camera image by flipping horizontally so
            # pointer coordinates align with the user's expectation (left
            # hand appears on the left side of the game screen).
            frame = cv2.flip(frame, 1)
            frame_rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            results = hands.process(frame_rgb)

            if results.multi_hand_landmarks:
                # collect all hands this frame
                hands_frame = []
                for idx_h, hand_landmarks in enumerate(results.multi_hand_landmarks):
                    # try to get the handedness label if available
                    hand_label = None
                    try:
                        hand_label = results.multi_handedness[idx_h].classification[0].label
                    except Exception:
                        hand_label = f"hand{idx_h}"

                    # key landmarks
                    lms = hand_landmarks.landmark
                    thumb = lms[4]
                    index_tip = lms[8]
                    wrist = lms[0]
                    index_mcp = lms[5]
                    middle_mcp = lms[9]

                    # normalized distances (scale-invariant)
                    raw_dist = _norm_dist(index_tip, thumb)
                    # estimate hand size using distance wrist <-> middle_mcp (normalized)
                    hand_size = _norm_dist(wrist, middle_mcp)
                    if hand_size <= 1e-6:
                        hand_size = _norm_dist(wrist, index_mcp)
                    if hand_size <= 1e-6:
                        hand_size = 0.1

                    score = raw_dist / hand_size

                    # Maintain a short history of recent normalized pinch
                    # scores per hand and use the median to reduce jitter.
                    hist = histories.get(hand_label)
                    if hist is None:
                        hist = deque(maxlen=smooth_frames)
                        histories[hand_label] = hist
                    hist.append(score)
                    smooth_score = statistics.median(hist)

                    # Dynamic baseline adapts to the current hand size and
                    # typical non-pinching score. This lets the detector be
                    # scale-invariant across users and distances.
                    base = baselines.get(hand_label)
                    if base is None:
                        baselines[hand_label] = smooth_score
                        base = smooth_score
                    else:
                        # Update baseline slowly to track gradual changes but
                        # avoid being pulled down by transient pinches.
                        if smooth_score > base * 0.9:
                            baselines[hand_label] = base * 0.9 + smooth_score * 0.1
                            base = baselines[hand_label]

                    # adaptive threshold: either provided pinch_threshold or dynamic_factor * baseline
                    adaptive_threshold = min(pinch_threshold, base * dynamic_factor)

                    # Compute a boolean pinch decision by comparing the
                    # normalized score against the adaptive threshold.
                    pinch = smooth_score < adaptive_threshold

                    # Debounce the transient boolean `pinch` into stable
                    # start/end events. We maintain a signed counter per
                    # hand that increments while pinching and decrements
                    # while not pinching; once the magnitude exceeds the
                    # configured debounce threshold we flip the stable
                    # state and emit a `pinch_event`.
                    cnt = pinch_counters.get(hand_label, 0)
                    prev = stable_pinch_state.get(hand_label, False)
                    if pinch:
                        cnt = cnt + 1 if cnt >= 0 else 1
                    else:
                        cnt = cnt - 1 if cnt <= 0 else -1
                    pinch_counters[hand_label] = cnt

                    event_msg = None
                    if not prev and cnt >= debounce_frames:
                        # pinch started
                        stable_pinch_state[hand_label] = True
                        event_msg = {"type": "pinch_event", "hand": hand_label, "event": "start"}
                    elif prev and cnt <= -debounce_frames:
                        # pinch ended
                        stable_pinch_state[hand_label] = False
                        event_msg = {"type": "pinch_event", "hand": hand_label, "event": "end"}

                    # Pointer coordinates are normalized (0..1). Collect
                    # the per-hand data and decide which hand to advertise
                    # as primary after processing the whole frame.
                    x, y = index_tip.x, index_tip.y
                    hands_frame.append({
                        "hand": hand_label,
                        "pos": (x, y),
                        "pinch": bool(pinch),
                        "score": smooth_score,
                        "threshold": adaptive_threshold,
                        "hand_size": hand_size,
                        "event_msg": event_msg,
                    })

                    if show:
                        h, w, _ = frame.shape
                        cx = int(x * w)
                        cy = int(y * h)
                        # color intensity based on how far below threshold (stronger pinch -> red)
                        intensity = max(0.0, min(1.0, (adaptive_threshold - smooth_score) / (adaptive_threshold)))
                        color = (int(255 * intensity), int(255 * (1 - intensity)), 0)  # red->green
                        cv2.circle(frame, (cx, cy), 10, color, -1)
                        cv2.putText(frame, f"S:{smooth_score:.3f} T:{adaptive_threshold:.3f}", (cx + 10, cy), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (255, 255, 255), 1)

                # end for each detected hand
                # Choose primary hand if focus_primary is enabled. We use a
                # short history buffer to avoid flicker when hands cross: a
                # candidate must be the most common item in the history to
                # be considered stable and advertised as primary.
                if focus_primary and hands_frame:
                    if primary_history <= 0:
                        primary_history = 1
                    if 'primary_history_buf' not in globals():
                        # Keep a per-process history buffer in module globals
                        globals()['primary_history_buf'] = deque(maxlen=primary_history)
                    ph_buf = globals()['primary_history_buf']

                    if primary_mode == "closest":
                        candidate = max(hands_frame, key=lambda d: d.get("hand_size", 0))
                    else:
                        # Compute distance to frame center as a tiebreaker mode
                        cx = 0.5
                        cy = 0.5
                        def center_dist(d):
                            px, py = d.get("pos", (0.5, 0.5))
                            return math.hypot(px - cx, py - cy)
                        candidate = min(hands_frame, key=center_dist)

                    candidate_id = candidate.get("hand") or (
                        round(candidate.get('pos', (0.5,0.5))[0],3),
                        round(candidate.get('pos',(0.5,0.5))[1],3),
                        round(candidate.get('hand_size',0),3)
                    )
                    ph_buf.append(candidate_id)
                    most_common_id, count = Counter(ph_buf).most_common(1)[0]
                    # Only advertise primary when the candidate is stable
                    if most_common_id == candidate_id:
                        pf = candidate
                        pmsg = {"type": "pointer", "hand": pf["hand"], "x": pf["pos"][0], "y": pf["pos"][1], "pinch": pf["pinch"], "score": pf["score"], "threshold": pf["threshold"], "primary": True}
                        if loop is not None:
                            try:
                                asyncio.run_coroutine_threadsafe(queue.put(pmsg), loop)
                            except Exception:
                                pass
                        else:
                            try:
                                queue.put_nowait(pmsg)
                            except Exception:
                                pass

                        # Emit pinch event (start/end) if detected for the
                        # primary hand.
                        if pf.get("event_msg") is not None:
                            try:
                                if loop is not None:
                                    asyncio.run_coroutine_threadsafe(queue.put(pf.get("event_msg")), loop)
                                else:
                                    queue.put_nowait(pf.get("event_msg"))
                            except Exception:
                                pass
                    else:
                        # Not stable yet; do not advertise a primary to reduce
                        # jitter when hands are crossing each other.
                        pass
                else:
                    # send all hands as before
                    for pf in hands_frame:
                        pmsg = {"type": "pointer", "hand": pf["hand"], "x": pf["pos"][0], "y": pf["pos"][1], "pinch": pf["pinch"], "score": pf["score"], "threshold": pf["threshold"], "primary": False}
                        if loop is not None:
                            try:
                                asyncio.run_coroutine_threadsafe(queue.put(pmsg), loop)
                            except Exception:
                                pass
                        else:
                            try:
                                queue.put_nowait(pmsg)
                            except Exception:
                                pass
                        # emit pinch events
                        if pf.get("event_msg") is not None:
                            try:
                                if loop is not None:
                                    asyncio.run_coroutine_threadsafe(queue.put(pf.get("event_msg")), loop)
                                else:
                                    queue.put_nowait(pf.get("event_msg"))
                            except Exception:
                                pass

            # show FPS
            if show:
                now = time.time()
                fps = 1.0 / (now - fps_time) if now != fps_time else 0.0
                fps_time = now
                cv2.putText(frame, f"FPS: {fps:.1f}", (10, 20), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 1)
                cv2.imshow("Hand Tracker", frame)
                if cv2.waitKey(1) & 0xFF == ord("q"):
                    stop_event.set()
                    break
    finally:
        cap.release()
        if show:
            cv2.destroyAllWindows()
        hands.close()


async def ws_sender(uri: str, queue: "asyncio.Queue[dict]", stop_event: threading.Event):
    # Robust sender with reconnect/backoff — don't crash if connection drops
    backoff = 1.0
    while not stop_event.is_set():
        try:
            async with websockets.connect(uri, ping_interval=30, ping_timeout=30) as ws:
                print("Connected to", uri)
                backoff = 1.0
                while not stop_event.is_set():
                    try:
                        msg = await asyncio.wait_for(queue.get(), timeout=0.2)
                    except asyncio.TimeoutError:
                        continue
                    if msg is None:
                        break
                    try:
                        await ws.send(json.dumps(msg))
                    except websockets.exceptions.ConnectionClosed:
                        print("Connection closed while sending, will reconnect")
                        break
                    except Exception as e:
                        print("Failed to send message:", e)
                        break
        except Exception as exc:
            print("WebSocket connection failed, retrying:", exc)
            # backoff with jitter
            await asyncio.sleep(backoff)
            backoff = min(backoff * 2, 10.0)
            continue
    # ensure stop_event is set on exit
    stop_event.set()


def main():
    args = parse_args()

    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    queue: asyncio.Queue[dict] = asyncio.Queue()
    stop_event = threading.Event()

    loop_ref = loop
    cap_thread = threading.Thread(target=capture_loop, args=(args.camera, queue, stop_event, args.pinch_threshold, args.show, loop_ref, args.smooth_frames, args.dynamic_factor, args.debounce_frames, args.focus_primary, args.primary_mode, args.primary_history), daemon=True)
    cap_thread.start()

    try:
        loop.run_until_complete(ws_sender(args.uri, queue, stop_event))
    finally:
        stop_event.set()
        # ensure the capture thread exits
        cap_thread.join(timeout=1)


if __name__ == "__main__":
    main()
