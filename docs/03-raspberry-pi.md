# Деплой на Raspberry Pi

Lemon отлично работает на Raspberry Pi — дешёвый способ держать агента всегда включённым.

---

## Рекомендуемое железо

| Модель | ОЗУ | Подходит? |
|--------|-----|-----------|
| Pi 3B+ | 1 ГБ | ⚠️ Минимум, только облачная модель |
| Pi 4 (2 ГБ) | 2 ГБ | ✅ Хорошо |
| Pi 4 (4 ГБ) | 4 ГБ | ✅ Отлично (рекомендуется) |
| Pi 5 (8 ГБ) | 8 ГБ | ✅ Для локальной модели Ollama |

---

## Быстрая установка (один скрипт)

```bash
git clone https://github.com/cyprusbot-coder/lemon.git ~/lemon
bash ~/lemon/deploy/setup-pi.sh
source ~/.bashrc
lemon setup
sudo systemctl enable lemon && sudo systemctl start lemon
```

Скрипт автоматически:
- Устанавливает системные зависимости
- Создаёт виртуальное окружение Python
- Устанавливает Lemon
- Настраивает systemd-сервис с автозапуском

---

## Первичная настройка

```bash
lemon setup
```

Пройдите мастер настройки:
1. **Модель** — рекомендуется `deepseek-chat` (дёшево) или `claude-sonnet-4-6` (качество)
2. **Telegram** — токен бота и ваш user ID
3. **Источники новостей** — каналы и RSS-ленты
4. **MTProto** (для Telegram-каналов):
   ```bash
   lemon setup mtproto
   ```

---

## Управление сервисом

```bash
# Статус
sudo systemctl status lemon

# Запустить / остановить / перезапустить
sudo systemctl start lemon
sudo systemctl stop lemon
sudo systemctl restart lemon

# Логи в реальном времени
journalctl -u lemon -f

# Последние 50 строк логов
journalctl -u lemon -n 50 --no-pager
```

---

## Обновление Lemon

```bash
cd ~/lemon
git pull
source .venv/bin/activate
pip install -e .
sudo systemctl restart lemon
```

---

## Тестирование

```bash
source ~/.bashrc
lemon doctor                  # проверка конфигурации
lemon digest --send           # тестовая рассылка в Telegram
```

---

## Локальная модель на Pi 5 (опционально)

Для полностью офлайн-работы на Pi 5 с 8 ГБ:

```bash
curl -fsSL https://ollama.ai/install.sh | sh
ollama pull qwen2.5:7b
```

В `lemon setup model` выберите Ollama, модель `qwen2.5:7b`.

> На Pi 5 модель 7B работает ~5–15 токенов/сек. Дайджест займёт 2–5 минут. Приемлемо для автоматических задач.

---

## Резервная копия

```bash
# С удалённой машины
rsync -avz pi@lemon-pi.local:~/.lemon/ ./lemon-backup/
```

---

## Безопасность

```bash
passwd                          # сменить пароль
sudo ufw enable                 # включить фаерволл
sudo ufw allow ssh
chmod 600 ~/.lemon/config.yaml  # защитить конфиг с ключами
```

---

## Устранение проблем

### Сервис не запускается
```bash
journalctl -u lemon -n 50 --no-pager
```

### Нехватка памяти (OOM)
```bash
# Добавить swap
sudo fallocate -l 2G /swapfile
sudo chmod 600 /swapfile
sudo mkswap /swapfile
sudo swapon /swapfile
echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab
```

### Перегрев (throttling)
```bash
vcgencmd measure_temp     # температура
vcgencmd get_throttled    # 0x0 = норма
```
