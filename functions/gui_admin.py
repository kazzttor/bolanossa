#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Shim de compatibilidade - implementação real em bolanossa.gui_admin."""

import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from bolanossa.gui_admin import *  # noqa: F401,F403

if __name__ == "__main__":
    from bolanossa.gui_admin import main
    main()
