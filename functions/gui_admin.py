#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Shim de compatibilidade - implementação real em bolanossa.gui_admin."""
from bolanossa.gui_admin import *  # noqa: F401,F403

if __name__ == "__main__":
    from bolanossa.gui_admin import main
    main()
