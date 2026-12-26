"""list_months.py DB_DIR MONTH... : list given months, one process each, into their own database"""
import common, sys
from concurrent.futures import ThreadPoolExecutor
from mfcir import config, pmc
cfg = config.load(data_dir=sys.argv[1])
with ThreadPoolExecutor(len(sys.argv) - 2) as ex: list(ex.map(lambda m: pmc.frame(cfg, m, m), sys.argv[2:]))
print("LISTED", *sys.argv[2:])
