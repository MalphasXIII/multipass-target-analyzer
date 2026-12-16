#!/bin/bash
# Crée « Multipass Target Analyzer.app » dans ~/Applications.
set -e
SRC="$(cd "$(dirname "$0")" && pwd)"
APP="$HOME/Applications/Multipass Target Analyzer.app"
cd "$SRC"
[ -f .venv/ok ] || { python3 -m venv .venv && .venv/bin/pip install --upgrade pip && .venv/bin/pip install -r requirements.txt && touch .venv/ok; }
mkdir -p "$APP/Contents/MacOS"
cat > "$APP/Contents/Info.plist" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<plist version="1.0"><dict>
  <key>CFBundleName</key><string>Multipass Target Analyzer</string>
  <key>CFBundleIdentifier</key><string>fr.multipass.targetanalyzer</string>
  <key>CFBundleExecutable</key><string>multipass</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>CFBundleIconFile</key><string>icone</string>
  <key>NSHighResolutionCapable</key><true/>
</dict></plist>
PLIST
# Icône : conversion de assets/icone-1024.png en .icns (outils macOS sips et iconutil)
mkdir -p "$APP/Contents/Resources"
if command -v iconutil >/dev/null && [ -f assets/icone-1024.png ]; then
  SET="$(mktemp -d)/icone.iconset"; mkdir -p "$SET"
  for s in 16 32 128 256 512; do
    sips -z $s $s assets/icone-1024.png --out "$SET/icon_${s}x${s}.png" >/dev/null
    sips -z $((s*2)) $((s*2)) assets/icone-1024.png --out "$SET/icon_${s}x${s}@2x.png" >/dev/null
  done
  iconutil -c icns "$SET" -o "$APP/Contents/Resources/icone.icns" || true
fi
printf '#!/bin/bash\ncd %q && exec .venv/bin/python -m multipass\n' "$SRC" > "$APP/Contents/MacOS/multipass"
chmod +x "$APP/Contents/MacOS/multipass"
echo "Application créée : $APP"
echo "Garde le dossier source à sa place : l'application l'utilise."
