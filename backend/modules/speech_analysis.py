"""
Speech & communication analysis (offline, numpy + wave only).

Two steps:
    analyze_audio(wav_bytes)              -> raw delivery metrics measured from the recording
    communication_report(audio, n_words)  -> pace (words/minute), pauses, volume, 0-100 score, tips

Measured from the audio signal itself (not from the transcript):
    duration, speaking time, pause ratio, number/length of pauses, loudness and its variation.
Combined with the final answer's word count to get speaking pace in words per minute.
"""

import io
import wave

import numpy as np

FRAME_MS = 30
PAUSE_MIN_S = 0.7  # a silence at least this long counts as a pause
LONG_PAUSE_S = 2.0
IDEAL_WPM = (110, 160)  # comfortable interview speaking rate
IDEAL_PAUSE_RATIO = (0.08, 0.35)


def _read_wav(wav_bytes):
    with wave.open(io.BytesIO(wav_bytes), "rb") as w:
        channels, width, rate, n = w.getnchannels(), w.getsampwidth(), w.getframerate(), w.getnframes()
        if rate <= 0 or channels <= 0:
            raise ValueError("The WAV header is invalid.")
        if n > rate * (MAX_SECONDS + 5):
            raise ValueError("The recording is too long (maximum 5 minutes per answer).")
        raw = w.readframes(n)
    if width == 2:
        data = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0
    elif width == 1:
        data = (np.frombuffer(raw, dtype=np.uint8).astype(np.float32) - 128.0) / 128.0
    elif width == 4:
        data = np.frombuffer(raw, dtype="<i4").astype(np.float32) / 2147483648.0
    elif width == 3:
        b = np.frombuffer(raw, dtype=np.uint8).reshape(-1, 3)
        ints = b[:, 0].astype(np.int32) | (b[:, 1].astype(np.int32) << 8) | (b[:, 2].astype(np.int32) << 16)
        ints = np.where(ints & 0x800000, ints - 0x1000000, ints)
        data = ints.astype(np.float32) / 8388608.0
    else:
        raise ValueError(f"Unsupported WAV sample width: {width}")
    if channels > 1:
        data = data[: len(data) - len(data) % channels].reshape(-1, channels).mean(axis=1)
    return data, rate


MAX_SECONDS = 300


PITCH_MIN_HZ, PITCH_MAX_HZ = 70, 400
MAX_PITCH_SECONDS = 120  # long recordings are sampled, to keep the CPU use small


def pitch_stats(signal, rate):
    """Rough voice pitch from autocorrelation (numpy only).
    Returns (mean_hz, variation_in_semitones) or (None, None) when there is not enough clear voiced speech.
    Variation is the standard deviation of the pitch in semitones: near 0 = monotone."""
    step = max(1, int(rate // 8000))  # work at about 8 kHz
    x = np.asarray(signal[: int(rate * MAX_PITCH_SECONDS)][::step], dtype=np.float64)
    sr = rate / step
    win, hop = int(sr * 0.040), int(sr * 0.020)
    if len(x) < win * 10:
        return None, None
    lo, hi = int(sr / PITCH_MAX_HZ), int(sr / PITCH_MIN_HZ)
    energy_floor = max(1e-4, float(np.percentile(np.abs(x), 60)) * 0.5)
    f0 = []
    for start in range(0, len(x) - win, hop):
        seg = x[start : start + win]
        if np.sqrt(np.mean(seg**2)) < energy_floor:
            continue
        seg = seg - seg.mean()
        spec = np.fft.rfft(seg, 2 * win)
        ac = np.fft.irfft(spec * np.conj(spec))[:win]
        if ac[0] <= 0 or hi >= len(ac):
            continue
        lag = lo + int(np.argmax(ac[lo:hi]))
        if ac[lag] / ac[0] > 0.5:  # clearly periodic = voiced
            f0.append(sr / lag)
    if len(f0) < 15:
        return None, None
    f0 = np.array(f0)
    keep = (f0 > np.median(f0) / 1.6) & (f0 < np.median(f0) * 1.6)  # drop octave jumps
    f0 = f0[keep]
    if len(f0) < 15:
        return None, None
    semitones = 12 * np.log2(f0 / np.median(f0))
    return float(f0.mean()), float(semitones.std())


def tone_label(variation_st):
    if variation_st is None:
        return "not measured"
    if variation_st < 1.0:
        return "monotone"
    if variation_st > 5.0:
        return "very varied"
    return "natural"


def analyze_audio(wav_bytes):
    """Measure delivery metrics from a WAV recording. Raises ValueError for unreadable audio."""
    try:
        signal, rate = _read_wav(wav_bytes)
    except (wave.Error, EOFError, ValueError) as e:
        raise ValueError(f"Could not read the recording as WAV audio: {e}")
    if len(signal) < rate * 0.3:
        raise ValueError("The recording is too short to analyse.")
    if len(signal) > rate * MAX_SECONDS:
        raise ValueError("The recording is too long (maximum 5 minutes per answer).")

    frame = max(1, int(rate * FRAME_MS / 1000))
    n_frames = len(signal) // frame
    frames = signal[: n_frames * frame].reshape(n_frames, frame)
    rms = np.sqrt((frames**2).mean(axis=1) + 1e-12)
    db = 20 * np.log10(rms + 1e-9)

    peak_db = float(np.percentile(db, 95))
    floor_db = float(np.percentile(db, 10))
    threshold = max(floor_db + 8.0, peak_db - 25.0, -60.0)  # adaptive speech/silence split
    voiced = db > threshold
    if voiced.sum() == 0 or peak_db < -55:
        return {
            "pitch_mean_hz": None,
            "pitch_variation_st": None,
            "tone_label": "not measured",
            "duration_s": round(len(signal) / rate, 2),
            "speaking_s": 0.0,
            "pause_ratio": 1.0,
            "pause_count": 0,
            "long_pause_count": 0,
            "longest_pause_s": round(len(signal) / rate, 2),
            "mean_volume_db": round(peak_db, 1),
            "volume_variation_db": 0.0,
            "silent": True,
        }

    # silence runs inside the speaking span (leading/trailing silence is not a "pause")
    idx = np.where(voiced)[0]
    first, last = int(idx[0]), int(idx[-1])
    span = voiced[first : last + 1]
    runs, run = [], 0
    for v in span:
        if not v:
            run += 1
        elif run:
            runs.append(run)
            run = 0
    pause_lengths = [r * FRAME_MS / 1000 for r in runs if r * FRAME_MS / 1000 >= PAUSE_MIN_S]
    speaking_s = float(voiced.sum()) * FRAME_MS / 1000
    span_s = len(span) * FRAME_MS / 1000

    pitch_mean, pitch_var = pitch_stats(signal, rate)
    return {
        "pitch_mean_hz": round(pitch_mean, 1) if pitch_mean else None,
        "pitch_variation_st": round(pitch_var, 2) if pitch_var is not None else None,
        "tone_label": tone_label(pitch_var),
        "duration_s": round(len(signal) / rate, 2),
        "speaking_s": round(speaking_s, 2),
        "pause_ratio": round(max(0.0, 1.0 - speaking_s / span_s), 3) if span_s else 0.0,
        "pause_count": len(pause_lengths),
        "long_pause_count": sum(1 for p in pause_lengths if p >= LONG_PAUSE_S),
        "longest_pause_s": round(max(pause_lengths), 2) if pause_lengths else 0.0,
        "mean_volume_db": round(float(db[voiced].mean()), 1),
        "volume_variation_db": round(float(db[voiced].std()), 1),
        "silent": False,
    }


def _band_score(value, ideal_low, ideal_high, floor_low, ceil_high):
    """100 inside the ideal band, falling linearly to 30 at floor_low / ceil_high."""
    if ideal_low <= value <= ideal_high:
        return 100.0
    if value < ideal_low:
        return max(30.0, 100.0 - 70.0 * (ideal_low - value) / max(1e-9, ideal_low - floor_low))
    return max(30.0, 100.0 - 70.0 * (value - ideal_high) / max(1e-9, ceil_high - ideal_high))


def communication_report(audio, n_words):
    """Combine the measured audio with the final answer's word count into a 0-100 communication score."""
    if audio.get("silent") or audio.get("speaking_s", 0) <= 0:
        return {
            **audio,
            "words": n_words,
            "wpm": 0.0,
            "pace_label": "no speech detected",
            "communication_score": 0.0,
            "feedback": ["No speech was detected in the recording. Check your microphone and speak clearly."],
        }

    minutes = max(audio["duration_s"], 1e-6) / 60.0
    wpm = round(n_words / minutes, 1)
    pace = _band_score(wpm, IDEAL_WPM[0], IDEAL_WPM[1], 60, 220)
    pause = _band_score(audio["pause_ratio"], IDEAL_PAUSE_RATIO[0], IDEAL_PAUSE_RATIO[1], 0.0, 0.7)
    pause -= min(30.0, 10.0 * audio["long_pause_count"])
    vol = 100.0
    if audio["mean_volume_db"] < -38:
        vol -= 40
    elif audio["mean_volume_db"] < -32:
        vol -= 20
    if audio["volume_variation_db"] < 3.0:
        vol -= 15  # very flat delivery
    score = round(max(0.0, min(100.0, 0.45 * pace + 0.35 * max(0.0, pause) + 0.20 * vol)), 1)

    feedback = []
    if wpm < IDEAL_WPM[0]:
        label = "slow"
        feedback.append(f"Your pace is {wpm} words/minute — a bit slow. Aim for {IDEAL_WPM[0]}-{IDEAL_WPM[1]}.")
    elif wpm > IDEAL_WPM[1]:
        label = "fast"
        feedback.append(f"Your pace is {wpm} words/minute — quite fast. Slow down to {IDEAL_WPM[0]}-{IDEAL_WPM[1]} so every point lands.")
    else:
        label = "good"
        feedback.append(f"Good speaking pace ({wpm} words/minute).")
    if audio["long_pause_count"]:
        feedback.append(
            f"You paused for {audio['longest_pause_s']}s at least once. Brief pauses help, "
            "but long silences can sound unsure — outline your answer before you start."
        )
    elif audio["pause_ratio"] > IDEAL_PAUSE_RATIO[1]:
        feedback.append("You pause a lot between words. Try to keep your thoughts flowing.")
    elif audio["pause_ratio"] < IDEAL_PAUSE_RATIO[0]:
        feedback.append("You barely pause. Short pauses between ideas make you easier to follow.")
    if audio["mean_volume_db"] < -32:
        feedback.append("Your voice is quiet. Speak a little louder or move closer to the microphone.")
    if audio["volume_variation_db"] < 3.0:
        feedback.append("Your delivery sounds flat. Vary your emphasis on key points.")
    if audio.get("tone_label") == "monotone":
        feedback.append("Your pitch hardly changes (monotone). Raise and lower your voice on key words to sound engaged.")
    elif audio.get("tone_label") == "natural":
        feedback.append("Good tone variation in your voice.")
    return {**audio, "words": n_words, "wpm": wpm, "pace_label": label, "communication_score": score, "feedback": feedback}
