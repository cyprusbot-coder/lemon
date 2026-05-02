#!/usr/bin/env bash
# Lemon Agent — one-line installer
# Usage: curl -fsSL https://your-domain.com/install.sh | sh
set -e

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

PY_VER=$($PY -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')")
PY_MAJOR=$($PY -c "import sys; print(sys.version_info.major)")
PY_MINOR=$($PY -c "import sys; print(sys.version_info.minor)")

if [ "$PY_MAJOR" -lt 3 ] || { [ "$PY_MAJOR" -eq 3 ] && [ "$PY_MINOR" -lt 10 ]; }; then
    err "Нужен Python 3.10+, найден $PY_VER"
fi
ok "Python $PY_VER"

# ── Check pip ───────────────────────────────────────────────────────────────

if ! $PY -m pip --version &>/dev/null; then
    err "pip не найден. Установите pip и повторите."
fi

# ── Install ─────────────────────────────────────────────────────────────────

log "Устанавливаю lemon-agent через pip…"
$PY -m pip install --quiet --upgrade lemon-agent

# Fallback: install from GitHub if not on PyPI yet
if ! command -v lemon &>/dev/null; then
    log "Устанавливаю из GitHub…"
    $PY -m pip install --quiet "git+https://github.com/your-org/lemon.git"
fi

ok "lemon-agent установлен"

# ── PATH check ──────────────────────────────────────────────────────────────

if ! command -v lemon &>/dev/null; then
    SCRIPTS_DIR=$($PY -m site --user-base)/bin
    warn "Команда 'lemon' не в PATH."
    warn "Добавьте в ~/.bashrc или ~/.zshrc:"
    echo ""
    echo "    export PATH=\"$SCRIPTS_DIR:\$PATH\""
    echo ""
    warn "Затем: source ~/.bashrc"
fi

# ── Create home dir ─────────────────────────────────────────────────────────

mkdir -p "$HOME/.lemon/skills"
ok "Директория ~/.lemon создана"

# ── Done ────────────────────────────────────────────────────────────────────

echo ""
echo -e "  ${GREEN}${BOLD}Готово! 🐱${RESET}"
echo ""
echo "  Следующий шаг: запустите настройку"
echo ""
echo -e "    ${BOLD}lemon setup${RESET}"
echo ""
echo "  Или сразу начните работу:"
echo ""
echo -e "    ${BOLD}lemon${RESET}"
echo ""
