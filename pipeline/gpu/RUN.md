# Full run on a rented GPU
Needs: CUDA 12.8+ image with torch (tested: runpod/pytorch:1.0.2-cu1281-torch280-ubuntu2404), 500 GB disk, 16+ vCPUs, 24 GB+ GPU memory, 60 GB+ RAM. `pod.env` holds POD_HOST and POD_PORT.

    ./pod.sh push                                     # code, from the Mac
    ./install.sh                                      # on the pod, about 20 s
    ./check_ref.sh /root/w/ref                        # must end in PASS
    WORKERS=<vCPUs> python3 full.py /root/w/two setup /root/w/frame.sqlite 0.02 && WORKERS=<vCPUs> python3 full.py /root/w/two run      # 2% check
    WORKERS=<vCPUs> python3 full.py /root/w/all setup /root/w/frame.sqlite
    WORKERS=<vCPUs> python3 full.py /root/w/all run   # resumable: same command again
    WORKERS=<vCPUs> python3 full.py /root/w/all after # mfcir's report, review plan, sensitivity test, bundle

The GPU only discards pairs. Anything within 2 matched points of the bar is decided by mfcir 0.6.0's own code on the images. Settings must equal c63169485d06.
Give the real vCPU count in WORKERS: containers report the host's.
