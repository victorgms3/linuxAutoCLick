#!/bin/bash
# Equivalent de run.bat pour Ubuntu/Linux

echo "Installation des dépendances système..."
sudo apt-get install -y python3-pip python3-tk python3-dev python3-xlib 2>/dev/null

echo "Installation des dépendances Python..."
pip3 install -q pynput customtkinter pillow

echo "Lancement de Skeez Click..."
python3 autoclick.py
