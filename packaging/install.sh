#!/usr/bin/env bash
# Sade Tarama'yı kullanıcı klasörüne kurar (root gerekmez).
set -e
DIR="$(cd "$(dirname "$0")" && pwd)"
DEST="$HOME/.local/share/sade-tarama"
APPS="$HOME/.local/share/applications"
ICONS="$HOME/.local/share/icons/hicolor/scalable/apps"

rm -rf "$DEST"
mkdir -p "$DEST" "$APPS" "$ICONS" "$HOME/.local/bin"
cp -r "$DIR/SadeTarama/." "$DEST/"
cp "$DIR/sade-tarama.svg" "$ICONS/sade-tarama.svg"
ln -sf "$DEST/SadeTarama" "$HOME/.local/bin/sade-tarama"

cat > "$APPS/sade-tarama.desktop" <<DESK
[Desktop Entry]
Type=Application
Name=Sade Tarama
Comment=Fotoğraftan ölçekli 2B çizim (DXF/SVG/PNG)
Exec="$DEST/SadeTarama" %f
Icon=sade-tarama
Terminal=false
Categories=Graphics;Engineering;
MimeType=image/jpeg;image/png;image/webp;image/tiff;image/bmp;
DESK

update-desktop-database "$APPS" >/dev/null 2>&1 || true
gtk-update-icon-cache -q "$HOME/.local/share/icons/hicolor" >/dev/null 2>&1 || true

echo "Kuruldu. Uygulama menüsünde 'Sade Tarama' olarak ya da terminalde 'sade-tarama' komutuyla açabilirsin."
