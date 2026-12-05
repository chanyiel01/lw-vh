"""lewei-vh 入口：python run.py"""
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from lv import server  # noqa: E402

if __name__ == "__main__":
    server.main()
