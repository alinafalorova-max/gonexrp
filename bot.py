# ============================================================
# GoneX RP Bot — полная версия
# Python 3.10+ | discord.py 2.x
# ============================================================
import discord
from discord.ext import commands
import sqlite3, random, os, re, asyncio
from pathlib import Path
from datetime import datetime, timedelta

# ============================================================
# КОНФИГУРАЦИЯ
# ============================================================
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

VOICE_TRIGGER_ID       = 1279890756701655112
VOICE_CATEGORY_ID      = 1278790272461049866
TICKET_DELETE_ROLE_ID  = 1284968166979539015

WEEKLY_TOP_CHANNEL_ID  = 1278070369219121174
FACTION_NEWS_CHANNEL_ID= 1443547890185277541

ADMIN_REPORT_CHANNEL_ID = BOT_LOG_CHANNEL_ID
SHADOW_ROLE_ID = None

DEFAULT_BALANCE = 100

# Единый справочник фракций (для упрощения кода)
FACTIONS = {
    "brc":  {"name": "Снежные Барсы", "role": ROLE_BRC,  "emoji": "🐆"},
    "as":   {"name": "Ас-Сайф",       "role": ROLE_AS,   "emoji": "🗡️"},
    "kang": {"name": "KANG",          "role": ROLE_KANG, "emoji": "🔥"},
}

# ============================================================
# БОТ
# ============================================================
intents = discord.Intents.default()
intents.message_content = True
intents.members = True
bot = commands.Bot(command_prefix='!', intents=intents, help_command=None)

temp_voices = {}

# ============================================================
# БД
# ============================================================
def db(): return sqlite3.connect(DB_PATH)

def init_db():
    conn = db(); c = conn.cursor()
    c.execute('CREATE TABLE IF NOT EXISTS users (user_id INTEGER PRIMARY KEY, balance INTEGER DEFAULT 100, last_daily TEXT DEFAULT NULL, weekly_msgs INTEGER DEFAULT 0, weekly_reset TEXT DEFAULT NULL)')
    c.execute('CREATE TABLE IF NOT EXISTS factions (name TEXT PRIMARY KEY, balance INTEGER DEFAULT 0)')
    c.execute('CREATE TABLE IF NOT EXISTS warns (id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, mod_id INTEGER, reason TEXT, active BOOLEAN DEFAULT 1, created_at TEXT DEFAULT NULL)')
    c.execute('CREATE TABLE IF NOT EXISTS contracts (id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT, reward INTEGER, taken_by INTEGER DEFAULT NULL, message_id INTEGER DEFAULT NULL, completed BOOLEAN DEFAULT 0)')
    c.execute('CREATE TABLE IF NOT EXISTS wars (id INTEGER PRIMARY KEY AUTOINCREMENT, leader1 INTEGER, leader2 INTEGER, territory TEXT DEFAULT NULL, active BOOLEAN DEFAULT 1)')
    c.execute('CREATE TABLE IF NOT EXISTS ticket_counter (id INTEGER PRIMARY KEY, last_number INTEGER DEFAULT 0)')
    c.execute('CREATE TABLE IF NOT EXISTS tickets (channel_id INTEGER PRIMARY KEY, user_id INTEGER, number INTEGER, status TEXT, accepted_by INTEGER DEFAULT NULL, created_at TEXT DEFAULT NULL, escalated_to INTEGER DEFAULT NULL)')
    c.execute('CREATE TABLE IF NOT EXISTS user_faction_info (id INTEGER PRIMARY KEY, name TEXT DEFAULT \'Пользовательская фракция\', description TEXT DEFAULT \'Описание не задано.\')')
    c.execute('CREATE TABLE IF NOT EXISTS ticket_notes (id INTEGER PRIMARY KEY AUTOINCREMENT, channel_id INTEGER, author_id INTEGER, note TEXT, created_at TEXT)')
    c.execute('CREATE TABLE IF NOT EXISTS admin_ratings (id INTEGER PRIMARY KEY AUTOINCREMENT, admin_id INTEGER, user_id INTEGER, ticket_id INTEGER, rating INTEGER, comment TEXT, created_at TEXT)')
    c.execute('CREATE TABLE IF NOT EXISTS duty_log (id INTEGER PRIMARY KEY AUTOINCREMENT, admin_id INTEGER, started_at TEXT, ended_at TEXT)')
    c.execute('CREATE TABLE IF NOT EXISTS admin_reports (id INTEGER PRIMARY KEY AUTOINCREMENT, reporter_id INTEGER, admin_id INTEGER, reason TEXT, status TEXT DEFAULT \'open\', created_at TEXT)')
    c.execute('CREATE TABLE IF NOT EXISTS admin_activity (id INTEGER PRIMARY KEY AUTOINCREMENT, admin_id INTEGER, week_start TEXT, tickets_closed INTEGER DEFAULT 0, warns_received INTEGER DEFAULT 0)')
    c.execute('CREATE TABLE IF NOT EXISTS faction_events (id INTEGER PRIMARY KEY AUTOINCREMENT, faction TEXT, creator_id INTEGER, name TEXT, active BOOLEAN DEFAULT 1, created_at TEXT, channel_id INTEGER DEFAULT NULL, message_id INTEGER DEFAULT NULL)')
    c.execute('CREATE TABLE IF NOT EXISTS faction_event_participants (id INTEGER PRIMARY KEY AUTOINCREMENT, event_id INTEGER, user_id INTEGER, joined_at TEXT, UNIQUE(event_id, user_id))')
    c.execute('CREATE TABLE IF NOT EXISTS audit_log (id INTEGER PRIMARY KEY AUTOINCREMENT, type TEXT, actor_id INTEGER, target_id INTEGER, details TEXT, created_at TEXT)')

    # миграции
    def _cols(table):
        c.execute(f"PRAGMA table_info({table})")
        return {r[1] for r in c.fetchall()}

    def _add(table, col, sql):
        if col not in _cols(table):
            try: c.execute(sql)
            except Exception as e: print(f"[MIGRATE] {table}.{col}: {e}")

    _add("tickets", "created_at",    "ALTER TABLE tickets ADD COLUMN created_at TEXT DEFAULT NULL")
    _add("tickets", "accepted_by",   "ALTER TABLE tickets ADD COLUMN accepted_by INTEGER DEFAULT NULL")
    _add("tickets", "status",        "ALTER TABLE tickets ADD COLUMN status TEXT DEFAULT 'open'")
    _add("tickets", "number",        "ALTER TABLE tickets ADD COLUMN number INTEGER DEFAULT 0")
    _add("tickets", "user_id",       "ALTER TABLE tickets ADD COLUMN user_id INTEGER DEFAULT 0")
    _add("tickets", "escalated_to",  "ALTER TABLE tickets ADD COLUMN escalated_to INTEGER DEFAULT NULL")
    _add("contracts", "completed",   "ALTER TABLE contracts ADD COLUMN completed BOOLEAN DEFAULT 0")
    _add("users", "last_daily",      "ALTER TABLE users ADD COLUMN last_daily TEXT DEFAULT NULL")
    _add("users", "weekly_msgs",     "ALTER TABLE users ADD COLUMN weekly_msgs INTEGER DEFAULT 0")
    _add("users", "weekly_reset",    "ALTER TABLE users ADD COLUMN weekly_reset TEXT DEFAULT NULL")
    _add("warns", "created_at",      "ALTER TABLE warns ADD COLUMN created_at TEXT DEFAULT NULL")
    _add("user_faction_info", "name",        "ALTER TABLE user_faction_info ADD COLUMN name TEXT DEFAULT 'Пользовательская фракция'")
    _add("user_faction_info", "description", "ALTER TABLE user_faction_info ADD COLUMN description TEXT DEFAULT 'Описание не задано.'")
    _add("faction_events", "channel_id",     "ALTER TABLE faction_events ADD COLUMN channel_id INTEGER DEFAULT NULL")
    _add("faction_events", "message_id",     "ALTER TABLE faction_events ADD COLUMN message_id INTEGER DEFAULT NULL")

    conn.commit(); conn.close()
    print("[DB] Инициализация OK")

def audit(typ, actor_id, target_id=None, details=""):
    try:
        conn = db(); c = conn.cursor()
        c.execute("INSERT INTO audit_log (type, actor_id, target_id, details, created_at) VALUES (?, ?, ?, ?, ?)",
                  (typ, actor_id, target_id, details, datetime.utcnow().isoformat()))
        conn.commit(); conn.close()
    except Exception as e:
        print(f"[AUDIT] {e}")

def get_balance(u):
    conn = db(); c = conn.cursor()
    c.execute("INSERT OR IGNORE INTO users (user_id, balance) VALUES (?, ?)", (u, DEFAULT_BALANCE))
    c.execute("SELECT balance FROM users WHERE user_id = ?", (u,))
    r = c.fetchone()[0]; conn.commit(); conn.close(); return r

def update_balance(u, a):
    conn = db(); c = conn.cursor()
    c.execute("INSERT OR IGNORE INTO users (user_id, balance) VALUES (?, ?)", (u, DEFAULT_BALANCE))
    c.execute("UPDATE users SET balance = balance + ? WHERE user_id = ?", (a, u))
    conn.commit(); conn.close()

def get_faction_balance(n):
    conn = db(); c = conn.cursor()
    c.execute("INSERT OR IGNORE INTO factions (name, balance) VALUES (?, 0)", (n,))
    c.execute("SELECT balance FROM factions WHERE name = ?", (n,))
    r = c.fetchone()[0]; conn.commit(); conn.close(); return r

def update_faction_balance(n, a):
    conn = db(); c = conn.cursor()
    c.execute("INSERT OR IGNORE INTO factions (name, balance) VALUES (?, 0)", (n,))
    c.execute("UPDATE factions SET balance = balance + ? WHERE name = ?", (a, n))
    conn.commit(); conn.close()

def get_user_faction_info():
    conn = db(); c = conn.cursor()
    c.execute("INSERT OR IGNORE INTO user_faction_info (id) VALUES (1)")
    c.execute("SELECT name, description FROM user_faction_info WHERE id = 1")
    r = c.fetchone(); conn.commit(); conn.close(); return r

def set_user_faction_info(name=None, description=None):
    conn = db(); c = conn.cursor()
    c.execute("INSERT OR IGNORE INTO user_faction_info (id) VALUES (1)")
    if name is not None: c.execute("UPDATE user_faction_info SET name = ? WHERE id = 1", (name,))
    if description is not None: c.execute("UPDATE user_faction_info SET description = ? WHERE id = 1", (description,))
    conn.commit(); conn.close()

# ============================================================
# ЛОГИ / ПРОВЕРКИ / ХЕЛПЕРЫ
# ============================================================
async def bot_log(text):
    ch = bot.get_channel(BOT_LOG_CHANNEL_ID)
    if ch:
        try: await ch.send(f"📋 {text}")
        except: pass

async def faction_news(text, embed=None):
    ch = bot.get_channel(FACTION_NEWS_CHANNEL_ID)
    if ch:
        try:
            if embed: await ch.send(embed=embed)
            else: await ch.send(text)
        except: pass

def has_any_role(m, ids):
    if m is None: return False
    roles = getattr(m, "roles", None)
    if roles is None: return False
    return any(discord.utils.get(roles, id=i) for i in ids)

def has_role(rid):
    async def p(ctx): return has_any_role(ctx.author, [rid])
    return commands.check(p)

def has_any_of(*role_ids):
    async def p(ctx): return has_any_role(ctx.author, list(role_ids))
    return commands.check(p)

def is_project_team():
    async def p(ctx): return has_any_role(ctx.author, [PROJECT_ROLE_ID, S_MEMBER_ROLE_ID])
    return commands.check(p)

def admin_check():
    async def p(ctx): return has_any_role(ctx.author, [ADMIN_ROLE_ID, PROJECT_ROLE_ID, S_MEMBER_ROLE_ID])
    return commands.check(p)

def curator_admin_check():
    async def p(ctx): return has_any_role(ctx.author, [CURATOR_ADMIN_ID, PROJECT_ROLE_ID, S_MEMBER_ROLE_ID])
    return commands.check(p)

def curator_sys_check():
    async def p(ctx): return has_any_role(ctx.author, [CURATOR_SYS_ID, PROJECT_ROLE_ID, S_MEMBER_ROLE_ID])
    return commands.check(p)

def curator_user_check():
    async def p(ctx): return has_any_role(ctx.author, [CURATOR_USER_ID, PROJECT_ROLE_ID, S_MEMBER_ROLE_ID])
    return commands.check(p)

def evm_check():
    async def p(ctx): return has_any_role(ctx.author, [EVENT_MASTER_ROLE_ID, PROJECT_ROLE_ID, S_MEMBER_ROLE_ID])
    return commands.check(p)

def parse_duration(s):
    m = re.match(r'^(\d+)([smhd])$', s.strip().lower())
    if not m: return None
    val, unit = int(m.group(1)), m.group(2)
    return val * {'s': 1, 'm': 60, 'h': 3600, 'd': 86400}[unit]

def in_faction(member, key):
    if key == "user":
        return discord.utils.get(member.roles, id=USER_FACTION_ROLE_ID) is not None
    return discord.utils.get(member.roles, id=FACTIONS[key]["role"]) is not None

def is_faction_leader(member, key):
    if key == "user":
        return discord.utils.get(member.roles, id=LEADER_USER_ID) is not None
    return discord.utils.get(member.roles, id=LEADER_SYS_ID) is not None and in_faction(member, key)

def is_faction_deputy(member, key):
    if key == "user":
        return discord.utils.get(member.roles, id=DEPUTY_USER_ID) is not None
    return discord.utils.get(member.roles, id=DEPUTY_SYS_ID) is not None and in_faction(member, key)

def faction_name(key):
    if key == "user":
        return get_user_faction_info()[0]
    return FACTIONS[key]["name"]

# ============================================================
# ОБРАБОТЧИК ОШИБОК
# ============================================================
@bot.event
async def on_command_error(ctx, error):
    if isinstance(error, commands.CommandNotFound): return
    if isinstance(error, commands.CheckFailure):
        try: await ctx.send(f"❌ У вас нет прав для `!{ctx.command.name}`. См. `!panel`.", delete_after=10)
        except: pass
        return
    if isinstance(error, commands.MissingRequiredArgument):
        try: await ctx.send(f"❌ Не хватает аргументов. Использование: `!{ctx.command.name} {ctx.command.signature}`", delete_after=15)
        except: pass
        return
    if isinstance(error, commands.BadArgument):
        try: await ctx.send(f"❌ Неверный аргумент в `!{ctx.command.name}`. См. `!panel`.", delete_after=15)
        except: pass
        return
    if isinstance(error, commands.CommandInvokeError):
        print(f"[CMD] {ctx.command}: {error}")
        try: await ctx.send(f"❌ Внутренняя ошибка `!{ctx.command.name}`. Админ уже уведомлён.")
        except: pass
        await bot_log(f"Ошибка в `!{ctx.command.name}`: `{error}`")
        return
    print(f"[ERROR] {ctx.command}: {error}")
    import traceback; traceback.print_exc()

# ============================================================
# ФОНОВЫЕ ЗАДАЧИ
# ============================================================
async def weekly_top_loop():
    await bot.wait_until_ready()
    while not bot.is_closed():
        try:
            now = datetime.utcnow()
            days_ahead = (7 - now.weekday()) % 7
            target = (now + timedelta(days=days_ahead)).replace(hour=10, minute=0, second=0, microsecond=0)
            if target <= now: target += timedelta(days=7)
            await asyncio.sleep((target - now).total_seconds())
            ch = bot.get_channel(WEEKLY_TOP_CHANNEL_ID)
            if ch:
                conn = db(); c = conn.cursor()
                c.execute("SELECT user_id, weekly_msgs FROM users ORDER BY weekly_msgs DESC LIMIT 1")
                row = c.fetchone()
                if row and row[1] > 0:
                    uid, cnt = row
                    m = ch.guild.get_member(uid)
                    if m:
                        update_balance(uid, 50)
                        emb = discord.Embed(title="🏆 Игрок недели",
                            description=f"**{m.display_name}** написал **{cnt}** сообщений за неделю!\nНаграда: **+50$**",
                            color=discord.Color.gold())
                        await ch.send(embed=emb)
                        await bot_log(f"weekly_top: {m.mention} выиграл ({cnt} сообщений, +50$)")
                c.execute("UPDATE users SET weekly_msgs = 0")
                conn.commit(); conn.close()
        except Exception as e:
            print(f"[WEEKLY] {e}")
        await asyncio.sleep(3600)

async def admin_rotation_loop():
    await bot.wait_until_ready()
    while not bot.is_closed():
        try:
            now = datetime.utcnow()
            days_ahead = (7 - now.weekday()) % 7
            target = (now + timedelta(days=days_ahead)).replace(hour=10, minute=0, second=0, microsecond=0)
            if target <= now: target += timedelta(days=7)
            await asyncio.sleep((target - now).total_seconds())

            log_ch = bot.get_channel(BOT_LOG_CHANNEL_ID)
            if log_ch:
                month_ago = (now - timedelta(days=30)).isoformat()
                conn = db(); c = conn.cursor()
                c.execute("SELECT user_id, COUNT(*) FROM warns WHERE active=1 AND created_at > ? GROUP BY user_id HAVING COUNT(*) >= 3", (month_ago,))
                for uid, cnt in c.fetchall():
                    m = log_ch.guild.get_member(uid)
                    if m and discord.utils.get(m.roles, id=ADMIN_ROLE_ID):
                        try:
                            await m.remove_roles(log_ch.guild.get_role(ADMIN_ROLE_ID), reason=f"Авто-ротация: {cnt} варнов за месяц")
                            await log_ch.send(f"🚫 {m.mention} снят с админа авто-ротацией ({cnt} варнов за месяц)")
                            audit("auto_demote", bot.user.id, uid, f"{cnt} warns")
                        except: pass
                conn.close()
        except Exception as e:
            print(f"[ROTATION] {e}")
        await asyncio.sleep(3600)

# ============================================================
# EVENTS
# ============================================================
@bot.event
async def on_ready():
    print(f'[READY] {bot.user} запускается...')
    try: init_db()
    except Exception as e: print(f'[READY] БД ошибка: {e}')

    try:
        bot.add_view(TicketView())
        bot.add_view(TicketControlView())
        bot.add_view(VoiceControlView())
        print('[READY] Views OK')
    except Exception as e:
        print(f'[READY] Views ошибка: {e}')

    try:
        await restore_temp_voices()
        print('[READY] Войсы OK')
    except Exception as e:
        print(f'[READY] Войсы ошибка: {e}')

    if not hasattr(bot, "_weekly_task"):
        bot._weekly_task = bot.loop.create_task(weekly_top_loop())
        bot._rotation_task = bot.loop.create_task(admin_rotation_loop())

    try:
        await bot.change_presence(activity=discord.Game(name="!panel - Все команды | GoneX RP"))
    except: pass
    print(f'[READY] Бот {bot.user} запущен!')

@bot.event
async def on_message(message):
    if message.author.bot: return
    try:
        conn = db(); c = conn.cursor()
        c.execute("INSERT OR IGNORE INTO users (user_id, balance) VALUES (?, ?)", (message.author.id, DEFAULT_BALANCE))
        c.execute("UPDATE users SET weekly_msgs = COALESCE(weekly_msgs, 0) + 1 WHERE user_id = ?", (message.author.id,))
        conn.commit(); conn.close()
    except: pass
    await bot.process_commands(message)

@bot.event
async def on_member_join(member):
    try:
        await member.send("Приветствую! Ты попал(а) на сервер GoneX, сервер является RP. Мы ждём твою квенту, потребуется помощь? Обратись в тикет! Мы рады вам! https://discord.gg/DtRAQ24Gs2")
    except: pass
    await bot_log(f"Новый участник: {member.mention} ({member.id})")
    audit("member_join", member.id)

# ============================================================
# ВОЙС
# ============================================================
async def restore_temp_voices():
    cat = bot.get_channel(VOICE_CATEGORY_ID)
    if not isinstance(cat, discord.CategoryChannel):
        print(f'[VOICE] категория {VOICE_CATEGORY_ID} не найдена'); return
    for vc in cat.voice_channels:
        owner = None
        for target, ow in vc.overwrites.items():
            if isinstance(target, discord.Member) and ow.manage_channels:
                owner = target; break
        if not owner: continue
        temp_voices[vc.id] = owner.id
        try:
            async for msg in vc.history(limit=30):
                if msg.author.id == bot.user.id and msg.embeds and msg.embeds[0].title == "🎙️ Управление войсом":
                    try: await msg.delete()
                    except: pass
        except: pass
        emb = discord.Embed(title="🎙️ Управление войсом", description="Используйте кнопки ниже.", color=discord.Color.blurple())
        emb.set_footer(text=f"Владелец: {owner.display_name}")
        try: await vc.send(embed=emb, view=VoiceControlView())
        except Exception as e: print(f'[VOICE] панель в {vc.name}: {e}')

@bot.event
async def on_voice_state_update(member, before, after):
    try:
        if after.channel and after.channel.id == VOICE_TRIGGER_ID:
            if not has_any_role(member, [WHITELIST_ROLE_ID, PROJECT_ROLE_ID, S_MEMBER_ROLE_ID]):
                try: await member.send("❌ Нужна роль **Whitelist** для создания войса.")
                except: pass
                return
            guild = member.guild
            for cid, oid in list(temp_voices.items()):
                if oid == member.id:
                    ch = guild.get_channel(cid)
                    if ch:
                        try: await member.move_to(ch); return
                        except: pass
                    else: temp_voices.pop(cid, None)

            cat_or_ch = guild.get_channel(VOICE_CATEGORY_ID)
            cat = cat_or_ch if isinstance(cat_or_ch, discord.CategoryChannel) else None
            wl_role = guild.get_role(WHITELIST_ROLE_ID)
            bot_member = guild.get_member(bot.user.id)
            overwrites = {
                guild.default_role: discord.PermissionOverwrite(view_channel=False, connect=False),
                member: discord.PermissionOverwrite(view_channel=True, connect=True, send_messages=True, manage_channels=True),
            }
            if wl_role: overwrites[wl_role] = discord.PermissionOverwrite(view_channel=True, connect=True, send_messages=True)
            if bot_member: overwrites[bot_member] = discord.PermissionOverwrite(view_channel=True, connect=True, send_messages=True, manage_channels=True)

            try:
                vc = await guild.create_voice_channel(f"🔊 {member.display_name}", category=cat, overwrites=overwrites)
            except Exception as e:
                print(f'[VOICE] ОШИБКА: {e}'); return
            temp_voices[vc.id] = member.id
            try: await member.move_to(vc)
            except: pass
            emb = discord.Embed(title="🎙️ Управление войсом", description="Используйте кнопки ниже.", color=discord.Color.blurple())
            emb.set_footer(text=f"Владелец: {member.display_name}")
            try: await vc.send(embed=emb, view=VoiceControlView())
            except: pass
            await bot_log(f"Создан войс {vc.name} ({vc.id})")
            audit("voice_create", member.id, vc.id, vc.name)
            return

        if before.channel and before.channel.id in temp_voices:
            ch_id = before.channel.id
            await asyncio.sleep(2)
            try:
                ch = member.guild.get_channel(ch_id)
                if ch and len(ch.members) == 0:
                    name = ch.name
                    await ch.delete()
                    temp_voices.pop(ch_id, None)
                    await bot_log(f"Удалён войс {name} ({ch_id})")
                    audit("voice_delete", member.id, ch_id, name)
            except: pass
    except Exception as e:
        print(f'[VOICE] общая: {e}')

# ============================================================
# ВОЙС-ПАНЕЛЬ (модалки и view)
# ============================================================
class VoiceRenameModal(discord.ui.Modal, title="Переименовать войс"):
    def __init__(self, vc):
        super().__init__()
        self.vc = vc
        self.name_input = discord.ui.TextInput(label="Новое название", max_length=90)
        self.add_item(self.name_input)
    async def on_submit(self, interaction):
        try:
            await self.vc.edit(name=f"🔊 {self.name_input.value}")
            await interaction.response.send_message(f"✅ Название: **{self.name_input.value}**", ephemeral=True)
        except Exception as ex:
            await interaction.response.send_message(f"❌ {ex}", ephemeral=True)

class VoiceDescModal(discord.ui.Modal, title="Изменить описание войса"):
    def __init__(self, vc):
        super().__init__()
        self.vc = vc
        self.desc_input = discord.ui.TextInput(label="Описание", style=discord.TextStyle.paragraph, max_length=1024, required=False)
        self.add_item(self.desc_input)
    async def on_submit(self, interaction):
        try:
            await self.vc.edit(topic=self.desc_input.value or "")
            await interaction.response.send_message("✅ Описание обновлено.", ephemeral=True)
        except Exception as ex:
            await interaction.response.send_message(f"❌ {ex}", ephemeral=True)

class VoiceKickSelect(discord.ui.UserSelect):
    def __init__(self, vc):
        super().__init__(placeholder="Выберите, кого выгнать…"); self.vc = vc
    async def callback(self, interaction):
        target = self.values[0]
        try:
            m = interaction.guild.get_member(target.id)
            if m and m.voice and m.voice.channel and m.voice.channel.id == self.vc.id:
                await m.move_to(None)
            await interaction.response.send_message(f"👢 {target.mention} выгнан.", ephemeral=True)
        except Exception as ex:
            await interaction.response.send_message(f"❌ {ex}", ephemeral=True)

class VoiceKickView(discord.ui.View):
    def __init__(self, vc):
        super().__init__(timeout=60); self.add_item(VoiceKickSelect(vc))

class VoiceBanSelect(discord.ui.UserSelect):
    def __init__(self, vc):
        super().__init__(placeholder="Кому запретить вход…"); self.vc = vc
    async def callback(self, interaction):
        target = self.values[0]
        try:
            ow = self.vc.overwrites_for(target); ow.connect = False
            await self.vc.set_permissions(target, overwrite=ow)
            m = interaction.guild.get_member(target.id)
            if m and m.voice and m.voice.channel and m.voice.channel.id == self.vc.id:
                await m.move_to(None)
            await interaction.response.send_message(f"🚫 {target.mention} заблокирован.", ephemeral=True)
        except Exception as ex:
            await interaction.response.send_message(f"❌ {ex}", ephemeral=True)

class VoiceBanView(discord.ui.View):
    def __init__(self, vc):
        super().__init__(timeout=60); self.add_item(VoiceBanSelect(vc))

class VoiceControlView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)
    async def _check(self, interaction):
        vc = interaction.channel
        if not isinstance(vc, discord.VoiceChannel):
            await interaction.response.send_message("❌ Только в голосовом канале.", ephemeral=True); return None
        owner_id = temp_voices.get(vc.id)
        if not owner_id:
            await interaction.response.send_message("❌ Этот войс не управляется ботом.", ephemeral=True); return None
        if interaction.user.id != owner_id and not has_any_role(interaction.user, [PROJECT_ROLE_ID, S_MEMBER_ROLE_ID]):
            await interaction.response.send_message("❌ Только владелец.", ephemeral=True); return None
        return vc
    @discord.ui.button(label="✏️ Название", style=discord.ButtonStyle.primary, custom_id="voice_rename")
    async def rename(self, interaction, button):
        vc = await self._check(interaction)
        if not vc: return
        await interaction.response.send_modal(VoiceRenameModal(vc))
    @discord.ui.button(label="👢 Выгнать", style=discord.ButtonStyle.secondary, custom_id="voice_kick")
    async def kick(self, interaction, button):
        vc = await self._check(interaction)
        if not vc: return
        await interaction.response.send_message("Кого выгнать?", view=VoiceKickView(vc), ephemeral=True)
    @discord.ui.button(label="🚫 Блок", style=discord.ButtonStyle.danger, custom_id="voice_ban")
    async def ban(self, interaction, button):
        vc = await self._check(interaction)
        if not vc: return
        await interaction.response.send_message("Кому запретить?", view=VoiceBanView(vc), ephemeral=True)
    @discord.ui.button(label="📝 Описание", style=discord.ButtonStyle.secondary, custom_id="voice_desc")
    async def desc(self, interaction, button):
        vc = await self._check(interaction)
        if not vc: return
        await interaction.response.send_modal(VoiceDescModal(vc))

# ============================================================
# ТИКЕТЫ — ИСПРАВЛЕНО
# ============================================================
TICKET_HELP_TEXT = (
    "# 🎫 Добро пожаловать в ваш тикет!\n\n"
    "**Инструкция:**\n"
    "1. Ознакомьтесь с каналами <#1278079345067425883> и <#1283008960705724437>.\n"
    "2. Скопируйте форму прохода из <#1279891904032669888> (первое сообщение).\n"
    "3. Заполните анкету в <#1284953074292490312>.\n\n"
    "**Далее:**\n"
    "• Опишите суть вопроса в этом канале.\n"
    "• Дождитесь ответа администратора.\n\n"
    "**Кнопки:** ✅ Взять · 🔒 Закрыть · 🔓 Открыть · 🗑️ Удалить\n"
    "📝 Заметка · ↪️ Передать · 🚨 Эскалация"
)

def build_ticket_overwrites(guild, user, allow_user_send=True):
    ow = {guild.default_role: discord.PermissionOverwrite(read_messages=False)}
    if user:
        ow[user] = discord.PermissionOverwrite(read_messages=True, send_messages=allow_user_send, attach_files=allow_user_send)
    bot_member = guild.get_member(bot.user.id)
    if bot_member:
        ow[bot_member] = discord.PermissionOverwrite(read_messages=True, send_messages=True, manage_channels=True, manage_messages=True, manage_permissions=True)
    for rid in [ADMIN_ROLE_ID, PROJECT_ROLE_ID, S_MEMBER_ROLE_ID, TICKET_DELETE_ROLE_ID]:
        r = guild.get_role(rid)
        if r: ow[r] = discord.PermissionOverwrite(read_messages=True, send_messages=True)
    return ow

class TicketNoteModal(discord.ui.Modal, title="Внутренняя заметка"):
    def __init__(self, channel_id):
        super().__init__()
        self.channel_id = channel_id
        self.note_input = discord.ui.TextInput(label="Заметка (юзер не увидит)", style=discord.TextStyle.paragraph, max_length=1000)
        self.add_item(self.note_input)
    async def on_submit(self, interaction):
        try:
            conn = db(); c = conn.cursor()
            c.execute("INSERT INTO ticket_notes (channel_id, author_id, note, created_at) VALUES (?, ?, ?, ?)",
                      (self.channel_id, interaction.user.id, self.note_input.value, datetime.utcnow().isoformat()))
            conn.commit(); conn.close()
            audit("ticket_note", interaction.user.id, self.channel_id, self.note_input.value[:100])
            await interaction.response.send_message("📝 Заметка сохранена (только для админов).", ephemeral=True)
        except Exception as e:
            await interaction.response.send_message(f"❌ {e}", ephemeral=True)

class TicketTransferSelect(discord.ui.UserSelect):
    def __init__(self, channel_id):
        super().__init__(placeholder="Кому передать тикет?")
        self.channel_id = channel_id
    async def callback(self, interaction):
        target = self.values[0]
        if not has_any_role(target, [ADMIN_ROLE_ID, PROJECT_ROLE_ID, S_MEMBER_ROLE_ID]):
            return await interaction.response.send_message("❌ Пользователь не админ.", ephemeral=True)
        conn = db(); c = conn.cursor()
        c.execute("UPDATE tickets SET accepted_by = ?, status = 'accepted' WHERE channel_id = ?", (target.id, self.channel_id))
        conn.commit(); conn.close()
        await interaction.response.send_message(f"↪️ Тикет передан {target.mention}.", ephemeral=True)
        await interaction.channel.send(f"↪️ Тикет передан {target.mention}.")
        audit("ticket_transfer", interaction.user.id, target.id, self.channel_id)

class TicketTransferView(discord.ui.View):
    def __init__(self, channel_id):
        super().__init__(timeout=60); self.add_item(TicketTransferSelect(channel_id))

class RatingView(discord.ui.View):
    def __init__(self, admin_id, ticket_id):
        super().__init__(timeout=3600)
        self.admin_id = admin_id; self.ticket_id = ticket_id
    async def _save(self, interaction, rating):
        try:
            conn = db(); c = conn.cursor()
            c.execute("INSERT INTO admin_ratings (admin_id, user_id, ticket_id, rating, comment, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                      (self.admin_id, interaction.user.id, self.ticket_id, rating, None, datetime.utcnow().isoformat()))
            conn.commit(); conn.close()
            await interaction.response.send_message(f"⭐ Спасибо! Оценка {rating}/5 сохранена.", ephemeral=True)
            self.stop()
        except Exception as e:
            await interaction.response.send_message(f"❌ {e}", ephemeral=True)
    @discord.ui.button(label="⭐⭐⭐⭐⭐", style=discord.ButtonStyle.success, custom_id="rate_5")
    async def r5(self, i, b): await self._save(i, 5)
    @discord.ui.button(label="⭐⭐⭐⭐", style=discord.ButtonStyle.primary, custom_id="rate_4")
    async def r4(self, i, b): await self._save(i, 4)
    @discord.ui.button(label="⭐⭐⭐", style=discord.ButtonStyle.secondary, custom_id="rate_3")
    async def r3(self, i, b): await self._save(i, 3)
    @discord.ui.button(label="⭐⭐", style=discord.ButtonStyle.secondary, custom_id="rate_2")
    async def r2(self, i, b): await self._save(i, 2)
    @discord.ui.button(label="⭐", style=discord.ButtonStyle.danger, custom_id="rate_1")
    async def r1(self, i, b): await self._save(i, 1)

class TicketControlView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    # ---------- ГЛОБАЛЬНЫЙ ОБРАБОТЧИК ОШИБОК VIEW ----------
    async def on_error(self, interaction: discord.Interaction, error: Exception, item):
        print(f"[VIEW ERROR] {item.custom_id if hasattr(item, 'custom_id') else item}: {error}")
        import traceback; traceback.print_exc()
        try:
            msg = f"❌ Ошибка кнопки: `{type(error).__name__}: {error}`"
            if interaction.response.is_done():
                await interaction.followup.send(msg, ephemeral=True)
            else:
                await interaction.response.send_message(msg, ephemeral=True)
        except: pass

    async def _ticket_row(self, interaction):
        try:
            conn = db(); c = conn.cursor()
            c.execute("SELECT user_id, number, status, accepted_by FROM tickets WHERE channel_id = ?", (interaction.channel.id,))
            row = c.fetchone()
            conn.close()
            return row
        except Exception as e:
            print(f"[TICKET] row error: {e}")
            return None

    @discord.ui.button(label="✅ Взять", style=discord.ButtonStyle.success, custom_id="ticket_accept")
    async def accept(self, interaction, button):
        # быстрые проверки — отвечаем сразу
        if not has_any_role(interaction.user, [ADMIN_ROLE_ID, PROJECT_ROLE_ID, S_MEMBER_ROLE_ID]):
            return await interaction.response.send_message("❌ Нет прав.", ephemeral=True)
        row = await self._ticket_row(interaction)
        if not row:
            return await interaction.response.send_message("❌ Это не тикет.", ephemeral=True)
        uid, num, status, accepted_by = row
        if status == "closed":
            return await interaction.response.send_message("❌ Тикет закрыт. Сначала **🔓 Открыть**.", ephemeral=True)
        if accepted_by and accepted_by != interaction.user.id:
            return await interaction.response.send_message(f"❌ Уже взят <@{accepted_by}>.", ephemeral=True)

        # долгие операции → defer
        await interaction.response.defer()
        try:
            cat = interaction.guild.get_channel(TICKET_ACCEPTED_CATEGORY_ID)
            if isinstance(cat, discord.CategoryChannel):
                try:
                    await interaction.channel.edit(name=f"ticket-accepted-{(num or 0):05d}", category=cat)
                except Exception as e:
                    print(f"[ACCEPT] edit: {e}")

            conn = db(); c = conn.cursor()
            c.execute("UPDATE tickets SET status='accepted', accepted_by=? WHERE channel_id=?", (interaction.user.id, interaction.channel.id))
            conn.commit(); conn.close()

            await interaction.followup.send(f"✅ Взят {interaction.user.mention}.")
            await bot_log(f"Тикет #{num:05d} взят {interaction.user.mention}")
            audit("ticket_accept", interaction.user.id, interaction.channel.id, num)
        except Exception as e:
            print(f"[ACCEPT] {e}")
            import traceback; traceback.print_exc()
            try: await interaction.followup.send(f"❌ {e}", ephemeral=True)
            except: pass

    @discord.ui.button(label="🔒 Закрыть", style=discord.ButtonStyle.danger, custom_id="ticket_close")
    async def close(self, interaction, button):
        # ---- 1. БЫСТРЫЕ ПРОВЕРКИ (ответ за <1 сек) ----
        if not has_any_role(interaction.user, [ADMIN_ROLE_ID, PROJECT_ROLE_ID, S_MEMBER_ROLE_ID]):
            return await interaction.response.send_message("❌ Нет прав.", ephemeral=True)
        row = await self._ticket_row(interaction)
        if not row:
            return await interaction.response.send_message("❌ Это не тикет.", ephemeral=True)
        uid, num, status, accepted_by = row
        if status == "closed":
            return await interaction.response.send_message("❌ Уже закрыт.", ephemeral=True)

        cat = interaction.guild.get_channel(TICKET_CLOSED_CATEGORY_ID)
        if not isinstance(cat, discord.CategoryChannel):
            return await interaction.response.send_message(
                f"❌ Категория для закрытых тикетов не найдена (ID: `{TICKET_CLOSED_CATEGORY_ID}`).\n"
                f"Проверь, что это именно **категория**, а не текстовый канал.", ephemeral=True)

        # ---- 2. DEFER (страхуемся от 3-сек таймаута) ----
        await interaction.response.defer()

        # ---- 3. ДОЛГИЕ ОПЕРАЦИИ ----
        try:
            user = interaction.guild.get_member(uid)
            ow = build_ticket_overwrites(interaction.guild, user, allow_user_send=False)

            await interaction.channel.edit(
                name=f"ticket-closed-{(num or 0):05d}",
                category=cat,
                overwrites=ow
            )

            conn = db(); c = conn.cursor()
            c.execute("UPDATE tickets SET status='closed', accepted_by=NULL WHERE channel_id=?", (interaction.channel.id,))
            conn.commit(); conn.close()

            await interaction.followup.send("🔒 Закрыт.")
            await bot_log(f"Тикет #{num:05d} закрыт {interaction.user.mention}")
            audit("ticket_close", interaction.user.id, interaction.channel.id, num)

            if user and accepted_by:
                try:
                    emb = discord.Embed(title="⭐ Оцените работу администратора",
                        description="Нажмите на кнопку ниже — оценка конфиденциальна.",
                        color=discord.Color.gold())
                    await user.send(embed=emb, view=RatingView(accepted_by, num))
                except: pass
        except discord.Forbidden:
            try: await interaction.followup.send("❌ **Нет прав.** Бот не может редактировать канал. Дай боту `Manage Channels` в категории.", ephemeral=True)
            except: pass
        except Exception as e:
            print(f"[CLOSE] {type(e).__name__}: {e}")
            import traceback; traceback.print_exc()
            try: await interaction.followup.send(f"❌ Ошибка: `{type(e).__name__}: {e}`", ephemeral=True)
            except: pass

    @discord.ui.button(label="🔓 Открыть", style=discord.ButtonStyle.primary, custom_id="ticket_reopen")
    async def reopen_ticket(self, interaction, button):
        row = await self._ticket_row(interaction)
        if not row:
            return await interaction.response.send_message("❌ Это не тикет.", ephemeral=True)
        uid, num, status, accepted_by = row

        is_owner = interaction.user.id == uid
        is_staff = has_any_role(interaction.user, [ADMIN_ROLE_ID, PROJECT_ROLE_ID, S_MEMBER_ROLE_ID])
        if not (is_owner or is_staff):
            return await interaction.response.send_message("❌ Нет прав.", ephemeral=True)
        if status != "closed":
            return await interaction.response.send_message(f"❌ Тикет не закрыт (статус: `{status}`).", ephemeral=True)

        cat = interaction.guild.get_channel(TICKET_FREE_CATEGORY_ID)
        if not isinstance(cat, discord.CategoryChannel):
            return await interaction.response.send_message(
                f"❌ Категория для открытых тикетов не найдена (ID: `{TICKET_FREE_CATEGORY_ID}`).", ephemeral=True)

        await interaction.response.defer()
        try:
            user = interaction.guild.get_member(uid)
            ow = build_ticket_overwrites(interaction.guild, user, allow_user_send=True)
            await interaction.channel.edit(
                name=f"ticket-A{(num or 0):05d}",
                category=cat,
                overwrites=ow
            )

            conn = db(); c = conn.cursor()
            c.execute("UPDATE tickets SET status='open', accepted_by=NULL WHERE channel_id=?", (interaction.channel.id,))
            conn.commit(); conn.close()

            # чистим старые панели
            try:
                async for msg in interaction.channel.history(limit=50):
                    if msg.author.id == bot.user.id and msg.embeds and \
                       msg.embeds[0].title in ("🔓 Тикет открыт", "🎫 Тикет", "📩 Тикет"):
                        try: await msg.delete()
                        except: pass
            except: pass

            await interaction.followup.send("🔓 Открыт. Тикет свободен для любого админа.")
            emb = discord.Embed(title="🔓 Тикет открыт",
                description=f"{user.mention if user else 'Участник'}, тикет снова активен. Назначьте админа.",
                color=discord.Color.green())
            await interaction.channel.send(embed=emb, view=TicketControlView())
            await bot_log(f"Тикет #{num:05d} переоткрыт {interaction.user.mention}")
            audit("ticket_reopen", interaction.user.id, interaction.channel.id, num)
        except discord.Forbidden:
            try: await interaction.followup.send("❌ **Нет прав.** Дай боту `Manage Channels` в категории.", ephemeral=True)
            except: pass
        except Exception as e:
            print(f"[REOPEN] {type(e).__name__}: {e}")
            import traceback; traceback.print_exc()
            try: await interaction.followup.send(f"❌ Ошибка: `{type(e).__name__}: {e}`", ephemeral=True)
            except: pass

    @discord.ui.button(label="🗑️ Удалить", style=discord.ButtonStyle.secondary, custom_id="ticket_delete")
    async def delete_ticket(self, interaction, button):
        has_delete = discord.utils.get(interaction.user.roles, id=TICKET_DELETE_ROLE_ID) is not None
        has_admin = has_any_role(interaction.user, [PROJECT_ROLE_ID, S_MEMBER_ROLE_ID])
        if not (has_delete or has_admin):
            return await interaction.response.send_message("❌ Нет прав.", ephemeral=True)
        row = await self._ticket_row(interaction)
        if not row:
            return await interaction.response.send_message("❌ Это не тикет.", ephemeral=True)
        num = row[1]

        await interaction.response.defer()
        try:
            conn = db(); c = conn.cursor()
            c.execute("DELETE FROM tickets WHERE channel_id = ?", (interaction.channel.id,))
            c.execute("DELETE FROM ticket_notes WHERE channel_id = ?", (interaction.channel.id,))
            conn.commit(); conn.close()
            await interaction.followup.send("🗑️ Удаляю через 2 сек…")
            await bot_log(f"Тикет #{num:05d} УДАЛЁН {interaction.user.mention}")
            audit("ticket_delete", interaction.user.id, interaction.channel.id, num)
            await asyncio.sleep(2)
            try: await interaction.channel.delete()
            except Exception as e: print(f"[DELETE] {e}")
        except Exception as e:
            print(f"[DELETE] {type(e).__name__}: {e}")
            import traceback; traceback.print_exc()
            try: await interaction.followup.send(f"❌ Ошибка: `{type(e).__name__}: {e}`", ephemeral=True)
            except: pass

    @discord.ui.button(label="📝 Заметка", style=discord.ButtonStyle.secondary, custom_id="ticket_note")
    async def note(self, interaction, button):
        if not has_any_role(interaction.user, [ADMIN_ROLE_ID, PROJECT_ROLE_ID, S_MEMBER_ROLE_ID]):
            return await interaction.response.send_message("❌ Только для админов.", ephemeral=True)
        await interaction.response.send_modal(TicketNoteModal(interaction.channel.id))

    @discord.ui.button(label="↪️ Передать", style=discord.ButtonStyle.primary, custom_id="ticket_transfer")
    async def transfer(self, interaction, button):
        if not has_any_role(interaction.user, [ADMIN_ROLE_ID, PROJECT_ROLE_ID, S_MEMBER_ROLE_ID]):
            return await interaction.response.send_message("❌ Только для админов.", ephemeral=True)
        await interaction.response.send_message("Кому передать тикет?", view=TicketTransferView(interaction.channel.id), ephemeral=True)

    @discord.ui.button(label="🚨 Эскалация", style=discord.ButtonStyle.danger, custom_id="ticket_escalate")
    async def escalate(self, interaction, button):
        if not has_any_role(interaction.user, [ADMIN_ROLE_ID, PROJECT_ROLE_ID, S_MEMBER_ROLE_ID]):
            return await interaction.response.send_message("❌ Нет прав.", ephemeral=True)
        row = await self._ticket_row(interaction)
        if not row:
            return await interaction.response.send_message("❌ Это не тикет.", ephemeral=True)
        num = row[1]

        await interaction.response.defer()
        try:
            conn = db(); c = conn.cursor()
            c.execute("UPDATE tickets SET escalated_to = ? WHERE channel_id = ?", (CURATOR_ADMIN_ID, interaction.channel.id))
            conn.commit(); conn.close()
            try: await interaction.channel.edit(name=f"ticket-escalated-{(num or 0):05d}")
            except: pass
            await interaction.followup.send("🚨 Эскалирован куратору админов.")
            try: await interaction.channel.send(f"<@&{CURATOR_ADMIN_ID}> — требуется вмешательство.")
            except: pass
            await bot_log(f"Тикет #{num:05d} ЭСКАЛИРОВАН {interaction.user.mention}")
            audit("ticket_escalate", interaction.user.id, interaction.channel.id, num)
        except Exception as e:
            print(f"[ESCALATE] {type(e).__name__}: {e}")
            import traceback; traceback.print_exc()
            try: await interaction.followup.send(f"❌ Ошибка: `{type(e).__name__}: {e}`", ephemeral=True)
            except: pass
    def __init__(self):
        super().__init__(timeout=None)

    async def _ticket_row(self, interaction):
        conn = db(); c = conn.cursor()
        c.execute("SELECT user_id, number, status, accepted_by FROM tickets WHERE channel_id = ?", (interaction.channel.id,))
        row = c.fetchone()
        conn.close()
        return row

    @discord.ui.button(label="✅ Взять", style=discord.ButtonStyle.success, custom_id="ticket_accept")
    async def accept(self, interaction, button):
        if not has_any_role(interaction.user, [ADMIN_ROLE_ID, PROJECT_ROLE_ID, S_MEMBER_ROLE_ID]):
            return await interaction.response.send_message("❌ Нет прав.", ephemeral=True)
        row = await self._ticket_row(interaction)
        if not row:
            return await interaction.response.send_message("❌ Не тикет.", ephemeral=True)
        uid, num, status, accepted_by = row
        if status == "closed":
            return await interaction.response.send_message("❌ Тикет закрыт. Сначала нажмите **🔓 Открыть**.", ephemeral=True)
        if accepted_by and accepted_by != interaction.user.id:
            return await interaction.response.send_message(f"❌ Уже взят <@{accepted_by}>.", ephemeral=True)

        cat = interaction.guild.get_channel(TICKET_ACCEPTED_CATEGORY_ID)
        if not isinstance(cat, discord.CategoryChannel):
            # всё равно фиксируем в БД, но предупреждаем
            conn = db(); c = conn.cursor()
            c.execute("UPDATE tickets SET status='accepted', accepted_by=? WHERE channel_id=?", (interaction.user.id, interaction.channel.id))
            conn.commit(); conn.close()
            return await interaction.response.send_message("⚠️ Взято в БД, но категория 'принятые' не найдена.", ephemeral=True)

        try:
            await interaction.channel.edit(name=f"ticket-accepted-{num:05d}", category=cat)
        except Exception as e:
            print(f"[ACCEPT] edit: {e}")
            return await interaction.response.send_message(f"⚠️ Не удалось переместить: {e}", ephemeral=True)

        conn = db(); c = conn.cursor()
        c.execute("UPDATE tickets SET status='accepted', accepted_by=? WHERE channel_id=?", (interaction.user.id, interaction.channel.id))
        conn.commit(); conn.close()

        await interaction.response.send_message(f"✅ Взят {interaction.user.mention}.")
        await bot_log(f"Тикет #{num:05d} взят {interaction.user.mention}")
        audit("ticket_accept", interaction.user.id, interaction.channel.id, num)

    @discord.ui.button(label="🔒 Закрыть", style=discord.ButtonStyle.danger, custom_id="ticket_close")
    async def close(self, interaction, button):
        if not has_any_role(interaction.user, [ADMIN_ROLE_ID, PROJECT_ROLE_ID, S_MEMBER_ROLE_ID]):
            return await interaction.response.send_message("❌ Нет прав.", ephemeral=True)
        row = await self._ticket_row(interaction)
        if not row:
            return await interaction.response.send_message("❌ Не тикет.", ephemeral=True)
        uid, num, status, accepted_by = row
        if status == "closed":
            return await interaction.response.send_message("❌ Уже закрыт.", ephemeral=True)

        cat = interaction.guild.get_channel(TICKET_CLOSED_CATEGORY_ID)
        if not isinstance(cat, discord.CategoryChannel):
            return await interaction.response.send_message("❌ Категория 'закрытые' не найдена.", ephemeral=True)

        user = interaction.guild.get_member(uid)
        ow = build_ticket_overwrites(interaction.guild, user, allow_user_send=False)
        try:
            await interaction.channel.edit(name=f"ticket-closed-{num:05d}", category=cat, overwrites=ow)
        except Exception as e:
            print(f"[CLOSE] edit: {e}")
            return await interaction.response.send_message(f"⚠️ Не удалось переместить: {e}", ephemeral=True)

        conn = db(); c = conn.cursor()
        c.execute("UPDATE tickets SET status='closed', accepted_by=NULL WHERE channel_id=?", (interaction.channel.id,))
        conn.commit(); conn.close()

        await interaction.response.send_message("🔒 Закрыт.")
        await bot_log(f"Тикет #{num:05d} закрыт {interaction.user.mention}")
        audit("ticket_close", interaction.user.id, interaction.channel.id, num)

        if user and accepted_by:
            try:
                emb = discord.Embed(title="⭐ Оцените работу администратора",
                    description="Нажмите на кнопку ниже — оценка конфиденциальна.",
                    color=discord.Color.gold())
                await user.send(embed=emb, view=RatingView(accepted_by, num))
            except: pass

    @discord.ui.button(label="🔓 Открыть", style=discord.ButtonStyle.primary, custom_id="ticket_reopen")
    async def reopen_ticket(self, interaction, button):
        row = await self._ticket_row(interaction)
        if not row:
            return await interaction.response.send_message("❌ Не тикет.", ephemeral=True)
        uid, num, status, accepted_by = row

        is_owner = interaction.user.id == uid
        is_staff = has_any_role(interaction.user, [ADMIN_ROLE_ID, PROJECT_ROLE_ID, S_MEMBER_ROLE_ID])
        if not (is_owner or is_staff):
            return await interaction.response.send_message("❌ Нет прав.", ephemeral=True)
        if status != "closed":
            return await interaction.response.send_message(f"❌ Тикет не закрыт (статус: {status}).", ephemeral=True)

        cat = interaction.guild.get_channel(TICKET_FREE_CATEGORY_ID)
        if not isinstance(cat, discord.CategoryChannel):
            return await interaction.response.send_message("❌ Категория 'открытые' не найдена. Позовите админа.", ephemeral=True)

        user = interaction.guild.get_member(uid)
        ow = build_ticket_overwrites(interaction.guild, user, allow_user_send=True)
        try:
            await interaction.channel.edit(name=f"ticket-A{num:05d}", category=cat, overwrites=ow)
        except Exception as e:
            print(f"[REOPEN] edit: {e}")
            return await interaction.response.send_message(f"❌ Не удалось открыть: {e}", ephemeral=True)

        conn = db(); c = conn.cursor()
        c.execute("UPDATE tickets SET status='open', accepted_by=NULL WHERE channel_id=?", (interaction.channel.id,))
        conn.commit(); conn.close()

        # удаляем старые панели, чтобы не было дубликатов
        try:
            async for msg in interaction.channel.history(limit=50):
                if msg.author.id == bot.user.id and msg.embeds and \
                   msg.embeds[0].title in ("🔓 Тикет открыт", "🎫 Тикет", "📩 Тикет"):
                    try: await msg.delete()
                    except: pass
        except: pass

        await interaction.response.send_message("🔓 Открыт. Тикет свободен для любого админа.")
        emb = discord.Embed(title="🔓 Тикет открыт",
            description=f"{user.mention if user else 'Участник'}, тикет снова активен. Назначьте админа.",
            color=discord.Color.green())
        await interaction.channel.send(embed=emb, view=TicketControlView())
        await bot_log(f"Тикет #{num:05d} переоткрыт {interaction.user.mention}")
        audit("ticket_reopen", interaction.user.id, interaction.channel.id, num)

    @discord.ui.button(label="🗑️ Удалить", style=discord.ButtonStyle.secondary, custom_id="ticket_delete")
    async def delete_ticket(self, interaction, button):
        has_delete = discord.utils.get(interaction.user.roles, id=TICKET_DELETE_ROLE_ID) is not None
        has_admin = has_any_role(interaction.user, [PROJECT_ROLE_ID, S_MEMBER_ROLE_ID])
        if not (has_delete or has_admin):
            return await interaction.response.send_message("❌ Нет прав.", ephemeral=True)
        row = await self._ticket_row(interaction)
        if not row:
            return await interaction.response.send_message("❌ Не тикет.", ephemeral=True)
        num = row[1]
        conn = db(); c = conn.cursor()
        c.execute("DELETE FROM tickets WHERE channel_id = ?", (interaction.channel.id,))
        c.execute("DELETE FROM ticket_notes WHERE channel_id = ?", (interaction.channel.id,))
        conn.commit(); conn.close()
        await interaction.response.send_message("🗑️ Удаляю…")
        await bot_log(f"Тикет #{num:05d} УДАЛЁН {interaction.user.mention}")
        audit("ticket_delete", interaction.user.id, interaction.channel.id, num)
        await asyncio.sleep(2)
        try: await interaction.channel.delete()
        except: pass

    @discord.ui.button(label="📝 Заметка", style=discord.ButtonStyle.secondary, custom_id="ticket_note")
    async def note(self, interaction, button):
        if not has_any_role(interaction.user, [ADMIN_ROLE_ID, PROJECT_ROLE_ID, S_MEMBER_ROLE_ID]):
            return await interaction.response.send_message("❌ Только для админов.", ephemeral=True)
        await interaction.response.send_modal(TicketNoteModal(interaction.channel.id))

    @discord.ui.button(label="↪️ Передать", style=discord.ButtonStyle.primary, custom_id="ticket_transfer")
    async def transfer(self, interaction, button):
        if not has_any_role(interaction.user, [ADMIN_ROLE_ID, PROJECT_ROLE_ID, S_MEMBER_ROLE_ID]):
            return await interaction.response.send_message("❌ Только для админов.", ephemeral=True)
        await interaction.response.send_message("Кому передать тикет?", view=TicketTransferView(interaction.channel.id), ephemeral=True)

    @discord.ui.button(label="🚨 Эскалация", style=discord.ButtonStyle.danger, custom_id="ticket_escalate")
    async def escalate(self, interaction, button):
        if not has_any_role(interaction.user, [ADMIN_ROLE_ID, PROJECT_ROLE_ID, S_MEMBER_ROLE_ID]):
            return await interaction.response.send_message("❌ Нет прав.", ephemeral=True)
        row = await self._ticket_row(interaction)
        if not row:
            return await interaction.response.send_message("❌ Не тикет.", ephemeral=True)
        num = row[1]
        conn = db(); c = conn.cursor()
        c.execute("UPDATE tickets SET escalated_to = ? WHERE channel_id = ?", (CURATOR_ADMIN_ID, interaction.channel.id))
        conn.commit(); conn.close()
        try: await interaction.channel.edit(name=f"ticket-escalated-{num:05d}")
        except: pass
        await interaction.response.send_message("🚨 Тикет эскалирован куратору админов.")
        await interaction.channel.send(f"<@&{CURATOR_ADMIN_ID}> — требуется вмешательство.")
        await bot_log(f"Тикет #{num:05d} ЭСКАЛИРОВАН {interaction.user.mention}")
        audit("ticket_escalate", interaction.user.id, interaction.channel.id, num)

class TicketView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="📩 Открыть тикет", style=discord.ButtonStyle.primary, custom_id="open_ticket_btn")
    async def open_ticket(self, interaction, button):
        try:
            guild = interaction.guild; user = interaction.user
            conn = db(); c = conn.cursor()
            c.execute("SELECT channel_id, status, created_at FROM tickets WHERE user_id = ? ORDER BY number DESC LIMIT 1", (user.id,))
            ex = c.fetchone()
            if ex:
                ch_id, st, created = ex
                existing_ch = guild.get_channel(ch_id)
                if existing_ch:
                    if st == 'closed':
                        # авто-удаление закрытых старше 3 дней
                        try:
                            created_dt = datetime.fromisoformat(created) if created else None
                        except: created_dt = None
                        if created_dt and (datetime.utcnow() - created_dt) > timedelta(days=3):
                            try: await existing_ch.delete()
                            except: pass
                            c.execute("DELETE FROM tickets WHERE channel_id = ?", (ch_id,)); conn.commit()
                        else:
                            conn.close()
                            return await interaction.response.send_message(
                                f"❌ У вас есть закрытый тикет: <#{ch_id}>. "
                                f"Нажмите **🔓 Открыть** в нём или удалите его, чтобы создать новый.",
                                ephemeral=True)
                    else:
                        conn.close()
                        return await interaction.response.send_message(
                            f"❌ У вас уже есть активный тикет: <#{ch_id}>", ephemeral=True)
                else:
                    c.execute("DELETE FROM tickets WHERE channel_id = ?", (ch_id,)); conn.commit()

            c.execute("INSERT OR IGNORE INTO ticket_counter (id, last_number) VALUES (1, 0)")
            c.execute("UPDATE ticket_counter SET last_number = last_number + 1 WHERE id = 1")
            c.execute("SELECT last_number FROM ticket_counter WHERE id = 1")
            num = c.fetchone()[0]; conn.commit(); conn.close()

            cat = guild.get_channel(TICKET_FREE_CATEGORY_ID)
            if not isinstance(cat, discord.CategoryChannel):
                return await interaction.response.send_message(
                    "❌ Категория тикетов не найдена. Позовите админа.", ephemeral=True)

            overwrites = build_ticket_overwrites(guild, user, allow_user_send=True)
            ch = await guild.create_text_channel(f"ticket-A{num:05d}", category=cat, overwrites=overwrites)

            conn = db(); c = conn.cursor()
            c.execute("INSERT INTO tickets (channel_id, user_id, number, status, created_at) VALUES (?, ?, ?, 'open', ?)",
                      (ch.id, user.id, num, datetime.utcnow().isoformat()))
            conn.commit(); conn.close()

            await ch.send(f"{user.mention}\n{TICKET_HELP_TEXT}", view=TicketControlView())
            await interaction.response.send_message(f"✅ Тикет создан: {ch.mention}", ephemeral=True)
            await bot_log(f"Тикет #{num:05d} создан {user.mention}")
            audit("ticket_create", user.id, ch.id, num)
        except Exception as e:
            print(f"[OPEN] {e}")
            import traceback; traceback.print_exc()
            try:
                if not interaction.response.is_done():
                    await interaction.response.send_message(f"❌ Ошибка: {e}", ephemeral=True)
            except: pass

# ============================================================
# ПАНЕЛЬ (расширенные описания)
# ============================================================
class PanelSelect(discord.ui.Select):
    def __init__(self, author):
        self.author = author
        options = [discord.SelectOption(label="👤 Пользователь", value="user", description="Экономика, инфо, игры, войс")]
        if has_any_role(author, [WHITELIST_ROLE_ID, ADMIN_ROLE_ID, PROJECT_ROLE_ID, S_MEMBER_ROLE_ID]):
            options.append(discord.SelectOption(label="🛡️ Администратор", value="admin", description="Варны, mute, тикеты, смены"))
        if has_any_role(author, [PROJECT_ROLE_ID, S_MEMBER_ROLE_ID]):
            options.append(discord.SelectOption(label="👑 Проект / S-Member", value="project", description="Управление доступами, wipe"))
        if has_any_role(author, [S_MEMBER_ROLE_ID, PROJECT_ROLE_ID]):
            options.append(discord.SelectOption(label="💎 S-Member", value="smember", description="smgive, wipe"))
        if has_any_role(author, [EVENT_MASTER_ROLE_ID, PROJECT_ROLE_ID]):
            options.append(discord.SelectOption(label="🎉 Event Master", value="evm", description="evmhearing, evmpoll"))
        if has_any_role(author, [CURATOR_SYS_ID, PROJECT_ROLE_ID, S_MEMBER_ROLE_ID]):
            options.append(discord.SelectOption(label="⚙️ Куратор системных", value="cs", description="Казна, лидеры, контракты, войны"))
        if has_any_role(author, [CURATOR_USER_ID, PROJECT_ROLE_ID, S_MEMBER_ROLE_ID]):
            options.append(discord.SelectOption(label="🎭 Куратор пользовательских", value="cu", description="Лидеры, замы, войны, удаление"))
        if has_any_role(author, [CURATOR_ADMIN_ID, PROJECT_ROLE_ID, S_MEMBER_ROLE_ID]):
            options.append(discord.SelectOption(label="🧑‍⚖️ Куратор админов", value="ca", description="Админы, варны, статистика"))
        if has_any_role(author, [ROLE_BRC]):
            options.append(discord.SelectOption(label="🐆 Снежные Барсы", value="brc", description="Контракты, казна, события"))
        if has_any_role(author, [ROLE_AS]):
            options.append(discord.SelectOption(label="🗡️ Ас-Сайф", value="as", description="Казна, события"))
        if has_any_role(author, [ROLE_KANG]):
            options.append(discord.SelectOption(label="🔥 KANG", value="kang", description="Казна, события"))
        if has_any_role(author, [USER_FACTION_ROLE_ID]):
            options.append(discord.SelectOption(label="🏴 Польз. фракция", value="user_f", description="Казна, roster, name/desc"))
        super().__init__(placeholder="Выберите раздел…", min_values=1, max_values=1, options=options)

    async def callback(self, interaction):
        if interaction.user.id != self.author.id:
            return await interaction.response.send_message("Это меню не для вас.", ephemeral=True)
        v = self.values[0]
        texts = {
            "user": (
                "👤 **Пользователь**\n\n"
                "**💰 Экономика:**\n"
                "`!balance` — показать свой баланс денег\n"
                "`!pay @user 100 Причина` — перевести деньги другому игроку\n"
                "`!daily` — получить ежедневный бонус (+10$)\n"
                "`!rich` — топ-10 игроков по балансу\n\n"
                "**ℹ️ Инфо:**\n"
                "`!profile [@user]` — карточка игрока (баланс, варны, фракция, роли)\n"
                "`!serverinfo` — информация о сервере\n"
                "`!ping` — проверить пинг бота\n\n"
                "**🎮 Игры:**\n"
                "`!blackjack 50` — блэкджек (ставка 1–100$)\n"
                "`!saper` — сапёр 5×5\n\n"
                "**🎫 Тикеты:**\n"
                "`!tickethelp` — инструкция по квенте\n"
                "`!rate_ticket` — оценить админа (в закрытом тикете)\n\n"
                f"**🎙️ Войс:**\nЗайди в <#{VOICE_TRIGGER_ID}> — бот создаст личный войс."
            ),
            "admin": (
                "🛡️ **Администратор**\n\n"
                "**⚠️ Варны:**\n"
                "`!warn @user Причина` — выдать варн (3 = снятие ролей, 5 с VIP)\n"
                "`!remwarn @user Причина` — снять последний варн\n"
                "`!warns` — топ-10 нарушителей\n"
                "`!history @user` — история варнов игрока\n\n"
                "**🔇 Модерация:**\n"
                "`!mute @user 10m Причина` — таймаут (10s/10m/10h/10d)\n"
                "`!unmute @user` — снять таймаут\n"
                "`!clear 20` — очистить 1–100 сообщений в канале\n\n"
                "**👔 Смена:**\n"
                "`!duty start` — начать смену\n"
                "`!duty end` — закончить смену\n"
                "`!dutylist` — кто сейчас на смене\n\n"
                "**🎫 Тикеты:**\n"
                "`!ticketmanager` — панель для открытия тикетов\n"
                "`!ticketstats` — статистика по тикетам\n"
                "`!closeticket` — закрыть текущий тикет\n"
                "`!deleteticket` — удалить тикет (спец. роль)\n"
                "`!ticketnotes` — просмотр заметок к тикету\n"
                "`!checkticket` / `!acceptticket @user` / `!deacceptticket`\n\n"
                "**Кнопки в тикете:** ✅ Взять · 🔒 Закрыть · 🔓 Открыть · 🗑️ Удалить · 📝 Заметка · ↪️ Передать · 🚨 Эскалация"
            ),
            "project": (
                "👑 **Проект / S-Member**\n\n"
                "**📋 Списки:**\n"
                "`!ocurslist` — кураторы системных\n"
                "`!oadminlist` — администраторы\n"
                "`!curlist` — все кураторы\n\n"
                "**⚙️ Доступы:**\n"
                "`!oaddcs/!oremcs @user` — выдать/снять куратора системных\n"
                "`!oaddcu/!oremcu @user` — куратор пользовательских\n"
                "`!oaddca/!oremca @user` — куратор админов\n"
                "`!oaddsm/!oremsm @user` — S-Member\n"
                "`!oevmgive/!oevmrem @user` — Event Master\n\n"
                "**💎 S-Member:**\n"
                "`!smgive @user 500 Причина` — выдать деньги\n"
                "`!wipe confirm` — ⚠️ полный сброс экономики\n\n"
                "**📨 Рассылка:**\n"
                "`!dmwhitelist Текст` — рассылка всем с ролью Whitelist"
            ),
            "smember": (
                "💎 **S-Member**\n\n"
                "`!smgive @user 500 Причина` — выдать деньги\n"
                "`!wipe confirm` — обнулить всю экономику\n"
                "Все команды `!o…` доступны"
            ),
            "evm": (
                "🎉 **Event Master**\n\n"
                "`!evmhearing Текст` — слухи по рации (можно фото)\n"
                "`!evmpoll Вопрос | Вар1 | Вар2` — опрос"
            ),
            "cs": (
                "⚙️ **Куратор системных**\n\n"
                "**💰 Казна:**\n"
                "`!csaddmoney_brc 1000` / `_as` / `_kang` — добавить в казну\n\n"
                "**👑 Лидеры:**\n"
                "`!csleaders` — список лидеров\n"
                "`!csgiveleader_brc @user` / `_as` / `_kang` — выдать лидера\n"
                "`!csgivedeputy_brc @user` / `_as` / `_kang` — выдать зама\n"
                "`!csremoveleader @user` — снять лидера/зама\n\n"
                "**📄 Контракты:**\n"
                "`!addcontract_brc Название 500` — создать\n"
                "`!cscontractplus_brc 1` — завершить + выплата в казну\n\n"
                "**⚔️ Войны:**\n"
                "`!cswars` — список активных войн\n"
                "`!cswar @l1 @l2` — разрешить войну\n"
                "`!csoffwar @l1 @l2` — запретить\n\n"
                "**📊 Стата:** `!factionstats`"
            ),
            "cu": (
                "🎭 **Куратор пользовательских**\n\n"
                "`!cugiveleader @user` — выдать лидера\n"
                "`!cugivezleader @user` — выдать зама\n"
                "`!curemoveleader @user` — снять ВСЕ лидерские роли\n"
                "`!curemoveleader-z @user` — снять только зама\n\n"
                "`!cuwars` — активные войны\n"
                "`!cuwar @l1 @l2 Территория` — разрешить войну\n"
                "`!cuoffwar @l1 @l2` — запретить\n\n"
                "`!factionstats` — статистика"
            ),
            "ca": (
                "🧑‍⚖️ **Куратор админов**\n\n"
                "`!caaddadmin @user` — выдать админку\n"
                "`!caremadmin @user` — снять админку\n"
                "`!calistadmin` — список админов\n"
                "`!cawarn @user Причина` — варн админу\n"
                "`!caremwarn @user Причина` — снять варн\n\n"
                "**📊 Статистика:**\n"
                "`!admincheck @user` — полное досье админа\n"
                "`!adminstats` — топ админов по оценкам\n"
                "`!admin_of_the_week` — админ недели\n"
                "`!adminreports` — открытые жалобы\n"
                "`!closereport <id>` — закрыть жалобу"
            ),
            "brc": (
                "🐆 **Снежные Барсы**\n\n"
                "**💼 Всем:**\n"
                "`!balance_brc` — казна\n"
                "`!pay_brc 100` — положить в казну\n"
                "`!contracts_brc` — список контрактов\n"
                "`!acceptcontract_brc 1` — взять контракт\n"
                "`!mp_brc` — список событий\n"
                "`!mpjoin <id>` — записаться на событие\n"
                "`!mplist <id>` — участники события\n\n"
                "**👑 Лидер/зам:**\n"
                "`!take_brc 100` — снять из казны\n"
                "`!invite_brc @user` — пригласить\n"
                "`!kick_brc @user` — исключить\n"
                "`!mpcreate_brc Название` — создать событие\n"
                "`!mpend_brc` — завершить все события\n"
                "`!faction_disband` — распустить фракцию (только лидер)"
            ),
            "as": (
                "🗡️ **Ас-Сайф**\n\n"
                "**💼 Всем:**\n"
                "`!balance_as` · `!pay_as 100` · `!mp_as` · `!mpjoin <id>` · `!mplist <id>`\n\n"
                "**👑 Лидер/зам:**\n"
                "`!take_as 100` · `!invite_as @user` · `!kick_as @user`\n"
                "`!mpcreate_as Название` · `!mpend_as` · `!faction_disband`"
            ),
            "kang": (
                "🔥 **KANG**\n\n"
                "**💼 Всем:**\n"
                "`!balance_kang` · `!pay_kang 100` · `!mp_kang` · `!mpjoin <id>` · `!mplist <id>`\n\n"
                "**👑 Лидер/зам:**\n"
                "`!take_kang 100` · `!invite_kang @user` · `!kick_kang @user`\n"
                "`!mpcreate_kang Название` · `!mpend_kang` · `!faction_disband`"
            ),
            "user_f": (
                "🏴 **Польз. фракция**\n\n"
                "**💼 Всем:**\n"
                "`!balance_user` · `!pay_user 100` · `!faction_info` · `!roster` · `!mp_user`\n"
                "`!mpjoin <id>` · `!mplist <id>`\n\n"
                "**👑 Лидер/зам:**\n"
                "`!take_user 100` · `!invite_user @user` · `!kick_user @user`\n"
                "`!mpcreate_user Название` · `!mpend_user`\n"
                "`!faction_disband` — только лидер\n\n"
                "**⭐ Лидер:**\n"
                "`!faction_setname Название` · `!faction_setdesc Описание`"
            ),
        }
        await interaction.response.send_message(texts.get(v, "Нет команд."), ephemeral=True)

class PanelView(discord.ui.View):
    def __init__(self, author):
        super().__init__(timeout=180)
        self.add_item(PanelSelect(author))

@bot.command(name='panel')
async def panel(ctx):
    e = discord.Embed(title="📋 Панель команд GoneX RP",
                      description="Выберите раздел ниже. Доступные разделы зависят от ваших ролей.",
                      color=discord.Color.blurple())
    e.set_footer(text="Бот Администратор • GoneX RP")
    await ctx.send(embed=e, view=PanelView(ctx.author))

# ============================================================
# ПОЛЬЗОВАТЕЛЬСКИЕ КОМАНДЫ
# ============================================================
@bot.command(name='balance')
async def balance(ctx):
    await ctx.send(f"💰 {ctx.author.mention}, баланс: **{get_balance(ctx.author.id)}$**")

@bot.command(name='pay')
async def pay(ctx, target: discord.Member, amount: int, *, reason: str):
    if amount <= 0: return await ctx.send("Сумма > 0.")
    if target.id == ctx.author.id: return await ctx.send("Нельзя перевести самому себе.")
    if get_balance(ctx.author.id) < amount: return await ctx.send("Недостаточно.")
    update_balance(ctx.author.id, -amount); update_balance(target.id, amount)
    await ctx.send(f"✅ {ctx.author.mention} → {target.mention}: **{amount}$**. {reason}")
    await bot_log(f"pay: {ctx.author.mention} → {target.mention} | {amount}$")
    audit("pay", ctx.author.id, target.id, f"{amount}$: {reason}")

@bot.command(name='daily')
async def daily(ctx):
    conn = db(); c = conn.cursor()
    c.execute("INSERT OR IGNORE INTO users (user_id, balance) VALUES (?, ?)", (ctx.author.id, DEFAULT_BALANCE))
    c.execute("SELECT last_daily FROM users WHERE user_id = ?", (ctx.author.id,))
    last = c.fetchone()[0]
    now = datetime.utcnow()
    if last:
        try:
            last_dt = datetime.fromisoformat(last)
            if now - last_dt < timedelta(hours=24):
                rem = timedelta(hours=24) - (now - last_dt)
                conn.close()
                return await ctx.send(f"⏳ Бонус через **{str(rem).split('.')[0]}**.")
        except: pass
    c.execute("UPDATE users SET balance = balance + 10, last_daily = ? WHERE user_id = ?", (now.isoformat(), ctx.author.id))
    conn.commit(); conn.close()
    await ctx.send(f"🎁 +10$! Баланс: **{get_balance(ctx.author.id)}$**")

@bot.command(name='rich')
async def rich(ctx):
    conn = db(); c = conn.cursor()
    c.execute("SELECT user_id, balance FROM users ORDER BY balance DESC LIMIT 10")
    rows = c.fetchall(); conn.close()
    if not rows: return await ctx.send("Пока никого.")
    lines = []
    for i, (uid, bal) in enumerate(rows, 1):
        m = ctx.guild.get_member(uid)
        lines.append(f"`{i}.` {m.mention if m else uid} — **{bal}$**")
    await ctx.send(embed=discord.Embed(title="💰 Топ-10", description="\n".join(lines), color=discord.Color.gold()))

@bot.command(name='ping')
async def ping(ctx):
    await ctx.send(f"🏓 **{round(bot.latency * 1000)} мс**")

@bot.command(name='serverinfo')
async def serverinfo(ctx):
    g = ctx.guild
    e = discord.Embed(title=f"📊 {g.name}", color=discord.Color.blurple())
    e.add_field(name="Участники", value=g.member_count, inline=True)
    e.add_field(name="Бусты", value=g.premium_subscription_count, inline=True)
    e.add_field(name="Каналы", value=len(g.channels), inline=True)
    e.add_field(name="Роли", value=len(g.roles), inline=True)
    e.add_field(name="Создан", value=g.created_at.strftime("%d.%m.%Y"), inline=True)
    if g.icon: e.set_thumbnail(url=g.icon.url)
    await ctx.send(embed=e)

@bot.command(name='profile')
async def profile(ctx, member: discord.Member = None):
    member = member or ctx.author
    conn = db(); c = conn.cursor()
    c.execute("SELECT COUNT(*) FROM warns WHERE user_id = ? AND active = 1", (member.id,))
    warns_cnt = c.fetchone()[0]; conn.close()
    bal = get_balance(member.id)
    faction = "—"
    if discord.utils.get(member.roles, id=ROLE_BRC): faction = "🐆 Снежные Барсы"
    elif discord.utils.get(member.roles, id=ROLE_AS): faction = "🗡️ Ас-Сайф"
    elif discord.utils.get(member.roles, id=ROLE_KANG): faction = "🔥 KANG"
    elif discord.utils.get(member.roles, id=USER_FACTION_ROLE_ID):
        fname, _ = get_user_faction_info()
        faction = f"🏴 {fname}"
    roles = [r.mention for r in member.roles if r.name != "@everyone" and not r.managed]
    color = member.color if member.color != discord.Color.default() else discord.Color.blurple()
    e = discord.Embed(title=f"👤 {member.display_name}", color=color)
    e.set_thumbnail(url=member.display_avatar.url)
    e.add_field(name="💰 Баланс", value=f"{bal}$", inline=True)
    e.add_field(name="⚠️ Варны", value=str(warns_cnt), inline=True)
    e.add_field(name="🏴 Фракция", value=faction, inline=True)
    e.add_field(name="🎭 Роли", value=" ".join(roles[:20]) or "—", inline=False)
    e.set_footer(text=f"ID: {member.id} | Создан: {member.created_at.strftime('%d.%m.%Y')}")
    await ctx.send(embed=e)

# --- Blackjack / Saper ---
@bot.command(name='blackjack')
async def blackjack(ctx, bet: int = 10):
    if bet < 1 or bet > 100: return await ctx.send("❌ Ставка 1–100$.")
    if get_balance(ctx.author.id) < bet: return await ctx.send("❌ Мало денег.")
    user_total = 0
    bot_total = 0
    deck = list(range(2, 12)) * 4
    random.shuffle(deck)
    user_total = deck.pop() + deck.pop()
    bot_total = deck.pop() + deck.pop()
    await ctx.send(f"🎴 Вы: **{user_total}**, бот: **{bot_total}**")
    if user_total == 21 or (bot_total < user_total and user_total > 21):
        update_balance(ctx.author.id, bet)
        return await ctx.send(f"🎉 Победа! +{bet}$")
    if bot_total == 21 or bot_total > user_total:
        update_balance(ctx.author.id, -bet)
        return await ctx.send(f"😢 Поражение. -{bet}$")
    await ctx.send("🤝 Ничья.")

@bot.command(name='saper')
async def saper(ctx):
    size = 5
    bombs = {(random.randint(0, size-1), random.randint(0, size-1)) for _ in range(5)}
    safe = size*size - len(bombs)
    prize = 10 * safe
    if random.random() < 0.3:
        await ctx.send("💥 **БУМ!** Вы наступили на мину. -10$")
        update_balance(ctx.author.id, -10)
    else:
        await ctx.send(f"✅ Поле пройдено! +{prize}$")
        update_balance(ctx.author.id, prize)

# ============================================================
# АДМИН
# ============================================================
@bot.command(name='mute')
@has_any_of(ADMIN_ROLE_ID, CURATOR_ADMIN_ID, PROJECT_ROLE_ID, S_MEMBER_ROLE_ID)
async def mute_cmd(ctx, member: discord.Member, duration: str, *, reason: str = "не указана"):
    secs = parse_duration(duration)
    if not secs: return await ctx.send("❌ `10s/10m/10h/10d`.")
    if secs > 28 * 86400: return await ctx.send("❌ Максимум 28 дней.")
    try: await member.timeout(timedelta(seconds=secs), reason=f"{ctx.author}: {reason}")
    except Exception as ex: return await ctx.send(f"❌ {ex}")
    await ctx.send(f"🔇 {member.mention} — таймаут {duration}. {reason}")
    audit("mute", ctx.author.id, member.id, f"{duration}: {reason}")

@bot.command(name='unmute')
@has_any_of(ADMIN_ROLE_ID, CURATOR_ADMIN_ID, PROJECT_ROLE_ID, S_MEMBER_ROLE_ID)
async def unmute_cmd(ctx, member: discord.Member):
    try:
        await member.timeout(None, reason=f"{ctx.author}")
        await ctx.send(f"🔊 С {member.mention} снят таймаут.")
        audit("unmute", ctx.author.id, member.id)
    except Exception as ex: await ctx.send(f"❌ {ex}")

@bot.command(name='duty')
@admin_check()
async def duty_cmd(ctx, action: str = None):
    if action == "start":
        conn = db(); c = conn.cursor()
        c.execute("SELECT id FROM duty_log WHERE admin_id = ? AND ended_at IS NULL", (ctx.author.id,))
        if c.fetchone(): conn.close(); return await ctx.send("❌ Вы уже на смене.")
        c.execute("INSERT INTO duty_log (admin_id, started_at) VALUES (?, ?)", (ctx.author.id, datetime.utcnow().isoformat()))
        conn.commit(); conn.close()
        await ctx.send(f"✅ {ctx.author.mention} начал смену.")
        await bot_log(f"duty: {ctx.author.mention} на смене")
        audit("duty_start", ctx.author.id)
    elif action == "end":
        conn = db(); c = conn.cursor()
        c.execute("SELECT id, started_at FROM duty_log WHERE admin_id = ? AND ended_at IS NULL ORDER BY id DESC LIMIT 1", (ctx.author.id,))
        row = c.fetchone()
        if not row: conn.close(); return await ctx.send("❌ Вы не на смене.")
        c.execute("UPDATE duty_log SET ended_at = ? WHERE id = ?", (datetime.utcnow().isoformat(), row[0]))
        conn.commit(); conn.close()
        start = datetime.fromisoformat(row[1])
        dur = datetime.utcnow() - start
        await ctx.send(f"✅ Смена завершена. Длительность: **{str(dur).split('.')[0]}**")
        await bot_log(f"duty: {ctx.author.mention} закончил смену ({str(dur).split('.')[0]})")
        audit("duty_end", ctx.author.id, details=str(dur))
    else:
        await ctx.send("❌ `!duty start` или `!duty end`.")

@bot.command(name='dutylist')
@admin_check()
async def dutylist_cmd(ctx):
    conn = db(); c = conn.cursor()
    c.execute("SELECT admin_id, started_at FROM duty_log WHERE ended_at IS NULL")
    rows = c.fetchall(); conn.close()
    if not rows: return await ctx.send("😴 Сейчас никто не на смене.")
    lines = []
    for aid, st in rows:
        m = ctx.guild.get_member(aid)
        lines.append(f"🟢 {m.mention if m else aid} — с {st[11:16]}")
    await ctx.send("**На смене:**\n" + "\n".join(lines))

@bot.command(name='warn')
@admin_check()
async def warn_user(ctx, member: discord.Member, *, reason: str):
    max_w = 5 if discord.utils.get(member.roles, id=VIP_ROLE_ID) else 3
    conn = db(); c = conn.cursor()
    c.execute("INSERT INTO warns (user_id, mod_id, reason, created_at) VALUES (?, ?, ?, ?)", (member.id, ctx.author.id, reason, datetime.utcnow().isoformat()))
    conn.commit()
    c.execute("SELECT COUNT(*) FROM warns WHERE user_id = ? AND active = 1", (member.id,))
    cnt = c.fetchone()[0]; conn.close()
    ch = bot.get_channel(WARN_LOG_CHANNEL_ID)
    if ch: await ch.send(f"Админ {ctx.author.mention} выдал варн {member.mention}\n\"{reason}\"\n{cnt}/{max_w}")
    if cnt >= max_w:
        rr = [r for r in member.roles if r.name != "@everyone" and not r.managed]
        if rr:
            try: await member.remove_roles(*rr, reason=f"{max_w} варнов")
            except: pass
        await ctx.send(f"🚫 {member.mention} — {cnt}/{max_w}, лишён ролей.")
    else:
        await ctx.send(f"✅ {member.mention} — варн ({cnt}/{max_w}). {reason}")
    audit("warn", ctx.author.id, member.id, reason)

@bot.command(name='remwarn')
@admin_check()
async def rem_warn_user(ctx, member: discord.Member, *, reason: str = "не указана"):
    conn = db(); c = conn.cursor()
    c.execute("SELECT id FROM warns WHERE user_id = ? AND active = 1 ORDER BY id DESC LIMIT 1", (member.id,))
    row = c.fetchone()
    if not row: conn.close(); return await ctx.send(f"❌ У {member.mention} нет варнов.")
    c.execute("UPDATE warns SET active = 0 WHERE id = ?", (row[0],)); conn.commit(); conn.close()
    await ctx.send(f"✅ С {member.mention} снят варн. {reason}")

@bot.command(name='warns')
@admin_check()
async def warns_top(ctx):
    conn = db(); c = conn.cursor()
    c.execute("SELECT user_id, COUNT(*) FROM warns WHERE active = 1 GROUP BY user_id ORDER BY COUNT(*) DESC LIMIT 10")
    rows = c.fetchall(); conn.close()
    if not rows: return await ctx.send("✅ Варнов нет.")
    lines = []
    for i, (uid, cnt) in enumerate(rows, 1):
        m = ctx.guild.get_member(uid)
        lines.append(f"`{i}.` {m.mention if m else uid} — **{cnt}**")
    await ctx.send(embed=discord.Embed(title="⚠️ Топ нарушителей", description="\n".join(lines), color=discord.Color.red()))

@bot.command(name='history')
@admin_check()
async def history(ctx, member: discord.Member):
    conn = db(); c = conn.cursor()
    c.execute("SELECT mod_id, reason, active, created_at FROM warns WHERE user_id = ? ORDER BY id DESC", (member.id,))
    rows = c.fetchall(); conn.close()
    if not rows: return await ctx.send(f"📜 У {member.mention} нет истории.")
    lines = []
    for mod_id, reason, active, created in rows:
        m = ctx.guild.get_member(mod_id)
        status = "🔴" if active else "🟢"
        date = (created or "")[:10] or "—"
        lines.append(f"{status} | {date} | {m.mention if m else mod_id} | {reason}")
    await ctx.send(embed=discord.Embed(title=f"📜 История {member.display_name}", description="\n".join(lines[:20]), color=discord.Color.orange()))

@bot.command(name='clear')
@admin_check()
async def clear(ctx, amount: int):
    if amount < 1 or amount > 100: return await ctx.send("1-100.")
    deleted = await ctx.channel.purge(limit=amount + 1)
    await ctx.send(f"🧹 Удалено {len(deleted) - 1}.", delete_after=5)

# ============================================================
# ТИКЕТ-КОМАНДЫ
# ============================================================
@bot.command(name='ticketmanager')
async def ticket_manager(ctx):
    if not has_any_role(ctx.author, [ADMIN_ROLE_ID, PROJECT_ROLE_ID, S_MEMBER_ROLE_ID]):
        return await ctx.send("❌ Нет прав.")
    emb = discord.Embed(title="📩 Система тикетов GoneX RP",
                        description="Нажмите кнопку ниже, чтобы открыть тикет.",
                        color=discord.Color.blue())
    await ctx.send(embed=emb, view=TicketView())

@bot.command(name='closeticket')
async def close_ticket(ctx):
    if not has_any_role(ctx.author, [ADMIN_ROLE_ID, PROJECT_ROLE_ID, S_MEMBER_ROLE_ID]):
        return await ctx.send("❌ Нет прав.")
    conn = db(); c = conn.cursor()
    c.execute("SELECT user_id, number, status, accepted_by FROM tickets WHERE channel_id = ?", (ctx.channel.id,))
    row = c.fetchone()
    if not row: conn.close(); return await ctx.send("❌ Не тикет.")
    uid, num, status, accepted_by = row
    if status == "closed": conn.close(); return await ctx.send("❌ Уже закрыт.")
    cat = ctx.guild.get_channel(TICKET_CLOSED_CATEGORY_ID)
    if not isinstance(cat, discord.CategoryChannel):
        conn.close(); return await ctx.send("❌ Категория 'закрытые' не найдена.")
    user = ctx.guild.get_member(uid)
    ow = build_ticket_overwrites(ctx.guild, user, allow_user_send=False)
    try:
        await ctx.channel.edit(name=f"ticket-closed-{num:05d}", category=cat, overwrites=ow)
    except Exception as e:
        conn.close(); return await ctx.send(f"❌ {e}")
    c.execute("UPDATE tickets SET status='closed', accepted_by=NULL WHERE channel_id=?", (ctx.channel.id,))
    conn.commit(); conn.close()
    await ctx.send("🔒 Закрыт.")
    if user and accepted_by:
        try:
            emb = discord.Embed(title="⭐ Оцените работу администратора", color=discord.Color.gold())
            await user.send(embed=emb, view=RatingView(accepted_by, num))
        except: pass

@bot.command(name='deleteticket')
async def delete_ticket_cmd(ctx):
    has_delete = discord.utils.get(ctx.author.roles, id=TICKET_DELETE_ROLE_ID) is not None
    has_admin = has_any_role(ctx.author, [PROJECT_ROLE_ID, S_MEMBER_ROLE_ID])
    if not (has_delete or has_admin):
        return await ctx.send("❌ Нет прав.")
    conn = db(); c = conn.cursor()
    c.execute("SELECT number FROM tickets WHERE channel_id = ?", (ctx.channel.id,))
    row = c.fetchone()
    if not row: conn.close(); return await ctx.send("❌ Не тикет.")
    num = row[0]
    c.execute("DELETE FROM tickets WHERE channel_id = ?", (ctx.channel.id,))
    conn.commit(); conn.close()
    await ctx.send("🗑️ Удаляю…")
    await bot_log(f"Тикет #{num:05d} УДАЛЁН {ctx.author.mention}")
    await asyncio.sleep(2)
    try: await ctx.channel.delete()
    except: pass

@bot.command(name='ticketnotes')
@admin_check()
async def ticketnotes_cmd(ctx):
    conn = db(); c = conn.cursor()
    c.execute("SELECT author_id, note, created_at FROM ticket_notes WHERE channel_id = ? ORDER BY id DESC", (ctx.channel.id,))
    rows = c.fetchall(); conn.close()
    if not rows: return await ctx.send("📝 Заметок нет.")
    lines = []
    for aid, note, cr in rows:
        m = ctx.guild.get_member(aid)
        lines.append(f"**{m.mention if m else aid}** ({cr[:10]}): {note}")
    await ctx.send(embed=discord.Embed(title="📝 Внутренние заметки", description="\n\n".join(lines), color=discord.Color.dark_grey()))

@bot.command(name='rate_ticket')
async def rate_ticket_cmd(ctx):
    conn = db(); c = conn.cursor()
    c.execute("SELECT number, accepted_by, user_id FROM tickets WHERE channel_id = ?", (ctx.channel.id,))
    row = c.fetchone()
    if not row: conn.close(); return await ctx.send("❌ Это не тикет.")
    num, admin_id, uid = row
    if ctx.author.id != uid: conn.close(); return await ctx.send("❌ Только автор тикета.")
    if not admin_id: conn.close(); return await ctx.send("❌ В тикете не было админа.")
    conn.close()
    emb = discord.Embed(title="⭐ Оцените работу администратора", color=discord.Color.gold())
    await ctx.send(embed=emb, view=RatingView(admin_id, num))

@bot.command(name='ticketstats')
async def ticketstats(ctx):
    if not has_any_role(ctx.author, [ADMIN_ROLE_ID, PROJECT_ROLE_ID, S_MEMBER_ROLE_ID]):
        return await ctx.send("❌ Нет прав.")
    conn = db(); c = conn.cursor()
    c.execute("SELECT status, COUNT(*) FROM tickets GROUP BY status")
    rows = c.fetchall(); conn.close()
    e = discord.Embed(title="📊 Тикеты", color=discord.Color.blurple())
    for status, count in rows: e.add_field(name=status, value=count, inline=True)
    await ctx.send(embed=e)

@bot.command(name='checkticket')
@admin_check()
async def check_ticket(ctx):
    await ctx.send("# Доброго времени суток участник GoneX RP.\nВаш тикет рассматривается.\nВскоре получите ответ. Ожидайте! <3")

@bot.command(name='acceptticket')
@admin_check()
async def accept_ticket(ctx, member: discord.Member):
    await member.add_roles(ctx.guild.get_role(WHITELIST_ROLE_ID))
    await ctx.send('# Ваш тикет одобрен! Статус: "Одобрено".')

@bot.command(name='deacceptticket')
@admin_check()
async def deaccept_ticket(ctx):
    await ctx.send('# Ваш тикет проверен. Статус: "Отказ". Дождитесь сообщения администратора.')

@bot.command(name='tickethelp')
async def ticket_help(ctx):
    await ctx.send(TICKET_HELP_TEXT)

# ============================================================
# EVENT MASTER
# ============================================================
@bot.command(name='evmhearing')
@evm_check()
async def evm_hearing(ctx, *, text: str):
    ch = bot.get_channel(HEARING_CHANNEL_ID)
    if not ch: return await ctx.send("❌ Канал не найден.")
    emb = discord.Embed(title="📻 Слухи по рации 150gc-550gc", description=text, color=discord.Color.gold())
    if ctx.message.attachments: emb.set_image(url=ctx.message.attachments[0].url)
    await ch.send(embed=emb)
    try: await ctx.message.delete()
    except: pass

@bot.command(name='evmpoll')
@evm_check()
async def evm_poll(ctx, *, args: str):
    parts = [p.strip() for p in args.split("|")]
    if len(parts) < 3: return await ctx.send("❌ `!evmpoll Вопрос | Вар1 | Вар2`")
    question = parts[0]; options = parts[1:]
    if len(options) > 10: return await ctx.send("❌ Макс. 10.")
    emojis = ["1️⃣","2️⃣","3️⃣","4️⃣","5️⃣","6️⃣","7️⃣","8️⃣","9️⃣","🔟"]
    desc = "\n".join(f"{emojis[i]} {opt}" for i, opt in enumerate(options))
    e = discord.Embed(title=f"📊 {question}", description=desc, color=discord.Color.gold())
    msg = await ctx.send(embed=e)
    for i in range(len(options)): await msg.add_reaction(emojis[i])
    try: await ctx.message.delete()
    except: pass

# ============================================================
# S-MEMBER + WIPE
# ============================================================
@bot.command(name='smgive')
async def sm_give(ctx, member: discord.Member, amount: int, *, reason: str = "не указана"):
    if not has_any_role(ctx.author, [S_MEMBER_ROLE_ID, PROJECT_ROLE_ID]):
        return await ctx.send("❌ Нет прав.")
    if amount <= 0: return await ctx.send("Сумма > 0.")
    update_balance(member.id, amount)
    await ctx.send(f"✅ {ctx.author.mention} выдал **{amount}$** {member.mention}. {reason}")
    audit("smgive", ctx.author.id, member.id, f"{amount}$")

@bot.command(name='wipe')
async def wipe_cmd(ctx, confirm: str = ""):
    """Полный сброс экономики. Требует S-Member или Проект + 'confirm'."""
    if not has_any_role(ctx.author, [S_MEMBER_ROLE_ID, PROJECT_ROLE_ID]):
        return await ctx.send("❌ Только S-Member или Проект.")
    if confirm.lower() not in ("confirm", "yes", "да", "wipe"):
        emb = discord.Embed(
            title="⚠️ WIPE ЭКОНОМИКИ — ПОДТВЕРЖДЕНИЕ",
            description=(
                "Команда **необратимо** сбросит:\n"
                f"• Балансы всех пользователей → **{DEFAULT_BALANCE}$**\n"
                "• Казна всех фракций → **0$**\n"
                "• Все контракты → **удалятся**\n"
                "• Все события фракций → **удалятся**\n\n"
                "**Не затрагивается:**\n"
                "• Роли и доступы (Discord)\n"
                "• Записи фракций (только казна)\n"
                "• Варны, тикеты, оценки, смены, жалобы\n\n"
                "Для подтверждения: `!wipe confirm`"
            ),
            color=discord.Color.red()
        )
        return await ctx.send(embed=emb)
    try:
        conn = db(); c = conn.cursor()
        c.execute("UPDATE users SET balance = ?", (DEFAULT_BALANCE,))
        c.execute("UPDATE factions SET balance = 0")
        c.execute("DELETE FROM contracts")
        c.execute("DELETE FROM faction_events")
        c.execute("DELETE FROM faction_event_participants")
        conn.commit(); conn.close()
        await ctx.send(f"✅ **WIPE выполнен.** Все балансы → {DEFAULT_BALANCE}$, казны → 0$, контракты и события удалены.")
        await bot_log(f"WIPE: {ctx.author.mention} обнулил экономику")
        audit("wipe", ctx.author.id, details="economy wipe")
    except Exception as e:
        await ctx.send(f"❌ Ошибка wipe: {e}")
        print(f"[WIPE] {e}")

@bot.command(name='dmwhitelist')
@is_project_team()
async def dmwhitelist_cmd(ctx, *, text: str):
    role = ctx.guild.get_role(WHITELIST_ROLE_ID)
    if not role: return await ctx.send("❌ Роль Whitelist не найдена.")
    ok = 0; fail = 0
    for m in role.members:
        try: await m.send(text); ok += 1
        except: fail += 1
    await ctx.send(f"✅ Рассылка: {ok} доставлено, {fail} ошибок.")
    audit("dmwhitelist", ctx.author.id, details=f"{ok}/{fail}")

# ============================================================
# ПРОЕКТ
# ============================================================
@bot.command(name='ocurslist')
@is_project_team()
async def o_curslist(ctx):
    cs = [m.mention for m in ctx.guild.members if discord.utils.get(m.roles, id=CURATOR_SYS_ID)]
    await ctx.send("⚙️ **Кураторы системных:**\n" + ("\n".join(cs) if cs else "Нет"))

@bot.command(name='oadminlist')
@is_project_team()
async def o_adminlist(ctx):
    adm = [m.mention for m in ctx.guild.members if discord.utils.get(m.roles, id=ADMIN_ROLE_ID)]
    await ctx.send("🛡️ **Администраторы:**\n" + ("\n".join(adm) if adm else "Нет"))

@bot.command(name='curlist')
@is_project_team()
async def cur_list(ctx):
    sc = [m.mention for m in ctx.guild.members if discord.utils.get(m.roles, id=CURATOR_SYS_ID)]
    uc = [m.mention for m in ctx.guild.members if discord.utils.get(m.roles, id=CURATOR_USER_ID)]
    ac = [m.mention for m in ctx.guild.members if discord.utils.get(m.roles, id=CURATOR_ADMIN_ID)]
    e = discord.Embed(title="👥 Все кураторы", color=discord.Color.purple())
    e.add_field(name="⚙️ Системных", value="\n".join(sc) if sc else "Нет", inline=False)
    e.add_field(name="🎭 Польз.", value="\n".join(uc) if uc else "Нет", inline=False)
    e.add_field(name="🧑‍⚖️ Админов", value="\n".join(ac) if ac else "Нет", inline=False)
    await ctx.send(embed=e)

@bot.command(name='oaddcs')
@is_project_team()
async def o_add_cs(ctx, m: discord.Member):
    try: await m.add_roles(ctx.guild.get_role(CURATOR_SYS_ID)); await ctx.send(f"✅ {m.mention} — Куратор системных.")
    except Exception as e: await ctx.send(f"❌ {e}")

@bot.command(name='oremcs')
@is_project_team()
async def o_rem_cs(ctx, m: discord.Member):
    try: await m.remove_roles(ctx.guild.get_role(CURATOR_SYS_ID)); await ctx.send(f"❌ У {m.mention} забран доступ.")
    except Exception as e: await ctx.send(f"❌ {e}")

@bot.command(name='oaddcu')
@is_project_team()
async def o_add_cu(ctx, m: discord.Member):
    try: await m.add_roles(ctx.guild.get_role(CURATOR_USER_ID)); await ctx.send(f"✅ {m.mention} — Куратор пользовательских.")
    except Exception as e: await ctx.send(f"❌ {e}")

@bot.command(name='oremcu')
@is_project_team()
async def o_rem_cu(ctx, m: discord.Member):
    try: await m.remove_roles(ctx.guild.get_role(CURATOR_USER_ID)); await ctx.send(f"❌ У {m.mention} забран.")
    except Exception as e: await ctx.send(f"❌ {e}")

@bot.command(name='oaddca')
@is_project_team()
async def o_add_ca(ctx, m: discord.Member):
    try: await m.add_roles(ctx.guild.get_role(CURATOR_ADMIN_ID)); await ctx.send(f"✅ {m.mention} — Куратор админов.")
    except Exception as e: await ctx.send(f"❌ {e}")

@bot.command(name='oremca')
@is_project_team()
async def o_rem_ca(ctx, m: discord.Member):
    try: await m.remove_roles(ctx.guild.get_role(CURATOR_ADMIN_ID)); await ctx.send(f"❌ У {m.mention} забран.")
    except Exception as e: await ctx.send(f"❌ {e}")

@bot.command(name='oaddsm')
@is_project_team()
async def o_add_sm(ctx, m: discord.Member):
    try: await m.add_roles(ctx.guild.get_role(S_MEMBER_ROLE_ID)); await ctx.send(f"✅ {m.mention} — S-Member.")
    except Exception as e: await ctx.send(f"❌ {e}")

@bot.command(name='oremsm')
@is_project_team()
async def o_rem_sm(ctx, m: discord.Member):
    try: await m.remove_roles(ctx.guild.get_role(S_MEMBER_ROLE_ID)); await ctx.send(f"❌ У {m.mention} забран S-Member.")
    except Exception as e: await ctx.send(f"❌ {e}")

@bot.command(name='oevmgive')
@is_project_team()
async def o_evm_give(ctx, m: discord.Member):
    try: await m.add_roles(ctx.guild.get_role(EVENT_MASTER_ROLE_ID)); await ctx.send(f"✅ {m.mention} — Event Master.")
    except Exception as e: await ctx.send(f"❌ {e}")

@bot.command(name='oevmrem')
@is_project_team()
async def o_evm_rem(ctx, m: discord.Member):
    try: await m.remove_roles(ctx.guild.get_role(EVENT_MASTER_ROLE_ID)); await ctx.send(f"❌ У {m.mention} забран Event Master.")
    except Exception as e: await ctx.send(f"❌ {e}")

# ============================================================
# КУРАТОР СИСТЕМНЫХ
# ============================================================
@bot.command(name='csaddmoney_brc')
@curator_sys_check()
async def cs_add_money_brc(ctx, amount: int):
    update_faction_balance("Снежные Барсы", amount)
    await ctx.send(f"💸 Барсы +{amount}$. Текущий: {get_faction_balance('Снежные Барсы')}$")

@bot.command(name='csaddmoney_as')
@curator_sys_check()
async def cs_add_money_as(ctx, amount: int):
    update_faction_balance("Ас-Сайф", amount)
    await ctx.send(f"💸 Ас-Сайф +{amount}$. Текущий: {get_faction_balance('Ас-Сайф')}$")

@bot.command(name='csaddmoney_kang')
@curator_sys_check()
async def cs_add_money_kang(ctx, amount: int):
    update_faction_balance("KANG", amount)
    await ctx.send(f"💸 KANG +{amount}$. Текущий: {get_faction_balance('KANG')}$")

@bot.command(name='addcontract_brc')
@curator_sys_check()
async def add_contract_brc(ctx, title: str, reward: int):
    conn = db(); c = conn.cursor()
    c.execute("INSERT INTO contracts (title, reward) VALUES (?, ?)", (title, reward))
    cid = c.lastrowid; conn.commit(); conn.close()
    ch = bot.get_channel(CONTRACT_CHANNEL_ID)
    if not ch: return await ctx.send("❌ Канал не найден.")
    emb = discord.Embed(title=f"📄 Контракт #{cid}", description=f"**{title}**\nНаграда: **{reward}$**\nСтатус: 🟢 свободен", color=discord.Color.green())
    msg = await ch.send(embed=emb)
    conn = db(); c = conn.cursor()
    c.execute("UPDATE contracts SET message_id = ? WHERE id = ?", (msg.id, cid)); conn.commit(); conn.close()
    await ctx.send(f"✅ Контракт #{cid} создан.")
    audit("contract_create", ctx.author.id, details=f"#{cid} {title} {reward}$")

@bot.command(name='cscontractplus_brc')
@curator_sys_check()
async def cs_contractplus_brc(ctx, contract_id: int):
    conn = db(); c = conn.cursor()
    c.execute("SELECT title, reward, taken_by, completed FROM contracts WHERE id = ?", (contract_id,))
    row = c.fetchone()
    if not row:
        conn.close(); return await ctx.send("❌ Контракт не найден.")
    title, reward, taken_by, completed = row
    if completed: conn.close(); return await ctx.send("❌ Контракт уже завершён.")
    if not taken_by: conn.close(); return await ctx.send("❌ Контракт ещё никто не взял.")
    c.execute("UPDATE contracts SET completed = 1 WHERE id = ?", (contract_id,)); conn.commit(); conn.close()
    update_faction_balance("Снежные Барсы", reward)
    m = ctx.guild.get_member(taken_by)
    await ctx.send(f"✅ Контракт #{contract_id} «{title}» завершён. **{reward}$** зачислено в казну Барсов.")
    await bot_log(f"contractplus: #{contract_id} «{title}» +{reward}$ в казну Барсов (исполнитель {m.mention if m else taken_by})")
    audit("contract_complete", ctx.author.id, taken_by, f"#{contract_id} +{reward}$")

@bot.command(name='csleaders')
@curator_sys_check()
async def cs_leaders(ctx):
    l = [m.mention for m in ctx.guild.members if discord.utils.get(m.roles, id=LEADER_SYS_ID)]
    await ctx.send("👑 **Лидеры:**\n" + ("\n".join(l) if l else "Нет"))

@bot.command(name='csgiveleader_brc')
@curator_sys_check()
async def cs_gl_brc(ctx, m: discord.Member):
    try:
        await m.add_roles(ctx.guild.get_role(LEADER_SYS_ID), ctx.guild.get_role(ROLE_BRC))
        await ctx.send(f"👑 {m.mention} — Лидер Снежных Барсов.")
        audit("give_leader", ctx.author.id, m.id, "brc")
    except Exception as e: await ctx.send(f"❌ {e}")

@bot.command(name='csgiveleader_as')
@curator_sys_check()
async def cs_gl_as(ctx, m: discord.Member):
    try:
        await m.add_roles(ctx.guild.get_role(LEADER_SYS_ID), ctx.guild.get_role(ROLE_AS))
        await ctx.send(f"👑 {m.mention} — Лидер Ас-Сайф.")
        audit("give_leader", ctx.author.id, m.id, "as")
    except Exception as e: await ctx.send(f"❌ {e}")

@bot.command(name='csgiveleader_kang')
@curator_sys_check()
async def cs_gl_kang(ctx, m: discord.Member):
    try:
        await m.add_roles(ctx.guild.get_role(LEADER_SYS_ID), ctx.guild.get_role(ROLE_KANG))
        await ctx.send(f"👑 {m.mention} — Лидер KANG.")
        audit("give_leader", ctx.author.id, m.id, "kang")
    except Exception as e: await ctx.send(f"❌ {e}")

@bot.command(name='csgivedeputy_brc')
@curator_sys_check()
async def cs_gd_brc(ctx, m: discord.Member):
    try:
        await m.add_roles(ctx.guild.get_role(DEPUTY_SYS_ID), ctx.guild.get_role(ROLE_BRC))
        await ctx.send(f"🥈 {m.mention} — Зам Барсов.")
    except Exception as e: await ctx.send(f"❌ {e}")

@bot.command(name='csgivedeputy_as')
@curator_sys_check()
async def cs_gd_as(ctx, m: discord.Member):
    try:
        await m.add_roles(ctx.guild.get_role(DEPUTY_SYS_ID), ctx.guild.get_role(ROLE_AS))
        await ctx.send(f"🥈 {m.mention} — Зам Ас-Сайф.")
    except Exception as e: await ctx.send(f"❌ {e}")

@bot.command(name='csgivedeputy_kang')
@curator_sys_check()
async def cs_gd_kang(ctx, m: discord.Member):
    try:
        await m.add_roles(ctx.guild.get_role(DEPUTY_SYS_ID), ctx.guild.get_role(ROLE_KANG))
        await ctx.send(f"🥈 {m.mention} — Зам KANG.")
    except Exception as e: await ctx.send(f"❌ {e}")

@bot.command(name='csremoveleader')
@curator_sys_check()
async def cs_remove_leader(ctx, m: discord.Member):
    rr = [r for r in m.roles if r.id in [LEADER_SYS_ID, DEPUTY_SYS_ID, ROLE_BRC, ROLE_AS, ROLE_KANG]]
    if not rr: return await ctx.send(f"ℹ️ У {m.mention} нет лидерских ролей.")
    try:
        await m.remove_roles(*rr)
        await ctx.send(f"❌ У {m.mention} забраны лидерские доступы.")
    except Exception as e: await ctx.send(f"❌ {e}")

@bot.command(name='cswars')
@curator_sys_check()
async def cs_wars(ctx):
    conn = db(); c = conn.cursor()
    c.execute("SELECT leader1, leader2 FROM wars WHERE active = 1"); w = c.fetchall(); conn.close()
    if not w: return await ctx.send("⚔️ Войн нет.")
    lines = []
    for l1, l2 in w:
        m1 = ctx.guild.get_member(l1); m2 = ctx.guild.get_member(l2)
        lines.append(f"{m1.mention if m1 else l1} ⚔️ {m2.mention if m2 else l2}")
    await ctx.send("⚔️ **Войны:**\n" + "\n".join(lines))

@bot.command(name='cswar')
@curator_sys_check()
async def cs_war(ctx, l1: discord.Member, l2: discord.Member):
    conn = db(); c = conn.cursor()
    c.execute("INSERT INTO wars (leader1, leader2) VALUES (?, ?)", (l1.id, l2.id)); conn.commit(); conn.close()
    await ctx.send(f"⚔️ {l1.mention} ⚔️ {l2.mention} разрешена.")

@bot.command(name='csoffwar')
@curator_sys_check()
async def cs_offwar(ctx, l1: discord.Member, l2: discord.Member):
    conn = db(); c = conn.cursor()
    c.execute("UPDATE wars SET active = 0 WHERE leader1 = ? AND leader2 = ?", (l1.id, l2.id)); conn.commit(); conn.close()
    await ctx.send(f"🕊️ {l1.mention} ⚔️ {l2.mention} запрещена.")

@bot.command(name='factionstats')
async def factionstats(ctx):
    if not has_any_role(ctx.author, [CURATOR_SYS_ID, CURATOR_USER_ID, PROJECT_ROLE_ID, S_MEMBER_ROLE_ID]):
        return await ctx.send("❌ Нет прав.")
    e = discord.Embed(title="📊 Статистика фракций", color=discord.Color.dark_blue())
    ufname, _ = get_user_faction_info()
    for name, role_id, key in [
        ("🐆 Снежные Барсы", ROLE_BRC, "Снежные Барсы"),
        ("🗡️ Ас-Сайф", ROLE_AS, "Ас-Сайф"),
        ("🔥 KANG", ROLE_KANG, "KANG"),
        (f"🏴 {ufname}", USER_FACTION_ROLE_ID, "Пользовательская"),
    ]:
        members = [m for m in ctx.guild.members if discord.utils.get(m.roles, id=role_id)]
        leader = next((m for m in members if discord.utils.get(m.roles, id=LEADER_SYS_ID) or discord.utils.get(m.roles, id=LEADER_USER_ID)), None)
        e.add_field(name=name, value=f"Участников: {len(members)}\nКазна: {get_faction_balance(key)}$\nЛидер: {leader.mention if leader else 'нет'}", inline=False)
    await ctx.send(embed=e)

# ============================================================
# КУРАТОР ПОЛЬЗОВАТЕЛЬСКИХ
# ============================================================
@bot.command(name='cugiveleader')
@curator_user_check()
async def cu_gl(ctx, m: discord.Member):
    try:
        await m.add_roles(ctx.guild.get_role(LEADER_USER_ID), ctx.guild.get_role(USER_FACTION_ROLE_ID))
        await ctx.send(f"👑 {m.mention} — Лидер польз. фракции.")
    except Exception as e: await ctx.send(f"❌ {e}")

@bot.command(name='cugivezleader')
@curator_user_check()
async def cu_gzl(ctx, m: discord.Member):
    try:
        await m.add_roles(ctx.guild.get_role(DEPUTY_USER_ID), ctx.guild.get_role(USER_FACTION_ROLE_ID))
        await ctx.send(f"🥈 {m.mention} — Зам польз. фракции.")
    except Exception as e: await ctx.send(f"❌ {e}")

@bot.command(name='curemoveleader')
@curator_user_check()
async def cu_rem_all(ctx, m: discord.Member):
    """Снимает ВСЕ роли пользовательской фракции."""
    rr = [r for r in m.roles if r.id in [LEADER_USER_ID, DEPUTY_USER_ID, USER_FACTION_ROLE_ID]]
    if not rr:
        return await ctx.send(f"ℹ️ У {m.mention} нет ролей пользовательской фракции.")
    try:
        await m.remove_roles(*rr, reason=f"{ctx.author}: curemoveleader")
        await ctx.send(f"❌ У {m.mention} забраны все роли пользовательской фракции: {', '.join(r.name for r in rr)}")
        audit("curemoveleader", ctx.author.id, m.id, ",".join(str(r.id) for r in rr))
    except Exception as e:
        await ctx.send(f"❌ {e}")

@bot.command(name='curemoveleader-z')
@curator_user_check()
async def cu_rem(ctx, m: discord.Member):
    rr = [r for r in m.roles if r.id in [LEADER_USER_ID, DEPUTY_USER_ID, USER_FACTION_ROLE_ID]]
    if not rr: return await ctx.send(f"ℹ️ У {m.mention} нет ролей пользовательской фракции.")
    try:
        await m.remove_roles(*rr)
        await ctx.send(f"❌ У {m.mention} забраны роли.")
    except Exception as e: await ctx.send(f"❌ {e}")

@bot.command(name='cuwars')
@curator_user_check()
async def cu_wars(ctx):
    conn = db(); c = conn.cursor()
    c.execute("SELECT leader1, leader2, territory FROM wars WHERE active = 1"); w = c.fetchall(); conn.close()
    if not w: return await ctx.send("⚔️ Войн нет.")
    lines = []
    for l1, l2, t in w:
        m1 = ctx.guild.get_member(l1); m2 = ctx.guild.get_member(l2)
        lines.append(f"{m1.mention if m1 else l1} ⚔️ {m2.mention if m2 else l2} — {t or 'без территории'}")
    await ctx.send("⚔️ **Войны:**\n" + "\n".join(lines))

@bot.command(name='cuwar')
@curator_user_check()
async def cu_war(ctx, l1: discord.Member, l2: discord.Member, *, territory: str):
    conn = db(); c = conn.cursor()
    c.execute("INSERT INTO wars (leader1, leader2, territory) VALUES (?, ?, ?)", (l1.id, l2.id, territory)); conn.commit(); conn.close()
    await ctx.send(f"⚔️ {l1.mention} ⚔️ {l2.mention} за **{territory}**.")

@bot.command(name='cuoffwar')
@curator_user_check()
async def cu_offwar(ctx, l1: discord.Member, l2: discord.Member):
    conn = db(); c = conn.cursor()
    c.execute("UPDATE wars SET active = 0 WHERE leader1 = ? AND leader2 = ?", (l1.id, l2.id)); conn.commit(); conn.close()
    await ctx.send(f"🕊️ {l1.mention} ⚔️ {l2.mention} запрещена.")

# ============================================================
# КУРАТОР АДМИНОВ
# ============================================================
@bot.command(name='caaddadmin')
@curator_admin_check()
async def ca_add(ctx, m: discord.Member):
    try:
        await m.add_roles(ctx.guild.get_role(ADMIN_ROLE_ID))
        await ctx.send(f"✅ {m.mention} — Администратор.")
        audit("caaddadmin", ctx.author.id, m.id)
    except Exception as e: await ctx.send(f"❌ {e}")

@bot.command(name='caremadmin')
@curator_admin_check()
async def ca_rem(ctx, m: discord.Member):
    try:
        await m.remove_roles(ctx.guild.get_role(ADMIN_ROLE_ID))
        await ctx.send(f"❌ У {m.mention} забран доступ.")
        audit("caremadmin", ctx.author.id, m.id)
    except Exception as e: await ctx.send(f"❌ {e}")

@bot.command(name='cawarn')
@curator_admin_check()
async def ca_warn(ctx, member: discord.Member, *, reason: str):
    max_w = 5 if discord.utils.get(member.roles, id=VIP_ROLE_ID) else 3
    conn = db(); c = conn.cursor()
    c.execute("INSERT INTO warns (user_id, mod_id, reason, created_at) VALUES (?, ?, ?, ?)", (member.id, ctx.author.id, reason, datetime.utcnow().isoformat()))
    conn.commit()
    c.execute("SELECT COUNT(*) FROM warns WHERE user_id = ? AND active = 1", (member.id,))
    cnt = c.fetchone()[0]; conn.close()
    ch = bot.get_channel(WARN_LOG_CHANNEL_ID)
    if ch: await ch.send(f"Админ {ctx.author.mention} выдал варн админу {member.mention}\n\"{reason}\"\n{cnt}/{max_w}")
    if cnt >= max_w:
        try: await member.remove_roles(ctx.guild.get_role(ADMIN_ROLE_ID), reason=f"{max_w} варнов")
        except: pass
        await ctx.send(f"🚫 {member.mention} снят с админа ({cnt}/{max_w}).")
    else:
        await ctx.send(f"⚠️ {member.mention} — варн ({cnt}/{max_w}). {reason}")
    audit("cawarn", ctx.author.id, member.id, reason)

@bot.command(name='caremwarn')
@curator_admin_check()
async def ca_remwarn(ctx, member: discord.Member, *, reason: str = "не указана"):
    conn = db(); c = conn.cursor()
    c.execute("SELECT id FROM warns WHERE user_id = ? AND active = 1 ORDER BY id DESC LIMIT 1", (member.id,))
    row = c.fetchone()
    if not row: conn.close(); return await ctx.send(f"❌ У {member.mention} нет варнов.")
    c.execute("UPDATE warns SET active = 0 WHERE id = ?", (row[0],)); conn.commit(); conn.close()
    await ctx.send(f"✅ С {member.mention} снят варн. {reason}")

@bot.command(name='calistadmin')
@curator_admin_check()
async def ca_listadmin(ctx):
    a = [m.mention for m in ctx.guild.members if discord.utils.get(m.roles, id=ADMIN_ROLE_ID)]
    await ctx.send("🛡️ **Администраторы:**\n" + ("\n".join(a) if a else "Нет"))

@bot.command(name='admincheck')
@curator_admin_check()
async def admincheck_cmd(ctx, member: discord.Member = None):
    if not member: return await ctx.send("❌ Укажите админа: `!admincheck @user`")
    conn = db(); c = conn.cursor()
    c.execute("SELECT COUNT(*) FROM admin_ratings WHERE admin_id = ?", (member.id,)); ratings_cnt = c.fetchone()[0] or 0
    c.execute("SELECT AVG(rating) FROM admin_ratings WHERE admin_id = ?", (member.id,)); avg = c.fetchone()[0]
    c.execute("SELECT COUNT(*) FROM tickets WHERE accepted_by = ? AND status IN ('closed','accepted')", (member.id,)); tickets_closed = c.fetchone()[0] or 0
    c.execute("SELECT COUNT(*) FROM warns WHERE user_id = ? AND active = 1", (member.id,)); warns_active = c.fetchone()[0] or 0
    c.execute("SELECT started_at, ended_at FROM duty_log WHERE admin_id = ?", (member.id,)); duty_rows = c.fetchall()
    total_secs = 0
    for st, en in duty_rows:
        try:
            start = datetime.fromisoformat(st)
            end = datetime.fromisoformat(en) if en else datetime.utcnow()
            total_secs += (end - start).total_seconds()
        except: pass
    conn.close()
    e = discord.Embed(title=f"🧑‍⚖️ Досье: {member.display_name}", color=discord.Color.blurple())
    e.set_thumbnail(url=member.display_avatar.url)
    e.add_field(name="🎫 Тикетов закрыто", value=str(tickets_closed), inline=True)
    e.add_field(name="⚠️ Активных варнов", value=str(warns_active), inline=True)
    e.add_field(name="⭐ Оценок", value=f"{ratings_cnt} (ср. {round(avg, 1) if avg else '—'})", inline=True)
    e.add_field(name="⏱️ В сменах", value=f"{round(total_secs/3600, 1)} ч", inline=True)
    e.add_field(name="📅 В команде с", value=member.joined_at.strftime('%d.%m.%Y') if member.joined_at else "—", inline=True)
    await ctx.send(embed=e)

@bot.command(name='adminstats')
@curator_admin_check()
async def adminstats_cmd(ctx, member: discord.Member = None):
    if member: return await admincheck_cmd(ctx, member)
    conn = db(); c = conn.cursor()
    c.execute("SELECT admin_id, COUNT(*) as cnt, AVG(rating) as avg FROM admin_ratings GROUP BY admin_id ORDER BY cnt DESC LIMIT 10")
    rows = c.fetchall(); conn.close()
    if not rows: return await ctx.send("Пока нет оценок.")
    lines = []
    for i, (aid, cnt, avg) in enumerate(rows, 1):
        m = ctx.guild.get_member(aid)
        lines.append(f"`{i}.` {m.mention if m else aid} — **{cnt}** оценок, ср. ⭐ {round(avg,1)}")
    await ctx.send(embed=discord.Embed(title="🏆 Топ админов по оценкам", description="\n".join(lines), color=discord.Color.gold()))

@bot.command(name='admin_of_the_week')
@curator_admin_check()
async def admin_of_the_week_cmd(ctx):
    week_ago = (datetime.utcnow() - timedelta(days=7)).isoformat()
    conn = db(); c = conn.cursor()
    c.execute("SELECT accepted_by, COUNT(*) as cnt FROM tickets WHERE status IN ('closed','accepted') AND created_at > ? GROUP BY accepted_by ORDER BY cnt DESC LIMIT 1", (week_ago,))
    row = c.fetchone()
    if not row: conn.close(); return await ctx.send("Нет данных за неделю.")
    aid, cnt = row
    c.execute("SELECT AVG(rating), COUNT(*) FROM admin_ratings WHERE admin_id = ? AND created_at > ?", (aid, week_ago))
    r = c.fetchone(); conn.close()
    m = ctx.guild.get_member(aid)
    e = discord.Embed(title="🏆 Админ недели",
        description=f"{m.mention if m else aid}\nЗакрыто тикетов: **{cnt}**\nСредняя оценка: ⭐ **{round(r[0],1) if r[0] else '—'}** ({r[1]} оценок)",
        color=discord.Color.gold())
    await ctx.send(embed=e)
    ch = bot.get_channel(WEEKLY_TOP_CHANNEL_ID)
    if ch: await ch.send(embed=e)

@bot.command(name='report_admin')
async def report_admin_cmd(ctx, admin: discord.Member, *, reason: str):
    if not has_any_role(admin, [ADMIN_ROLE_ID, CURATOR_ADMIN_ID, PROJECT_ROLE_ID]):
        return await ctx.send("❌ Указанный пользователь не админ.")
    conn = db(); c = conn.cursor()
    c.execute("INSERT INTO admin_reports (reporter_id, admin_id, reason, created_at) VALUES (?, ?, ?, ?)",
              (ctx.author.id, admin.id, reason, datetime.utcnow().isoformat()))
    rid = c.lastrowid; conn.commit(); conn.close()
    ch = bot.get_channel(ADMIN_REPORT_CHANNEL_ID)
    if ch:
        e = discord.Embed(title=f"🚨 Жалоба на админа #{rid}", color=discord.Color.red())
        e.add_field(name="От", value=ctx.author.mention, inline=True)
        e.add_field(name="На", value=admin.mention, inline=True)
        e.add_field(name="Причина", value=reason, inline=False)
        await ch.send(embed=e)
    await ctx.send("✅ Жалоба отправлена кураторам.")
    audit("admin_report", ctx.author.id, admin.id, reason)

@bot.command(name='adminreports')
@curator_admin_check()
async def adminreports_cmd(ctx):
    conn = db(); c = conn.cursor()
    c.execute("SELECT id, reporter_id, admin_id, reason, status, created_at FROM admin_reports WHERE status = 'open' ORDER BY id DESC LIMIT 20")
    rows = c.fetchall(); conn.close()
    if not rows: return await ctx.send("✅ Открытых жалоб нет.")
    lines = []
    for rid, rep, adm, reason, st, cr in rows:
        m1 = ctx.guild.get_member(rep); m2 = ctx.guild.get_member(adm)
        lines.append(f"`#{rid}` {m1.mention if m1 else rep} → {m2.mention if m2 else adm}: {reason[:50]}")
    await ctx.send(embed=discord.Embed(title="🚨 Жалобы на админов", description="\n".join(lines), color=discord.Color.red()))

@bot.command(name='closereport')
@curator_admin_check()
async def closereport_cmd(ctx, report_id: int):
    conn = db(); c = conn.cursor()
    c.execute("UPDATE admin_reports SET status = 'closed' WHERE id = ?", (report_id,))
    conn.commit(); conn.close()
    await ctx.send(f"✅ Жалоба #{report_id} закрыта.")
    audit("report_close", ctx.author.id, details=str(report_id))

# ============================================================
# ФРАКЦИИ — УНИВЕРСАЛЬНЫЕ КОМАНДЫ (все 4 фракции)
# ============================================================
async def _faction_balance_cmd(ctx, key):
    if not in_faction(ctx.author, key):
        return await ctx.send("❌ Вы не в этой фракции.")
    await ctx.send(f"🏦 Казна «{faction_name(key)}»: **{get_faction_balance(faction_name(key))}$**")

async def _faction_pay_cmd(ctx, key, amount):
    if not in_faction(ctx.author, key): return await ctx.send("❌ Вы не в этой фракции.")
    if amount <= 0: return await ctx.send("Сумма > 0.")
    if get_balance(ctx.author.id) < amount: return await ctx.send("Мало денег.")
    update_balance(ctx.author.id, -amount); update_faction_balance(faction_name(key), amount)
    await ctx.send(f"✅ {amount}$ в казну «{faction_name(key)}».")

async def _faction_take_cmd(ctx, key, amount):
    if not in_faction(ctx.author, key): return await ctx.send("❌ Вы не в этой фракции.")
    if not (is_faction_leader(ctx.author, key) or is_faction_deputy(ctx.author, key)):
        return await ctx.send("❌ Только лидер/зам.")
    if amount <= 0: return await ctx.send("Сумма > 0.")
    if get_faction_balance(faction_name(key)) < amount: return await ctx.send("Мало в казне.")
    update_faction_balance(faction_name(key), -amount); update_balance(ctx.author.id, amount)
    await ctx.send(f"💸 Снято {amount}$.")

async def _faction_invite_cmd(ctx, key, m):
    if not in_faction(ctx.author, key): return await ctx.send("❌ Вы не в этой фракции.")
    if not (is_faction_leader(ctx.author, key) or is_faction_deputy(ctx.author, key)):
        return await ctx.send("❌ Только лидер/зам.")
    role_id = USER_FACTION_ROLE_ID if key == "user" else FACTIONS[key]["role"]
    try:
        await m.add_roles(ctx.guild.get_role(role_id))
        await ctx.send(f"✅ {m.mention} в «{faction_name(key)}».")
    except Exception as e: await ctx.send(f"❌ {e}")

async def _faction_kick_cmd(ctx, key, m):
    if not in_faction(ctx.author, key): return await ctx.send("❌ Вы не в этой фракции.")
    if not (is_faction_leader(ctx.author, key) or is_faction_deputy(ctx.author, key)):
        return await ctx.send("❌ Только лидер/зам.")
    role_id = USER_FACTION_ROLE_ID if key == "user" else FACTIONS[key]["role"]
    try:
        await m.remove_roles(ctx.guild.get_role(role_id))
        await ctx.send(f"❌ {m.mention} исключён из «{faction_name(key)}».")
    except Exception as e: await ctx.send(f"❌ {e}")

# --- BRC ---
@bot.command(name='balance_brc')
async def bal_brc(ctx): await _faction_balance_cmd(ctx, "brc")
@bot.command(name='pay_brc')
async def pay_brc(ctx, amount: int): await _faction_pay_cmd(ctx, "brc", amount)
@bot.command(name='take_brc')
async def take_brc(ctx, amount: int): await _faction_take_cmd(ctx, "brc", amount)
@bot.command(name='invite_brc')
async def inv_brc(ctx, m: discord.Member): await _faction_invite_cmd(ctx, "brc", m)
@bot.command(name='kick_brc')
async def kick_brc(ctx, m: discord.Member): await _faction_kick_cmd(ctx, "brc", m)

# --- AS ---
@bot.command(name='balance_as')
async def bal_as(ctx): await _faction_balance_cmd(ctx, "as")
@bot.command(name='pay_as')
async def pay_as(ctx, amount: int): await _faction_pay_cmd(ctx, "as", amount)
@bot.command(name='take_as')
async def take_as(ctx, amount: int): await _faction_take_cmd(ctx, "as", amount)
@bot.command(name='invite_as')
async def inv_as(ctx, m: discord.Member): await _faction_invite_cmd(ctx, "as", m)
@bot.command(name='kick_as')
async def kick_as(ctx, m: discord.Member): await _faction_kick_cmd(ctx, "as", m)

# --- KANG ---
@bot.command(name='balance_kang')
async def bal_kang(ctx): await _faction_balance_cmd(ctx, "kang")
@bot.command(name='pay_kang')
async def pay_kang(ctx, amount: int): await _faction_pay_cmd(ctx, "kang", amount)
@bot.command(name='take_kang')
async def take_kang(ctx, amount: int): await _faction_take_cmd(ctx, "kang", amount)
@bot.command(name='invite_kang')
async def inv_kang(ctx, m: discord.Member): await _faction_invite_cmd(ctx, "kang", m)
@bot.command(name='kick_kang')
async def kick_kang(ctx, m: discord.Member): await _faction_kick_cmd(ctx, "kang", m)

# --- USER FACTION ---
@bot.command(name='balance_user')
async def bal_user(ctx): await _faction_balance_cmd(ctx, "user")
@bot.command(name='pay_user')
async def pay_user(ctx, amount: int): await _faction_pay_cmd(ctx, "user", amount)
@bot.command(name='take_user')
async def take_user(ctx, amount: int): await _faction_take_cmd(ctx, "user", amount)
@bot.command(name='invite_user')
async def inv_user(ctx, m: discord.Member): await _faction_invite_cmd(ctx, "user", m)
@bot.command(name='kick_user')
async def kick_user(ctx, m: discord.Member): await _faction_kick_cmd(ctx, "user", m)

@bot.command(name='faction_info')
async def faction_info(ctx):
    name, desc = get_user_faction_info()
    await ctx.send(embed=discord.Embed(title=f"🏴 {name}", description=desc, color=discord.Color.dark_red()))

@bot.command(name='roster')
async def roster(ctx):
    if not has_any_role(ctx.author, [USER_FACTION_ROLE_ID]):
        return await ctx.send("❌ Только для пользовательской фракции.")
    role = ctx.guild.get_role(USER_FACTION_ROLE_ID)
    if not role: return await ctx.send("❌ Роль не найдена.")
    members = role.members
    lines = []
    for m in members:
        tag = "👑 Лидер" if discord.utils.get(m.roles, id=LEADER_USER_ID) else ("🥈 Зам" if discord.utils.get(m.roles, id=DEPUTY_USER_ID) else "•")
        lines.append(f"{tag} {m.mention}")
    await ctx.send(embed=discord.Embed(title="🏴 Состав", description="\n".join(lines) or "Пусто", color=discord.Color.dark_red()))

@bot.command(name='faction_setname')
async def faction_setname(ctx, *, name: str):
    if not has_any_role(ctx.author, [LEADER_USER_ID]):
        return await ctx.send("❌ Только лидер пользовательской фракции.")
    set_user_faction_info(name=name)
    await ctx.send(f"✅ Название фракции: **{name}**")

@bot.command(name='faction_setdesc')
async def faction_setdesc(ctx, *, desc: str):
    if not has_any_role(ctx.author, [LEADER_USER_ID]):
        return await ctx.send("❌ Только лидер пользовательской фракции.")
    set_user_faction_info(description=desc)
    await ctx.send("✅ Описание обновлено.")

@bot.command(name='faction_disband')
async def faction_disband_cmd(ctx):
    key = None
    for k in ["brc", "as", "kang"]:
        if is_faction_leader(ctx.author, k):
            key = k; break
    if not key and discord.utils.get(ctx.author.roles, id=LEADER_USER_ID):
        key = "user"
    if not key:
        return await ctx.send("❌ Только лидер фракции может её распустить.")

    name = faction_name(key)
    role_id = USER_FACTION_ROLE_ID if key == "user" else FACTIONS[key]["role"]
    role = ctx.guild.get_role(role_id)
    if not role: return await ctx.send("❌ Роль фракции не найдена.")
    removed = 0
    for m in list(role.members):
        try:
            await m.remove_roles(role, reason=f"Распуск фракции {name}")
            removed += 1
        except: pass
    # сброс казны
    try:
        update_faction_balance(name, -get_faction_balance(name))
    except: pass
    await ctx.send(f"🏴 Фракция «{name}» распущена. Снято ролей: {removed}. Казна обнулена.")
    await bot_log(f"DISBAND: {ctx.author.mention} распустил фракцию {name}")
    audit("faction_disband", ctx.author.id, details=name)

# ============================================================
# КОНТРАКТЫ И СОБЫТИЯ (для Барсов)
# ============================================================
@bot.command(name='contracts_brc')
async def contracts_brc(ctx):
    if discord.utils.get(ctx.author.roles, id=ROLE_BRC) is None: return
    conn = db(); c = conn.cursor()
    c.execute("SELECT id, title, reward, taken_by, completed FROM contracts")
    rows = c.fetchall(); conn.close()
    if not rows: return await ctx.send("📄 Контрактов нет.")
    lines = []
    for i, t, r, tb, done in rows:
        status = "🏁 завершён" if done else ("✅ взят" if tb else "🟢 свободен")
        lines.append(f"`#{i}` **{t}** — {r}$ — {status}")
    await ctx.send("📄 **Контракты:**\n" + "\n".join(lines))

@bot.command(name='acceptcontract_brc')
async def acc_brc(ctx, cid: int):
    if discord.utils.get(ctx.author.roles, id=ROLE_BRC) is None: return
    conn = db(); c = conn.cursor()
    c.execute("SELECT taken_by, completed FROM contracts WHERE id = ?", (cid,))
    row = c.fetchone()
    if not row: conn.close(); return await ctx.send("Не найден.")
    if row[1]: conn.close(); return await ctx.send("Завершён.")
    if row[0]: conn.close(); return await ctx.send("Уже взят.")
    c.execute("UPDATE contracts SET taken_by = ? WHERE id = ?", (ctx.author.id, cid)); conn.commit(); conn.close()
    await ctx.send(f"✅ {ctx.author.mention} взял контракт #{cid}.")

# ============================================================
# СОБЫТИЯ ФРАКЦИЙ — РАСШИРЕНО
# ============================================================
async def _event_list(ctx, key):
    if not in_faction(ctx.author, key):
        return await ctx.send("❌ Вы не в этой фракции.")
    fname = faction_name(key)
    conn = db(); c = conn.cursor()
    c.execute("SELECT id, name, created_at FROM faction_events WHERE faction = ? AND active = 1 ORDER BY id DESC", (fname,))
    rows = c.fetchall(); conn.close()
    if not rows: return await ctx.send("📅 Активных событий нет.")
    lines = [f"`#{i}` **{n}** — создано {cr[:10]}" for i, n, cr in rows]
    await ctx.send(embed=discord.Embed(
        title=f"📅 События «{fname}»",
        description="\n".join(lines),
        color=discord.Color.gold()
    ))

async def _event_create(ctx, key, name):
    if not in_faction(ctx.author, key):
        return await ctx.send("❌ Вы не в этой фракции.")
    if not (is_faction_leader(ctx.author, key) or is_faction_deputy(ctx.author, key)):
        return await ctx.send("❌ Только лидер/зам.")
    fname = faction_name(key)
    conn = db(); c = conn.cursor()
    c.execute("INSERT INTO faction_events (faction, creator_id, name, created_at) VALUES (?, ?, ?, ?)",
              (fname, ctx.author.id, name, datetime.utcnow().isoformat()))
    eid = c.lastrowid; conn.commit(); conn.close()

    # анонс в FACTION_NEWS_CHANNEL_ID
    emb = discord.Embed(
        title=f"📢 Новое событие: {fname}",
        description=f"**{name}**\n\nСоздал: {ctx.author.mention}\nID события: `#{eid}`\n\n"
                    f"Записаться: `!mpjoin {eid}`",
        color=discord.Color.gold()
    )
    await faction_news("", embed=emb)

    # отправляем в канал события (если он есть)
    conn = db(); c = conn.cursor()
    c.execute("SELECT id FROM faction_events WHERE id = ?", (eid,))
    conn.close()

    await ctx.send(f"✅ Событие #{eid} создано: **{name}**\nЗаписаться: `!mpjoin {eid}`")

async def _event_end(ctx, key):
    if not in_faction(ctx.author, key):
        return await ctx.send("❌ Вы не в этой фракции.")
    if not (is_faction_leader(ctx.author, key) or is_faction_deputy(ctx.author, key)):
        return await ctx.send("❌ Только лидер/зам.")
    fname = faction_name(key)
    conn = db(); c = conn.cursor()
    c.execute("UPDATE faction_events SET active = 0 WHERE faction = ? AND active = 1", (fname,))
    cnt = c.rowcount; conn.commit(); conn.close()
    await ctx.send(f"✅ Завершено событий: {cnt}")

    emb = discord.Embed(
        title=f"🏁 События завершены: {fname}",
        description=f"Завершено событий: **{cnt}**\nЗавершил: {ctx.author.mention}",
        color=discord.Color.dark_green()
    )
    await faction_news("", embed=emb)

# BRC events
@bot.command(name='mp_brc')
async def mp_brc(ctx): await _event_list(ctx, "brc")
@bot.command(name='mpcreate_brc')
async def mpc_brc(ctx, *, name: str): await _event_create(ctx, "brc", name)
@bot.command(name='mpend_brc')
async def mpend_brc(ctx): await _event_end(ctx, "brc")

# AS events
@bot.command(name='mp_as')
async def mp_as(ctx): await _event_list(ctx, "as")
@bot.command(name='mpcreate_as')
async def mpc_as(ctx, *, name: str): await _event_create(ctx, "as", name)
@bot.command(name='mpend_as')
async def mpend_as(ctx): await _event_end(ctx, "as")

# KANG events
@bot.command(name='mp_kang')
async def mp_kang(ctx): await _event_list(ctx, "kang")
@bot.command(name='mpcreate_kang')
async def mpc_kang(ctx, *, name: str): await _event_create(ctx, "kang", name)
@bot.command(name='mpend_kang')
async def mpend_kang(ctx): await _event_end(ctx, "kang")

# USER FACTION events
@bot.command(name='mp_user')
async def mp_user(ctx): await _event_list(ctx, "user")
@bot.command(name='faction_event_start')
async def faction_event_start_cmd(ctx, *, name: str):
    await _event_create(ctx, "user", name)
@bot.command(name='faction_event_end')
async def faction_event_end_cmd(ctx):
    await _event_end(ctx, "user")

# Универсальные join/list
@bot.command(name='mpjoin')
async def mpjoin_cmd(ctx, event_id: int):
    conn = db(); c = conn.cursor()
    c.execute("SELECT faction, name, active FROM faction_events WHERE id = ?", (event_id,))
    row = c.fetchone()
    if not row:
        conn.close(); return await ctx.send("❌ Событие не найдено.")
    fname, name, active = row
    if not active:
        conn.close(); return await ctx.send("❌ Событие уже завершено.")
    try:
        c.execute("INSERT INTO faction_event_participants (event_id, user_id, joined_at) VALUES (?, ?, ?)",
                  (event_id, ctx.author.id, datetime.utcnow().isoformat()))
        conn.commit()
        await ctx.send(f"✅ {ctx.author.mention} записался на событие **{name}** ({fname}).")
    except sqlite3.IntegrityError:
        await ctx.send("ℹ️ Вы уже записаны.")
    finally:
        conn.close()

@bot.command(name='mplist')
async def mplist_cmd(ctx, event_id: int):
    conn = db(); c = conn.cursor()
    c.execute("SELECT faction, name FROM faction_events WHERE id = ?", (event_id,))
    row = c.fetchone()
    if not row:
        conn.close(); return await ctx.send("❌ Событие не найдено.")
    fname, name = row
    c.execute("SELECT user_id, joined_at FROM faction_event_participants WHERE event_id = ?", (event_id,))
    parts = c.fetchall(); conn.close()
    if not parts:
        return await ctx.send(f"📅 Событие **{name}** ({fname}): участников пока нет.")
    lines = []
    for uid, ja in parts:
        m = ctx.guild.get_member(uid)
        lines.append(f"• {m.mention if m else uid} (с {ja[11:16]})")
    await ctx.send(embed=discord.Embed(
        title=f"📅 {name} — участники",
        description="\n".join(lines),
        color=discord.Color.gold()
    ))

# ============================================================
# ИНСТРУКЦИИ — ОТДЕЛЬНЫЕ ДЛЯ КАЖДОГО
# ============================================================
@bot.command(name='help_player')
async def help_player(ctx):
    e = discord.Embed(
        title="📖 Инструкция для ИГРОКА — GoneX RP",
        description=(
            "**Добро пожаловать на GoneX RP!**\n\n"
            "🎫 **Начало игры**\n"
            "1. Зайди в тикет-канал и нажми **📩 Открыть тикет**\n"
            "2. Заполни анкету по инструкции\n"
            "3. Дождись одобрения и получи роль **Whitelist**\n"
            "4. Вступи в одну из фракций (см. ниже)\n\n"
            "💰 **Экономика**\n"
            "`!balance` — твой баланс\n"
            "`!daily` — бонус +10$ раз в 24ч\n"
            "`!pay @user 100 Причина` — перевод\n"
            "`!rich` — топ-10 по балансу\n\n"
            "🏴 **Фракции**\n"
            "• Вступить можно через лидера или зама фракции\n"
            "• Каждая фракция имеет казну (`!balance_brc`, `_as`, `_kang`, `_user`)\n"
            "• Пополнять казну: `!pay_brc 100` (аналогично для других)\n"
            "• Участвовать в событиях: `!mp_brc` (или `_as`, `_kang`, `_user`)\n"
            "• Записаться: `!mpjoin <id>`, участники: `!mplist <id>`\n\n"
            "🎙️ **Личный войс**\n"
            f"Зайди в <#{VOICE_TRIGGER_ID}> — бот создаст твой войс, а кнопки внутри позволят:\n"
            "переименовать, выгнать, заблокировать, добавить описание\n\n"
            "⭐ **Оценка админов**\n"
            "После закрытия тикета тебе в ЛС придёт кнопка оценки\n"
            "или используй `!rate_ticket` в закрытом тикете\n\n"
            "❓ **Проблемы / вопросы**\n"
            "Открывай тикет — админ поможет\n\n"
            "📋 Полный список команд — `!panel`"
        ),
        color=discord.Color.blue()
    )
    await ctx.send(embed=e)

@bot.command(name='help_admin')
async def help_admin(ctx):
    if not has_any_role(ctx.author, [ADMIN_ROLE_ID, PROJECT_ROLE_ID, S_MEMBER_ROLE_ID, WHITELIST_ROLE_ID]):
        return await ctx.send("❌ Только для администрации.")
    e = discord.Embed(
        title="📖 Инструкция для АДМИНИСТРАТОРА — GoneX RP",
        description=(
            "**Твоя задача: тикеты, варны, mute, смены, помощь игрокам.**\n\n"
            "🎫 **Тикеты**\n"
            "`!ticketmanager` — панель тикетов (для админа)\n"
            "Кнопки в тикете: ✅ Взять · 🔒 Закрыть · 🔓 Открыть · 🗑️ Удалить\n"
            "📝 Заметка (внутренняя) · ↪️ Передать · 🚨 Эскалация\n"
            "`!ticketstats` — статистика\n"
            "`!ticketnotes` — заметки к текущему тикету\n"
            "`!closeticket` — закрыть командой\n"
            "`!deleteticket` — удалить (спец. роль)\n\n"
            "⚠️ **Варны**\n"
            "`!warn @user Причина` — выдать (3 = снятие ролей, 5 с VIP)\n"
            "`!remwarn @user Причина` — снять последний\n"
            "`!warns` — топ нарушителей\n"
            "`!history @user` — история игрока\n\n"
            "🔇 **Модерация**\n"
            "`!mute @user 10m Причина` — таймаут (s/m/h/d, до 28 дней)\n"
            "`!unmute @user` — снять\n"
            "`!clear 20` — очистить сообщения (1–100)\n\n"
            "👔 **Смены**\n"
            "`!duty start` — начать\n"
            "`!duty end` — закончить\n"
            "`!dutylist` — кто на смене\n\n"
            "📋 **Оценка работы**\n"
            "После закрытия тикета игрок получает запрос на оценку\n"
            "Куратор может проверить: `!admincheck @user`\n\n"
            "⚠️ **Правила**\n"
            "• Не снимай тикет без причины\n"
            "• Не выгорай — бери паузы\n"
            "• Все действия логируются в канал логов\n\n"
            "📋 Полный список — `!panel`"
        ),
        color=discord.Color.red()
    )
    await ctx.send(embed=e)

@bot.command(name='help_project')
async def help_project(ctx):
    if not has_any_role(ctx.author, [PROJECT_ROLE_ID, S_MEMBER_ROLE_ID, CURATOR_SYS_ID, CURATOR_USER_ID, CURATOR_ADMIN_ID]):
        return await ctx.send("❌ Только для кураторов и проекта.")
    e = discord.Embed(
        title="📖 Инструкция для ПРОЕКТА / S-MEMBER / КУРАТОРОВ",
        description=(
            "**Твоя задача: управление командой, доступы, экономика, фракции.**\n\n"
            "👑 **Проект / S-Member**\n"
            "`!ocurslist` — кураторы системных\n"
            "`!oadminlist` — администраторы\n"
            "`!curlist` — все кураторы\n"
            "`!oaddcs / !oremcs @user` — куратор системных\n"
            "`!oaddcu / !oremcu @user` — куратор пользовательских\n"
            "`!oaddca / !oremca @user` — куратор админов\n"
            "`!oaddsm / !oremsm @user` — S-Member\n"
            "`!oevmgive / !oevmrem @user` — Event Master\n"
            "`!dmwhitelist Текст` — рассылка Whitelist\n\n"
            "💎 **Экономика**\n"
            "`!smgive @user 500 Причина` — выдать деньги\n"
            "`!wipe confirm` — ⚠️ **ПОЛНЫЙ СБРОС ЭКОНОМИКИ**\n"
            "   → Балансы игроков = 100$\n"
            "   → Казны фракций = 0$\n"
            "   → Контракты и события удаляются\n"
            "   → **Роли, доступы, фракции, тикеты, варны — НЕ трогаются**\n\n"
            "⚙️ **Куратор системных**\n"
            "`!csaddmoney_brc/as/kang 1000` — казна\n"
            "`!csgiveleader_brc/as/kang @user` — лидер\n"
            "`!csgivedeputy_brc/as/kang @user` — зам\n"
            "`!csremoveleader @user` — снять лидера/зама\n"
            "`!cswars` / `!cswar` / `!csoffwar` — войны\n"
            "`!addcontract_brc Название 500` — контракт\n"
            "`!cscontractplus_brc 1` — завершить контракт\n"
            "`!factionstats` — статистика фракций\n\n"
            "🎭 **Куратор пользовательских**\n"
            "`!cugiveleader @user` — лидер\n"
            "`!cugivezleader @user` — зам\n"
            "`!curemoveleader @user` — снять ВСЕ роли фракции\n"
            "`!cuwars` / `!cuwar` / `!cuoffwar` — войны\n\n"
            "🧑‍⚖️ **Куратор админов**\n"
            "`!caaddadmin @user` — выдать админку\n"
            "`!caremadmin @user` — снять\n"
            "`!calistadmin` — список\n"
            "`!cawarn @user Причина` — варн админу\n"
            "`!caremwarn @user Причина` — снять\n"
            "`!admincheck @user` — досье\n"
            "`!adminstats` — топ по оценкам\n"
            "`!admin_of_the_week` — админ недели\n"
            "`!adminreports` / `!closereport <id>` — жалобы\n\n"
            "📋 Полный список — `!panel`"
        ),
        color=discord.Color.purple()
    )
    await ctx.send(embed=e)

# ============================================================
# ЗАПУСК
# ============================================================
if __name__ == "__main__":
    if not TOKEN:
        print("[FATAL] DISCORD_BOT_TOKEN не задан в переменных окружения!")
        raise SystemExit(1)
    bot.run(TOKEN)