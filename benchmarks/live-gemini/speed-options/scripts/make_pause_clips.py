"""Copies of the scorecard's task 28 clip with a longer pause: anob.wav has exactly 0.30 s of
digital silence at 1.635 s (after "Click Export as PDF."); this writes anob_p450.wav and
anob_p600.wav beside it with 0.45 and 0.6 s there. Run from scorecard/ (tasks 2845 and 2860)."""
import wave

with wave.open("clips/anob.wav") as src:
    params, pcm = src.getparams(), src.readframes(src.getnframes())
at = int(1.6354166666666667 * 24000) * 2
for ms in (450, 600):
    with wave.open(f"clips/anob_p{ms}.wav", "wb") as w:
        w.setparams(params)
        w.writeframes(pcm[:at] + b"\0\0" * int(24000 * (ms - 300) / 1000) + pcm[at:])
