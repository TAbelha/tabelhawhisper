#!/usr/bin/env bash
set -euo pipefail

REPO="$(cd "$(dirname "$0")" && pwd)"
NIRI_SCRIPTS="$HOME/.config/niri/scripts"
DMS_PLUGINS="$HOME/.config/DankMaterialShell/plugins"
CFG_DIR="$HOME/.config/dms-dictation"
DATA_DIR="$HOME/.local/share/dms-dictation"

echo "==> dms-dictation installer"

# One-time migration from legacy config dirs (newest first); mv keeps history.json and perms
for old in "$HOME/.config/tabelha/tabelhawhisper" "$HOME/.config/tabelha/whisper-dictate" "$HOME/.config/tabela/whisper-dictate"; do
    if [ ! -e "$CFG_DIR" ] && [ -d "$old" ]; then
        mkdir -p "$(dirname "$CFG_DIR")"
        mv "$old" "$CFG_DIR"
        echo "    migrated $old -> $CFG_DIR"
    fi
done

# Saved recordings (save_audio) follow the same rename
OLD_DATA_DIR="$HOME/.local/share/tabelha/tabelhawhisper"
if [ ! -e "$DATA_DIR" ] && [ -d "$OLD_DATA_DIR" ]; then
    mkdir -p "$(dirname "$DATA_DIR")"
    mv "$OLD_DATA_DIR" "$DATA_DIR"
    # History entries store absolute recording paths
    if [ -f "$CFG_DIR/history.json" ]; then
        sed -i "s#$OLD_DATA_DIR/#$DATA_DIR/#g" "$CFG_DIR/history.json"
    fi
    echo "    migrated $OLD_DATA_DIR -> $DATA_DIR"
fi

echo "==> syncing uv environment (downloads torch on first run, may take a while)"
( cd "$REPO" && uv sync --all-groups )

echo "==> niri keybind wrapper ($NIRI_SCRIPTS/dms-dictation.sh)"
mkdir -p "$NIRI_SCRIPTS"
cat > "$NIRI_SCRIPTS/dms-dictation.sh" <<EOF
#!/usr/bin/env bash
set -euo pipefail
export PATH="\$HOME/.local/share/mise/shims:/usr/local/bin:/usr/bin:/bin:\$PATH"
exec "$REPO/.venv/bin/python" "$REPO/bin/dms_dictation.py" toggle "\$@"
EOF
chmod +x "$NIRI_SCRIPTS/dms-dictation.sh"

echo "==> dms plugin (composite: daemon pill + widget history)"
mkdir -p "$DMS_PLUGINS"
ln -sfn "$REPO/dms-plugin/dmsDictation" "$DMS_PLUGINS/dmsDictation"

# Remove legacy symlinks and niri wrappers from before the renames
for old in tabelhawhisper whisper-dictate; do
    if [ -L "$DMS_PLUGINS/$old" ]; then
        rm "$DMS_PLUGINS/$old"
        echo "    removed legacy $DMS_PLUGINS/$old"
    fi
    if [ -f "$NIRI_SCRIPTS/$old.sh" ] && grep -qE '(tabelhawhisper|whisper_dictate)\.py' "$NIRI_SCRIPTS/$old.sh"; then
        rm "$NIRI_SCRIPTS/$old.sh"
        echo "    removed legacy $NIRI_SCRIPTS/$old.sh (point your Mod+E bind at dms-dictation.sh)"
    fi
done

echo "==> config"
mkdir -p "$CFG_DIR"
if [ ! -f "$CFG_DIR/config.toml" ]; then
    cp "$REPO/config/dms-dictation.toml.example" "$CFG_DIR/config.toml"
    echo "    created $CFG_DIR/config.toml (edit as needed)"
else
    echo "    $CFG_DIR/config.toml already exists, leaving it alone"
fi

echo
echo "Pronto. A tecla Mod+E grava/transcreve."
echo
echo "Opcional: enviar a transcrição pro agente herdr focado (cola + Enter)."
echo "Adicione no binds do niri (config.kdl):"
echo "    Mod+Shift+E { spawn \"$NIRI_SCRIPTS/dms-dictation.sh\" \"--send\"; }"
echo "ATENÇÃO: o niri padrão usa Mod+Shift+E pra sair da sessão (quit);"
echo "troque ou remova esse bind antes, ou escolha outra tecla."
echo
echo "Pill flutuante aparece durante gravacao. Widget na barra mostra historico."
echo "Recarregue o dms e habilite o plugin 'DMS Dictation' nas configs."
