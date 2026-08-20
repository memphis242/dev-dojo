from pathlib import Path
import sys
DOJO_ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(DOJO_ROOT.parent))
from dojo_platform.server import main
if __name__ == "__main__": main(DOJO_ROOT)
