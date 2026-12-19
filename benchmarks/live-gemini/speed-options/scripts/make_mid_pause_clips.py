"""Copies of three scorecard clips with a longer pause inside the request, where a
person stops to think: after "Type this." in dictate2.wav (task 24), after "in" in
"Type hello world in the name field" (e3.wav, task 3), and in the form sentence
(form.wav, task 17) after "Fill in the form." and after "Dana Lee,". Digital silence
is inserted at a quiet point so the whole pause is the length in the name (the
dictate2 and form pauses already hold some quiet). Run from scorecard/ (tasks 2460,
2490, 360, 390, 1790 and 1795)."""

import wave

SR = 24000


def insert(src, dst, at_s, add_ms):
    with wave.open(f"clips/{src}.wav") as w:
        params, pcm = w.getparams(), w.readframes(w.getnframes())
    at = int(at_s * SR) * 2
    with wave.open(f"clips/{dst}.wav", "wb") as w:
        w.setparams(params)
        w.writeframes(pcm[:at] + b"\0\0" * int(SR * add_ms / 1000) + pcm[at:])


# dictate2: quiet from 0.74 to 1.00 s after "Type this." (0.26 s)
insert("dictate2", "dictate2_p600", 0.86, 600 - 260)
insert("dictate2", "dictate2_p900", 0.86, 900 - 260)
# e3: a 0.06 s dip at 1.22 s between "in" and "the"
insert("e3", "e3_p600", 1.22, 600 - 60)
insert("e3", "e3_p900", 1.22, 900 - 60)
# form: 0.46 s of quiet from 0.96 s after "Fill in the form.", 0.38 s from 2.86 s after "Dana Lee,"
insert("form", "form_p900a", 1.2, 900 - 460)
insert("form", "form_p900b", 3.0, 900 - 380)
