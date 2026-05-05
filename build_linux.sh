#!/bin/bash
# Equivalent de build_exe.bat pour Ubuntu/Linux

echo "============================================"
echo "  Skeez Click - Build binaire Linux"
echo "============================================"
echo

echo "[1/4] Installation des dépendances système..."
sudo apt-get install -y python3-pip python3-tk python3-dev python3-xlib 2>/dev/null
echo "  Fait."
echo

echo "[2/4] Installation des dépendances Python..."
pip3 install -q pynput customtkinter pyinstaller pillow
echo "  Fait."
echo

echo "[3/4] Génération de l'icône..."
python3 create_icon.py
echo

echo "[4/4] Build de Skeez Click..."
python3 -m PyInstaller --onefile --windowed \
    --name "Skeez Click" \
    --add-data "icon.ico:." \
    --hidden-import pynput.keyboard \
    --hidden-import pynput.mouse \
    --collect-all customtkinter \
    autoclick.py

echo
if [ -f "dist/Skeez Click" ]; then
    echo "  ============================================"
    echo "   SUCCESS!"
    echo "   dist/Skeez Click est prêt."
    echo "   Déplacez-le où vous voulez — Python n'est pas requis."
    echo "  ============================================"
else
    echo "  Build échoué. Vérifiez les erreurs ci-dessus."
fi
echo
