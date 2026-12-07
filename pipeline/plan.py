"""Work out which week to build, and skip it if it already exists.

Usage: python pipeline/plan.py [YYYY-MM-DD]
"""
import sys

from common import pending_weeks, published_weeks, set_output, window

start, end, week = window(sys.argv[1] if len(sys.argv) > 1 else "")
done = week in published_weeks() or week in pending_weeks()
if done:
    print(f"{week} already exists, nothing to build.", file=sys.stderr)
set_output(week=week, start=start.isoformat(), end=end.isoformat(), skip=str(done).lower())
