#!/bin/bash
cd /tmp/bench; H1=$(cat half1_len.txt); O=/tmp/bench/out/f4.jsonl
b(){ timeout 90 /tmp/v/bin/python bench4.py "$@" 2>&1 | sed "s/${GEMINI_API_KEY}/[KEY]/g" | tail -1 >> $O; sleep 2; }
rep(){ n=$1; shift; for i in $(seq $n); do for m in gemini-live-1 gemini-4-live; do b $m "$@"; done; done; }
for s in 300 200 100; do rep 5 p1-s$s --voice click_send.wav --silence $s --listen 7; done
for s in 300 200 100; do for p in 250 500 800; do rep 3 p2-s$s-p$p --voice two_$p.wav --split $H1 --silence $s --listen 8; done; done
rep 10 p3-4a --big --prompt 3
rep 10 p4b --big --prompt 3 --note
rep 10 p4c-silent --big --prompt 3 --nonblocking --scheduling SILENT
rep 10 p4c-whenidle --big --prompt 3 --nonblocking --scheduling WHEN_IDLE
rep 10 p4d --big --prompt 3d
rep 5 p5 --immediate
echo ALLDONE >> /tmp/bench/out/f4.done
