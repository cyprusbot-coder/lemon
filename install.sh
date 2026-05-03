#!/usr/bin/env bash
# Lemon Agent — one-line installer
# Usage: bash <(curl -fsSL https://raw.githubusercontent.com/cyprusbot-coder/lemon/main/install.sh)
set -e

REPO_URL="https://github.com/cyprusbot-coder/lemon.git"

BOLD="\033[1m"
GREEN="\033[32m"
YELLOW="\033[33m"
RED="\033[31m"
RESET="\033[0m"

log()  { echo -e "  ${BOLD}$*${RESET}"; }
ok()   { echo -e "  ${GREEN}✓${RESET} $*"; }
warn() { echo -e "  ${YELLOW}⚠${RESET}  $*"; }
err()  { echo -e "  ${RED}✗${RESET}  $*"; exit 1; }

echo ""
echo -e "  /\\_/\\ "
echo -e " ( o.o )  ${BOLD}Lemon Agent installer${RESET}"
echo -e "  > ^ < "
echo ""

# ── Check Python ────────────────────────────────────────────────────────────

if command -v python3 &>/dev/null; then
    PY=python3
elif command -v python &>/dev/null; then
    PY=python
else
    err "Python не найден. Установите Python 3.10+ и повторите."
fi

PY_MAJOR=$($PY -c "import sys; print(sys.version_info.major)")
PY_MINOR=$($PY -c "import sys; print(sys.version_info.minor)")
PY_VER="$PY_MAJOR.$PY_MINOR"

if [ "$PY_MAJOR" -lt 3 ] || { [ "$PY_MAJOR" -eq 3 ] && [ "$PY_MINOR" -lt 10 ]; }; then
    err "Нужен Python 3.10+, найден $PY_VER"
fi
ok "Python $PY_VER"

# ── Install ─────────────────────────────────────────────────────────────────

log "Клонирование репозитория..."
if [ -d "$HOME/lemon" ]; then
    warn "~/lemon уже существует, обновляю..."
    cd "$HOME/lemon" && git pull --quiet
else
    git clone --quiet "$REPO_URL" "$HOME/lemon"
    cd "$HOME/lemon"
fi

log "Создание виртуального окружения..."
$PY -m venv .venv
source .venv/bin/activate
pip install -q --upgrade pip
pip install -q -e .
ok "lemon-agent установлен"

# ── PATH ────────────────────────────────────────────────────────────────────

LEMON_BIN="$HOME/lemon/.venv/bin"
if ! grep -q "lemon/.venv/bin" "$HOME/.bashrc" 2>/dev/null; then
    echo "" >> "$HOME/.bashrc"
    echo "# Lemon Agent" >> "$HOME/.bashrc"
    echo "export PATH=\"$LEMON_BIN:\$PATH\"" >> "$HOME/.bashrc"
fi

# ── Create home dir ─────────────────────────────────────────────────────────

mkdir -p "$HOME/.lemon/skills"
ok "Директория ~/.lemon создана"

# ── Done ────────────────────────────────────────────────────────────────────

echo ""
echo -e "  ${GREEN}${BOLD}Готово! 🐱${RESET}"
echo ""
echo "  Перезагрузите PATH и запустите настройку:"
echo ""
echo -e "    ${BOLD}source ~/.bashrc && lemon setup${RESET}"
echo ""
