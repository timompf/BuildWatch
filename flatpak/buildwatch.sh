#!/bin/sh
export PYTHONPATH=/app/lib/buildwatch
exec python3 -P -s -m buildwatch "$@"
