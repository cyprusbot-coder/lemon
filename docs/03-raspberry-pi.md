# Деплой на Raspberry Pi

Lemon отлично работает на Raspberry Pi — это дешёвый (~$50–80) способ держать агента всегда включённым.

## Рекомендуемое железо

| Модель | ОЗУ | Подходит? | Примечание |
|--------|-----|-----------|-----------|
| Pi 3B+ | 1 ГБ | ⚠️ Минимум | Только с облачной моделью |
| Pi 4 (2 ГБ) | 2 ГБ | ✅ Хорошо | Рекомендуется для старта |
| Pi 4 (4 ГБ) | 4 ГБ | ✅ Отлично | Можно запустить небольшую локальную модель |
| Pi 5 (8 ГБ) | 8 ГБ | ✅ Отлично | Локальная модель ~7B + Lemon комфортно |

> Если планируете локальную модель (Ollama) — берите Pi 5 с 8 ГБ. Для облачных моделей достаточно Pi 4 с 2 ГБ.

---

## Что нужно

- Raspberry Pi (4 или 5, рекомендуется 4 ГБ+)
- MicroSD карта 16 ГБ+, Class 10 / A1 (рекомендуется 32 ГБ)
- Блок питания (официальный, Pi 4 = 5V/3A, Pi 5 = 5V/5A)
- Подключение к интернету (Ethernet или Wi-Fi)
- SSH-доступ к Pi

---

## Шаг 1: Подготовка образа

Используйте **Raspberry Pi OS Lite (64-bit)** — без графического интерфейса, меньше расходует ОЗУ.

1. Скачайте [Raspberry Pi Imager](https://www.raspberrypi.com/software/)
2. Выберите: **Raspberry Pi OS Lite (64-bit)**
3. Перед записью нажмите ⚙️ (настройки):
   - Включите SSH
   - Задайте имя хоста: `lemon-pi`
   - Задайте логин/пароль
   - Настройте Wi-Fi (если нужно)
4. Запишите образ на MicroSD

---

## Шаг 2: Первое подключение

```bash
# Найти Pi в сети
ping lemon-pi.local

# Или через nmap
nmap -sn 192.168.1.0/24 | grep -i raspberry

# Подключиться по SSH
ssh pi@lemon-pi.local
```

---

## Шаг 3: Обновление системы

```bash
sudo apt update && sudo apt upgrade -y
sudo apt install -y git curl python3 python3-pip python3-venv
```

---

## Шаг 4: Установка Lemon

### Вариант А: pip (простой)

```bash
pip3 install --user lemon-agent
echo 'export PATH="$HOME/.local/bin:$PATH"' >> ~/.bashrc
source ~/.bashrc
lemon setup
```

### Вариант Б: из исходников (рекомендуется для Pi)

```bash
cd ~
git clone https://github.com/your-org/lemon.git
cd lemon
python3 -m venv .venv
source .venv/bin/activate
pip install -e .
lemon doctor
```

---

## Шаг 5: Первичная настройка

```bash
lemon setup
```

Пройдите интерактивный мастер:

1. **Модель** — рекомендуется облачная (claude-sonnet-4-6 или deepseek-chat)
2. **API-ключ** — вставьте ключ от выбранного провайдера
3. **Telegram** — токен бота и ваш Telegram user ID
4. **Источники новостей** — каналы и RSS
5. **Расписание** — 12:00, 16:00, 20:00 по умолчанию

---

## Шаг 6: systemd-сервис (автозапуск)

Создайте unit-файл:

```bash
sudo nano /etc/systemd/system/lemon.service
```

Содержимое:

```ini
[Unit]
Description=Lemon Agent
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
User=pi
WorkingDirectory=/home/pi
Environment=LEMON_HOME=/home/pi/.lemon

# Если установлено через pip
ExecStart=/home/pi/.local/bin/lemon daemon

# Если установлено из исходников в venv:
# ExecStart=/home/pi/lemon/.venv/bin/lemon daemon

Restart=on-failure
RestartSec=10
StandardOutput=journal
StandardError=journal

[Install]
WantedBy=multi-user.target
```

Активация:

```bash
sudo systemctl daemon-reload
sudo systemctl enable lemon
sudo systemctl start lemon
sudo systemctl status lemon
```

Просмотр логов:

```bash
journalctl -u lemon -f          # в реальном времени
journalctl -u lemon --since today
journalctl -u lemon -n 50       # последние 50 строк
```

---

## Шаг 7: Проверка работы

```bash
# Через SSH — отправить тестовый запрос
lemon digest --send

# Статус сервиса
sudo systemctl status lemon

# Убедиться что бот отвечает — напишите боту в Telegram
```

---

## Обслуживание Pi

### Просмотр ресурсов

```bash
# Температура процессора
vcgencmd measure_temp

# Загрузка
htop

# Место на диске
df -h

# Память
free -h
```

### Обновление Lemon

```bash
# Если pip
pip3 install --user --upgrade lemon-agent
sudo systemctl restart lemon

# Если из исходников
cd ~/lemon
git pull
source .venv/bin/activate
pip install -e .
sudo systemctl restart lemon
```

### Резервная копия данных

```bash
# Скопировать данные Lemon на другую машину
rsync -avz pi@lemon-pi.local:~/.lemon/ ./lemon-backup/

# Или архив
ssh pi@lemon-pi.local "tar -czf - ~/.lemon" > lemon-backup-$(date +%Y%m%d).tar.gz
```

---

## Вариант с Docker на Pi

Docker удобен для изоляции и обновлений.

### Установка Docker на Pi

```bash
curl -fsSL https://get.docker.com | sh
sudo usermod -aG docker pi
newgrp docker
```

### Запуск Lemon через docker-compose

```bash
cd ~/lemon
cp .env.example .env
nano .env    # вставьте ключи

docker-compose up -d
docker-compose logs -f lemon
```

### Обновление через Docker

```bash
docker-compose pull
docker-compose up -d
```

---

## Локальная модель на Pi 5 (опционально)

Если хотите запустить Lemon полностью офлайн на Pi 5 с 8 ГБ:

```bash
# Установить Ollama
curl -fsSL https://ollama.ai/install.sh | sh

# Скачать лёгкую модель
ollama pull qwen2.5:7b          # ~4 ГБ, нормально для агентских задач
# или
ollama pull llama3.1:8b

# В lemon setup выбрать:
# Provider: ollama
# Model: qwen2.5:7b
# API Base: http://localhost:11434/v1
```

> Предупреждение: на Pi 5 с 8 ГБ ОЗУ модель 7B будет работать медленно (~5-15 токенов/сек). Для новостного дайджеста с переводом это означает ~2-5 минут на обработку. Приемлемо для ночной задачи, неудобно для интерактивного чата.

---

## Рекомендуемая конфигурация для Pi

Оптимальная конфигурация `~/.lemon/config.yaml` для Pi:

```yaml
model:
  provider: deepseek       # дешевле всего при хорошем качестве
  model: deepseek-chat
  api_key: "sk-..."
  temperature: 0.7
  max_tokens: 2048          # меньше токенов = быстрее и дешевле

telegram:
  bot_token: "123456:ABC..."
  allowed_user_ids:
    - 123456789             # ваш Telegram user ID

scheduler:
  timezone: "Europe/Moscow"
  digest_times: ["12:00", "16:00", "20:00"]

news:
  telegram_channels: []     # заполнить позже
  rss_feeds: []             # заполнить позже
  max_items_per_source: 5

debug: false
```

---

## Безопасность Pi

```bash
# Сменить пароль по умолчанию
passwd

# Обновить систему автоматически
sudo apt install unattended-upgrades -y
sudo dpkg-reconfigure -plow unattended-upgrades

# Закрыть ненужные порты (оставить только SSH)
sudo ufw enable
sudo ufw allow ssh
sudo ufw status
```

---

## Решение проблем на Pi

### Lemon падает с OOM (нехватка памяти)
```bash
# Проверить логи
journalctl -u lemon -n 100

# Добавить swap (если Pi 4 с 2 ГБ)
sudo fallocate -l 2G /swapfile
sudo chmod 600 /swapfile
sudo mkswap /swapfile
sudo swapon /swapfile
echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab
```

### Медленный Pi после обновления
```bash
# Проверить температуру (>80°C = throttling)
vcgencmd measure_temp

# Убедиться в качественном питании
vcgencmd get_throttled
# 0x0 = всё хорошо, любое другое значение = проблема с питанием
```

### systemd: сервис не стартует
```bash
# Детальная информация
journalctl -u lemon --no-pager | tail -30

# Проверить путь к бинарю
which lemon
ls -la /home/pi/.local/bin/lemon
```
