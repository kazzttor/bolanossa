@echo off
setlocal enabledelayedexpansion
echo Reconstrunido a tabela
python bolanossa.py --init-db --force
echo Realizando atualizacao total
python bolanossa.py --full-update
echo Arquivando torneios antigos
python bolanossa.py --auto-archive
echo Recalculando campeonato com IA
python bolanossa.py --update --treinar-ml
echo Base reconstruida
@echo on