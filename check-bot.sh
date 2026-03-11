#!/bin/bash
# Скрипт проверки состояния бота
# Использование: ./check-bot.sh

set -e

# Цвета
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
CYAN='\033[0;36m'
NC='\033[0m'

echo ""
echo "=========================================="
echo -e "  ${CYAN}🔍 Проверка состояния бота${NC}"
echo "=========================================="
echo ""

BOT_DIR="/opt/clothes-bot"
SERVICE_NAME="clothes-bot"

# 1. Проверка службы systemd
echo -e "${BLUE}[1/5]${NC} Проверка службы..."
if systemctl is-active --quiet $SERVICE_NAME; then
    echo -e "  ${GREEN}✓${NC} Служба активна и работает"
    
    # Получаем uptime
    UPTIME=$(systemctl show $SERVICE_NAME --property=ActiveEnterTimestamp --value)
    if [ -n "$UPTIME" ]; then
        START_TIME=$(date -d "$UPTIME" +"%Y-%m-%d %H:%M:%S" 2>/dev/null || echo "неизвестно")
        echo -e "  ${GREEN}→${NC} Запущен: $START_TIME"
    fi
else
    echo -e "  ${RED}✗${NC} Служба НЕ активна"
    echo -e "  ${YELLOW}→${NC} Запустите: systemctl start $SERVICE_NAME"
fi
echo ""

# 2. Проверка процесса
echo -e "${BLUE}[2/5]${NC} Проверка процесса..."
if pgrep -f "python.*bot.py" > /dev/null 2>&1; then
    PID=$(pgrep -f "python.*bot.py")
    echo -e "  ${GREEN}✓${NC} Процесс бота запущен (PID: $PID)"
    
    # Потребление памяти
    MEM=$(ps -p $PID -o %mem --no-headers 2>/dev/null | tr -d ' ' || echo "N/A")
    CPU=$(ps -p $PID -o %cpu --no-headers 2>/dev/null | tr -d ' ' || echo "N/A")
    echo -e "  ${GREEN}→${NC} Память: ${MEM}%"
    echo -e "  ${GREEN}→${NC} CPU: ${CPU}%"
else
    echo -e "  ${RED}✗${NC} Процесс бота НЕ найден"
fi
echo ""

# 3. Проверка логов
echo -e "${BLUE}[3/5]${NC} Последние логи..."
LOGS=$(journalctl -u $SERVICE_NAME --no-pager -n 3 2>/dev/null || echo "Логи недоступны")
if [ -n "$LOGS" ] && [ "$LOGS" != "Логи недоступны" ]; then
    echo -e "  ${GREEN}✓${NC} Логи:"
    echo "$LOGS" | while read -r line; do
        echo -e "     ${CYAN}→${NC} $line"
    done
else
    echo -e "  ${YELLOW}!${NC} Логи пустые или недоступны"
fi
echo ""

# 4. Проверка файлов бота
echo -e "${BLUE}[4/5]${NC} Проверка файлов..."
if [ -d "$BOT_DIR" ]; then
    echo -e "  ${GREEN}✓${NC} Папка бота: $BOT_DIR"
    
    if [ -f "$BOT_DIR/bot.py" ]; then
        echo -e "  ${GREEN}✓${NC} bot.py найден"
    else
        echo -e "  ${RED}✗${NC} bot.py НЕ найден"
    fi
    
    if [ -f "$BOT_DIR/.env" ]; then
        echo -e "  ${GREEN}✓${NC} .env найден"
        
        # Проверка заполненности .env
        if grep -q "CLOTHES_BOT_TOKEN=" "$BOT_DIR/.env" && ! grep -q "CLOTHES_BOT_TOKEN=$" "$BOT_DIR/.env"; then
            echo -e "  ${GREEN}✓${NC} Токен бота настроен"
        else
            echo -e "  ${RED}✗${NC} Токен бота НЕ настроен"
        fi
        
        if grep -q "ADMIN_ID=" "$BOT_DIR/.env" && ! grep -q "ADMIN_ID=$" "$BOT_DIR/.env"; then
            echo -e "  ${GREEN}✓${NC} ADMIN_ID настроен"
        else
            echo -e "  ${RED}✗${NC} ADMIN_ID НЕ настроен"
        fi
    else
        echo -e "  ${RED}✗${NC} .env НЕ найден"
    fi
else
    echo -e "  ${RED}✗${NC} Папка бота НЕ найдена"
fi
echo ""

# 5. Проверка базы данных
echo -e "${BLUE}[5/5]${NC} Проверка базы данных..."
if [ -f "$BOT_DIR/bot_data.db" ]; then
    SIZE=$(du -h "$BOT_DIR/bot_data.db" 2>/dev/null | cut -f1)
    echo -e "  ${GREEN}✓${NC} База данных: $SIZE"
else
    echo -e "  ${YELLOW}!${NC} База данных не найдена (создаётся при первом запуске)"
fi
echo ""

# Итог
echo "=========================================="
if systemctl is-active --quiet $SERVICE_NAME && pgrep -f "python.*bot.py" > /dev/null 2>&1; then
    echo -e "  ${GREEN}✅ ВСЁ РАБОТАЕТ!${NC}"
    echo "=========================================="
    echo ""
    echo "Бот готов к использованию!"
    echo "Проверьте в Telegram: @YourBotName"
else
    echo -e "  ${RED}❌ ЕСТЬ ПРОБЛЕМЫ${NC}"
    echo "=========================================="
    echo ""
    echo "Полезные команды:"
    echo "  • Запустить:      systemctl start $SERVICE_NAME"
    echo "  • Перезапустить:  systemctl restart $SERVICE_NAME"
    echo "  • Логи:           journalctl -u $SERVICE_NAME -f"
    echo "  • Статус:         systemctl status $SERVICE_NAME"
fi
echo ""
