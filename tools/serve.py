import os
import argparse
import sys
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
import uvicorn

parser = argparse.ArgumentParser()
parser.add_argument("--host", default="127.0.0.1")
parser.add_argument("--port", type=int, default=int(os.environ.get("PORT","3000")))
parser.add_argument("--strictPort", action="store_true")
args = parser.parse_args()
uvicorn.run("annotabench.api:app",host=args.host,port=args.port)
