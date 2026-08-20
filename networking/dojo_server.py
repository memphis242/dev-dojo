#!/usr/bin/env python3
from pathlib import Path
import sys
DOJO_ROOT = Path(__file__).resolve().parent
REPOSITORY_ROOT = DOJO_ROOT.parent
if str(REPOSITORY_ROOT) not in sys.path: sys.path.insert(0, str(REPOSITORY_ROOT))
from dojo_platform.server import main
if __name__ == "__main__": main(DOJO_ROOT)

