"""Round 2 command line entry point. Round 1 is preserved in mold_round1.py."""
import sys
sys.dont_write_bytecode=True
from round2 import main
if __name__=="__main__": raise SystemExit(main())
