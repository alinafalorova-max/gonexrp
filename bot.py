import discord
from discord.ext import commands
import sqlite3
import random
import os
import re
from pathlib import Path
from datetime import datetime, timedelta
import asyncio

# --- КОНФИГУРАЦИЯ ---
TOKEN = os.getenv('DISCORD_BOT_TOKEN')
DATA_DIR = Path(os.environ.get("DATA_DIR", "/app/data"))
DATA_DIR.mkdir(parents=True, exist_ok=True)
DB_PATH = DATA_DIR / "gonex.db"

PROJECT_ROLE_ID = 1278072174548353147
S_MEMBER_ROLE_ID = 1284968024075665439
CURATOR_SYS_ID = 1282623971447144489
CURATOR_USER_ID = 1488247323203997837
CURATOR_ADMIN_ID = 1281265642028400725
ADMIN_ROLE_ID = 1284959545570885662
WHITELIST_ROLE_ID = 1278361077947564052
EVENT_MASTER_ROLE_ID = 1280956031999938582
VIP_ROLE_ID = 1336280746494656553

ROLE_BRC = 1446875450428100618
ROLE_AS = 1487683459064397865
ROLE_KANG = 1279202397847294075

LEADER_SYS_ID = 1279754694507364362
DEPUTY_SYS_ID = 1443547131980943390
LEADER_USER_ID = 1444545796434296872
DEPUTY_USER_ID = 1577301026455691304
USER_FACTION_ROLE_ID = 1444545729656787075

WARN_LOG_CHANNEL_ID = 1281290944385126433
CONTRACT_CHANNEL_ID = 1577307162315726928
TICKET_FREE_CATEGORY_ID = 1284952913973739520
TICKET_ACCEPTED_CATEGORY_ID = 1577610738007150612
TICKET_CLOSED_CATEGORY_ID = 1446587460510285926
HEARING_CHANNEL_ID = 1445796989748121600
BOT_LOG_CHANNEL_ID = 1577611945622904913

VOICE_TRIGGER_ID = 1279890756701655112
VOICE_CATEGORY_ID = 1278790272461049866
TICKET_DELETE_ROLE_ID = 1284968166979539015

# NEW: каналы для ротации/топа/новостей
WEEKLY_TOP_CHANNEL_ID = 1278070369219121174
FACTION_NEWS_CHANNEL_ID = 1443547890185277541

# NEW: канал для жалоб на админов (если не задан, будет использован BOT_LOG)
ADMIN_REPORT_CHANNEL_ID = BOT_LOG_CHANNEL_ID

# NEW: роль для "отстранённых" админов (shadowmute)
SHADOW_ROLE_ID = None  # если хочешь реальную роль — впиши ID

# --- БОТ ---
intents = discord.Intents.default()
intents.message_content = True
intents.members = True
bot = commands.Bot(command_prefix='!', intents=intents, help_command=None)

temp_voices = {}

# --- БД ---
def init_db():
    conn = sqlite3.connect(DB_PATH); c = conn.cursor()
    c.execute('''CREATE TABLE IF NOT EXISTS users (user_id INTEGER PRIMARY KEY, balance INTEGER DEFAULT 100, last_daily TEXT DEFAULT NULL, weekly_msgs INTEGER DEFAULT 0, weekly_reset TEXT DEFAULT NULL)''')
    c.execute('''CREATE TABLE IF NOT EXISTS factions (name TEXT PRIMARY KEY, balance INTEGER DEFAULT 0)''')
    c.execute('''CREATE TABLE IF NOT EXISTS warns (id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, mod_id INTEGER, reason TEXT, active BOOLEAN DEFAULT 1, created_at TEXT DEFAULT NULL)''')
    c.execute('''CREATE TABLE IF NOT EXISTS contracts (id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT, reward INTEGER, taken_by INTEGER DEFAULT NULL, message_id INTEGER DEFAULT NULL, completed BOOLEAN DEFAULT 0)''')
    c.execute('''CREATE TABLE IF NOT EXISTS wars (id INTEGER PRIMARY KEY AUTOINCREMENT, leader1 INTEGER, leader2 INTEGER, territory TEXT DEFAULT NULL, active BOOLEAN DEFAULT 1)''')
    c.execute('''CREATE TABLE IF NOT EXISTS ticket_counter (id INTEGER PRIMARY KEY, last_number INTEGER DEFAULT 0)''')
    c.execute('''CREATE TABLE IF NOT EXISTS tickets (channel_id INTEGER PRIMARY KEY, user_id INTEGER, number INTEGER, status TEXT, accepted_by INTEGER DEFAULT NULL, created_at TEXT DEFAULT NULL, escalated_to INTEGER DEFAULT NULL)''')
    c.execute('''CREATE TABLE IF NOT EXISTS user_faction_info (id INTEGER PRIMARY KEY, name TEXT DEFAULT 'Пользовательская фракция', description TEXT DEFAULT 'Описание не задано.')''')

    # NEW: заметки к тикетам
    c.execute('''CREATE TABLE IF NOT EXISTS ticket_notes (id INTEGER PRIMARY KEY AUTOINCREMENT, channel_id INTEGER, author_id INTEGER, note TEXT, created_at TEXT)''')
    # NEW: оценки админов
    c.execute('''CREATE TABLE IF NOT EXISTS admin_ratings (id INTEGER PRIMARY KEY AUTOINCREMENT, admin_id INTEGER, user_id INTEGER, ticket_id INTEGER, rating INTEGER, comment TEXT, created_at TEXT)''')
    # NEW: смены (duty)
    c.execute('''CREATE TABLE IF NOT EXISTS duty_log (id INTEGER PRIMARY KEY AUTOINCREMENT, admin_id INTEGER, started_at TEXT, ended_at TEXT)''')
    # NEW: жалобы на админов
    c.execute('''CREATE TABLE IF NOT EXISTS admin_reports (id INTEGER PRIMARY KEY AUTOINCREMENT, reporter_id INTEGER, admin_id INTEGER, reason TEXT, status TEXT DEFAULT 'open', created_at TEXT)''')
    # NEW: статистика активности админов по неделям
    c.execute('''CREATE TABLE IF NOT EXISTS admin_activity (id INTEGER PRIMARY KEY AUTOINCREMENT, admin_id INTEGER, week_start TEXT, tickets_closed INTEGER DEFAULT 0, warns_received INTEGER DEFAULT 0)''')
    # NEW: события фракций (мероприятия) с возможностью завершения
    c.execute('''CREATE TABLE IF NOT EXISTS faction_events (id INTEGER PRIMARY KEY AUTOINCREMENT, faction TEXT, creator_id INTEGER, name TEXT, active BOOLEAN DEFAULT 1, created_at TEXT)''')
    # NEW: лог всех действий
    c.execute('''CREATE TABLE IF NOT EXISTS audit_log (id INTEGER PRIMARY KEY AUTOINCREMENT, type TEXT, actor_id INTEGER, target_id INTEGER, details TEXT, created_at TEXT)''')

    # --- МИГРАЦИИ ---
    c.execute("PRAGMA table_info(tickets)")
    cols = {row[1] for row in c.fetchall()}
    for col, sql in [
        ("created_at", "ALTER TABLE tickets ADD COLUMN created_at TEXT DEFAULT NULL"),
        ("accepted_by", "ALTER TABLE tickets ADD COLUMN accepted_by INTEGER DEFAULT NULL"),
        ("status", "ALTER TABLE tickets ADD COLUMN status TEXT DEFAULT 'open'"),
        ("number", "ALTER TABLE tickets ADD COLUMN number INTEGER DEFAULT 0"),
        ("user_id", "ALTER TABLE tickets ADD COLUMN user_id INTEGER DEFAULT 0"),
        ("escalated_to", "ALTER TABLE tickets ADD COLUMN escalated_to INTEGER DEFAULT NULL"),
    ]:
        if col not in cols:
            try: c.execute(sql)
            except Exception as e: print(f"[MIGRATE] tickets.{col}: {e}")

    c.execute("PRAGMA table_info(contracts)")
    cols = {row[1] for row in c.fetchall()}
    if "completed" not in cols:
        try: c.execute("ALTER TABLE contracts ADD COLUMN completed BOOLEAN DEFAULT 0")
        except Exception as e: print(f"[MIGRATE] contracts.completed: {e}")

    c.execute("PRAGMA table_info(users)")
    cols = {row[1] for row in c.fetchall()}
    for col, sql in [
        ("last_daily", "ALTER TABLE users ADD COLUMN last_daily TEXT DEFAULT NULL"),
        ("weekly_msgs", "ALTER TABLE users ADD COLUMN weekly_msgs INTEGER DEFAULT 0"),
        ("weekly_reset", "ALTER TABLE users ADD COLUMN weekly_reset TEXT DEFAULT NULL"),
    ]:
        if col not in cols:
            try: c.execute(sql)
            except Exception as e: print(f"[MIGRATE] users.{col}: {e}")

    c.execute("PRAGMA table_info(warns)")
    cols = {row[1] for row in c.fetchall()}
    if "created_at" not in cols:
        try: c.execute("ALTER TABLE warns ADD COLUMN created_at TEXT DEFAULT NULL")
        except Exception as e: print(f"[MIGRATE] warns.created_at: {e}")

    c.execute("PRAGMA table_info(user_faction_info)")
    cols = {row[1] for row in c.fetchall()}
    if "name" not in cols:
        try: c.execute("ALTER TABLE user_faction_info ADD COLUMN name TEXT DEFAULT 'Пользовательская фракция'")
        except Exception as e: print(f"[MIGRATE] user_faction_info.name: {e}")
    if "description" not in cols:
        try: c.execute("ALTER TABLE user_faction_info ADD COLUMN description TEXT DEFAULT 'Описание не задано.'")
        except Exception as e: print(f"[MIGRATE] user_faction_info.description: {e}")

    conn.commit(); conn.close()
    print("[DB] Инициализация + миграции OK")

def db(): return sqlite3.connect(DB_PATH)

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
    c.execute("INSERT OR IGNORE INTO users (user_id, balance) VALUES (?, 100)", (u,))
    c.execute("SELECT balance FROM users WHERE user_id = ?", (u,))
    r = c.fetchone()[0]; conn.commit(); conn.close(); return r

def update_balance(u, a):
    conn = db(); c = conn.cursor()
    c.execute("INSERT OR IGNORE INTO users (user_id, balance) VALUES (?, 100)", (u,))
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

# --- ЛОГИ ---
async def bot_log(text):
    ch = bot.get_channel(BOT_LOG_CHANNEL_ID)
    if ch:
        try: await ch.send(f"📋 {text}")
        except: pass

# --- ПРОВЕРКИ ---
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

# --- ОБРАБОТЧИК ОШИБОК ---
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
    print(f"[ERROR] {ctx.command}: {error}")
    import traceback; traceback.print_exc()

# --- ФОНОВЫЕ ЗАДАЧИ ---
# NEW: еженедельный топ игрока + авто-ротация админов
async def weekly_top_loop():
    await bot.wait_until_ready()
    while not bot.is_closed():
        try:
            now = datetime.utcnow()
            # Понедельник 10:00 UTC ~ 13:00 МСК
            days_ahead = (7 - now.weekday() + 0) % 7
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
                        emb = discord.Embed(
                            title="🏆 Игрок недели",
                            description=f"**{m.display_name}** написал **{cnt}** сообщений за неделю!\nНаграда: **+50$**",
                            color=discord.Color.gold())
                        await ch.send(embed=emb)
                        await bot_log(f"weekly_top: {m.mention} выиграл ({cnt} сообщений, +50$)")
                c.execute("UPDATE users SET weekly_msgs = 0")
                conn.commit(); conn.close()
        except Exception as e:
            print(f"[WEEKLY] {e}")
            await asyncio.sleep(3600)
        await asyncio.sleep(3600)

# NEW: авто-чистка/ротация админов раз в неделю
async def admin_rotation_loop():
    await bot.wait_until_ready()
    while not bot.is_closed():
        try:
            now = datetime.utcnow()
            days_ahead = (7 - now.weekday()) % 7
            target = (now + timedelta(days=days_ahead)).replace(hour=10, minute=0, second=0, microsecond=0)
            if target <= now: target += timedelta(days=7)
            await asyncio.sleep((target - now).total_seconds())

            conn = db(); c = conn.cursor()
            week_start = (now - timedelta(days=7)).strftime("%Y-%m-%d")
            c.execute("SELECT user_id, weekly_msgs FROM users ORDER BY weekly_msgs DESC LIMIT 1")
            conn.commit(); conn.close()

            # уведомление кураторам о неактивных админах
            log_ch = bot.get_channel(BOT_LOG_CHANNEL_ID)
            if log_ch:
                conn = db(); c = conn.cursor()
                c.execute("SELECT admin_id, SUM(tickets_closed) FROM admin_activity WHERE week_start = ? GROUP BY admin_id", (week_start,))
                rows = c.fetchall()
                if rows:
                    lines = []
                    for aid, tc in rows:
                        m = log_ch.guild.get_member(aid)
                        if m and tc == 0:
                            lines.append(f"⚠️ {m.mention} — 0 тикетов за неделю")
                    if lines:
                        await log_ch.send("🧹 **Авто-ротация:**\n" + "\n".join(lines))

                # 3+ варна за месяц → снять роль
                month_ago = (now - timedelta(days=30)).isoformat()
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

# NEW: сброс weekly_msgs по понедельникам уже внутри weekly_top_loop

@bot.event
async def on_ready():
    print(f'[READY] {bot.user} запускается...')
    try:
        init_db(); bj_init_db()
    except Exception as e:
        print(f'[READY] БД ошибка: {e}')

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

    # NEW: запуск фоновых задач
    if not hasattr(bot, "_weekly_task"):
        bot._weekly_task = bot.loop.create_task(weekly_top_loop())
        bot._rotation_task = bot.loop.create_task(admin_rotation_loop())

    try:
        await bot.change_presence(activity=discord.Game(name="!panel - Все команды | Администратор"))
    except: pass
    print(f'[READY] Бот {bot.user} запущен!')

@bot.event
async def on_message(message):
    if message.author.bot: return
    # NEW: счётчик сообщений для топа недели
    try:
        conn = db(); c = conn.cursor()
        c.execute("INSERT OR IGNORE INTO users (user_id, balance) VALUES (?, 100)", (message.author.id,))
        c.execute("UPDATE users SET weekly_msgs = COALESCE(weekly_msgs, 0) + 1 WHERE user_id = ?", (message.author.id,))
        conn.commit(); conn.close()
    except: pass
    await bot.process_commands(message)

@bot.event
async def on_member_join(member):
    try:
        await member.send("Приветствую! Ты попал(а) на сервер GoneX, сервер является RP. Мы ждём твою квенту, потребуется помощь? Обратись в тикет! Мы ради вам! https://discord.gg/DtRAQ24Gs2")
    except: pass
    await bot_log(f"Новый участник: {member.mention} ({member.id})")
    audit("member_join", member.id)

async def restore_temp_voices():
    cat = bot.get_channel(VOICE_CATEGORY_ID)
    if not isinstance(cat, discord.CategoryChannel):
        print(f'[VOICE] категория {VOICE_CATEGORY_ID} не найдена')
        return
    for vc in cat.voice_channels:
        owner = None
        for target, ow in vc.overwrites.items():
            if isinstance(target, discord.Member) and ow.manage_channels:
                owner = target; break
        if not owner: continue
        temp_voices[vc.id] = owner.id
        # NEW: удаляем старые панели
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

# --- ВОЙС-ПАНЕЛЬ ---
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
        except Exception as ex: await interaction.response.send_message(f"❌ {ex}", ephemeral=True)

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
        except Exception as ex: await interaction.response.send_message(f"❌ {ex}", ephemeral=True)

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
        except Exception as ex: await interaction.response.send_message(f"❌ {ex}", ephemeral=True)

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
        except Exception as ex: await interaction.response.send_message(f"❌ {ex}", ephemeral=True)

class VoiceBanView(discord.ui.View):
    def __init__(self, vc):
        super().__init__(timeout=60); self.add_item(VoiceBanSelect(vc))

class VoiceControlView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    async def _check(self, interaction):
        vc = interaction.channel
        if not isinstance(vc, discord.VoiceChannel):
            await interaction.response.send_message("❌ Только в голосовом канале.", ephemeral=True)
            return None
        owner_id = temp_voices.get(vc.id)
        if not owner_id:
            await interaction.response.send_message("❌ Этот войс не управляется ботом.", ephemeral=True)
            return None
        if interaction.user.id != owner_id and not has_any_role(interaction.user, [PROJECT_ROLE_ID, S_MEMBER_ROLE_ID]):
            await interaction.response.send_message("❌ Только владелец.", ephemeral=True)
            return None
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

# --- НОВОЕ: модалка заметки ---
class TicketNoteModal(discord.ui.Modal, title="Внутренняя заметка"):
    def __init__(self, channel_id):
        super().__init__()
        self.channel_id = channel_id
        self.note_input = discord.ui.TextInput(label="Заметка (юзер не увидит)", style=discord.TextStyle.paragraph, max_length=1000)
        self.add_item(self.note_input)
    async def on_submit(self, interaction):
        conn = db(); c = conn.cursor()
        c.execute("INSERT INTO ticket_notes (channel_id, author_id, note, created_at) VALUES (?, ?, ?, ?)",
                  (self.channel_id, interaction.user.id, self.note_input.value, datetime.utcnow().isoformat()))
        conn.commit(); conn.close()
        audit("ticket_note", interaction.user.id, self.channel_id, self.note_input.value[:100])
        await interaction.response.send_message("📝 Заметка сохранена (только для админов).", ephemeral=True)

# --- НОВОЕ: передача тикета ---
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

# --- НОВОЕ: модалка оценки ---
class RatingView(discord.ui.View):
    def __init__(self, admin_id, ticket_id):
        super().__init__(timeout=3600)
        self.admin_id = admin_id
        self.ticket_id = ticket_id

    async def _save(self, interaction, rating):
        conn = db(); c = conn.cursor()
        c.execute("INSERT INTO admin_ratings (admin_id, user_id, ticket_id, rating, comment, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                  (self.admin_id, interaction.user.id, self.ticket_id, rating, None, datetime.utcnow().isoformat()))
        conn.commit(); conn.close()
        await interaction.response.send_message(f"⭐ Спасибо! Оценка {rating}/5 сохранена.", ephemeral=True)
        self.stop()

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

# --- ПАНЕЛЬ ---
class PanelSelect(discord.ui.Select):
    def __init__(self, author):
        self.author = author
        options = [discord.SelectOption(label="👤 Пользователь", value="user", description="Экономика, инфо, игры, войс")]
        if has_any_role(author, [WHITELIST_ROLE_ID, ADMIN_ROLE_ID, PROJECT_ROLE_ID, S_MEMBER_ROLE_ID]):
            options.append(discord.SelectOption(label="🛡️ Администратор", value="admin", description="Варны, mute, тикеты, смены"))
        if has_any_role(author, [PROJECT_ROLE_ID, S_MEMBER_ROLE_ID]):
            options.append(discord.SelectOption(label="👑 Проект / S-Member", value="project", description="Управление доступами"))
        if has_any_role(author, [S_MEMBER_ROLE_ID, PROJECT_ROLE_ID]):
            options.append(discord.SelectOption(label="💎 S-Member", value="smember", description="smgive"))
        if has_any_role(author, [EVENT_MASTER_ROLE_ID, PROJECT_ROLE_ID]):
            options.append(discord.SelectOption(label="🎉 Event Master", value="evm", description="evmhearing, evmpoll"))
        if has_any_role(author, [CURATOR_SYS_ID, PROJECT_ROLE_ID, S_MEMBER_ROLE_ID]):
            options.append(discord.SelectOption(label="⚙️ Куратор системных", value="cs", description="Казна, лидеры, контракты"))
        if has_any_role(author, [CURATOR_USER_ID, PROJECT_ROLE_ID, S_MEMBER_ROLE_ID]):
            options.append(discord.SelectOption(label="🎭 Куратор пользовательских", value="cu", description="Лидеры, замы, войны"))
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

    async def callback(self, interaction: discord.Interaction):
        if interaction.user.id != self.author.id:
            return await interaction.response.send_message("Это меню не для вас.", ephemeral=True)
        v = self.values[0]
        texts = {
            "user": (
                "👤 **Пользователь**\n\n"
                "**💰 Экономика:**\n"
                "`!balance` — показать баланс\n"
                "`!pay @user 100 Причина` — перевести деньги\n"
                "`!daily` — бонус +10$ раз в 24ч\n"
                "`!rich` — топ-10 по балансу\n\n"
                "**ℹ️ Инфо:**\n"
                "`!profile [@user]` — карточка игрока\n"
                "`!serverinfo` — инфо о сервере\n"
                "`!ping` — пинг бота\n\n"
                "**🎮 Игры:**\n"
                "`!blackjack 50` — блэкджек (1–100$)\n"
                "`!saper` — сапёр 5×5\n\n"
                "**🎫 Тикеты:**\n"
                "`!tickethelp` — инструкция по квенте\n"
                "`!rate_ticket` — оценить админа (в закрытом тикете)\n\n"
                f"**🎙️ Войс:**\nЗайди в <#{VOICE_TRIGGER_ID}> — бот создаст личный войс."
            ),
            "admin": (
                "🛡️ **Администратор**\n\n"
                "**⚠️ Варны:**\n"
                "`!warn @user Причина` — выдать варн\n"
                "`!remwarn @user Причина` — снять последний\n"
                "`!warns` — топ-10 нарушителей\n"
                "`!history @user` — история варнов\n\n"
                "**🔇 Модерация:**\n"
                "`!mute @user 10m Причина` — таймаут\n"
                "`!unmute @user` — снять таймаут\n"
                "`!clear 20` — очистить 1–100 сообщений\n\n"
                "**👔 Смена:**\n"
                "`!duty start` — начать смену\n"
                "`!duty end` — закончить смену\n"
                "`!dutylist` — кто на смене\n\n"
                "**🎫 Тикеты:**\n"
                "`!ticketmanager` — панель тикетов\n"
                "`!ticketstats` — статистика\n"
                "`!closeticket` — закрыть текущий\n"
                "`!deleteticket` — удалить (спец. роль)\n"
                "`!checkticket` / `!acceptticket @user` / `!deacceptticket`\n\n"
                "**Кнопки в тикете:** ✅ Взять · 🔒 Закрыть · 🔓 Открыть · 🗑️ Удалить · 📝 Заметка · ↪️ Передать · 🚨 Эскалация"
            ),
            "project": (
                "👑 **Проект / S-Member**\n\n"
                "**📋 Списки:** `!ocurslist` · `!oadminlist` · `!curlist`\n\n"
                "**⚙️ Доступы:**\n"
                "`!oaddcs/!oremcs @user` — куратор системных\n"
                "`!oaddcu/!oremcu @user` — куратор пользовательских\n"
                "`!oaddca/!oremca @user` — куратор админов\n"
                "`!oaddsm/!oremsm @user` — S-Member\n"
                "`!oevmgive/!oevmrem @user` — Event Master\n\n"
                "**📨 Рассылка:** `!dmwhitelist`"
            ),
            "smember": "💎 **S-Member**\n\n`!smgive @user 500 Причина` — выдать деньги\n\nВсе команды `!o…` доступны",
            "evm": "🎉 **Event Master**\n\n`!evmhearing Текст` — слухи по рации (можно фото)\n`!evmpoll Вопрос | Вар1 | Вар2` — опрос",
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
                "`!cscontractplus_brc 1` — завершить + выплата в казну фракции\n\n"
                "**⚔️ Войны:**\n"
                "`!cswars` · `!cswar @l1 @l2` · `!csoffwar @l1 @l2`\n\n"
                "**📊 Стата:** `!factionstats`"
            ),
            "cu": (
                "🎭 **Куратор польз.**\n\n"
                "`!cugiveleader @user` — выдать лидера\n"
                "`!cugivezleader @user` — выдать зама\n"
                "`!curemoveleader-z @user` — снять роли\n\n"
                "`!cuwars` · `!cuwar @l1 @l2 Территория` · `!cuoffwar @l1 @l2`\n\n"
                "`!factionstats`"
            ),
            "ca": (
                "🧑‍⚖️ **Куратор админов**\n\n"
                "`!caaddadmin @user` — выдать админку\n"
                "`!caremadmin @user` — снять админку\n"
                "`!calistadmin` — список админов\n"
                "`!cawarn @user Причина` — варн админу\n"
                "`!caremwarn @user Причина` — снять варн\n\n"
                "**📊 Статистика:**\n"
                "`!adminstats @user` — полный досье админа\n"
                "`!adminstats` — топ админов\n"
                "`!admin_of_the_week` — админ недели\n"
                "`!adminreports` — жалобы на админов"
            ),
            "brc": (
                "🐆 **Снежные Барсы**\n\n"
                "**💼 Всем:**\n"
                "`!balance_brc` · `!pay_brc 100` · `!contracts_brc` · `!acceptcontract_brc 1` · `!mp_brc`\n\n"
                "**👑 Лидер/зам:**\n"
                "`!take_brc 100` · `!invite_brc @user` · `!kick_brc @user`\n"
                "`!mpcreate_brc Текст` — создать событие\n"
                "`!mpend_brc` — завершить событие\n"
                "`!faction_disband` — распустить фракцию (только лидер)"
            ),
            "as": (
                "🗡️ **Ас-Сайф**\n\n`!balance_as` · `!pay_as 100` · `!mp_as`\n\n"
                "**Лидер/зам:** `!take_as 100` · `!invite_as @user` · `!kick_as @user` · `!mpcreate_as Текст` · `!mpend_as` · `!faction_disband`"
            ),
            "kang": (
                "🔥 **KANG**\n\n`!balance_kang` · `!pay_kang 100` · `!mp_kang`\n\n"
                "**Лидер/зам:** `!take_kang 100` · `!invite_kang @user` · `!kick_kang @user` · `!mpcreate_kang Текст` · `!mpend_kang` · `!faction_disband`"
            ),
            "user_f": (
                "🏴 **Польз. фракция**\n\n"
                "**💼 Всем:**\n"
                "`!balance_user` · `!pay_user 100` · `!faction_info` · `!roster`\n\n"
                "**👑 Лидер/зам:**\n"
                "`!take_user 100` · `!invite_user @user` · `!kick_user @user`\n"
                "`!faction_event_start Текст` · `!faction_event_end`\n"
                "`!faction_disband` — распустить (только лидер)\n\n"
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
    e = discord.Embed(
        title="📋 Панель команд GoneX RP",
        description="Выберите раздел ниже.",
        color=discord.Color.blurple())
    e.set_footer(text="Бот Администратор • GoneX RP")
    await ctx.send(embed=e, view=PanelView(ctx.author))

# --- ПОЛЬЗОВАТЕЛЬСКИЕ ---
@bot.command(name='balance')
async def balance(ctx):
    await ctx.send(f"💰 {ctx.author.mention}, баланс: **{get_balance(ctx.author.id)}$**")

@bot.command(name='pay')
async def pay(ctx, target: discord.Member, amount: int, *, reason: str):
    if amount <= 0: return await ctx.send("Сумма > 0.")
    if get_balance(ctx.author.id) < amount: return await ctx.send("Недостаточно.")
    update_balance(ctx.author.id, -amount); update_balance(target.id, amount)
    await ctx.send(f"✅ {ctx.author.mention} → {target.mention}: **{amount}$**. {reason}")
    await bot_log(f"pay: {ctx.author.mention} → {target.mention} | {amount}$")
    audit("pay", ctx.author.id, target.id, f"{amount}$: {reason}")

@bot.command(name='daily')
async def daily(ctx):
    conn = db(); c = conn.cursor()
    c.execute("INSERT OR IGNORE INTO users (user_id, balance) VALUES (?, 100)", (ctx.author.id,))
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

# --- NEW: смены (duty) ---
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

# --- NEW: admincheck / adminstats ---
@bot.command(name='admincheck')
@curator_admin_check()
async def admincheck_cmd(ctx, member: discord.Member = None):
    if not member:
        return await ctx.send("❌ Укажите админа: `!admincheck @user`")
    conn = db(); c = conn.cursor()
    c.execute("SELECT COUNT(*) FROM admin_ratings WHERE admin_id = ?", (member.id,))
    ratings_cnt = c.fetchone()[0] or 0
    c.execute("SELECT AVG(rating) FROM admin_ratings WHERE admin_id = ?", (member.id,))
    avg = c.fetchone()[0]
    c.execute("SELECT COUNT(*) FROM tickets WHERE accepted_by = ? AND status IN ('closed','accepted')", (member.id,))
    tickets_closed = c.fetchone()[0] or 0
    c.execute("SELECT COUNT(*) FROM warns WHERE user_id = ? AND active = 1", (member.id,))
    warns_active = c.fetchone()[0] or 0
    c.execute("SELECT started_at, ended_at FROM duty_log WHERE admin_id = ?", (member.id,))
    duty_rows = c.fetchall()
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
    if member:
        return await admincheck_cmd(ctx, member)
    # NEW: топ админов
    conn = db(); c = conn.cursor()
    c.execute("""
        SELECT admin_id, COUNT(*) as cnt, AVG(rating) as avg
        FROM admin_ratings GROUP BY admin_id ORDER BY cnt DESC LIMIT 10
    """)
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
    c.execute("""
        SELECT accepted_by, COUNT(*) as cnt FROM tickets
        WHERE status IN ('closed','accepted') AND created_at > ?
        GROUP BY accepted_by ORDER BY cnt DESC LIMIT 1
    """, (week_ago,))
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

# --- NEW: жалобы на админов ---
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

# --- S-MEMBER ---
@bot.command(name='smgive')
async def sm_give(ctx, member: discord.Member, amount: int, *, reason: str = "не указана"):
    if not has_any_role(ctx.author, [S_MEMBER_ROLE_ID, PROJECT_ROLE_ID]):
        return await ctx.send("❌ Нет прав.")
    if amount <= 0: return await ctx.send("Сумма > 0.")
    update_balance(member.id, amount)
    await ctx.send(f"✅ {ctx.author.mention} выдал **{amount}$** {member.mention}. {reason}")
    audit("smgive", ctx.author.id, member.id, f"{amount}$")

# --- ПРОЕКТ ---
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
    await m.add_roles(ctx.guild.get_role(CURATOR_SYS_ID)); await ctx.send(f"✅ {m.mention} — Куратор системных.")

@bot.command(name='oremcs')
@is_project_team()
async def o_rem_cs(ctx, m: discord.Member):
    await m.remove_roles(ctx.guild.get_role(CURATOR_SYS_ID)); await ctx.send(f"❌ У {m.mention} забран доступ.")

@bot.command(name='oaddcu')
@is_project_team()
async def o_add_cu(ctx, m: discord.Member):
    await m.add_roles(ctx.guild.get_role(CURATOR_USER_ID)); await ctx.send(f"✅ {m.mention} — Куратор пользовательских.")

@bot.command(name='oremcu')
@is_project_team()
async def o_rem_cu(ctx, m: discord.Member):
    await m.remove_roles(ctx.guild.get_role(CURATOR_USER_ID)); await ctx.send(f"❌ У {m.mention} забран.")

@bot.command(name='oaddca')
@is_project_team()
async def o_add_ca(ctx, m: discord.Member):
    await m.add_roles(ctx.guild.get_role(CURATOR_ADMIN_ID)); await ctx.send(f"✅ {m.mention} — Куратор админов.")

@bot.command(name='oremca')
@is_project_team()
async def o_rem_ca(ctx, m: discord.Member):
    await m.remove_roles(ctx.guild.get_role(CURATOR_ADMIN_ID)); await ctx.send(f"❌ У {m.mention} забран.")

@bot.command(name='oaddsm')
@is_project_team()
async def o_add_sm(ctx, m: discord.Member):
    await m.add_roles(ctx.guild.get_role(S_MEMBER_ROLE_ID)); await ctx.send(f"✅ {m.mention} — S-Member.")

@bot.command(name='oremsm')
@is_project_team()
async def o_rem_sm(ctx, m: discord.Member):
    await m.remove_roles(ctx.guild.get_role(S_MEMBER_ROLE_ID)); await ctx.send(f"❌ У {m.mention} забран S-Member.")

@bot.command(name='oevmgive')
@is_project_team()
async def o_evm_give(ctx, m: discord.Member):
    await m.add_roles(ctx.guild.get_role(EVENT_MASTER_ROLE_ID)); await ctx.send(f"✅ {m.mention} — Event Master.")

@bot.command(name='oevmrem')
@is_project_team()
async def o_evm_rem(ctx, m: discord.Member):
    await m.remove_roles(ctx.guild.get_role(EVENT_MASTER_ROLE_ID)); await ctx.send(f"❌ У {m.mention} забран Event Master.")

# --- КУРАТОР СИСТЕМНЫХ ---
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

# NEW: !cscontractplus_brc — завершение контракта
@bot.command(name='cscontractplus_brc')
@curator_sys_check()
async def cs_contractplus_brc(ctx, contract_id: int):
    conn = db(); c = conn.cursor()
    c.execute("SELECT title, reward, taken_by, completed FROM contracts WHERE id = ?", (contract_id,))
    row = c.fetchone()
    if not row:
        conn.close(); return await ctx.send("❌ Контракт не найден.")
    title, reward, taken_by, completed = row
    if completed:
        conn.close(); return await ctx.send("❌ Контракт уже завершён.")
    if not taken_by:
        conn.close(); return await ctx.send("❌ Контракт ещё никто не взял.")
    c.execute("UPDATE contracts SET completed = 1 WHERE id = ?", (contract_id,))
    conn.commit(); conn.close()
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
    await m.add_roles(ctx.guild.get_role(LEADER_SYS_ID), ctx.guild.get_role(ROLE_BRC))
    await ctx.send(f"👑 {m.mention} — Лидер Снежных Барсов.")
    audit("give_leader", ctx.author.id, m.id, "brc")

@bot.command(name='csgiveleader_as')
@curator_sys_check()
async def cs_gl_as(ctx, m: discord.Member):
    await m.add_roles(ctx.guild.get_role(LEADER_SYS_ID), ctx.guild.get_role(ROLE_AS))
    await ctx.send(f"👑 {m.mention} — Лидер Ас-Сайф.")
    audit("give_leader", ctx.author.id, m.id, "as")

@bot.command(name='csgiveleader_kang')
@curator_sys_check()
async def cs_gl_kang(ctx, m: discord.Member):
    await m.add_roles(ctx.guild.get_role(LEADER_SYS_ID), ctx.guild.get_role(ROLE_KANG))
    await ctx.send(f"👑 {m.mention} — Лидер KANG.")
    audit("give_leader", ctx.author.id, m.id, "kang")

@bot.command(name='csgivedeputy_brc')
@curator_sys_check()
async def cs_gd_brc(ctx, m: discord.Member):
    await m.add_roles(ctx.guild.get_role(DEPUTY_SYS_ID), ctx.guild.get_role(ROLE_BRC))
    await ctx.send(f"🥈 {m.mention} — Зам Барсов.")

@bot.command(name='csgivedeputy_as')
@curator_sys_check()
async def cs_gd_as(ctx, m: discord.Member):
    await m.add_roles(ctx.guild.get_role(DEPUTY_SYS_ID), ctx.guild.get_role(ROLE_AS))
    await ctx.send(f"🥈 {m.mention} — Зам Ас-Сайф.")

@bot.command(name='csgivedeputy_kang')
@curator_sys_check()
async def cs_gd_kang(ctx, m: discord.Member):
    await m.add_roles(ctx.guild.get_role(DEPUTY_SYS_ID), ctx.guild.get_role(ROLE_KANG))
    await ctx.send(f"🥈 {m.mention} — Зам KANG.")

@bot.command(name='csremoveleader')
@curator_sys_check()
async def cs_remove_leader(ctx, m: discord.Member):
    rr = [r for r in m.roles if r.id in [LEADER_SYS_ID, DEPUTY_SYS_ID, ROLE_BRC, ROLE_AS, ROLE_KANG]]
    if rr: await m.remove_roles(*rr)
    await ctx.send(f"❌ У {m.mention} забраны лидерские доступы.")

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

# --- КУРАТОР ПОЛЬЗОВАТЕЛЬСКИХ ---
@bot.command(name='cugiveleader')
@curator_user_check()
async def cu_gl(ctx, m: discord.Member):
    await m.add_roles(ctx.guild.get_role(LEADER_USER_ID), ctx.guild.get_role(USER_FACTION_ROLE_ID))
    await ctx.send(f"👑 {m.mention} — Лидер польз. фракции.")

@bot.command(name='cugivezleader')
@curator_user_check()
async def cu_gzl(ctx, m: discord.Member):
    await m.add_roles(ctx.guild.get_role(DEPUTY_USER_ID), ctx.guild.get_role(USER_FACTION_ROLE_ID))
    await ctx.send(f"🥈 {m.mention} — Зам польз. фракции.")

@bot.command(name='curemoveleader-z')
@curator_user_check()
async def cu_rem(ctx, m: discord.Member):
    rr = [r for r in m.roles if r.id in [LEADER_USER_ID, DEPUTY_USER_ID, USER_FACTION_ROLE_ID]]
    if rr: await m.remove_roles(*rr)
    await ctx.send(f"❌ У {m.mention} забраны роли.")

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

# --- КУРАТОР АДМИНОВ ---
@bot.command(name='caaddadmin')
@curator_admin_check()
async def ca_add(ctx, m: discord.Member):
    await m.add_roles(ctx.guild.get_role(ADMIN_ROLE_ID)); await ctx.send(f"✅ {m.mention} — Администратор.")
    audit("caaddadmin", ctx.author.id, m.id)

@bot.command(name='caremadmin')
@curator_admin_check()
async def ca_rem(ctx, m: discord.Member):
    await m.remove_roles(ctx.guild.get_role(ADMIN_ROLE_ID)); await ctx.send(f"❌ У {m.mention} забран доступ.")
    audit("caremadmin", ctx.author.id, m.id)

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
        await member.remove_roles(ctx.guild.get_role(ADMIN_ROLE_ID), reason=f"{max_w} варнов")
        await ctx.send(f"🚫 {member.mention} снят с админа ({cnt}/{max_w}).")
    else:
        await ctx.send(f"⚠️ {member.mention} — варн ({cnt}/{max_w}). {reason}")
    audit("cawarn", ctx.author.id, member.id, reason)

@bot.command(name='caremwarn')
@curator_admin_check()
async def ca_remwarn(ctx, member: discord.Member, *, reason: str):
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

# --- АДМИНИСТРАТОР ---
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
        if rr: await member.remove_roles(*rr, reason=f"{max_w} варнов")
        await ctx.send(f"🚫 {member.mention} — {cnt}/{max_w}, лишён ролей.")
    else:
        await ctx.send(f"✅ {member.mention} — варн ({cnt}/{max_w}). {reason}")
    audit("warn", ctx.author.id, member.id, reason)

@bot.command(name='remwarn')
@admin_check()
async def rem_warn_user(ctx, member: discord.Member, *, reason: str):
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
    e = discord.Embed(title=f"📜 История {member.display_name}", description="\n".join(lines[:20]), color=discord.Color.orange())
    await ctx.send(embed=e)

@bot.command(name='clear')
@admin_check()
async def clear(ctx, amount: int):
    if amount < 1 or amount > 100: return await ctx.send("1-100.")
    deleted = await ctx.channel.purge(limit=amount + 1)
    await ctx.send(f"🧹 Удалено {len(deleted) - 1}.", delete_after=5)

# --- ТИКЕТЫ ---
TICKET_HELP_TEXT = ("# 🎫 Добро пожаловать в ваш тикет!\n\n"
                    "**Инструкция:**\n"
                    "1. Ознакомьтесь с каналами <#1278079345067425883> и <#1283008960705724437>.\n"
                    "2. Скопируйте форму прохода из канала <#1279891904032669888> (первое сообщение).\n"
                    "3. Заполните анкету в канале <#1284953074292490312>.\n\n"
                    "**Далее:**\n"
                    "• Опишите суть вопроса в этом канале.\n"
                    "• Дождитесь ответа администратора.\n\n"
                    "**Кнопки:**\n"
                    "✅ Взять · 🔒 Закрыть · 🔓 Открыть · 🗑️ Удалить\n"
                    "📝 Заметка (только админы) · ↪️ Передать · 🚨 Эскалация")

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

class TicketControlView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="✅ Взять", style=discord.ButtonStyle.success, custom_id="ticket_accept")
    async def accept(self, interaction, button):
        if not has_any_role(interaction.user, [ADMIN_ROLE_ID, PROJECT_ROLE_ID, S_MEMBER_ROLE_ID]):
            return await interaction.response.send_message("❌ Нет прав.", ephemeral=True)
        conn = db(); c = conn.cursor()
        c.execute("SELECT user_id, number, status, accepted_by FROM tickets WHERE channel_id = ?", (interaction.channel.id,))
        row = c.fetchone()
        if not row: conn.close(); return await interaction.response.send_message("❌ Не тикет.", ephemeral=True)
        uid, num, status, accepted_by = row
        if status == "closed": conn.close(); return await interaction.response.send_message("❌ Закрыт, откройте сначала.", ephemeral=True)
        if accepted_by: conn.close(); return await interaction.response.send_message(f"❌ Уже взят <@{accepted_by}>.", ephemeral=True)
        c.execute("UPDATE tickets SET status = 'accepted', accepted_by = ? WHERE channel_id = ?", (interaction.user.id, interaction.channel.id))
        conn.commit(); conn.close()
        cat = interaction.guild.get_channel(TICKET_ACCEPTED_CATEGORY_ID)
        await interaction.channel.edit(name=f"ticket-accepted-{num:05d}", category=cat)
        await interaction.response.send_message(f"✅ Взят {interaction.user.mention}.")
        await bot_log(f"Тикет #{num:05d} взят {interaction.user.mention}")
        audit("ticket_accept", interaction.user.id, interaction.channel.id, num)

    @discord.ui.button(label="🔒 Закрыть", style=discord.ButtonStyle.danger, custom_id="ticket_close")
    async def close(self, interaction, button):
        if not has_any_role(interaction.user, [ADMIN_ROLE_ID, PROJECT_ROLE_ID, S_MEMBER_ROLE_ID]):
            return await interaction.response.send_message("❌ Нет прав.", ephemeral=True)
        conn = db(); c = conn.cursor()
        c.execute("SELECT user_id, number, status FROM tickets WHERE channel_id = ?", (interaction.channel.id,))
        row = c.fetchone()
        if not row: conn.close(); return await interaction.response.send_message("❌ Не тикет.", ephemeral=True)
        uid, num, status = row
        if status == "closed": conn.close(); return await interaction.response.send_message("❌ Уже закрыт.", ephemeral=True)
        c.execute("UPDATE tickets SET status = 'closed' WHERE channel_id = ?", (interaction.channel.id,))
        conn.commit(); conn.close()
        cat = interaction.guild.get_channel(TICKET_CLOSED_CATEGORY_ID)
        user = interaction.guild.get_member(uid)
        ow = build_ticket_overwrites(interaction.guild, user, allow_user_send=False)
        await interaction.channel.edit(name=f"ticket-closed-{num:05d}", category=cat, overwrites=ow)
        await interaction.response.send_message("🔒 Закрыт.")
        await bot_log(f"Тикет #{num:05d} закрыт {interaction.user.mention}")
        audit("ticket_close", interaction.user.id, interaction.channel.id, num)
        # NEW: запрос оценки
        if user:
            try:
                emb = discord.Embed(title="⭐ Оцените работу администратора", description="Нажмите на кнопку ниже — оценка конфиденциальна.", color=discord.Color.gold())
                await user.send(embed=emb, view=RatingView(interaction.user.id, num))
            except: pass

    @discord.ui.button(label="🔓 Открыть", style=discord.ButtonStyle.primary, custom_id="ticket_reopen")
    async def reopen_ticket(self, interaction, button):
        conn = db(); c = conn.cursor()
        c.execute("SELECT user_id, number, status, accepted_by FROM tickets WHERE channel_id = ?", (interaction.channel.id,))
        row = c.fetchone()
        if not row: conn.close(); return await interaction.response.send_message("❌ Не тикет.", ephemeral=True)
        uid, num, status, accepted_by = row
        is_owner = interaction.user.id == uid
        is_staff = has_any_role(interaction.user, [ADMIN_ROLE_ID, PROJECT_ROLE_ID, S_MEMBER_ROLE_ID])
        if not (is_owner or is_staff): conn.close(); return await interaction.response.send_message("❌ Нет прав.", ephemeral=True)
        if status != "closed": conn.close(); return await interaction.response.send_message("❌ Не закрыт.", ephemeral=True)
        # NEW: сбрасываем accepted_by, чтобы другой админ мог взять
        c.execute("UPDATE tickets SET status = 'open', accepted_by = NULL WHERE channel_id = ?", (interaction.channel.id,))
        conn.commit(); conn.close()
        cat = interaction.guild.get_channel(TICKET_FREE_CATEGORY_ID)
        user = interaction.guild.get_member(uid)
        ow = build_ticket_overwrites(interaction.guild, user, allow_user_send=True)
        await interaction.channel.edit(name=f"ticket-A{num:05d}", category=cat, overwrites=ow)
        await interaction.response.send_message("🔓 Открыт. Тикет свободен для любого админа.")
        emb = discord.Embed(title="🔓 Тикет открыт", description=f"{user.mention if user else 'Участник'}, тикет снова активен. Назначьте админа.", color=discord.Color.green())
        await interaction.channel.send(embed=emb, view=TicketControlView())
        await bot_log(f"Тикет #{num:05d} переоткрыт {interaction.user.mention}")
        audit("ticket_reopen", interaction.user.id, interaction.channel.id, num)

    @discord.ui.button(label="🗑️ Удалить", style=discord.ButtonStyle.secondary, custom_id="ticket_delete")
    async def delete_ticket(self, interaction, button):
        has_delete = discord.utils.get(interaction.user.roles, id=TICKET_DELETE_ROLE_ID) is not None
        has_admin = has_any_role(interaction.user, [PROJECT_ROLE_ID, S_MEMBER_ROLE_ID])
        if not (has_delete or has_admin):
            return await interaction.response.send_message("❌ Нет прав.", ephemeral=True)
        conn = db(); c = conn.cursor()
        c.execute("SELECT number FROM tickets WHERE channel_id = ?", (interaction.channel.id,))
        row = c.fetchone()
        if not row: conn.close(); return await interaction.response.send_message("❌ Не тикет.", ephemeral=True)
        num = row[0]
        c.execute("DELETE FROM tickets WHERE channel_id = ?", (interaction.channel.id,))
        c.execute("DELETE FROM ticket_notes WHERE channel_id = ?", (interaction.channel.id,))
        conn.commit(); conn.close()
        await interaction.response.send_message("🗑️ Удаляю…")
        await bot_log(f"Тикет #{num:05d} УДАЛЁН {interaction.user.mention}")
        audit("ticket_delete", interaction.user.id, interaction.channel.id, num)
        await asyncio.sleep(2)
        try: await interaction.channel.delete()
        except: pass

    # NEW: заметка
    @discord.ui.button(label="📝 Заметка", style=discord.ButtonStyle.secondary, custom_id="ticket_note")
    async def note(self, interaction, button):
        if not has_any_role(interaction.user, [ADMIN_ROLE_ID, PROJECT_ROLE_ID, S_MEMBER_ROLE_ID]):
            return await interaction.response.send_message("❌ Только для админов.", ephemeral=True)
        await interaction.response.send_modal(TicketNoteModal(interaction.channel.id))

    # NEW: передача
    @discord.ui.button(label="↪️ Передать", style=discord.ButtonStyle.primary, custom_id="ticket_transfer")
    async def transfer(self, interaction, button):
        if not has_any_role(interaction.user, [ADMIN_ROLE_ID, PROJECT_ROLE_ID, S_MEMBER_ROLE_ID]):
            return await interaction.response.send_message("❌ Только для админов.", ephemeral=True)
        await interaction.response.send_message("Кому передать тикет?", view=TicketTransferView(interaction.channel.id), ephemeral=True)

    # NEW: эскалация
    @discord.ui.button(label="🚨 Эскалация", style=discord.ButtonStyle.danger, custom_id="ticket_escalate")
    async def escalate(self, interaction, button):
        if not has_any_role(interaction.user, [ADMIN_ROLE_ID, PROJECT_ROLE_ID, S_MEMBER_ROLE_ID]):
            return await interaction.response.send_message("❌ Нет прав.", ephemeral=True)
        conn = db(); c = conn.cursor()
        c.execute("SELECT number FROM tickets WHERE channel_id = ?", (interaction.channel.id,))
        row = c.fetchone()
        if not row: conn.close(); return await interaction.response.send_message("❌ Не тикет.", ephemeral=True)
        num = row[0]
        c.execute("UPDATE tickets SET escalated_to = ? WHERE channel_id = ?", (CURATOR_ADMIN_ID, interaction.channel.id))
        conn.commit(); conn.close()
        await interaction.channel.edit(name=f"ticket-escalated-{num:05d}")
        await interaction.response.send_message(f"🚨 Тикет эскалирован куратору админов.")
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
            c.execute("SELECT channel_id, status FROM tickets WHERE user_id = ? ORDER BY number DESC LIMIT 1", (user.id,))
            ex = c.fetchone()
            if ex:
                ch_id, st = ex
                existing_ch = guild.get_channel(ch_id)
                if existing_ch:
                    conn.close()
                    if st == 'closed':
                        return await interaction.response.send_message(
                            f"❌ У вас есть закрытый тикет: <#{ch_id}>. Перейдите и нажмите **🔓 Открыть**.", ephemeral=True)
                    return await interaction.response.send_message(f"❌ У вас уже есть тикет: <#{ch_id}>", ephemeral=True)
                else:
                    c.execute("DELETE FROM tickets WHERE channel_id = ?", (ch_id,)); conn.commit()

            c.execute("INSERT OR IGNORE INTO ticket_counter (id, last_number) VALUES (1, 0)")
            c.execute("UPDATE ticket_counter SET last_number = last_number + 1 WHERE id = 1")
            c.execute("SELECT last_number FROM ticket_counter WHERE id = 1")
            num = c.fetchone()[0]; conn.commit(); conn.close()

            cat_or_ch = guild.get_channel(TICKET_FREE_CATEGORY_ID)
            cat = cat_or_ch if isinstance(cat_or_ch, discord.CategoryChannel) else None
            overwrites = build_ticket_overwrites(guild, user, allow_user_send=True)

            ch = await guild.create_text_channel(f"ticket-A{num:05d}", category=cat, overwrites=overwrites)

            conn = db(); c = conn.cursor()
            c.execute("INSERT INTO tickets (channel_id, user_id, number, status, created_at) VALUES (?, ?, ?, 'open', ?)",
                      (ch.id, user.id, num, datetime.utcnow().isoformat()))
            conn.commit(); conn.close()

            try:
                await ch.send(f"{user.mention}\n{TICKET_HELP_TEXT}", view=TicketControlView())
            except Exception as e:
                try: await ch.send(f"{user.mention}\n{TICKET_HELP_TEXT}")
                except: pass

            await interaction.response.send_message(f"✅ Тикет создан: {ch.mention}", ephemeral=True)
            await bot_log(f"Тикет #{num:05d} создан {user.mention}")
            audit("ticket_create", user.id, ch.id, num)
        except Exception as e:
            print(f"Ошибка open_ticket: {e}")
            import traceback; traceback.print_exc()
            try:
                if not interaction.response.is_done():
                    await interaction.response.send_message(f"❌ Ошибка: {e}", ephemeral=True)
            except: pass


@bot.command(name='ticketmanager')
async def ticket_manager(ctx):
    if not has_any_role(ctx.author, [ADMIN_ROLE_ID, PROJECT_ROLE_ID, S_MEMBER_ROLE_ID]):
        return await ctx.send("❌ Нет прав.")
    emb = discord.Embed(title="📩 Система тикетов GoneX RP", description="Нажмите кнопку ниже, чтобы открыть тикет.", color=discord.Color.blue())
    await ctx.send(embed=emb, view=TicketView())

@bot.command(name='closeticket')
async def close_ticket(ctx):
    if not has_any_role(ctx.author, [ADMIN_ROLE_ID, PROJECT_ROLE_ID, S_MEMBER_ROLE_ID]):
        return await ctx.send("❌ Нет прав.")
    conn = db(); c = conn.cursor()
    c.execute("SELECT user_id, number, status FROM tickets WHERE channel_id = ?", (ctx.channel.id,))
    row = c.fetchone()
    if not row: conn.close(); return await ctx.send("❌ Не тикет.")
    uid, num, status = row
    if status == "closed": conn.close(); return await ctx.send("❌ Уже закрыт.")
    c.execute("UPDATE tickets SET status = 'closed' WHERE channel_id = ?", (ctx.channel.id,))
    conn.commit(); conn.close()
    cat = ctx.guild.get_channel(TICKET_CLOSED_CATEGORY_ID)
    user = ctx.guild.get_member(uid)
    ow = build_ticket_overwrites(ctx.guild, user, allow_user_send=False)
    await ctx.channel.edit(name=f"ticket-closed-{num:05d}", category=cat, overwrites=ow)
    await ctx.send(f"🔒 Закрыт.")
    if user:
        try:
            emb = discord.Embed(title="⭐ Оцените работу администратора", description="Нажмите на кнопку ниже.", color=discord.Color.gold())
            await user.send(embed=emb, view=RatingView(ctx.author.id, num))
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

# NEW: заметки и оценки — просмотр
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
    """Юзер вызывает в закрытом тикете или в ЛС — оценить админа."""
    conn = db(); c = conn.cursor()
    c.execute("SELECT number, accepted_by, user_id FROM tickets WHERE channel_id = ?", (ctx.channel.id,))
    row = c.fetchone()
    if not row:
        conn.close(); return await ctx.send("❌ Это не тикет.")
    num, admin_id, uid = row
    if ctx.author.id != uid: conn.close(); return await ctx.send("❌ Только автор тикета.")
    if not admin_id: conn.close(); return await ctx.send("❌ В тикете не было админа.")
    conn.close()
    emb = discord.Embed(title="⭐ Оцените работу администратора", description="Нажмите на кнопку.", color=discord.Color.gold())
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
    await ctx.send("# Ваш тикет одобрен! Статус: \"Одобрено\".")

@bot.command(name='deacceptticket')
@admin_check()
async def deaccept_ticket(ctx):
    await ctx.send("# Ваш тикет проверен. Статус: \"Отказ\". Дождитесь сообщения администратора.")

@bot.command(name='tickethelp')
async def ticket_help(ctx):
    await ctx.send(TICKET_HELP_TEXT)

# --- EVENT MASTER ---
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

# --- ФРАКЦИИ ---
@bot.command(name='balance_brc')
async def bal_brc(ctx):
    if discord.utils.get(ctx.author.roles, id=ROLE_BRC) is None: return
    await ctx.send(f"🏦 Казна Барсов: **{get_faction_balance('Снежные Барсы')}$**")

@bot.command(name='pay_brc')
async def pay_brc(ctx, amount: int):
    if discord.utils.get(ctx.author.roles, id=ROLE_BRC) is None: return
    if amount <= 0: return await ctx.send("Сумма > 0.")
    if get_balance(ctx.author.id) < amount: return await ctx.send("Мало денег.")
    update_balance(ctx.author.id, -amount); update_faction_balance("Снежные Барсы", amount)
    await ctx.send(f"✅ {amount}$ в казну Барсов.")

@bot.command(name='take_brc')
async def take_brc(ctx, amount: int):
    if not discord.utils.get(ctx.author.roles, id=ROLE_BRC): return await ctx.send("Не в Барсах.")
    if not has_any_role(ctx.author, [LEADER_SYS_ID, DEPUTY_SYS_ID]): return await ctx.send("Только лидер/зам.")
    if amount <= 0: return await ctx.send("Сумма > 0.")
    if get_faction_balance("Снежные Барсы") < amount: return await ctx.send("Мало в казне.")
    update_faction_balance("Снежные Барсы", -amount); update_balance(ctx.author.id, amount)
    await ctx.send(f"💸 Снято {amount}$.")

@bot.command(name='invite_brc')
async def inv_brc(ctx, m: discord.Member):
    if not discord.utils.get(ctx.author.roles, id=ROLE_BRC): return await ctx.send("Не в Барсах.")
    if not has_any_role(ctx.author, [LEADER_SYS_ID, DEPUTY_SYS_ID]): return await ctx.send("Только лидер/зам.")
    await m.add_roles(ctx.guild.get_role(ROLE_BRC)); await ctx.send(f"✅ {m.mention} в Барсах.")

@bot.command(name='kick_brc')
async def kick_brc(ctx, m: discord.Member):
    if not discord.utils.get(ctx.author.roles, id=ROLE_BRC): return await ctx.send("Не в Барсах.")
    if not has_any_role(ctx.author, [LEADER_SYS_ID, DEPUTY_SYS_ID]): return await ctx.send("Только лидер/зам.")
    await m.remove_roles(ctx.guild.get_role(ROLE_BRC)); await ctx.send(f"❌ {m.mention} исключён.")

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

@bot.command(name='mp_brc')
async def mp_brc(ctx):
    if discord.utils.get(ctx.author.roles, id=ROLE_BRC) is None: return
    conn = db(); c = conn.cursor()
    c.execute("SELECT id, name FROM faction_events WHERE faction = 'Снежные Барсы' AND active = 1")
    rows = c.fetchall(); conn.close()
    if not rows: return await ctx.send("📅 Событий нет.")
    await ctx.send("📅 **Активные события:**\n" + "\n".join(f"`#{i}` {n}" for i, n in rows))

@bot.command(name='mpcreate_brc')
async def mpc_brc(ctx, *, event: str):
    if not discord.utils.get(ctx.author.roles, id=ROLE_BRC): return await ctx.send("Не в Барсах.")
    if not has_any_role(ctx.author, [LEADER_SYS_ID, DEPUTY_SYS_ID]): return await ctx.send("Только лидер/зам.")
    conn = db(); c = conn.cursor()
    c.execute("INSERT INTO faction_events (faction, creator_id, name, created_at) VALUES (?, ?, ?, ?)",
              ("Снежные Барсы", ctx.author.id, event, datetime.utcnow().isoformat()))
    conn.commit(); conn.close()
    await ctx.send(f"📅 Событие Барсов: **{event}**")

# NEW: завершение событий
@bot.command(name='mpend_brc')
async def mpend_brc(ctx):
    if not discord.utils.get(ctx.author.roles, id=ROLE_BRC): return await ctx.send("Не в Барсах.")
    if not has_any_role(ctx.author, [LEADER_SYS_ID, DEPUTY_SYS_ID]): return await ctx.send("Только лидер/зам.")
    conn = db(); c = conn.cursor()
    c.execute("UPDATE faction_events SET active = 0 WHERE faction = 'Снежные Барсы' AND active = 1")
    conn.commit(); conn.close()
    await ctx.send("✅ События Барсов завершены.")

@bot.command(name='balance_as')
async def bal_as(ctx):
    if discord.utils.get(ctx.author.roles, id=ROLE_AS) is None: return
    await ctx.send(f"🏦 Казна Ас-Сайф: **{get_faction_balance('Ас-Сайф')}$**")

@bot.command(name='pay_as')
async def pay_as(ctx, amount: int):
    if discord.utils.get(ctx.author.roles, id=ROLE_AS) is None: return
    if amount <= 0: return await ctx.send("Сумма > 0.")
    if get_balance(ctx.author.id) < amount: return await ctx.send("Мало денег.")
    update_balance(ctx.author.id, -amount); update_faction_balance("Ас-Сайф", amount)
    await ctx.send(f"✅ {amount}$ в казну Ас-Сайф.")

@bot.command(name='take_as')
async def take_as(ctx, amount: int):
    if not discord.utils.get(ctx.author.roles, id=ROLE_AS): return await ctx.send("Не в Ас-Сайф.")
    if not has_any_role(ctx.author, [LEADER_SYS_ID, DEPUTY_SYS_ID]): return await ctx.send("Только лидер/зам.")
    if get_faction_balance("Ас-Сайф") < amount: return await ctx.send("Мало в казне.")
    update_faction_balance("Ас-Сайф", -amount); update_balance(ctx.author.id, amount)
    await ctx.send(f"💸 Снято {amount}$.")

@bot.command(name='invite_as')
async def inv_as(ctx, m: discord.Member):
    if not discord.utils.get(ctx.author.roles, id=ROLE_AS): return await ctx.send("Не в Ас-Сайф.")
    if not has_any_role(ctx.author, [LEADER_SYS_ID, DEPUTY_SYS_ID]): return await ctx.send("Только лидер/зам.")
    await m.add_roles(ctx.guild.get_role(ROLE_AS)); await ctx.send(f"✅ {m.mention} в Ас-Сайф.")

@bot.command(name='kick_as')
async def kick_as(ctx, m: discord.Member):
    if not discord.utils.get(ctx.author.roles, id=ROLE_AS): return await ctx.send("Не в Ас-Сайф.")
    if not has_any_role(ctx.author, [LEADER_SYS_ID, DEPUTY_SYS_ID]): return await ctx.send("Только лидер/зам.")
    await m.remove_roles(ctx.guild.get_role(ROLE_AS)); await ctx.send(f"❌ {m.mention} исключён.")

@bot.command(name='mp_as')
async def mp_as(ctx):
    if discord.utils.get(ctx.author.roles, id=ROLE_AS) is None: return
    conn = db(); c = conn.cursor()
    c.execute("SELECT id, name FROM faction_events WHERE faction = 'Ас-Сайф' AND active = 1")
    rows = c.fetchall(); conn.close()
    if not rows: return await ctx.send("📅 Событий нет.")
    await ctx.send("📅 **Активные события:**\n" + "\n".join(f"`#{i}` {n}" for i, n in rows))

@bot.command(name='mpcreate_as')
async def mpc_as(ctx, *, event: str):
    if not discord.utils.get(ctx.author.roles, id=ROLE_AS): return await ctx.send("Не в Ас-Сайф.")
    if not has_any_role(ctx.author, [LEADER_SYS_ID, DEPUTY_SYS_ID]): return await ctx.send("Только лидер/зам.")
    conn = db(); c = conn.cursor()
    c.execute("INSERT INTO faction_events (faction, creator_id, name, created_at) VALUES (?, ?, ?, ?)",
              ("Ас-Сайф", ctx.author.id, event, datetime.utcnow().isoformat()))
    conn.commit(); conn.close()
    await ctx.send(f"📅 Событие Ас-Сайф: **{event}**")

@bot.command(name='mpend_as')
async def mpend_as(ctx):
    if not discord.utils.get(ctx.author.roles, id=ROLE_AS): return await ctx.send("Не в Ас-Сайф.")
    if not has_any_role(ctx.author, [LEADER_SYS_ID, DEPUTY_SYS_ID]): return await ctx.send("Только лидер/зам.")
    conn = db(); c = conn.cursor()
    c.execute("UPDATE faction_events SET active = 0 WHERE faction = 'Ас-Сайф' AND active = 1")
    conn.commit(); conn.close()
    await ctx.send("✅ События Ас-Сайф завершены.")

@bot.command(name='balance_kang')
async def bal_kang(ctx):
    if discord.utils.get(ctx.author.roles, id=ROLE_KANG) is None: return
    await ctx.send(f"🏦 Казна KANG: **{get_faction_balance('KANG')}$**")

@bot.command(name='pay_kang')
async def pay_kang(ctx, amount: int):
    if discord.utils.get(ctx.author.roles, id=ROLE_KANG) is None: return
    if amount <= 0: return await ctx.send("Сумма > 0.")
    if get_balance(ctx.author.id) < amount: return await ctx.send("Мало денег.")
    update_balance(ctx.author.id, -amount); update_faction_balance("KANG", amount)
    await ctx.send(f"✅ {amount}$ в казну KANG.")

@bot.command(name='take_kang')
async def take_kang(ctx, amount: int):
    if not discord.utils.get(ctx.author.roles, id=ROLE_KANG): return await ctx.send("Не в KANG.")
    if not has_any_role(ctx.author, [LEADER_SYS_ID, DEPUTY_SYS_ID]): return await ctx.send("Только лидер/зам.")
    if get_faction_balance("KANG") < amount: return await ctx.send("Мало в казне.")
    update_faction_balance("KANG", -amount); update_balance(ctx.author.id, amount)
    await ctx.send(f"💸 Снято {amount}$.")

@bot.command(name='invite_kang')
async def inv_kang(ctx, m: discord.Member):
    if not discord.utils.get(ctx.author.roles, id=ROLE_KANG): return await ctx.send("Не в KANG.")
    if not has_any_role(ctx.author, [LEADER_SYS_ID, DEPUTY_SYS_ID]): return await ctx.send("Только лидер/зам.")
    await m.add_roles(ctx.guild.get_role(ROLE_KANG)); await ctx.send(f"✅ {m.mention} в KANG.")

@bot.command(name='kick_kang')
async def kick_kang(ctx, m: discord.Member):
    if not discord.utils.get(ctx.author.roles, id=ROLE_KANG): return await ctx.send("Не в KANG.")
    if not has_any_role(ctx.author, [LEADER_SYS_ID, DEPUTY_SYS_ID]): return await ctx.send("Только лидер/зам.")
    await m.remove_roles(ctx.guild.get_role(ROLE_KANG)); await ctx.send(f"❌ {m.mention} исключён.")

@bot.command(name='mp_kang')
async def mp_kang(ctx):
    if discord.utils.get(ctx.author.roles, id=ROLE_KANG) is None: return
    conn = db(); c = conn.cursor()
    c.execute("SELECT id, name FROM faction_events WHERE faction = 'KANG' AND active = 1")
    rows = c.fetchall(); conn.close()
    if not rows: return await ctx.send("📅 Событий нет.")
    await ctx.send("📅 **Активные события:**\n" + "\n".join(f"`#{i}` {n}" for i, n in rows))

@bot.command(name='mpcreate_kang')
async def mpc_kang(ctx, *, event: str):
    if not discord.utils.get(ctx.author.roles, id=ROLE_KANG): return await ctx.send("Не в KANG.")
    if not has_any_role(ctx.author, [LEADER_SYS_ID, DEPUTY_SYS_ID]): return await ctx.send("Только лидер/зам.")
    conn = db(); c = conn.cursor()
    c.execute("INSERT INTO faction_events (faction, creator_id, name, created_at) VALUES (?, ?, ?, ?)",
              ("KANG", ctx.author.id, event, datetime.utcnow().isoformat()))
    conn.commit(); conn.close()
    await ctx.send(f"📅 Событие KANG: **{event}**")

@bot.command(name='mpend_kang')
async def mpend_kang(ctx):
    if not discord.utils.get(ctx.author.roles, id=ROLE_KANG): return await ctx.send("Не в KANG.")
    if not has_any_role(ctx.author, [LEADER_SYS_ID, DEPUTY_SYS_ID]): return await ctx.send("Только лидер/зам.")
    conn = db(); c = conn.cursor()
    c.execute("UPDATE faction_events SET active = 0 WHERE faction = 'KANG' AND active = 1")
    conn.commit(); conn.close()
    await ctx.send("✅ События KANG завершены.")

# --- ПОЛЬЗОВАТЕЛЬСКАЯ ФРАКЦИЯ ---
@bot.command(name='balance_user')
async def bal_user(ctx):
    if discord.utils.get(ctx.author.roles, id=USER_FACTION_ROLE_ID) is None: return
    ufname, _ = get_user_faction_info()
    await ctx.send(f"🏦 Казна «{ufname}»: **{get_faction_balance('Пользовательская')}$**")

@bot.command(name='pay_user')
async def pay_user(ctx, amount: int):
    if discord.utils.get(ctx.author.roles, id=USER_FACTION_ROLE_ID) is None: return
    if amount <= 0: return await ctx.send("Сумма > 0.")
    if get_balance(ctx.author.id) < amount: return await ctx.send("Мало денег.")
    update_balance(ctx.author.id, -amount); update_faction_balance("Пользовательская", amount)
    await ctx.send(f"✅ {amount}$ в казну польз. фракции.")

@bot.command(name='take_user')
async def take_user(ctx, amount: int):
    if not discord.utils.get(ctx.author.roles, id=USER_FACTION_ROLE_ID): return await ctx.send("Не в польз. фракции.")
    if not has_any_role(ctx.author, [LEADER_USER_ID, DEPUTY_USER_ID]): return await ctx.send("Только лидер/зам.")
    if get_faction_balance("Пользовательская") < amount: return await ctx.send("Мало в казне.")
    update_faction_balance("Пользовательская", -amount); update_balance(ctx.author.id, amount)
    await ctx.send(f"💸 Снято {amount}$.")

@bot.command(name='invite_user')
async def inv_user(ctx, m: discord.Member):
    if not has_any_role(ctx.author, [LEADER_USER_ID, DEPUTY_USER_ID]): return await ctx.send("Только лидер/зам.")
    await m.add_roles(ctx.guild.get_role(USER_FACTION_ROLE_ID)); await ctx.send(f"✅ {m.mention} принят.")

@bot.command(name='kick_user')
async def kick_user(ctx, m: discord.Member):
    if not has_any_role(ctx.author, [LEADER_USER_ID, DEPUTY_USER_ID]): return await ctx.send("Только лидер/зам.")
    await m.remove_roles(ctx.guild.get_role(USER_FACTION_ROLE_ID)); await ctx.send(f"❌ {m.mention} исключён.")

@bot.command(name='roster')
async def roster(ctx):
    if not has_any_role(ctx.author, [LEADER_USER_ID, DEPUTY_USER_ID, PROJECT_ROLE_ID, S_MEMBER_ROLE_ID]):
        return await ctx.send("❌ Только лидер/зам.")
    members = [m for m in ctx.guild.members if discord.utils.get(m.roles, id=USER_FACTION_ROLE_ID)]
    leaders = [m for m in members if discord.utils.get(m.roles, id=LEADER_USER_ID)]
    deputies = [m for m in members if discord.utils.get(m.roles, id=DEPUTY_USER_ID)]
    fighters = [m for m in members if m not in leaders and m not in deputies]
    fname, fdesc = get_user_faction_info()
    e = discord.Embed(title=f"🏴 Состав «{fname}»", description=fdesc, color=discord.Color.dark_red())
    e.add_field(name="👑 Лидер", value="\n".join(m.mention for m in leaders) or "—", inline=False)
    e.add_field(name="🥈 Замы", value="\n".join(m.mention for m in deputies) or "—", inline=False)
    e.add_field(name=f"⚔️ Бойцы ({len(fighters)})", value="\n".join(m.mention for m in fighters[:25]) or "—", inline=False)
    await ctx.send(embed=e)

@bot.command(name='faction_setname')
async def faction_setname(ctx, *, name: str):
    if not (discord.utils.get(ctx.author.roles, id=LEADER_USER_ID) or has_any_role(ctx.author, [PROJECT_ROLE_ID, S_MEMBER_ROLE_ID])):
        return await ctx.send("❌ Только лидер.")
    if len(name) > 60: return await ctx.send("❌ Макс. 60 символов.")
    set_user_faction_info(name=name)
    await ctx.send(f"✅ Название: **{name}**.")
    ch = bot.get_channel(FACTION_NEWS_CHANNEL_ID)
    if ch: await ch.send(f"📰 Фракция переименована: **{name}**")

@bot.command(name='faction_setdesc')
async def faction_setdesc(ctx, *, desc: str):
    if not (discord.utils.get(ctx.author.roles, id=LEADER_USER_ID) or has_any_role(ctx.author, [PROJECT_ROLE_ID, S_MEMBER_ROLE_ID])):
        return await ctx.send("❌ Только лидер.")
    if len(desc) > 500: return await ctx.send("❌ Макс. 500 символов.")
    set_user_faction_info(description=desc)
    await ctx.send(f"✅ Описание обновлено.")

@bot.command(name='faction_info')
async def faction_info(ctx):
    fname, fdesc = get_user_faction_info()
    members = [m for m in ctx.guild.members if discord.utils.get(m.roles, id=USER_FACTION_ROLE_ID)]
    leader = next((m for m in members if discord.utils.get(m.roles, id=LEADER_USER_ID)), None)
    e = discord.Embed(title=f"🏴 {fname}", description=fdesc, color=discord.Color.dark_red())
    e.add_field(name="👥 Участников", value=len(members), inline=True)
    e.add_field(name="🏦 Казна", value=f"{get_faction_balance('Пользовательская')}$", inline=True)
    e.add_field(name="👑 Лидер", value=leader.mention if leader else "не назначен", inline=True)
    await ctx.send(embed=e)

# NEW: disband пользовательской фракции (лидер)
@bot.command(name='faction_disband')
async def faction_disband(ctx):
    # работает для любой фракции, только для лидера/зама
    is_user_leader = discord.utils.get(ctx.author.roles, id=LEADER_USER_ID) or discord.utils.get(ctx.author.roles, id=DEPUTY_USER_ID)
    is_sys_leader = discord.utils.get(ctx.author.roles, id=LEADER_SYS_ID) or discord.utils.get(ctx.author.roles, id=DEPUTY_SYS_ID)
    if not (is_user_leader or is_sys_leader or has_any_role(ctx.author, [PROJECT_ROLE_ID, S_MEMBER_ROLE_ID])):
        return await ctx.send("❌ Только лидер/зам фракции.")
    if is_user_leader:
        faction_name = "Пользовательская"
        faction_role = USER_FACTION_ROLE_ID
    else:
        if discord.utils.get(ctx.author.roles, id=ROLE_BRC):
            faction_name, faction_role = "Снежные Барсы", ROLE_BRC
        elif discord.utils.get(ctx.author.roles, id=ROLE_AS):
            faction_name, faction_role = "Ас-Сайф", ROLE_AS
        elif discord.utils.get(ctx.author.roles, id=ROLE_KANG):
            faction_name, faction_role = "KANG", ROLE_KANG
        else:
            return await ctx.send("❌ Не понятно, какая фракция.")
    role = ctx.guild.get_role(faction_role)
    if not role: return await ctx.send("❌ Роль фракции не найдена.")
    for m in list(role.members):
        try: await m.remove_roles(role)
        except: pass
    # зачистка лидера/зама
    if is_user_leader:
        for rid in [LEADER_USER_ID, DEPUTY_USER_ID]:
            r = ctx.guild.get_role(rid)
            if r:
                for m in list(r.members):
                    try: await m.remove_roles(r)
                    except: pass
    await ctx.send(f"🏴 Фракция **{faction_name}** распущена. Все роли сняты.")
    await bot_log(f"disband: {ctx.author.mention} распустил «{faction_name}»")
    audit("faction_disband", ctx.author.id, details=faction_name)

# NEW: события пользовательской фракции
@bot.command(name='faction_event_start')
async def faction_event_start(ctx, *, name: str):
    if not has_any_role(ctx.author, [LEADER_USER_ID, DEPUTY_USER_ID]): return await ctx.send("Только лидер/зам.")
    conn = db(); c = conn.cursor()
    c.execute("INSERT INTO faction_events (faction, creator_id, name, created_at) VALUES (?, ?, ?, ?)",
              ("Пользовательская", ctx.author.id, name, datetime.utcnow().isoformat()))
    conn.commit(); conn.close()
    await ctx.send(f"📅 Событие создано: **{name}**")
    ch = bot.get_channel(FACTION_NEWS_CHANNEL_ID)
    if ch:
        fname, _ = get_user_faction_info()
        await ch.send(f"📰 **{fname}** анонсирует мероприятие: **{name}**")

@bot.command(name='faction_event_end')
async def faction_event_end(ctx):
    if not has_any_role(ctx.author, [LEADER_USER_ID, DEPUTY_USER_ID]): return await ctx.send("Только лидер/зам.")
    conn = db(); c = conn.cursor()
    c.execute("UPDATE faction_events SET active = 0 WHERE faction = 'Пользовательская' AND active = 1")
    conn.commit(); conn.close()
    await ctx.send("✅ События польз. фракции завершены.")

# --- САПЁР ---
class SaperCell(discord.ui.Button):
    def __init__(self, x, y, game):
        super().__init__(style=discord.ButtonStyle.secondary, label="⬜", row=y)
        self.x = x; self.y = y; self.game = game
    async def callback(self, interaction):
        if self.disabled: return
        if (self.x, self.y) in self.game.bombs:
            self.label = "💥"; self.style = discord.ButtonStyle.danger
            for child in self.game.children:
                if isinstance(child, SaperCell):
                    if (child.x, child.y) in self.game.bombs:
                        child.label = "💥"; child.style = discord.ButtonStyle.danger
                    child.disabled = True
            await interaction.response.edit_message(content="💥 **БУМ!**", view=self.game)
            self.game.stop()
        else:
            self.label = "✅"; self.style = discord.ButtonStyle.success; self.disabled = True
            self.game.safe += 1
            if self.game.safe >= self.game.total_safe:
                for child in self.game.children:
                    if isinstance(child, SaperCell) and (child.x, child.y) in self.game.bombs:
                        child.label = "💥"; child.style = discord.ButtonStyle.danger
                await interaction.response.edit_message(content="🎉 **Победа!**", view=self.game)
                self.game.stop()
            else:
                await interaction.response.edit_message(view=self.game)

class SaperGame(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=180)
        cells = [(x, y) for x in range(5) for y in range(5)]
        self.bombs = set(random.sample(cells, 5))
        self.total_safe = 20; self.safe = 0
        for y in range(5):
            for x in range(5):
                self.add_item(SaperCell(x, y, self))

@bot.command(name='saper')
async def saper(ctx):
    await ctx.send("💣 **Сапёр** — 5x5", view=SaperGame())

# --- РАССЫЛКА ---
@bot.command(name='dmwhitelist')
@is_project_team()
async def dm_whitelist(ctx):
    await ctx.send("📨 Рассылка…")
    sent = 0; failed = 0; skipped = 0
    text = ("Привет, я бот GoneX RP. У вас нет роли WhiteList — "
            "чтобы её получить, откройте тикет и напишите квенту. "
            "Добро пожаловать в мир зомбиков! https://discord.gg/5V7pUndypE")
    for member in ctx.guild.members:
        if member.bot: continue
        if discord.utils.get(member.roles, id=WHITELIST_ROLE_ID):
            skipped += 1; continue
        try:
            await member.send(text)
            sent += 1
            await asyncio.sleep(2.5)
        except discord.Forbidden: failed += 1
        except discord.HTTPException: failed += 1; await asyncio.sleep(5)
    await ctx.send(f"✅ Готово.\nОтправлено: **{sent}**\nНе удалось: **{failed}**\nПропущено: **{skipped}**")

# --- BLACKJACK (исправлено: теперь выплата корректная) ---
def bj_init_db():
    conn = db(); c = conn.cursor()
    c.execute('''CREATE TABLE IF NOT EXISTS blackjack_daily (user_id INTEGER, date TEXT, count INTEGER DEFAULT 0, PRIMARY KEY (user_id, date))''')
    c.execute('''CREATE TABLE IF NOT EXISTS blackjack_games (user_id INTEGER PRIMARY KEY, bet INTEGER, player_cards TEXT, dealer_cards TEXT, deck TEXT)''')
    conn.commit(); conn.close()

def bj_get_count(user_id):
    today = datetime.utcnow().strftime("%Y-%m-%d")
    conn = db(); c = conn.cursor()
    c.execute("SELECT count FROM blackjack_daily WHERE user_id = ? AND date = ?", (user_id, today))
    row = c.fetchone(); conn.close()
    return row[0] if row else 0

def bj_inc_count(user_id):
    today = datetime.utcnow().strftime("%Y-%m-%d")
    conn = db(); c = conn.cursor()
    c.execute("INSERT OR IGNORE INTO blackjack_daily (user_id, date, count) VALUES (?, ?, 0)", (user_id, today))
    c.execute("UPDATE blackjack_daily SET count = count + 1 WHERE user_id = ? AND date = ?", (user_id, today))
    conn.commit(); conn.close()

def bj_new_deck():
    suits = ["♠", "♥", "♦", "♣"]
    ranks = ["2","3","4","5","6","7","8","9","10","J","Q","K","A"]
    deck = [r+s for s in suits for r in ranks]
    random.shuffle(deck); return deck

def bj_value(cards):
    total = 0; aces = 0
    for card in cards:
        rank = card[:-1]
        if rank in ["J","Q","K"]: total += 10
        elif rank == "A": total += 11; aces += 1
        else: total += int(rank)
    while total > 21 and aces: total -= 10; aces -= 1
    return total

def bj_fmt(cards): return " ".join(cards)

class BlackjackView(discord.ui.View):
    def __init__(self, user_id):
        super().__init__(timeout=120); self.user_id = user_id

    @discord.ui.button(label="🃏 Взять", style=discord.ButtonStyle.primary)
    async def hit(self, interaction, button):
        if interaction.user.id != self.user_id:
            return await interaction.response.send_message("Не ваша игра.", ephemeral=True)
        conn = db(); c = conn.cursor()
        c.execute("SELECT bet, player_cards, dealer_cards, deck FROM blackjack_games WHERE user_id = ?", (self.user_id,))
        row = c.fetchone()
        if not row: conn.close(); return await interaction.response.send_message("Игра не найдена.", ephemeral=True)
        bet, pcards, dcards, deck = row
        p = pcards.split(","); d = dcards.split(","); deck = deck.split(",")
        p.append(deck.pop()); pv = bj_value(p)
        if pv > 21:
            c.execute("DELETE FROM blackjack_games WHERE user_id = ?", (self.user_id,)); conn.commit(); conn.close()
            return await interaction.response.edit_message(content=f"💥 Перебор! {bj_fmt(p)} = **{pv}**\nПроиграли **{bet}$**.", embed=None, view=None)
        if pv == 21:
            c.execute("DELETE FROM blackjack_games WHERE user_id = ?", (self.user_id,)); conn.commit(); conn.close()
            await interaction.response.edit_message(content="21! Дилер играет…", embed=None, view=None)
            return await self.finish(interaction, p, d, deck, bet)
        c.execute("UPDATE blackjack_games SET player_cards = ?, deck = ? WHERE user_id = ?", (",".join(p), ",".join(deck), self.user_id))
        conn.commit(); conn.close()
        e = discord.Embed(title="🃏 Blackjack", color=discord.Color.green())
        e.add_field(name="Ваши", value=f"{bj_fmt(p)} = **{pv}**", inline=False)
        e.add_field(name="Дилер", value=f"{d[0]} ?", inline=False)
        e.add_field(name="Ставка", value=f"{bet}$", inline=False)
        await interaction.response.edit_message(embed=e, view=self)

    @discord.ui.button(label="✋ Стоп", style=discord.ButtonStyle.secondary)
    async def stand(self, interaction, button):
        if interaction.user.id != self.user_id:
            return await interaction.response.send_message("Не ваша игра.", ephemeral=True)
        conn = db(); c = conn.cursor()
        c.execute("SELECT bet, player_cards, dealer_cards, deck FROM blackjack_games WHERE user_id = ?", (self.user_id,))
        row = c.fetchone()
        if not row: conn.close(); return await interaction.response.send_message("Игра не найдена.", ephemeral=True)
        bet, pcards, dcards, deck = row
        p = pcards.split(","); d = dcards.split(","); deck = deck.split(",")
        c.execute("DELETE FROM blackjack_games WHERE user_id = ?", (self.user_id,)); conn.commit(); conn.close()
        await interaction.response.edit_message(content="Дилер играет…", embed=None, view=None)
        await self.finish(interaction, p, d, deck, bet)

    async def finish(self, interaction, p, d, deck, bet):
        while bj_value(d) < 17: d.append(deck.pop())
        pv = bj_value(p); dv = bj_value(d)
        # ИСПРАВЛЕНО: при выигрыше возвращаем ставку + выигрыш (2x), при ничьей — ставку (1x)
        if dv > 21:
            result = f"🎉 **Дилер перебрал!** {bj_fmt(p)}={pv} vs {bj_fmt(d)}={dv}\nВыиграли **{bet * 2}$**."
            update_balance(self.user_id, bet * 2)
        elif pv > dv:
            result = f"🎉 **Вы выиграли!** {bj_fmt(p)}={pv} vs {bj_fmt(d)}={dv}\nВыиграли **{bet * 2}$**."
            update_balance(self.user_id, bet * 2)
        elif pv == dv:
            result = f"🤝 **Ничья.** {bj_fmt(p)}={pv} vs {bj_fmt(d)}={dv}\nВозврат ставки."
            update_balance(self.user_id, bet)
        else:
            result = f"😢 **Вы проиграли.** {bj_fmt(p)}={pv} vs {bj_fmt(d)}={dv}\nПотеряли **{bet}$**."
        e = discord.Embed(title="🃏 Итог", description=result, color=discord.Color.gold())
        try: await interaction.edit_original_response(embed=e, view=None)
        except: await interaction.followup.send(embed=e)

@bot.command(name='blackjack')
async def blackjack(ctx, bet: int):
    if bet < 1 or bet > 100: return await ctx.send("❌ 1-100$.")
    if bj_get_count(ctx.author.id) >= 5: return await ctx.send("❌ 5 игр сегодня.")
    if get_balance(ctx.author.id) < bet: return await ctx.send(f"❌ Мало. Баланс: {get_balance(ctx.author.id)}$")
    conn = db(); c = conn.cursor()
    c.execute("SELECT user_id FROM blackjack_games WHERE user_id = ?", (ctx.author.id,))
    if c.fetchone(): conn.close(); return await ctx.send("❌ Уже активная игра.")
    deck = bj_new_deck()
    p = [deck.pop(), deck.pop()]; d = [deck.pop(), deck.pop()]
    if bj_value(p) == 21:
        update_balance(ctx.author.id, int(bet * 2.5)); bj_inc_count(ctx.author.id); conn.close()
        return await ctx.send(embed=discord.Embed(title="🃏 Блэкджек!", description=f"{bj_fmt(p)} = **21**\nВыиграли **{int(bet*2.5)}$** (3:2)!", color=discord.Color.gold()))
    c.execute("INSERT INTO blackjack_games (user_id, bet, player_cards, dealer_cards, deck) VALUES (?, ?, ?, ?, ?)",
              (ctx.author.id, bet, ",".join(p), ",".join(d), ",".join(deck)))
    conn.commit(); conn.close()
    update_balance(ctx.author.id, -bet); bj_inc_count(ctx.author.id)
    e = discord.Embed(title="🃏 Blackjack", color=discord.Color.green())
    e.add_field(name="Ваши", value=f"{bj_fmt(p)} = **{bj_value(p)}**", inline=False)
    e.add_field(name="Дилер", value=f"{d[0]} ?", inline=False)
    e.add_field(name="Ставка", value=f"{bet}$", inline=False)
    e.set_footer(text=f"Осталось: {5 - bj_get_count(ctx.author.id)}")
    await ctx.send(embed=e, view=BlackjackView(ctx.author.id))

# --- ЗАПУСК ---
bot.run(TOKEN)