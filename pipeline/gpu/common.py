import os, sys
for k in ('OMP_NUM_THREADS', 'OPENBLAS_NUM_THREADS', 'MKL_NUM_THREADS'): os.environ[k] = '1'      # many worker processes: one thread each
os.environ.setdefault('OMP_WAIT_POLICY', 'passive'); os.environ.setdefault('GOMP_SPINCOUNT', '0')
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "mfcir_full_v060")]
from mfcir import net
net.UA = "research-client/0.1"      # generic: no contact details, no project name
def fitted(w, h, side, up):
    """Size imgio.fit() gives, without touching pixels."""
    m = max(h, w); f = side / m if m > side else (min(up / m, 2.0) if up and m < up else 1.0)
    return (w, h) if abs(f - 1) < 1e-6 else (max(1, round(w * f)), max(1, round(h * f)))
FROZEN = "c63169485d06"      # settings that passed the held-out test (run_full.sh refuses any other)
def frozen(cfg):
    from mfcir import config
    if config.fingerprint(cfg) != FROZEN: raise SystemExit(f"STOPPED: settings {config.fingerprint(cfg)} differ from those that passed the final test ({FROZEN}).")
