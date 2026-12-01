#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Shim de compatibilidade - implementação real em bolanossa.criterios_desempate."""

import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from bolanossa.criterios_desempate import *  # noqa: F401,F403

if __name__ == "__main__":
    # Delegate to module CLI if present
    import importlib, sys
    mod = importlib.import_module("bolanossa.criterios_desempate")
    if hasattr(mod, "main"):
        mod.main()
    elif hasattr(mod, "exportar_completo") and "criterios_desempate" == "exportador_json":
        # legacy entry
        import argparse
        parser = argparse.ArgumentParser(description="Exporta dados do banco para JSON")
        parser.add_argument("--tudo", action="store_true")
        parser.add_argument("--indice", action="store_true")
        parser.add_argument("--fase", type=int)
        parser.add_argument("--slug", type=str)
        parser.add_argument("--ano", type=int)
        args = parser.parse_args()
        if args.tudo:
            mod.exportar_completo()
        elif args.indice:
            e = mod.ExportadorJSON(); e.exportar_indice(); e.fechar()
        elif args.fase:
            if not args.slug or not args.ano:
                print("[ERRO] --slug e --ano são obrigatórios com --fase"); sys.exit(1)
            e = mod.ExportadorJSON(); e.exportar_fase(args.fase, args.slug, args.ano); e.fechar()
        else:
            print("Use --tudo, --indice ou --fase <idfase> --slug <slug> --ano <ano>")
