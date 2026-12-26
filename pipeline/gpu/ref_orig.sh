#!/bin/bash
cd /root/w/gpu; OMP=6; OMP_NUM_THREADS=6 WORKERS=7 setsid nohup python3 drive.py /root/w/ref orig retrieve verify > /root/w/results/orig060.log 2>&1 < /dev/null &
