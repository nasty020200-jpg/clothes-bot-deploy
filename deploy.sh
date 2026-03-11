#!/bin/bash
# Скрипт автоматической установки Telegram-бота на сервер Aeza
# Версия: 1.0

set -e

echo "=========================================="
echo "  🤖 Автоматическая установка бота"
echo "  Сервер: Aeza (Ubuntu 24.04)"
echo "=========================================="
echo ""

# Цвета для вывода
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

# Функция для красивого вывода
log_info() {
    echo -e "${GREEN}[INFO]${NC} $1"
}

log_warn() {
    echo -e "${YELLOW}[WARN]${NC} $1"
}

log_error() {
    echo -e "${RED}[ERROR]${NC} $1"
}

# Проверка запуска от root
if [ "$EUID" -ne 0 ]; then 
    log_error "Пожалуйста, запустите скрипт от root (sudo ./deploy.sh)"
    exit 1
fi

# Шаг 1: Обновление системы
echo ""
log_info "Шаг 1/8: Обновление системы..."
apt update -qq
apt upgrade -y -qq
log_info "Система обновлена!"

# Шаг 2: Установка базовых зависимостей
echo ""
log_info "Шаг 2/8: Установка базовых зависимостей..."
apt install -y -qq \
    python3 \
    python3-pip \
    python3-venv \
    git \
    curl \
    wget \
    unzip \
    ca-certificates \
    gnupg \
    lsb-release
log_info "Базовые зависимости установлены!"

# Шаг 3: Установка зависимостей для Playwright/Selenium
echo ""
log_info "Шаг 3/8: Установка браузеров для парсеров..."
apt install -y -qq \
    chromium \
    chromium-driver \
    xvfb \
    libgbm1 \
    libnss3 \
    libatk1.0-0 \
    libatk-bridge2.0-0 \
    libcups2 \
    libdrm2 \
    libxkbcommon0 \
    libxcomposite1 \
    libxdamage1 \
    libxfixes3 \
    libxrandr2 \
    libasound2 \
    libpango-1.0-0 \
    libcairo2 \
    libatspi2.0-0

# Создаем симлинки для совместимости
ln -sf /usr/bin/chromium /usr/bin/google-chrome 2>/dev/null || true
ln -sf /usr/lib/chromium-browser/chromedriver /usr/bin/chromedriver 2>/dev/null || true
log_info "Браузеры установлены!"

# Шаг 4: Создание директории для бота
echo ""
log_info "Шаг 4/8: Создание директории для бота..."
BOT_DIR="/opt/clothes-bot"
mkdir -p "$BOT_DIR"
cd "$BOT_DIR"
log_info "Директория создана: $BOT_DIR"

# Шаг 5: Создание виртуального окружения Python
echo ""
log_info "Шаг 5/8: Настройка Python окружения..."
python3 -m venv venv
source venv/bin/activate

# Обновление pip
pip install --upgrade pip -q
log_info "Python окружение настроено!"

# Шаг 6: Установка зависимостей Python
echo ""
log_info "Шаг 6/8: Установка Python зависимостей..."
# Файл requirements.txt должен быть загружен в директорию бота
if [ -f "requirements.txt" ]; then
    pip install -r requirements.txt -q
    log_info "Python зависимости установлены!"
else
    log_warn "requirements.txt не найден! Установлены только базовые пакеты."
    pip install aiogram aiohttp-socks sqlalchemy aiosqlite pydantic-settings httpx requests curl-cffi loguru -q
fi

# Установка Playwright браузеров
log_info "Установка браузеров Playwright..."
playwright install chromium 2>/dev/null || true
log_info "Playwright готов!"

# Шаг 7: Настройка systemd сервиса
echo ""
log_info "Шаг 7/8: Настройка автозапуска..."

cat > /etc/systemd/system/clothes-bot.service << 'EOF'
[Unit]
Description=Clothes Parser Telegram Bot
After=network.target

[Service]
Type=simple
User=root
WorkingDirectory=/opt/clothes-bot
Environment="PATH=/opt/clothes-bot/venv/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"
ExecStart=/opt/clothes-bot/venv/bin/python /opt/clothes-bot/bot.py
Restart=always
RestartSec=10
StandardOutput=journal
StandardError=journal
SyslogIdentifier=clothes-bot

[Install]
WantedBy=multi-user.target
EOF

systemctl daemon-reload
systemctl enable clothes-bot.service
log_info "Systemd сервис настроен!"

# Делаем скрипт проверки исполняемым
chmod +x /opt/clothes-bot/check-bot.sh 2>/dev/null || true

# Шаг 8: Создание файла .env если не существует
echo ""
log_info "Шаг 8/8: Проверка конфигурации..."

if [ ! -f ".env" ]; then
    cat > .env << 'EOF'
# Токен бота от @BotFather
CLOTHES_BOT_TOKEN=YOUR_BOT_TOKEN_HERE

# ID администратора (можно узнать у @userinfobot)
ADMIN_ID=YOUR_ADMIN_ID_HERE

# База данных (не менять)
DATABASE_URL=sqlite+aiosqlite:///./bot_data.db
EOF
    log_warn "Создан файл .env! Не забудьте заполнить CLOTHES_BOT_TOKEN и ADMIN_ID"
else
    log_info "Файл .env найден!"
fi

# Финальные инструкции
echo ""
echo "=========================================="
echo -e "${GREEN}✅ Установка завершена успешно!${NC}"
echo "=========================================="
echo ""
echo "📁 Директория бота: $BOT_DIR"
echo "📝 Лог файл: journalctl -u clothes-bot -f"
echo ""
echo " Полезные команды:"
echo "   • Запустить бота:      systemctl start clothes-bot"
echo "   • Остановить бота:     systemctl stop clothes-bot"
echo "   • Перезапустить:       systemctl restart clothes-bot"
echo "   • Статус:              systemctl status clothes-bot"
echo "   • Логи:                journalctl -u clothes-bot -f"
echo "   • Проверка:            ./check-bot.sh"
echo ""
echo "⚠️  ВАЖНО: Перед запуском заполните файл .env:"
echo "   1. cd $BOT_DIR"
echo "   2. nano .env"
echo "   3. Вставьте токен бота и ADMIN_ID"
echo "   4. Сохраните (Ctrl+O, Enter, Ctrl+X)"
echo ""
echo "🚀 Для запуска бота выполните:"
echo "   systemctl start clothes-bot"
echo ""
echo "✅ Для проверки запустите:"
echo "   ./check-bot.sh"
echo ""
echo "=========================================="
