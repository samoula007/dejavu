#!/bin/bash
# Fresh Ubuntu CUDA image -> working pipeline. Versions are pinned to what was tested.
set -euo pipefail; cd "$(dirname "$0")"; export PATH=$PATH:/usr/local/cuda/bin
python3 -m pip install -q --break-system-packages "numpy>=2.1,<3" opencv-python-headless==5.0.0.93 faiss-cpu==1.16.1 pandas==3.1.2 pyarrow==27.0.0 pillow==13.0.0 lxml==6.2.1 requests==2.34.2 tqdm pyyaml pytest
g++ -O2 -std=c++17 -shared -fPIC host_sift.cpp -o libhostsift.so
nvcc -O3 -std=c++17 -shared -Xcompiler -fPIC,-fopenmp,-O3 gpulib.cu -o libgpu.so -lgomp
python3 -c "import torch, glib; print('ready', torch.__version__, torch.cuda.get_device_name(0))"
