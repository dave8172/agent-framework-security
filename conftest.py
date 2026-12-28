"""pytest: put the pinned suite (runner, scorer, world, targets) on the path."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "suite"))
