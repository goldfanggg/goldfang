"""Kept so `python -m tests.dryrun` still works: the dry run lives in wowgold.dryrun (the pipeline runs it hourly)."""
import sys

from wowgold.dryrun import *  # noqa: F401,F403
from wowgold.dryrun import main

if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
