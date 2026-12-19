"""Copies of the scorecard's task 28 clip with a longer pause: anob.wav has exactly 0.30 s of
digital silence at 1.635 s (after "Click Export as PDF."); this writes anob_p450.wav,
anob_p600.wav, anob_p900.wav and anob_p1200.wav beside it with that many ms there. Run from
scorecard/ (tasks 2845, 2860, 2890 and 28120)."""
import wave

with wave.open("clips/anob.wav") as src:
    params, pcm = src.getparams(), src.readframes(src.getnframes())
at = int(1.6354166666666667 * 24000) * 2
for ms in (450, 600, 900, 1200):
    with wave.open(f"clips/anob_p{ms}.wav", "wb") as w:
        w.setparams(params)
        w.writeframes(pcm[:at] + b"\0\0" * int(24000 * (ms - 300) / 1000) + pcm[at:])
