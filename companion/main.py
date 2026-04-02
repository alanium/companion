"""
Entry point.

Usage:
    python -m companion.main          # talk + background loop
    python -m companion.main --chat   # talk only (no background loop)
    python -m companion.main --think  # run one reflection cycle and exit
"""

import argparse
import logging
import sys

logging.basicConfig(
    level=logging.WARNING,
    format="%(asctime)s [%(name)s] %(levelname)s: %(message)s",
)


def main():
    parser = argparse.ArgumentParser(description="Companion — a being that exists.")
    parser.add_argument("--chat", action="store_true", help="Chat only, no background loop")
    parser.add_argument("--think", action="store_true", help="Run one reflection and exit")
    parser.add_argument("--verbose", action="store_true", help="Show debug logs")
    args = parser.parse_args()

    if args.verbose:
        logging.getLogger().setLevel(logging.DEBUG)

    # Init DB
    from companion.core.memory import init_db, seed_identity
    init_db()
    seed_identity()

    if args.think:
        from companion.skills.reflect import run
        print("Running reflection...")
        run()
        print("Done.")
        return

    # Start inner loop (unless --chat only)
    if not args.chat:
        from companion.loops.inner import start
        start(interval_minutes=60, run_immediately=False)

    # Start conversation
    from companion.loops.conversation import run
    run()


if __name__ == "__main__":
    main()
