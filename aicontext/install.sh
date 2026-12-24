#!/bin/sh

set -eu

SCRIPT_DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd -P)
CONFIG_HOME=${XDG_CONFIG_HOME:-"$HOME/.config"}
OPENCODE_DIR="$CONFIG_HOME/opencode"

SKILLS_SOURCE="$SCRIPT_DIR/skills"
AGENTS_SOURCE="$SCRIPT_DIR/agents"
SKILLS_LINK="$OPENCODE_DIR/skills/product-forge-ai"
AGENTS_LINK="$OPENCODE_DIR/agents/product-forge-ai"

if [ ! -d "$SKILLS_SOURCE" ]; then
  printf 'Error: no existe la carpeta de skills: %s\n' "$SKILLS_SOURCE" >&2
  exit 1
fi

if [ ! -d "$AGENTS_SOURCE" ]; then
  printf 'Error: no existe la carpeta de agentes: %s\n' "$AGENTS_SOURCE" >&2
  exit 1
fi

check_destination() {
  source=$1
  link=$2

  if [ -L "$link" ]; then
    current=$(readlink "$link")
    if [ "$current" = "$source" ]; then
      return 0
    fi

    printf 'Error: ya existe un symlink con otro destino: %s -> %s\n' \
      "$link" "$current" >&2
    return 1
  fi

  if [ -e "$link" ]; then
    printf 'Error: ya existe una ruta que no es symlink: %s\n' "$link" >&2
    return 1
  fi
}

# Validar ambos destinos antes de crear ninguno para evitar una instalación parcial.
check_destination "$SKILLS_SOURCE" "$SKILLS_LINK"
check_destination "$AGENTS_SOURCE" "$AGENTS_LINK"

mkdir -p "$OPENCODE_DIR/skills" "$OPENCODE_DIR/agents"

if [ ! -L "$SKILLS_LINK" ]; then
  ln -s "$SKILLS_SOURCE" "$SKILLS_LINK"
  printf 'Creado: %s -> %s\n' "$SKILLS_LINK" "$SKILLS_SOURCE"
else
  printf 'Ya existe: %s -> %s\n' "$SKILLS_LINK" "$SKILLS_SOURCE"
fi

if [ ! -L "$AGENTS_LINK" ]; then
  ln -s "$AGENTS_SOURCE" "$AGENTS_LINK"
  printf 'Creado: %s -> %s\n' "$AGENTS_LINK" "$AGENTS_SOURCE"
else
  printf 'Ya existe: %s -> %s\n' "$AGENTS_LINK" "$AGENTS_SOURCE"
fi

printf 'Instalación completada.\n'
