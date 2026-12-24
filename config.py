# ============================================================
# config.py — конфигурация GoneX RP Bot
# ============================================================
import os
from pathlib import Path

TOKEN = os.getenv('DISCORD_BOT_TOKEN')
DATA_DIR = Path(os.environ.get("DATA_DIR", "/app/data"))
DATA_DIR.mkdir(parents=True, exist_ok=True)
DB_PATH = DATA_DIR / "gonex.db"

PROJECT_ROLE_ID        = 1278072174548353147
S_MEMBER_ROLE_ID       = 1284968024075665439
CURATOR_SYS_ID         = 1282623971447144489
CURATOR_USER_ID        = 1488247323203997837
CURATOR_ADMIN_ID       = 1281265642028400725
ADMIN_ROLE_ID          = 1284959545570885662
WHITELIST_ROLE_ID      = 1278361077947564052
EVENT_MASTER_ROLE_ID   = 1280956031999938582
VIP_ROLE_ID            = 1336280746494656553

ROLE_BRC               = 1446875450428100618
ROLE_AS                = 1487683459064397865
ROLE_KANG              = 1279202397847294075

LEADER_SYS_ID          = 1279754694507364362
DEPUTY_SYS_ID          = 1443547131980943390
LEADER_USER_ID         = 1444545796434296872
DEPUTY_USER_ID         = 1577301026455691304
USER_FACTION_ROLE_ID   = 1444545729656787075

WARN_LOG_CHANNEL_ID    = 1281290944385126433
CONTRACT_CHANNEL_ID    = 1577307162315726928
TICKET_FREE_CATEGORY_ID     = 1284952913973739520
TICKET_ACCEPTED_CATEGORY_ID = 1577610738007150612
TICKET_CLOSED_CATEGORY_ID   = 1446587460510285926
HEARING_CHANNEL_ID     = 1445796989748121600
BOT_LOG_CHANNEL_ID     = 1577611945622904913
RPK_LOG_CHANNEL_ID     = 1284954104237658273

VOICE_TRIGGER_ID       = 1279890756701655112
VOICE_CATEGORY_ID      = 1278790272461049866
TICKET_DELETE_ROLE_ID  = 1284968166979539015

WEEKLY_TOP_CHANNEL_ID  = 1278070369219121174
FACTION_NEWS_CHANNEL_ID = 1443547890185277541

ADMIN_REPORT_CHANNEL_ID = BOT_LOG_CHANNEL_ID
SHADOW_ROLE_ID = None

DEFAULT_BALANCE = 100

FACTIONS = {
    "brc":  {"name": "Снежные Барсы", "role": ROLE_BRC,  "emoji": "🐆"},
    "as":   {"name": "Ас-Сайф",       "role": ROLE_AS,   "emoji": "🗡️"},
    "kang": {"name": "KANG",          "role": ROLE_KANG, "emoji": "🔥"},
}

TICKET_HELP_TEXT = (
    "# 🎫 Добро пожаловать в ваш тикет!\n\n"
    "**Инструкция:**\n"
    "1. Ознакомьтесь с каналами <#1278079345067425883> и <#1283008960705724437>.\n"
    "2. Скопируйте форму прохода из <#1279891904032669888>.\n"
    "3. Заполните анкету в <#1284953074292490312>.\n\n"
    "**Далее:**\n"
    "• Опишите суть вопроса в этом канале.\n"
    "• Дождитесь ответа администратора.\n\n"
    "**Кнопки:** ✅ Взять · 🔒 Закрыть · 🔓 Открыть · 🗑️ Удалить\n"
    "📝 Заметка · ↪️ Передать · 🚨 Эскалация"
)

# --- НОВОЕ (рации / capture / чат-команд) ---
COMMANDS_CHANNEL_ID = 1578393085681860679   # ⚠️ ЗАМЕНИ на ID канала #чат-команд
R200_CHANNEL_ID = 1284896108509794315
R190_CHANNEL_ID = 1442054575795212409

CAPTURE_POINTS = [
    "Малдро (Muldraugh)",
    "Риверсайд (Riverside)",
    "Роузвуд (Rosewood)",
    "Вест Поинт (West Point)",
    "Марч-Ридж (March Ridge)",
    "Фаллас-Лейк (Fallas Lake)",
    "Экрон (Ekron)",
    "Бранденбург (Brandenburg)",
    "Ирвингтон (Irvington)",
    "Эхо-Крик (Echo Creek)",
    "Вэлли Стейшн (Valley Station)",
    "Дикси (Dixie)",
]
CAPTURE_REWARD_PER_DAY = 1000
CAPTURE_REWARD_USER_FACTION = 500

# ============================================================
# НОВЫЕ РОЛИ
# ============================================================
D_MEMBER_ROLE_ID = 1581407343869038752   # D-Member (руководящий состав)
# КП — это PROJECT_ROLE_ID (уже есть) = 1278072174548353147

# ============================================================
# ПЕРСОНАЛЬНЫЕ НАСТРОЙКИ BLACKJACK
# ============================================================
LUCKY_USER_ID = 568788863565299723
LUCKY_WIN_CHANCE = 0.70  # 70%