import os
import time
import cv2
import numpy as np

try:
    from PIL import Image, ImageSequence
    PIL_AVAILABLE = True
except Exception:
    Image = None
    ImageSequence = None
    PIL_AVAILABLE = False

try:
    from playsound3 import playsound
    SOUND_AVAILABLE = True
except Exception:
    playsound = None
    SOUND_AVAILABLE = False

BASE_DIR = os.path.dirname(os.path.abspath(__file__)) if "__file__" in globals() else os.getcwd()
SND_ACTIVATE_PATH = os.path.join(BASE_DIR, "david-martinez-sandevistan-start.mp3")
SND_DEACTIVATE_PATH = os.path.join(BASE_DIR, "sandevistan-exit.mp3")
GIF_PATH = os.path.join(BASE_DIR, "cyberpunk-edgerunners-sandevistan.gif")

INTRO_MODE = "gif"
INTRO_DURATION = 1.2  


def load_gif_frames(gif_path: str, target_w: int = 640, target_h: int = 480):
    if not PIL_AVAILABLE or not os.path.exists(gif_path):
        return [], []
    frames = []
    durations = []
    try:
        with Image.open(gif_path) as im:
            for frame in ImageSequence.Iterator(im):
                rgba = frame.convert("RGBA").resize((target_w, target_h), Image.Resampling.BILINEAR)
                arr = np.array(rgba, dtype=np.uint8)
                bgr = cv2.cvtColor(arr, cv2.COLOR_RGBA2BGR)
                dur_ms = frame.info.get("duration", 60)
                frames.append(bgr)
                durations.append(max(0.02, float(dur_ms) / 1000.0))
    except Exception:
        return [], []
    return frames, durations


GIF_FRAMES, GIF_DURATIONS = load_gif_frames(GIF_PATH, 640, 480)


def play_sound_file(path: str) -> None:
    if not SOUND_AVAILABLE or not os.path.exists(path):
        return
    try:
        playsound(path, block=False)
    except Exception:
        pass


def open_camera() -> cv2.VideoCapture:
    backends = [("DEFAULT", cv2.CAP_ANY)]
    if os.name == "nt":
        backends = [
            ("DSHOW", cv2.CAP_DSHOW),
            ("MSMF", cv2.CAP_MSMF),
            ("DEFAULT", cv2.CAP_ANY),
        ]

    for idx in range(4):
        for _, flag in backends:
            cap_try = None
            try:
                cap_try = cv2.VideoCapture(idx, flag)
                if cap_try.isOpened():
                    ret_test, frame_test = cap_try.read()
                    if ret_test and frame_test is not None and frame_test.size > 0:
                        return cap_try
            except Exception:
                pass
            if cap_try is not None:
                cap_try.release()

    raise RuntimeError("Kamera acilamadi.")


cap = open_camera()
cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)

DURATION = 25.0
end_time = 0.0

intro_active = False
intro_start_time = 0.0
intro_end_time = 0.0
gif_idx = 0
gif_last_switch = 0.0

prev_gray = None
frame_idx = 0
snapshots = []
recorded_frames = []

replay_active = False
replay_frames = []
replay_idx = 0
REPLAY_SPEED = 3

DECAY = 0.996
STEP_FRAMES = 3
MAX_SNAPSHOTS = 45


def colorize_once(frame_bgr: np.ndarray, age_ratio: float) -> np.ndarray:
    hsv = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2HSV).astype(np.float32)
    target_hue = (1.0 - age_ratio) * 4.0 + age_ratio * 144.0
    hsv[:, :, 0] = np.clip(target_hue, 0.0, 179.0)
    hsv[:, :, 1] = np.clip(hsv[:, :, 1] * 0.65 + 115.0, 0.0, 255.0)
    hsv[:, :, 2] = np.clip(hsv[:, :, 2] * 0.95 + 10.0, 0.0, 255.0)
    return cv2.cvtColor(hsv.astype(np.uint8), cv2.COLOR_HSV2BGR).astype(np.float32)


def start_effect(now: float) -> None:
    global end_time, intro_active, intro_start_time, intro_end_time, gif_idx, gif_last_switch
    global prev_gray, frame_idx, snapshots, recorded_frames, replay_active

    prev_gray = None
    frame_idx = 0
    snapshots.clear()
    recorded_frames.clear()
    replay_active = False
    play_sound_file(SND_ACTIVATE_PATH)

    if INTRO_MODE == "gif" and len(GIF_FRAMES) > 0:
        total_gif_time = sum(GIF_DURATIONS)
        intro_active = True
        intro_start_time = now
        intro_end_time = now + total_gif_time
        end_time = intro_end_time + DURATION
        gif_idx = 0
        gif_last_switch = now
    elif INTRO_MODE == "black":
        intro_active = True
        intro_start_time = now
        intro_end_time = now + INTRO_DURATION
        end_time = intro_end_time + DURATION
    else:
        intro_active = False
        end_time = now + DURATION


def begin_replay_or_stop(play_off_sound: bool = True) -> None:
    global end_time, intro_active, prev_gray, frame_idx, snapshots, recorded_frames, replay_active, replay_frames, replay_idx
    was_active = end_time > 0.0 or replay_active or intro_active
    end_time = 0.0
    intro_active = False
    prev_gray = None
    frame_idx = 0
    snapshots.clear()

    if play_off_sound and was_active:
        play_sound_file(SND_DEACTIVATE_PATH)

    if len(recorded_frames) > 0:
        replay_frames = recorded_frames.copy()
        recorded_frames.clear()
        replay_idx = 0
        replay_active = True
    else:
        replay_active = False
        replay_frames.clear()
        replay_idx = 0


while True:
    ret, frame = cap.read()
    if not ret or frame is None or frame.size == 0:
        break

    frame = cv2.flip(frame, 1)
    h, w, _ = frame.shape
    now = time.monotonic()

    if intro_active and now >= intro_end_time:
        intro_active = False
        prev_gray = None

    remaining = max(0.0, end_time - now)

    if remaining == 0.0 and end_time > 0.0:
        begin_replay_or_stop(play_off_sound=True)

    if intro_active:
        if INTRO_MODE == "gif" and len(GIF_FRAMES) > 0:
            if now - gif_last_switch >= GIF_DURATIONS[gif_idx]:
                gif_last_switch = now
                if gif_idx + 1 < len(GIF_FRAMES):
                    gif_idx += 1
            result = cv2.resize(GIF_FRAMES[gif_idx], (w, h), interpolation=cv2.INTER_LINEAR)
        else:
            result = np.zeros((h, w, 3), dtype=np.uint8)

    elif remaining > 0.0:
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        gray_blur = cv2.GaussianBlur(gray, (5, 5), 0)

        frame_idx += 1
        recorded_frames.append(frame.copy())

        if prev_gray is None:
            prev_gray = gray_blur.copy()

        diff = cv2.absdiff(prev_gray, gray_blur)
        _, motion = cv2.threshold(diff, 16, 255, cv2.THRESH_BINARY)
        prev_gray = gray_blur.copy()

        if frame_idx % STEP_FRAMES == 0 and np.any(motion > 0):
            mask_f = (motion > 0).astype(np.float32)[:, :, None]
            colored_new = colorize_once(frame, 0.0)
            snapshots.append([colored_new, mask_f])
            if len(snapshots) > MAX_SNAPSHOTS:
                snapshots.pop(0)

            n = len(snapshots)
            for i in range(n):
                age = 1.0 - (i / max(1, n - 1)) if n > 1 else 0.0
                if i == n - 1:
                    snapshots[i][0] = colorize_once(frame, age)

        updated = []
        for snap_colored, snap_mask in snapshots:
            faded = snap_mask * DECAY
            if np.max(faded) > 0.08:
                updated.append([snap_colored, faded])
        snapshots = updated

        base = frame.astype(np.float32)

        green_bg = base.copy()
        green_bg[:, :, 0] *= 0.38
        green_bg[:, :, 2] *= 0.38
        green_bg[:, :, 1] = np.clip(green_bg[:, :, 1] * 1.25 + 32.0, 0.0, 255.0)

        out = green_bg.copy()

        for snap_colored, snap_mask in snapshots:
            alpha = snap_mask * 0.85
            out = out * (1.0 - alpha) + snap_colored * alpha

        live_mask = (motion > 0).astype(np.float32)[:, :, None] * 0.75
        out = out * (1.0 - live_mask) + base * live_mask

        result = np.clip(out, 0, 255).astype(np.uint8)
        cv2.putText(
            result,
            f"SANDEVISTAN: {remaining:.1f}s | [F] Kapat & 3x",
            (15, 35),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.7,
            (255, 255, 255),
            2,
        )

    elif replay_active:
        if replay_idx < len(replay_frames):
            result = replay_frames[replay_idx].copy()
            replay_idx += REPLAY_SPEED
            cv2.putText(
                result,
                f"HIZLI TEKRAR ({REPLAY_SPEED}x) | [F] Atla",
                (15, 35),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.7,
                (0, 255, 255),
                2,
            )
        else:
            replay_active = False
            replay_frames.clear()
            result = frame

    else:
        result = frame
        cv2.putText(
            result,
            "[F] Sandevistan (25sn) | [Q] Cikis",
            (15, 35),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.75,
            (0, 255, 0),
            2,
        )

    cv2.imshow("Kamera", result)

    key = cv2.waitKey(1) & 0xFF
    if key == ord("q"):
        break
    elif key == ord("f"):
        if intro_active or remaining > 0.0:
            begin_replay_or_stop(play_off_sound=True)
        elif replay_active:
            replay_active = False
            replay_frames.clear()
            replay_idx = 0
        else:
            start_effect(time.monotonic())

cap.release()
cv2.destroyAllWindows()

#JSTRBDM3