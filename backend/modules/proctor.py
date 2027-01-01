"""
Offline integrity monitoring (OpenCV Haar cascades, no internet, no paid API).

    PROCTOR_AVAILABLE                      -> bool (False if OpenCV is missing or broken)
    run_presence_check(image_bytes)        -> one-snapshot check (used by Streamlit)
                                              {"face_count", "status", "severity", "message"}
    analyze_frame(image_bytes)             -> per-frame analysis used for CONTINUOUS monitoring:
                                              {"face_count", "flags", "severity", "message"}
    integrity_summary(events, ...)         -> end-of-session integrity report (score, risk, counts,
                                              timeline) built from frame flags + browser events

What continuous monitoring can detect (scope):
  * from the camera, every few seconds: no face, 2+ faces, head turned away (profile face),
    head dropped low in frame (looking down), face far from camera / off-centre
  * from the browser (React app): tab switch, window losing focus, leaving full screen, paste/copy
It does NOT detect phones, second screens, gaze direction or earpieces. Its output is a set of
indicators for a human reviewer, not proof of misconduct.
Images are decoded in memory and never written to disk.
"""

import io
import os

BUNDLED_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")

try:
    import cv2
    import numpy as np

    PROCTOR_AVAILABLE = hasattr(cv2, "CascadeClassifier")
except Exception:  # OpenCV not installed, or installed in a broken state
    cv2 = None
    np = None
    PROCTOR_AVAILABLE = False

_CASCADE = None


def _get_cascade():
    """Load the Haar cascade from OpenCV's own data folder, falling back to the copy bundled
    in data/ (some OpenCV builds, e.g. 5.x wheels, do not ship the XML files)."""
    global _CASCADE
    if _CASCADE is None:
        name = "haarcascade_frontalface_default.xml"
        candidates = [os.path.join(BUNDLED_DIR, name)]
        try:
            candidates.insert(0, cv2.data.haarcascades + name)
        except Exception:
            pass
        for path in candidates:
            if os.path.exists(path):
                cascade = cv2.CascadeClassifier(path)
                if not cascade.empty():
                    _CASCADE = cascade
                    break
        if _CASCADE is None:
            raise RuntimeError("Could not load the OpenCV face cascade file.")
    return _CASCADE


MAX_IMAGE_BYTES = 6 * 1024 * 1024
MAX_PIXELS = 12_000_000  # about 4000 x 3000; anything bigger is refused before decoding
WORK_WIDTH = 640  # frames are shrunk to this width before face detection (faster, less memory)


def _decode(image_bytes):
    """Decode an uploaded image safely. Raises ValueError (never a raw OpenCV error)."""
    if not image_bytes:
        raise ValueError("The image is empty.")
    if len(image_bytes) > MAX_IMAGE_BYTES:
        raise ValueError("The image is too large.")
    try:
        from PIL import Image

        with Image.open(io.BytesIO(image_bytes)) as im:  # reads only the header
            width, height = im.size
        if width * height > MAX_PIXELS:
            raise ValueError("The image resolution is too large.")
    except ValueError:
        raise
    except Exception:
        raise ValueError("The image could not be read.")
    try:
        img = cv2.imdecode(np.frombuffer(image_bytes, dtype=np.uint8), cv2.IMREAD_COLOR)
    except Exception:
        img = None
    if img is None:
        raise ValueError("The image could not be decoded.")
    h, w = img.shape[:2]
    if w > WORK_WIDTH:
        img = cv2.resize(img, (WORK_WIDTH, max(1, int(h * WORK_WIDTH / w))), interpolation=cv2.INTER_AREA)
    return img


def _iou(a, b):
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    ix, iy = max(ax, bx), max(ay, by)
    ox, oy = min(ax + aw, bx + bw), min(ay + ah, by + bh)
    inter = max(0, ox - ix) * max(0, oy - iy)
    union = aw * ah + bw * bh - inter
    return inter / union if union else 0.0


def _merge_overlaps(boxes, threshold=0.3):
    kept = []
    for box in sorted(boxes, key=lambda b: -b[2] * b[3]):
        if all(_iou(box, k) < threshold for k in kept):
            kept.append(box)
    return kept


def run_presence_check(image_bytes):
    if not PROCTOR_AVAILABLE:
        raise RuntimeError("OpenCV is not available on this install.")
    img = _decode(image_bytes)

    gray = cv2.equalizeHist(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY))
    h, w = gray.shape
    min_side = max(40, int(min(h, w) * 0.12))
    found = _get_cascade().detectMultiScale(gray, scaleFactor=1.1, minNeighbors=6, minSize=(min_side, min_side))
    faces = _merge_overlaps([tuple(int(v) for v in f) for f in found])
    n = len(faces)

    if n == 1:
        return {"face_count": 1, "status": "face_detected", "severity": "ok", "message": "1 face detected — you are clearly in frame."}
    if n == 0:
        return {
            "face_count": 0,
            "status": "no_face",
            "severity": "warning",
            "message": "No face detected. Make sure you are visible, well lit and facing the camera.",
        }
    return {
        "face_count": n,
        "status": "multiple_faces",
        "severity": "error",
        "message": f"{n} faces detected. Only the candidate should be in frame during an interview.",
    }


# ---------------------------------------------------------------------------
# Continuous monitoring
# ---------------------------------------------------------------------------
_PROFILE = None
_SMILE = None


def _get_profile_cascade():
    global _PROFILE
    if _PROFILE is None:
        name = "haarcascade_profileface.xml"
        candidates = [os.path.join(BUNDLED_DIR, name)]
        try:
            candidates.insert(0, cv2.data.haarcascades + name)
        except Exception:
            pass
        for path in candidates:
            if os.path.exists(path):
                cascade = cv2.CascadeClassifier(path)
                if not cascade.empty():
                    _PROFILE = cascade
                    break
        if _PROFILE is None:
            _PROFILE = False  # optional: profile detection simply stays off
    return _PROFILE or None


def _get_smile_cascade():
    global _SMILE
    if _SMILE is None:
        path = os.path.join(BUNDLED_DIR, "haarcascade_smile.xml")
        cascade = cv2.CascadeClassifier(path) if os.path.exists(path) else None
        _SMILE = cascade if cascade is not None and not cascade.empty() else False
    return _SMILE or None


def _smile_in(gray, box):
    """True when the smile detector fires inside the lower half of a face box (approximate)."""
    cascade = _get_smile_cascade()
    if cascade is None:
        return False
    x, y, fw, fh = box
    roi = gray[y + fh // 2 : y + fh, x : x + fw]
    if roi.size == 0:
        return False
    hits = cascade.detectMultiScale(roi, scaleFactor=1.7, minNeighbors=22, minSize=(max(20, fw // 4), max(10, fh // 8)))
    return len(hits) > 0


FLAG_MESSAGES = {
    "no_face": "No face detected. Please stay in front of the camera.",
    "multiple_faces": "More than one face detected. Only the candidate should be in frame.",
    "looking_away": "Your head looks turned away from the screen.",
    "head_down": "Your head is low in the frame (looking down?).",
    "face_off_center": "You are far to one side of the frame.",
    "face_too_far": "You are too far from the camera.",
}
_SEVERITY = {
    "no_face": "warning",
    "multiple_faces": "error",
    "looking_away": "warning",
    "head_down": "warning",
    "face_off_center": "info",
    "face_too_far": "info",
}


def analyze_frame(image_bytes):
    """Analyse one webcam frame. Returns {"face_count", "flags": [...], "severity", "message"}.
    flags is empty when the frame looks normal (exactly one centred, front-facing face)."""
    if not PROCTOR_AVAILABLE:
        raise RuntimeError("OpenCV is not available on this install.")
    img = _decode(image_bytes)
    gray = cv2.equalizeHist(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY))
    h, w = gray.shape
    min_side = max(40, int(min(h, w) * 0.12))
    found = _get_cascade().detectMultiScale(gray, scaleFactor=1.1, minNeighbors=6, minSize=(min_side, min_side))
    faces = _merge_overlaps([tuple(int(v) for v in f) for f in found])
    flags = []
    n = len(faces)
    metrics = None  # position / smile of the largest face, used for the body language report

    if n == 0:
        profile = _get_profile_cascade()
        turned = False
        if profile is not None:
            for candidate in (gray, cv2.flip(gray, 1)):  # profile cascade sees one side only
                hits = profile.detectMultiScale(candidate, scaleFactor=1.1, minNeighbors=5, minSize=(min_side, min_side))
                if len(hits):
                    turned = True
                    break
        flags.append("looking_away" if turned else "no_face")
        metrics = {"frontal": False} if turned else {"frontal": None}
    elif n >= 2:
        flags.append("multiple_faces")
    if n >= 1:
        x, y, fw, fh = max(faces, key=lambda f: f[2] * f[3])
        metrics = {
            "frontal": True,
            "cx": round((x + fw / 2) / w, 3),
            "cy": round((y + fh / 2) / h, 3),
            "size": round(fw / w, 3),
            "smile": _smile_in(gray, (x, y, fw, fh)),
        }
    if n == 1:
        x, y, fw, fh = faces[0]
        cx, cy = (x + fw / 2) / w, (y + fh / 2) / h
        if fw / w < 0.14:
            flags.append("face_too_far")
        if abs(cx - 0.5) > 0.30:
            flags.append("face_off_center")
        if cy > 0.72:
            flags.append("head_down")

    order = {"error": 3, "warning": 2, "info": 1}
    severity = "ok"
    for f in flags:
        if order[_SEVERITY[f]] > order.get(severity, 0):
            severity = _SEVERITY[f]
    message = FLAG_MESSAGES[flags[0]] if flags else "Looking good."
    return {"face_count": n, "flags": flags, "severity": severity, "message": message, "metrics": metrics}


# event type -> (points deducted per incident, label). Browser events come from the React app.
EVENT_RULES = {
    "multiple_faces": (12, "Another face in frame"),
    "no_face": (6, "Face not visible"),
    "looking_away": (4, "Head turned away"),
    "head_down": (3, "Head down / looking down"),
    "face_off_center": (2, "Far off-centre"),
    "face_too_far": (1, "Too far from camera"),
    "tab_switch": (8, "Switched browser tab"),
    "window_blur": (3, "Window lost focus"),
    "fullscreen_exit": (4, "Left full screen"),
    "paste": (6, "Pasted text into an answer"),
    "copy": (2, "Copied text"),
    "camera_stopped": (10, "Camera turned off or lost"),
}
MAX_EVENTS = 600
MERGE_GAP_S = 10  # same event type within 10 s is ONE incident
CAP_PER_TYPE = 30  # one kind of incident can cost at most 30 points


def integrity_summary(events, frames_checked=0, duration_s=0, monitored=True):
    """Build the end-of-session integrity report.

    events: [{"type": str, "t": seconds since the interview started}, ...] (unknown types are ignored)
    Returns a JSON-serialisable dict. Higher score = fewer indicators. Not proof of misconduct."""
    try:
        frames_checked = max(0, int(frames_checked or 0))
    except (TypeError, ValueError):
        frames_checked = 0
    try:
        duration_s = max(0.0, float(duration_s or 0))
    except (TypeError, ValueError):
        duration_s = 0.0
    if not monitored:
        return {
            "monitored": False,
            "score": None,
            "risk": "not_monitored",
            "message": "Integrity monitoring was not enabled for this session.",
        }
    clean = []
    for e in list(events or [])[:MAX_EVENTS]:
        try:
            kind, t = str(e.get("type")), float(e.get("t", 0))
        except (AttributeError, TypeError, ValueError):
            continue
        if kind in EVENT_RULES and t >= 0:
            clean.append((t, kind))
    clean.sort()

    incidents = []  # [type, start, end]
    last_end = {}
    for t, kind in clean:
        prev = last_end.get(kind)
        if prev is not None and t - incidents[prev][2] <= MERGE_GAP_S:
            incidents[prev][2] = t
        else:
            incidents.append([kind, t, t])
            last_end[kind] = len(incidents) - 1

    counts = {}
    for kind, _s, _e in incidents:
        counts[kind] = counts.get(kind, 0) + 1
    deduction = sum(min(EVENT_RULES[k][0] * c, CAP_PER_TYPE) for k, c in counts.items())
    score = max(0, 100 - deduction)
    risk = "low" if score >= 80 else "medium" if score >= 50 else "high"

    frame_flags = {"no_face", "multiple_faces", "looking_away", "head_down", "face_off_center", "face_too_far"}
    flagged_frames = sum(1 for _t, k in clean if k in frame_flags)
    pct = round(100 * flagged_frames / frames_checked, 1) if frames_checked else 0.0
    pct = min(pct, 100.0)

    return {
        "monitored": True,
        "score": score,
        "risk": risk,
        "frames_checked": int(frames_checked),
        "duration_s": round(float(duration_s or 0), 1),
        "flagged_frame_pct": pct,
        "incident_count": len(incidents),
        "counts": {k: {"label": EVENT_RULES[k][1], "incidents": c} for k, c in sorted(counts.items())},
        "timeline": [{"type": k, "label": EVENT_RULES[k][1], "start_s": round(s, 1), "end_s": round(e, 1)} for k, s, e in incidents[:60]],
        "message": (
            "These are automated indicators for a human reviewer, not proof of misconduct. "
            "Phones, second screens and gaze direction are not detected."
        ),
    }
