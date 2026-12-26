"""drive.py DIR gpu|orig [process] [retrieve] [verify]   runs the chosen version of each stage on a database"""
import common, sys, json, os
from mfcir import config
W = int(os.environ.get("WORKERS", 9))
def main():
    cfg = config.load(data_dir=sys.argv[1]); cfg["workers"] = W
    for s in sys.argv[3:] or ["process", "retrieve", "verify"]:
        if sys.argv[2] == "gpu": m = __import__(s + "_gpu")
        else: m = __import__("mfcir." + s, fromlist=["run"])
        print(s, json.dumps(m.run(cfg)), flush=True)
if __name__ == "__main__": main()
