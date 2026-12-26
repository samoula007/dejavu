#!/bin/bash
# reference test in the background, result in results/retest_cmp.txt
cd /root/w/gpu; python3 reset.py /root/w/ref.new; WORKERS=5 python3 drive.py /root/w/ref.new gpu retrieve verify > /root/w/results/retest.log 2>&1; python3 compare_ref.py /root/w/ref /root/w/ref.new > /root/w/results/retest_cmp.txt 2>&1
