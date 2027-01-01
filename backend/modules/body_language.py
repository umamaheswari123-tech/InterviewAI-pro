"""Non-verbal (body language) summary from the camera samples taken during an interview.

    body_language_summary(samples) -> {"available", "non_verbal_score", "eye_contact_pct", ...}

A sample is one analysed camera frame: {"t", "frontal", "cx", "cy", "size", "smile"}
    frontal  True  = a front-facing face was found, False = head turned away, None = no face at all
    cx, cy   centre of the face as a fraction of the frame width / height (0..1)
    size     face width as a fraction of the frame width
    smile    True when the Haar smile detector fired on the face

Honest scope: these are proxies measured with classical OpenCV detectors. "Eye contact" means the
face is front-facing and near the centre of the screen (not real gaze tracking); "posture" is how
steady the head stays; "expression" is a simple smile detector. They give practice hints only.
"""

import numpy as np

MIN_SAMPLES = 6
MAX_SAMPLES = 400


def _clean(samples):
    out = []
    for s in list(samples or [])[:MAX_SAMPLES] if isinstance(samples, (list, tuple)) else []:
        if not isinstance(s, dict):
            continue
        frontal = s.get("frontal")
        if frontal not in (True, False, None):
            continue
        row = {"frontal": frontal, "smile": bool(s.get("smile"))}
        for k in ("cx", "cy", "size"):
            try:
                v = float(s.get(k)) if s.get(k) is not None else None
            except (TypeError, ValueError):
                v = None
            row[k] = v if v is not None and 0.0 <= v <= 1.5 else None
        if frontal is True and None in (row["cx"], row["cy"], row["size"]):
            row["frontal"] = None
        out.append(row)
    return out


def body_language_summary(samples):
    rows = _clean(samples)
    if len(rows) < MIN_SAMPLES:
        return {
            "available": False,
            "samples": len(rows),
            "message": "Not enough camera samples for a body language report (turn on integrity monitoring and "
            "answer for at least a minute).",
        }
    n = len(rows)
    front = [r for r in rows if r["frontal"] is True]
    contact = [r for r in front if abs(r["cx"] - 0.5) <= 0.2 and 0.15 <= r["cy"] <= 0.65]
    eye_contact = round(100 * len(contact) / n, 1)
    away = round(100 * sum(1 for r in rows if r["frontal"] is False) / n, 1)
    absent = round(100 * sum(1 for r in rows if r["frontal"] is None) / n, 1)

    if len(front) >= 3:
        cy = np.array([r["cy"] for r in front])
        size = np.array([r["size"] for r in front])
        cx = np.array([r["cx"] for r in front])
        steadiness = float(np.std(cy) + 0.6 * np.std(size))
        posture = round(max(0.0, 100.0 - steadiness / 0.12 * 100.0), 1)
        moves = np.hypot(np.diff(cx), np.diff(cy))
        movement = float(moves.mean()) if len(moves) else 0.0
        calm = round(max(0.0, 100.0 - movement / 0.10 * 100.0), 1)
        smile_pct = round(100 * sum(1 for r in front if r["smile"]) / len(front), 1)
    else:
        posture = calm = 0.0
        smile_pct = 0.0

    score = round(0.5 * eye_contact + 0.3 * posture + 0.2 * calm, 1)
    posture_label = "steady" if posture >= 70 else "mostly steady" if posture >= 45 else "unsteady"
    movement_label = "calm" if calm >= 70 else "moderate movement" if calm >= 40 else "restless"

    tips = []
    if eye_contact >= 70:
        tips.append("Good screen contact: your face stayed front-facing and centred most of the time.")
    elif eye_contact >= 40:
        tips.append("Your face was front-facing only part of the time. Look at the camera when you give the main point.")
    else:
        tips.append("You were often turned away, off-centre or out of frame. Sit centred and face the camera.")
    if absent >= 20:
        tips.append(f"You were out of the camera view for about {absent:.0f}% of the interview.")
    if away >= 20:
        tips.append(f"Your head was turned away in about {away:.0f}% of the samples. Avoid looking at notes or another screen.")
    if posture_label == "unsteady":
        tips.append("Your head position changed a lot (leaning or slouching). Sit upright and keep a steady distance.")
    elif posture_label == "steady":
        tips.append("Steady posture: you kept a consistent distance and height.")
    if movement_label == "restless":
        tips.append("You moved a lot while answering. Calm, controlled movement looks more confident.")
    if len(front) >= 3:
        if smile_pct < 5:
            tips.append("No smile was detected. A natural smile at the start and end adds warmth (the detector is approximate).")
        elif smile_pct > 70:
            tips.append("You smiled most of the time. Match your expression to the question, for example serious for technical points.")
        else:
            tips.append("A natural amount of smiling was detected.")
    return {
        "available": True,
        "samples": n,
        "non_verbal_score": score,
        "eye_contact_pct": eye_contact,
        "head_turned_pct": away,
        "out_of_view_pct": absent,
        "posture_score": posture,
        "posture_label": posture_label,
        "movement_score": calm,
        "movement_label": movement_label,
        "smile_pct": smile_pct,
        "tips": tips,
        "note": "Measured with simple OpenCV face detectors: practice hints, not real gaze or emotion recognition.",
    }
