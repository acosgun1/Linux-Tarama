#!/usr/bin/env bash
# Sade Tarama'yı kaldırır (ayarlar ~/.config/SadeTarama içinde kalır).
rm -rf "$HOME/.local/share/sade-tarama"
rm -f "$HOME/.local/bin/sade-tarama" "$HOME/.local/share/applications/sade-tarama.desktop" \
      "$HOME/.local/share/icons/hicolor/scalable/apps/sade-tarama.svg"
update-desktop-database "$HOME/.local/share/applications" >/dev/null 2>&1 || true
echo "Kaldırıldı."
