#!/usr/bin/env bash
# Lemon Agent — скрипт настройки Raspberry Pi
# Запускать на Pi: bash setup-pi.sh
set -e

REPO_URL="https://github.com/cyprusbot-coder/lemon.git"

BOLD="\033[1m"
GREEN="\033[32m"
YELLOW="\033[33m"
RED="\033[31m"
RESET="\033[0m"

ok()   { echo -e "  ${GREEN}✓${RESET}  $*"; }
warn() { echo -e "  ${YELLOW}⚠${RESET}  $*"; }
err()  { echo -e "  ${RED}✗${RESET}  $*"; exit 1; }
step() { echo -e "\n${BOLD}▶ $*${RESET}"; }

echo ""
echo -e "  /\\_/\\ "
echo -e " ( o.o )  ${BOLD}Lemon Pi Setup${RESET}"
echo -e "  > ^ < "
echo ""

# ── Системные зависимости ──────────────────────────────────────────────────
step "Обновление системы и установка зависимостей"
sudo apt-get update -qq
sudo apt-get install -y --no-install-recommends \
    python3 python3-pip python3-venv \
    libxml2 libxslt1.1 curl git \
    2>/dev/null
ok "Системные зависимости установлены"

# ── Python версия ──────────────────────────────────────────────────────────
PY_VER=$(python3 -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')")
ok "Python $PY_VER"

# ── Клонирование / обновление репозитория ─────────────────────────────────
step "Установка Lemon Agent"

if [ -d "$HOME/lemon" ]; then
    warn "Папка ~/lemon уже существует, обновляю..."
    cd "$HOME/lemon"
    git pull --quiet 2>/dev/null || true
else
    warn "Клонирование репозитория..."
    git clone "$REPO_URL" "$HOME/lemon"
    cd "$HOME/lemon"
fi

# ── Виртуальное окружение ─────────────────────────────────────────────────
if [ ! -d ".venv" ]; then
    python3 -m venv .venv
fi

source .venv/bin/activate
pip install -q --upgrade pip
pip install -q -e .
ok "Lemon установлен"

# ── Добавить в PATH ────────────────────────────────────────────────────────
step "Настройка PATH"

LEMON_BIN="$HOME/lemon/.venv/bin"
if ! grep -q "lemon/.venv/bin" "$HOME/.bashrc" 2>/dev/null; then
    echo "" >> "$HOME/.bashrc"
    echo "# Lemon Agent" >> "$HOME/.bashrc"
    echo "export PATH=\"$LEMON_BIN:\$PATH\"" >> "$HOME/.bashrc"
    ok "PATH добавлен в ~/.bashrc"
else
    ok "PATH уже настроен"
fi

# ── Директория данных ──────────────────────────────────────────────────────
step "Создание директории данных"
mkdir -p "$HOME/.lemon/skills"
chmod 700 "$HOME/.lemon"
ok "~/.lemon создана"

# ── systemd-сервис ─────────────────────────────────────────────────────────
step "Установка systemd-сервиса"

SERVICE_SRC="$HOME/lemon/deploy/lemon.service"
SERVICE_DEST="/etc/systemd/system/lemon.service"
LEMON_EXEC="$HOME/lemon/.venv/bin/lemon"

sudo cp "$SERVICE_SRC" "$SERVICE_DEST"
sudo sed -i "s|User=pi|User=$USER|g"                               "$SERVICE_DEST"
sudo sed -i "s|Group=pi|Group=$USER|g"                             "$SERVICE_DEST"
sudo sed -i "s|WorkingDirectory=/home/pi/lemon|WorkingDirectory=$HOME/lemon|g" "$SERVICE_DEST"
sudo sed -i "s|Environment=LEMON_HOME=/home/pi/.lemon|Environment=LEMON_HOME=$HOME/.lemon|g" "$SERVICE_DEST"
sudo sed -i "s|ExecStart=/home/pi/lemon/.venv/bin/lemon|ExecStart=$LEMON_EXEC|g" "$SERVICE_DEST"

WEB_SERVICE_SRC="$HOME/lemon/deploy/lemon-web.service"
WEB_SERVICE_DEST="/etc/systemd/system/lemon-web.service"

sudo cp "$WEB_SERVICE_SRC" "$WEB_SERVICE_DEST"
sudo sed -i "s|User=pi|User=$USER|g"                               "$WEB_SERVICE_DEST"
sudo sed -i "s|Group=pi|Group=$USER|g"                             "$WEB_SERVICE_DEST"
sudo sed -i "s|WorkingDirectory=/home/pi/lemon|WorkingDirectory=$HOME/lemon|g" "$WEB_SERVICE_DEST"
sudo sed -i "s|Environment=LEMON_HOME=/home/pi/.lemon|Environment=LEMON_HOME=$HOME/.lemon|g" "$WEB_SERVICE_DEST"
sudo sed -i "s|ExecStart=/home/pi/lemon/.venv/bin/lemon|ExecStart=$LEMON_EXEC|g" "$WEB_SERVICE_DEST"

sudo systemctl daemon-reload
ok "systemd-сервисы установлены (lemon + lemon-web)"

# ── Проверка ───────────────────────────────────────────────────────────────
step "Проверка установки"
"$LEMON_EXEC" doctor || true

# ── Инструкции ─────────────────────────────────────────────────────────────
echo ""
echo -e "  ${GREEN}${BOLD}Готово! 🐱${RESET}"
echo ""
echo "  Следующие шаги:"
echo ""
echo -e "  1. Перезагрузите PATH и настройте агента:"
echo -e "     ${BOLD}source ~/.bashrc && lemon setup${RESET}"
echo ""
echo -e "  2. Запустите как сервис (автозапуск при перезагрузке):"
echo -e "     ${BOLD}sudo systemctl enable lemon lemon-web${RESET}"
echo -e "     ${BOLD}sudo systemctl start lemon lemon-web${RESET}"
echo ""
echo -e "  3. Веб-интерфейс (порт 8080):"
echo -e "     http://$(hostname -I | awk '{print $1}'):8080"
echo -e "     Через Tailscale: tailscale serve --bg --https=8181 http://localhost:8080"
echo -e "     Затем: https://$(hostname).$(tailscale status --json 2>/dev/null | python3 -c 'import sys,json; d=json.load(sys.stdin); print(d.get(\"MagicDNSSuffix\",\"your-tailnet.ts.net\"))' 2>/dev/null || echo 'your-tailnet.ts.net'):8181"
echo ""
echo -e "  4. Проверьте логи:"
echo -e "     ${BOLD}journalctl -u lemon -f${RESET}"
echo ""
