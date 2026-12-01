#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Compatibility wrapper - prefer `python -m bolanossa` or the `bolanossa` command."""
from bolanossa.cli import main

if __name__ == "__main__":
    import time, sys
    start_time = time.time()
    main()
    elapsed = time.time() - start_time
    hours = int(elapsed // 3600)
    minutes = int((elapsed % 3600) // 60)
    seconds = elapsed % 60
    if hours > 0:
        print(f"\nTempo total de execução: {hours}h {minutes}m {seconds:.2f}s")
    elif minutes > 0:
        print(f"\nTempo total de execução: {minutes}m {seconds:.2f}s")
    else:
        print(f"\nTempo total de execução: {seconds:.2f}s")
