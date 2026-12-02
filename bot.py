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
TICKET_CLOSED_CATEGORY_ID = 1577648577298300938
HEARING_CHANNEL_ID = 1445796989748121600
BOT_LOG_CHANNEL_ID = 1577611945622904913

VOICE_TRIGGER_ID = 1279890756701655112
VOICE_CATEGORY_ID = 1278790272461049866
TICKET_DELETE_ROLE_ID = 1284968166979539015

# --- БОТ ---
intents = discord.Intents.default()
intents.message_content = True
intents.members = True
bot = commands.Bot(command_prefix='!', intents=intents, help_command=None)

temp_voices = {}

# --- БД ---
def init_db():
    conn = sqlite3.connect(DB_PATH); c = conn.cursor()
    c.execute('''CREATE TABLE IF NOT EXISTS users (user_id INTEGER PRIMARY KEY, balance INTEGER DEFAULT 100, last_daily TEXT DEFAULT NULL)''')
    c.execute('''CREATE TABLE IF NOT EXISTS factions (name TEXT PRIMARY KEY, balance INTEGER DEFAULT 0)''')
    c.execute('''CREATE TABLE IF NOT EXISTS warns (id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, mod_id INTEGER, reason TEXT, active BOOLEAN DEFAULT 1, created_at TEXT DEFAULT NULL)''')
    c.execute('''CREATE TABLE IF NOT EXISTS contracts (id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT, reward INTEGER, taken_by INTEGER DEFAULT NULL, message_id INTEGER DEFAULT NULL)''')
    c.execute('''CREATE TABLE IF NOT EXISTS wars (id INTEGER PRIMARY KEY AUTOINCREMENT, leader1 INTEGER, leader2 INTEGER, territory TEXT DEFAULT NULL, active BOOLEAN DEFAULT 1)''')
    c.execute('''CREATE TABLE IF NOT EXISTS ticket_counter (id INTEGER PRIMARY KEY, last_number INTEGER DEFAULT 0)''')
    c.execute('''CREATE TABLE IF NOT EXISTS tickets (channel_id INTEGER PRIMARY KEY, user_id INTEGER, number INTEGER, status TEXT, accepted_by INTEGER DEFAULT NULL, created_at TEXT DEFAULT NULL)''')
    c.execute('''CREATE TABLE IF NOT EXISTS user_faction_info (id INTEGER PRIMARY KEY, name TEXT DEFAULT 'Пользовательская фракция', description TEXT DEFAULT 'Описание не задано.')''')
    conn.commit(); conn.close()

def db(): return sqlite3.connect(DB_PATH)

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
    if name is not None:
        c.execute("UPDATE user_faction_info SET name = ? WHERE id = 1", (name,))
    if description is not None:
        c.execute("UPDATE user_faction_info SET description = ? WHERE id = 1", (description,))
    conn.commit(); conn.close()

# --- ЛОГИ ---
async def bot_log(text):
    ch = bot.get_channel(BOT_LOG_CHANNEL_ID)
    if ch:
        try: await ch.send(f"📋 {text}")
        except: pass

# --- ПРОВЕРКИ ---
def has_any_role(m, ids):
    return any(discord.utils.get(m.roles, id=i) for i in ids)

def has_role(rid):
    async def p(ctx): return discord.utils.get(ctx.author.roles, id=rid) is not None
    return commands.check(p)

def has_any_of(*role_ids):
    async def p(ctx): return has_any_role(ctx.author, list(role_ids))
    return commands.check(p)

def is_project_team():
    async def p(ctx): return has_any_role(ctx.author, [PROJECT_ROLE_ID, S_MEMBER_ROLE_ID])
    return commands.check(p)

# Иерархические проверки (проект + S-Member всегда могут)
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
    if isinstance(error, commands.CommandNotFound):
        return
    if isinstance(error, commands.CheckFailure):
        try: await ctx.send(f"❌ У вас нет прав для `!{ctx.command.name}`. См. `!panel`.", delete_after=10)
        except: pass
        return
    if isinstance(error, commands.MissingRequiredArgument):
        try: await ctx.send(f"❌ Не хватает аргументов для `!{ctx.command.name}`. Использование: `!{ctx.command.name} {ctx.command.signature}`", delete_after=15)
        except: pass
        return
    if isinstance(error, commands.BadArgument):
        try: await ctx.send(f"❌ Неверный аргумент в `!{ctx.command.name}`. Проверьте синтаксис в `!panel`.", delete_after=15)
        except: pass
        return
    print(f"Ошибка команды {ctx.command}: {error}")

# --- СОБЫТИЯ ---
@bot.event
async def on_ready():
    init_db()
    bj_init_db()
    bot.add_view(TicketView())
    await restore_temp_voices()
    await bot.change_presence(activity=discord.Game(name="!panel - Все команды | Администратор"))
    print(f'Бот {bot.user} запущен!')

@bot.event
async def on_member_join(member):
    try:
        await member.send("Приветствую! Ты попал(а) на сервер GoneX, сервер является RP. Мы ждём твою квенту, потребуется помощь? Обратись в тикет! Мы ради вам!")
    except: pass
    await bot_log(f"Новый участник: {member.mention} ({member.id})")

async def restore_temp_voices():
    cat = bot.get_channel(VOICE_CATEGORY_ID)
    if not isinstance(cat, discord.CategoryChannel): return
    for vc in cat.voice_channels:
        owner = None
        for target, ow in vc.overwrites.items():
            if isinstance(target, discord.Member) and ow.manage_channels:
                owner = target; break
        if not owner: continue
        temp_voices[vc.id] = owner.id
        panel_exists = False
        try:
            async for msg in vc.history(limit=15):
                if msg.author.id == bot.user.id and msg.embeds and msg.embeds[0].title == "🎙️ Управление войсом":
                    panel_exists = True; break
        except: pass
        if not panel_exists:
            emb = discord.Embed(title="🎙️ Управление войсом", description="Используйте кнопки ниже.", color=discord.Color.blurple())
            emb.set_footer(text=f"Владелец: {owner.display_name}")
            try: await vc.send(embed=emb, view=VoiceControlView(vc.id, owner.id))
            except: pass

@bot.event
async def on_voice_state_update(member, before, after):
    if after.channel and after.channel.id == VOICE_TRIGGER_ID:
        if not has_any_role(member, [WHITELIST_ROLE_ID, PROJECT_ROLE_ID, S_MEMBER_ROLE_ID]):
            try: await member.send("❌ Для создания собственного войса нужна роль **Whitelist**.")
            except: pass
            return
        guild = member.guild
        for cid, oid in list(temp_voices.items()):
            if oid == member.id:
                ch = guild.get_channel(cid)
                if ch:
                    try: await member.move_to(ch)
                    except: pass
                    return
                else: temp_voices.pop(cid, None)
        cat_or_ch = guild.get_channel(VOICE_CATEGORY_ID)
        cat = cat_or_ch if isinstance(cat_or_ch, discord.CategoryChannel) else None
        wl_role = guild.get_role(WHITELIST_ROLE_ID)
        overwrites = {
            guild.default_role: discord.PermissionOverwrite(view_channel=False, connect=False),
            member: discord.PermissionOverwrite(view_channel=True, connect=True, send_messages=True, manage_channels=True),
        }
        if wl_role: overwrites[wl_role] = discord.PermissionOverwrite(view_channel=True, connect=True, send_messages=True)
        try:
            vc = await guild.create_voice_channel(f"🔊 {member.display_name}", category=cat, overwrites=overwrites)
        except Exception as e:
            print(f"Ошибка создания войса: {e}"); return
        temp_voices[vc.id] = member.id
        try: await member.move_to(vc)
        except: pass
        emb = discord.Embed(title="🎙️ Управление войсом", description="Используйте кнопки ниже.", color=discord.Color.blurple())
        emb.set_footer(text=f"Владелец: {member.display_name}")
        try: await vc.send(embed=emb, view=VoiceControlView(vc.id, member.id))
        except: pass
        await bot_log(f"Создан войс {vc.name} ({vc.id}) для {member.mention}")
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
                await bot_log(f"Удалён пустой войс {name} ({ch_id})")
        except: pass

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
    def __init__(self, vc_id, owner_id):
        super().__init__(timeout=None); self.vc_id = vc_id; self.owner_id = owner_id
    def _get_vc(self, interaction): return interaction.guild.get_channel(self.vc_id)
    async def _check_owner(self, interaction):
        if interaction.user.id != self.owner_id and not has_any_role(interaction.user, [PROJECT_ROLE_ID, S_MEMBER_ROLE_ID]):
            await interaction.response.send_message("❌ Только владелец войса.", ephemeral=True); return False
        return True
    @discord.ui.button(label="✏️ Название", style=discord.ButtonStyle.primary)
    async def rename(self, interaction, button):
        if not await self._check_owner(interaction): return
        vc = self._get_vc(interaction)
        if not vc: return await interaction.response.send_message("Канал не найден.", ephemeral=True)
        await interaction.response.send_modal(VoiceRenameModal(vc))
    @discord.ui.button(label="👢 Выгнать", style=discord.ButtonStyle.secondary)
    async def kick(self, interaction, button):
        if not await self._check_owner(interaction): return
        vc = self._get_vc(interaction)
        if not vc: return await interaction.response.send_message("Канал не найден.", ephemeral=True)
        await interaction.response.send_message("Кого выгнать?", view=VoiceKickView(vc), ephemeral=True)
    @discord.ui.button(label="🚫 Блок", style=discord.ButtonStyle.danger)
    async def ban(self, interaction, button):
        if not await self._check_owner(interaction): return
        vc = self._get_vc(interaction)
        if not vc: return await interaction.response.send_message("Канал не найден.", ephemeral=True)
        await interaction.response.send_message("Кому запретить вход?", view=VoiceBanView(vc), ephemeral=True)
    @discord.ui.button(label="📝 Описание", style=discord.ButtonStyle.secondary)
    async def desc(self, interaction, button):
        if not await self._check_owner(interaction): return
        vc = self._get_vc(interaction)
        if not vc: return await interaction.response.send_message("Канал не найден.", ephemeral=True)
        await interaction.response.send_modal(VoiceDescModal(vc))

# --- ПАНЕЛЬ ---
class PanelSelect(discord.ui.Select):
    def __init__(self, author):
        self.author = author
        options = []
        options.append(discord.SelectOption(label="👤 Пользователь", value="user", description="Экономика, инфо, игры, войс"))
        if has_any_role(author, [WHITELIST_ROLE_ID, ADMIN_ROLE_ID, PROJECT_ROLE_ID, S_MEMBER_ROLE_ID]):
            options.append(discord.SelectOption(label="🛡️ Администратор", value="admin", description="Варны, mute, тикеты, clear"))
        if has_any_role(author, [PROJECT_ROLE_ID, S_MEMBER_ROLE_ID]):
            options.append(discord.SelectOption(label="👑 Команда Проекта / S-Member", value="project", description="Управление доступами, кураторами, спец. ролями"))
        if has_any_role(author, [S_MEMBER_ROLE_ID, PROJECT_ROLE_ID]):
            options.append(discord.SelectOption(label="💎 S-Member", value="smember", description="smgive + все команды проекта"))
        if has_any_role(author, [EVENT_MASTER_ROLE_ID, PROJECT_ROLE_ID]):
            options.append(discord.SelectOption(label="🎉 Event Master", value="evm", description="evmhearing, evmpoll"))
        if has_any_role(author, [CURATOR_SYS_ID, PROJECT_ROLE_ID, S_MEMBER_ROLE_ID]):
            options.append(discord.SelectOption(label="⚙️ Куратор системных", value="cs", description="Деньги, лидеры, контракты, войны"))
        if has_any_role(author, [CURATOR_USER_ID, PROJECT_ROLE_ID, S_MEMBER_ROLE_ID]):
            options.append(discord.SelectOption(label="🎭 Куратор пользовательских", value="cu", description="Лидеры, замы, войны"))
        if has_any_role(author, [CURATOR_ADMIN_ID, PROJECT_ROLE_ID, S_MEMBER_ROLE_ID]):
            options.append(discord.SelectOption(label="🧑‍⚖️ Куратор админов", value="ca", description="Админы, варны"))
        if discord.utils.get(author.roles, id=ROLE_BRC):
            options.append(discord.SelectOption(label="🐆 Снежные Барсы", value="brc", description="Контракты, казна, invite, kick"))
        if discord.utils.get(author.roles, id=ROLE_AS):
            options.append(discord.SelectOption(label="🗡️ Ас-Сайф", value="as", description="Казна, invite, kick"))
        if discord.utils.get(author.roles, id=ROLE_KANG):
            options.append(discord.SelectOption(label="🔥 KANG", value="kang", description="Казна, invite, kick"))
        if discord.utils.get(author.roles, id=USER_FACTION_ROLE_ID):
            options.append(discord.SelectOption(label="🏴 Пользовательская фракция", value="user_f", description="Казна, invite, kick, roster, name/desc"))
        super().__init__(placeholder="Выберите раздел…", min_values=1, max_values=1, options=options)

    async def callback(self, interaction: discord.Interaction):
        if interaction.user.id != self.author.id:
            return await interaction.response.send_message("Это меню не для вас.", ephemeral=True)
        v = self.values[0]
        texts = {
            "user": (
                "👤 **Пользователь**\n\n"
                "**💰 Экономика:**\n"
                "`!balance` — ваш баланс\n"
                "`!pay @user 100 Причина` — перевести деньги\n"
                "`!daily` — бонус +10$ раз в 24ч\n"
                "`!rich` — топ-10 богатых\n\n"
                "**ℹ️ Информация:**\n"
                "`!profile [@user]` — карточка игрока\n"
                "`!serverinfo` — инфо о сервере\n"
                "`!ping` — пинг бота\n\n"
                "**🎮 Игры:**\n"
                "`!blackjack 50` — блэкджек (1–100$, 5 раз/день)\n"
                "`!saper` — сапёр 5×5\n\n"
                "**🎙️ Временный войс:**\n"
                f"Зайдите в <#{VOICE_TRIGGER_ID}> — бот создаст личный войс с панелью управления.\n"
                "Кнопки: ✏️ название · 👢 выгнать · 🚫 блок · 📝 описание.\n"
                "Доступ: Whitelist + владелец. Удаляется автоматически."
            ),
            "admin": (
                "🛡️ **Администратор**\n\n"
                "**⚠️ Варны:**\n"
                "`!warn @user Причина` — выдать варн (3 / 5 с VIP)\n"
                "`!remwarn @user Причина` — снять последний варн\n"
                "`!warns` — топ-10 нарушителей\n"
                "`!history @user` — история варнов\n\n"
                "**🔇 Модерация:**\n"
                "`!mute @user 10m Причина` — таймаут (s/m/h/d, до 28д)\n"
                "`!unmute @user` — снять таймаут\n"
                "`!clear 20` — удалить 1–100 сообщений\n\n"
                "**🎫 Тикеты:**\n"
                "`!ticketmanager` — панель тикетов\n"
                "`!ticketstats` — статистика\n"
                "`!closeticket` — закрыть (внутри тикета)\n"
                "`!deleteticket` — удалить (спец. роль)\n"
                "`!checkticket` / `!acceptticket @user` / `!deacceptticket` / `!tickethelp`\n\n"
                "**Кнопки в тикете:** ✅ Взять · 🔒 Закрыть · 🔓 Открыть · 🗑️ Удалить"
            ),
            "project": (
                "👑 **Команда Проекта / S-Member**\n\n"
                "**📋 Списки:**\n"
                "`!ocurslist` — кураторы системных\n"
                "`!oadminlist` — администраторы\n"
                "`!curlist` — все кураторы\n\n"
                "**⚙️ Выдача доступов:**\n"
                "`!oaddcs @user` / `!oremcs @user` — куратор системных\n"
                "`!oaddcu @user` / `!oremcu @user` — куратор пользовательских\n"
                "`!oaddca @user` / `!oremca @user` — куратор админов\n"
                "`!oaddsm @user` / `!oremsm @user` — S-Member\n"
                "`!oevmgive @user` / `!oevmrem @user` — Event Master\n\n"
                "**📨 Рассылка:**\n"
                "`!dmwhitelist` — рассылка в ЛС всем без Whitelist"
            ),
            "smember": (
                "💎 **S-Member**\n\n"
                "`!smgive @user 500 Причина` — выдать деньги\n"
                "Все команды `!o…` (проекта) доступны"
            ),
            "evm": (
                "🎉 **Event Master**\n\n"
                "`!evmhearing Текст` — слухи по рации (можно с фото)\n"
                "`!evmpoll Вопрос | Вариант1 | Вариант2` — опрос (2–10 вариантов)"
            ),
            "cs": (
                "⚙️ **Куратор системных**\n\n"
                "**💰 Казна:**\n"
                "`!csaddmoney_brc 1000` / `_as` / `_kang` — добавить в казну\n\n"
                "**👑 Лидеры:**\n"
                "`!csleaders` — список лидеров\n"
                "`!csgiveleader_brc @user` / `_as` / `_kang` — выдать лидера\n"
                "`!csgivedeputy_brc @user` / `_as` / `_kang` — выдать зама\n"
                "`!csremoveleader @user` — снять лидера/зама/фракцию\n\n"
                "**📄 Контракты:**\n"
                "`!addcontract_brc Название 500` — создать контракт\n\n"
                "**⚔️ Войны:**\n"
                "`!cswars` — активные войны\n"
                "`!cswar @leader1 @leader2` — разрешить войну\n"
                "`!csoffwar @leader1 @leader2` — остановить войну\n\n"
                "**📊 Статистика:**\n"
                "`!factionstats` — статы всех фракций"
            ),
            "cu": (
                "🎭 **Куратор пользовательских**\n\n"
                "`!cugiveleader @user` — выдать лидера\n"
                "`!cugivezleader @user` — выдать зама\n"
                "`!curemoveleader-z @user` — снять роли\n\n"
                "`!cuwars` — активные войны\n"
                "`!cuwar @leader1 @leader2 Территория` — разрешить войну\n"
                "`!cuoffwar @leader1 @leader2` — остановить\n\n"
                "`!factionstats` — статистика фракций"
            ),
            "ca": (
                "🧑‍⚖️ **Куратор админов**\n\n"
                "`!caaddadmin @user` — выдать админку\n"
                "`!caremadmin @user` — снять админку\n"
                "`!calistadmin` — список админов\n\n"
                "`!cawarn @user Причина` — варн админу\n"
                "`!caremwarn @user Причина` — снять варн"
            ),
            "brc": (
                "🐆 **Снежные Барсы**\n\n"
                "**💼 Всем участникам:**\n"
                "`!balance_brc` — казна\n"
                "`!pay_brc 100` — перевести в казну\n"
                "`!contracts_brc` — список контрактов\n"
                "`!acceptcontract_brc 1` — взять контракт\n"
                "`!mp_brc` — события фракции\n\n"
                "**👑 Лидеру / заму:**\n"
                "`!take_brc 100` — взять из казны\n"
                "`!invite_brc @user` — принять\n"
                "`!kick_brc @user` — исключить\n"
                "`!mpcreate_brc Текст` — создать событие"
            ),
            "as": (
                "🗡️ **Ас-Сайф**\n\n"
                "`!balance_as` — казна\n"
                "`!pay_as 100` — в казну\n"
                "`!mp_as` — события\n\n"
                "**Лидер/зам:**\n"
                "`!take_as 100` · `!invite_as @user` · `!kick_as @user` · `!mpcreate_as Текст`"
            ),
            "kang": (
                "🔥 **KANG**\n\n"
                "`!balance_kang` — казна\n"
                "`!pay_kang 100` — в казну\n"
                "`!mp_kang` — события\n\n"
                "**Лидер/зам:**\n"
                "`!take_kang 100` · `!invite_kang @user` · `!kick_kang @user` · `!mpcreate_kang Текст`"
            ),
            "user_f": (
                "🏴 **Пользовательская фракция**\n\n"
                "**💼 Всем участникам:**\n"
                "`!balance_user` — казна\n"
                "`!pay_user 100` — в казну\n"
                "`!faction_info` — инфо о фракции\n"
                "`!roster` — состав (лидер/зам)\n\n"
                "**👑 Лидеру / заму:**\n"
                "`!take_user 100` — снять из казны\n"
                "`!invite_user @user` — принять в фракцию\n"
                "`!kick_user @user` — исключить\n\n"
                "**⭐ Только лидеру:**\n"
                "`!faction_setname Название` — переименовать (до 60 симв.)\n"
                "`!faction_setdesc Описание` — изменить описание (до 500 симв.)"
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
        description="Выберите раздел в меню ниже. Показываются только доступные вам разделы.",
        color=discord.Color.blurple())
    e.set_footer(text="Бот Администратор • GoneX RP")
    await ctx.send(embed=e, view=PanelView(ctx.author))

# --- ПОЛЬЗОВАТЕЛЬСКИЕ ---
@bot.command(name='balance')
async def balance(ctx):
    await ctx.send(f"💰 {ctx.author.mention}, ваш баланс: **{get_balance(ctx.author.id)}$**")

@bot.command(name='pay')
async def pay(ctx, target: discord.Member, amount: int, *, reason: str):
    if amount <= 0: return await ctx.send("Сумма должна быть положительной.")
    if get_balance(ctx.author.id) < amount: return await ctx.send("Недостаточно средств.")
    update_balance(ctx.author.id, -amount); update_balance(target.id, amount)
    await ctx.send(f"✅ {ctx.author.mention} перевёл **{amount}$** {target.mention}. Причина: {reason}")
    await bot_log(f"Перевод: {ctx.author.mention} → {target.mention} | {amount}$ | {reason}")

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
                return await ctx.send(f"⏳ {ctx.author.mention}, следующий бонус через **{str(rem).split('.')[0]}**.")
        except: pass
    c.execute("UPDATE users SET balance = balance + 10, last_daily = ? WHERE user_id = ?", (now.isoformat(), ctx.author.id))
    conn.commit(); conn.close()
    await ctx.send(f"🎁 {ctx.author.mention} получил **+10$**! Баланс: **{get_balance(ctx.author.id)}$**")

@bot.command(name='rich')
async def rich(ctx):
    conn = db(); c = conn.cursor()
    c.execute("SELECT user_id, balance FROM users ORDER BY balance DESC LIMIT 10")
    rows = c.fetchall(); conn.close()
    if not rows: return await ctx.send("Пока никого нет.")
    lines = []
    for i, (uid, bal) in enumerate(rows, 1):
        m = ctx.guild.get_member(uid)
        lines.append(f"`{i}.` {m.mention if m else uid} — **{bal}$**")
    await ctx.send(embed=discord.Embed(title="💰 Топ-10 богатейших", description="\n".join(lines), color=discord.Color.gold()))

@bot.command(name='ping')
async def ping(ctx):
    await ctx.send(f"🏓 Понг! Задержка: **{round(bot.latency * 1000)} мс**")

@bot.command(name='serverinfo')
async def serverinfo(ctx):
    g = ctx.guild
    e = discord.Embed(title=f"📊 {g.name}", color=discord.Color.blurple())
    e.add_field(name="Участники", value=g.member_count, inline=True)
    e.add_field(name="Бусты", value=f"{g.premium_subscription_count} (ур. {g.premium_tier})", inline=True)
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
    if not secs: return await ctx.send("❌ Формат: `10s`, `10m`, `10h`, `10d`.")
    if secs > 28 * 86400: return await ctx.send("❌ Максимум 28 дней.")
    if secs < 1: return await ctx.send("❌ Слишком мало.")
    try:
        await member.timeout(timedelta(seconds=secs), reason=f"{ctx.author}: {reason}")
    except Exception as ex:
        return await ctx.send(f"❌ Ошибка: {ex}")
    await ctx.send(f"🔇 {member.mention} получил таймаут на **{duration}**.\nПричина: {reason}")
    await bot_log(f"mute: {ctx.author.mention} → {member.mention} | {duration} | {reason}")

@bot.command(name='unmute')
@has_any_of(ADMIN_ROLE_ID, CURATOR_ADMIN_ID, PROJECT_ROLE_ID, S_MEMBER_ROLE_ID)
async def unmute_cmd(ctx, member: discord.Member):
    try:
        await member.timeout(None, reason=f"{ctx.author}: снятие таймаута")
        await ctx.send(f"🔊 С {member.mention} снят таймаут.")
        await bot_log(f"unmute: {ctx.author.mention} снял с {member.mention}")
    except Exception as ex:
        await ctx.send(f"❌ Ошибка: {ex}")

# --- S-MEMBER ---
@bot.command(name='smgive')
async def sm_give(ctx, member: discord.Member, amount: int, *, reason: str = "не указана"):
    if not has_any_role(ctx.author, [S_MEMBER_ROLE_ID, PROJECT_ROLE_ID]):
        return await ctx.send("❌ Нет прав.")
    if amount <= 0: return await ctx.send("Сумма должна быть положительной.")
    update_balance(member.id, amount)
    await ctx.send(f"✅ {ctx.author.mention} выдал **{amount}$** {member.mention}. Причина: {reason}")
    await bot_log(f"smgive: {ctx.author.mention} → {member.mention} | {amount}$")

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
    e.add_field(name="🎭 Пользовательских", value="\n".join(uc) if uc else "Нет", inline=False)
    e.add_field(name="🧑‍⚖️ Админов", value="\n".join(ac) if ac else "Нет", inline=False)
    await ctx.send(embed=e)

@bot.command(name='oaddcs')
@is_project_team()
async def o_add_cs(ctx, m: discord.Member):
    await m.add_roles(ctx.guild.get_role(CURATOR_SYS_ID))
    await ctx.send(f"✅ {m.mention} — Куратор системных.")
    await bot_log(f"oaddcs: {ctx.author.mention} выдал {m.mention}")

@bot.command(name='oremcs')
@is_project_team()
async def o_rem_cs(ctx, m: discord.Member):
    await m.remove_roles(ctx.guild.get_role(CURATOR_SYS_ID))
    await ctx.send(f"❌ У {m.mention} забран доступ.")

@bot.command(name='oaddcu')
@is_project_team()
async def o_add_cu(ctx, m: discord.Member):
    await m.add_roles(ctx.guild.get_role(CURATOR_USER_ID))
    await ctx.send(f"✅ {m.mention} — Куратор пользовательских.")

@bot.command(name='oremcu')
@is_project_team()
async def o_rem_cu(ctx, m: discord.Member):
    await m.remove_roles(ctx.guild.get_role(CURATOR_USER_ID))
    await ctx.send(f"❌ У {m.mention} забран доступ.")

@bot.command(name='oaddca')
@is_project_team()
async def o_add_ca(ctx, m: discord.Member):
    await m.add_roles(ctx.guild.get_role(CURATOR_ADMIN_ID))
    await ctx.send(f"✅ {m.mention} — Куратор админов.")

@bot.command(name='oremca')
@is_project_team()
async def o_rem_ca(ctx, m: discord.Member):
    await m.remove_roles(ctx.guild.get_role(CURATOR_ADMIN_ID))
    await ctx.send(f"❌ У {m.mention} забран доступ.")

@bot.command(name='oaddsm')
@is_project_team()
async def o_add_sm(ctx, m: discord.Member):
    await m.add_roles(ctx.guild.get_role(S_MEMBER_ROLE_ID))
    await ctx.send(f"✅ {m.mention} — S-Member.")
    await bot_log(f"oaddsm: {ctx.author.mention} выдал {m.mention}")

@bot.command(name='oremsm')
@is_project_team()
async def o_rem_sm(ctx, m: discord.Member):
    await m.remove_roles(ctx.guild.get_role(S_MEMBER_ROLE_ID))
    await ctx.send(f"❌ У {m.mention} забран S-Member.")

@bot.command(name='oevmgive')
@is_project_team()
async def o_evm_give(ctx, m: discord.Member):
    await m.add_roles(ctx.guild.get_role(EVENT_MASTER_ROLE_ID))
    await ctx.send(f"✅ {m.mention} — Event Master.")

@bot.command(name='oevmrem')
@is_project_team()
async def o_evm_rem(ctx, m: discord.Member):
    await m.remove_roles(ctx.guild.get_role(EVENT_MASTER_ROLE_ID))
    await ctx.send(f"❌ У {m.mention} забран Event Master.")

# --- КУРАТОР СИСТЕМНЫХ ---
@bot.command(name='csaddmoney_brc')
@curator_sys_check()
async def cs_add_money_brc(ctx, amount: int):
    update_faction_balance("Снежные Барсы", amount)
    await ctx.send(f"💸 Казна Барсов +{amount}$. Текущий: {get_faction_balance('Снежные Барсы')}$")

@bot.command(name='csaddmoney_as')
@curator_sys_check()
async def cs_add_money_as(ctx, amount: int):
    update_faction_balance("Ас-Сайф", amount)
    await ctx.send(f"💸 Казна Ас-Сайф +{amount}$. Текущий: {get_faction_balance('Ас-Сайф')}$")

@bot.command(name='csaddmoney_kang')
@curator_sys_check()
async def cs_add_money_kang(ctx, amount: int):
    update_faction_balance("KANG", amount)
    await ctx.send(f"💸 Казна KANG +{amount}$. Текущий: {get_faction_balance('KANG')}$")

@bot.command(name='addcontract_brc')
@curator_sys_check()
async def add_contract_brc(ctx, title: str, reward: int):
    conn = db(); c = conn.cursor()
    c.execute("INSERT INTO contracts (title, reward) VALUES (?, ?)", (title, reward))
    cid = c.lastrowid; conn.commit(); conn.close()
    ch = bot.get_channel(CONTRACT_CHANNEL_ID)
    if not ch: return await ctx.send("❌ Канал не найден.")
    emb = discord.Embed(title=f"📄 Контракт #{cid}", description=f"**{title}**\nНаграда: **{reward}$**\nСтатус: 🟢 свободен", color=discord.Color.green())
    emb.set_footer(text=f"Взять: !acceptcontract_brc {cid}")
    msg = await ch.send(embed=emb)
    conn = db(); c = conn.cursor()
    c.execute("UPDATE contracts SET message_id = ? WHERE id = ?", (msg.id, cid)); conn.commit(); conn.close()
    await ctx.send(f"✅ Контракт #{cid} создан.")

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

@bot.command(name='csgiveleader_as')
@curator_sys_check()
async def cs_gl_as(ctx, m: discord.Member):
    await m.add_roles(ctx.guild.get_role(LEADER_SYS_ID), ctx.guild.get_role(ROLE_AS))
    await ctx.send(f"👑 {m.mention} — Лидер Ас-Сайф.")

@bot.command(name='csgiveleader_kang')
@curator_sys_check()
async def cs_gl_kang(ctx, m: discord.Member):
    await m.add_roles(ctx.guild.get_role(LEADER_SYS_ID), ctx.guild.get_role(ROLE_KANG))
    await ctx.send(f"👑 {m.mention} — Лидер KANG.")

# НОВОЕ: выдача замов
@bot.command(name='csgivedeputy_brc')
@curator_sys_check()
async def cs_gd_brc(ctx, m: discord.Member):
    await m.add_roles(ctx.guild.get_role(DEPUTY_SYS_ID), ctx.guild.get_role(ROLE_BRC))
    await ctx.send(f"🥈 {m.mention} — Зам лидера Барсов.")

@bot.command(name='csgivedeputy_as')
@curator_sys_check()
async def cs_gd_as(ctx, m: discord.Member):
    await m.add_roles(ctx.guild.get_role(DEPUTY_SYS_ID), ctx.guild.get_role(ROLE_AS))
    await ctx.send(f"🥈 {m.mention} — Зам лидера Ас-Сайф.")

@bot.command(name='csgivedeputy_kang')
@curator_sys_check()
async def cs_gd_kang(ctx, m: discord.Member):
    await m.add_roles(ctx.guild.get_role(DEPUTY_SYS_ID), ctx.guild.get_role(ROLE_KANG))
    await ctx.send(f"🥈 {m.mention} — Зам лидера KANG.")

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
    if not w: return await ctx.send("⚔️ Действующих войн нет.")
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
    await ctx.send(f"⚔️ Война {l1.mention} ⚔️ {l2.mention} разрешена.")

@bot.command(name='csoffwar')
@curator_sys_check()
async def cs_offwar(ctx, l1: discord.Member, l2: discord.Member):
    conn = db(); c = conn.cursor()
    c.execute("UPDATE wars SET active = 0 WHERE leader1 = ? AND leader2 = ?", (l1.id, l2.id)); conn.commit(); conn.close()
    await ctx.send(f"🕊️ Война {l1.mention} ⚔️ {l2.mention} запрещена.")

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
    await ctx.send(f"🥈 {m.mention} — Зам лидера польз. фракции.")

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
    if not w: return await ctx.send("⚔️ Действующих войн нет.")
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
    await ctx.send(f"⚔️ Война {l1.mention} ⚔️ {l2.mention} за **{territory}**.")

@bot.command(name='cuoffwar')
@curator_user_check()
async def cu_offwar(ctx, l1: discord.Member, l2: discord.Member):
    conn = db(); c = conn.cursor()
    c.execute("UPDATE wars SET active = 0 WHERE leader1 = ? AND leader2 = ?", (l1.id, l2.id)); conn.commit(); conn.close()
    await ctx.send(f"🕊️ Война {l1.mention} ⚔️ {l2.mention} запрещена.")

# --- КУРАТОР АДМИНОВ ---
@bot.command(name='caaddadmin')
@curator_admin_check()
async def ca_add(ctx, m: discord.Member):
    await m.add_roles(ctx.guild.get_role(ADMIN_ROLE_ID))
    await ctx.send(f"✅ {m.mention} — Администратор.")
    await bot_log(f"caaddadmin: {ctx.author.mention} выдал {m.mention}")

@bot.command(name='caremadmin')
@curator_admin_check()
async def ca_rem(ctx, m: discord.Member):
    await m.remove_roles(ctx.guild.get_role(ADMIN_ROLE_ID))
    await ctx.send(f"❌ У {m.mention} забран доступ.")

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
    if ch:
        await ch.send(f"Администратор {ctx.author.mention} выдал предупреждение администратору {member.mention}\nПричина : \"{reason}\"\nАдминистратор имеет {cnt}/{max_w} предупреждений.")
    if cnt >= max_w:
        await member.remove_roles(ctx.guild.get_role(ADMIN_ROLE_ID), reason=f"{max_w}/{max_w} варнов")
        await ctx.send(f"🚫 {member.mention} получил {cnt}/{max_w} варнов и снят с админа.")
    else:
        await ctx.send(f"⚠️ {member.mention} получил варн ({cnt}/{max_w}). Причина: {reason}")

@bot.command(name='caremwarn')
@curator_admin_check()
async def ca_remwarn(ctx, member: discord.Member, *, reason: str):
    conn = db(); c = conn.cursor()
    c.execute("SELECT id FROM warns WHERE user_id = ? AND active = 1 ORDER BY id DESC LIMIT 1", (member.id,))
    row = c.fetchone()
    if not row: conn.close(); return await ctx.send(f"❌ У {member.mention} нет активных варнов.")
    c.execute("UPDATE warns SET active = 0 WHERE id = ?", (row[0],)); conn.commit(); conn.close()
    await ctx.send(f"✅ С {member.mention} снят варн. Причина: {reason}")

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
    if ch:
        await ch.send(f"Администратор {ctx.author.mention} выдал предупреждение {member.mention}\nПричина : \"{reason}\"\nИгрок имеет {cnt}/{max_w} предупреждений.")
    if cnt >= max_w:
        rr = [r for r in member.roles if r.name != "@everyone" and not r.managed]
        if rr: await member.remove_roles(*rr, reason=f"{max_w}/{max_w} варнов")
        await ctx.send(f"🚫 {member.mention} получил {cnt}/{max_w} варнов и лишён всех ролей.")
    else:
        await ctx.send(f"✅ {member.mention} получил предупреждение ({cnt}/{max_w}). Причина: {reason}")

@bot.command(name='remwarn')
@admin_check()
async def rem_warn_user(ctx, member: discord.Member, *, reason: str):
    conn = db(); c = conn.cursor()
    c.execute("SELECT id FROM warns WHERE user_id = ? AND active = 1 ORDER BY id DESC LIMIT 1", (member.id,))
    row = c.fetchone()
    if not row: conn.close(); return await ctx.send(f"❌ У {member.mention} нет активных варнов.")
    c.execute("UPDATE warns SET active = 0 WHERE id = ?", (row[0],)); conn.commit(); conn.close()
    ch = bot.get_channel(WARN_LOG_CHANNEL_ID)
    if ch: await ch.send(f"Администратор {ctx.author.mention} снял предупреждение с {member.mention}\nПричина : \"{reason}\"")
    await ctx.send(f"✅ С {member.mention} снят варн. Причина: {reason}")

@bot.command(name='warns')
@admin_check()
async def warns_top(ctx):
    conn = db(); c = conn.cursor()
    c.execute("SELECT user_id, COUNT(*) as cnt FROM warns WHERE active = 1 GROUP BY user_id ORDER BY cnt DESC LIMIT 10")
    rows = c.fetchall(); conn.close()
    if not rows: return await ctx.send("✅ Активных варнов нет.")
    lines = []
    for i, (uid, cnt) in enumerate(rows, 1):
        m = ctx.guild.get_member(uid)
        lines.append(f"`{i}.` {m.mention if m else uid} — **{cnt}** варн(ов)")
    await ctx.send(embed=discord.Embed(title="⚠️ Топ нарушителей", description="\n".join(lines), color=discord.Color.red()))

@bot.command(name='history')
@admin_check()
async def history(ctx, member: discord.Member):
    conn = db(); c = conn.cursor()
    c.execute("SELECT mod_id, reason, active, created_at FROM warns WHERE user_id = ? ORDER BY id DESC", (member.id,))
    rows = c.fetchall(); conn.close()
    if not rows: return await ctx.send(f"📜 У {member.mention} нет истории варнов.")
    lines = []
    for mod_id, reason, active, created in rows:
        m = ctx.guild.get_member(mod_id)
        status = "🔴 активен" if active else "🟢 снят"
        date = created[:10] if created else "—"
        lines.append(f"{status} | {date} | {m.mention if m else mod_id} | {reason}")
    e = discord.Embed(title=f"📜 История варнов {member.display_name}", description="\n".join(lines[:20]), color=discord.Color.orange())
    await ctx.send(embed=e)

@bot.command(name='clear')
@admin_check()
async def clear(ctx, amount: int):
    if amount < 1 or amount > 100:
        return await ctx.send("Введите число от 1 до 100.")
    deleted = await ctx.channel.purge(limit=amount + 1)
    await ctx.send(f"🧹 Удалено {len(deleted) - 1} сообщений.", delete_after=5)

# --- ТИКЕТЫ ---
TICKET_HELP_TEXT = ("# 🎫 Добро пожаловать в ваш тикет!\n\n"
                    "**Инструкция:**\n"
                    "1. Ознакомьтесь с каналами <#1278079345067425883> и <#1283008960705724437>.\n"
                    "2. Скопируйте форму прохода из канала <#1279891904032669888> (первое сообщение).\n"
                    "3. Заполните анкету в канале <#1284953074292490312>.\n\n"
                    "**Далее:**\n"
                    "• Опишите суть вашего вопроса в этом канале.\n"
                    "• Дождитесь ответа администратора.")

class TicketControlView(discord.ui.View):
    def __init__(self): super().__init__(timeout=None)

    @discord.ui.button(label="✅ Взять тикет", style=discord.ButtonStyle.success, custom_id="ticket_accept")
    async def accept(self, interaction, button):
        if not has_any_role(interaction.user, [ADMIN_ROLE_ID, PROJECT_ROLE_ID, S_MEMBER_ROLE_ID]):
            return await interaction.response.send_message("❌ Нет прав.", ephemeral=True)
        conn = db(); c = conn.cursor()
        c.execute("SELECT user_id, number, status, accepted_by FROM tickets WHERE channel_id = ?", (interaction.channel.id,))
        row = c.fetchone()
        if not row:
            conn.close()
            return await interaction.response.send_message("❌ Это не тикет.", ephemeral=True)
        uid, num, status, accepted_by = row
        if status == "closed":
            conn.close()
            return await interaction.response.send_message("❌ Тикет закрыт. Сначала откройте его.", ephemeral=True)
        if accepted_by:
            conn.close()
            return await interaction.response.send_message(f"❌ Тикет уже взят <@{accepted_by}>.", ephemeral=True)
        c.execute("UPDATE tickets SET status = 'accepted', accepted_by = ? WHERE channel_id = ?", (interaction.user.id, interaction.channel.id))
        conn.commit(); conn.close()
        cat = interaction.guild.get_channel(TICKET_ACCEPTED_CATEGORY_ID)
        await interaction.channel.edit(name=f"ticket-accepted-{num:05d}", category=cat)
        await interaction.response.send_message(f"✅ Тикет взят {interaction.user.mention}.")
        await bot_log(f"Тикет #{num:05d} взят {interaction.user.mention}")

    @discord.ui.button(label="🔒 Закрыть", style=discord.ButtonStyle.danger, custom_id="ticket_close")
    async def close(self, interaction, button):
        if not has_any_role(interaction.user, [ADMIN_ROLE_ID, PROJECT_ROLE_ID, S_MEMBER_ROLE_ID]):
            return await interaction.response.send_message("❌ Нет прав.", ephemeral=True)
        conn = db(); c = conn.cursor()
        c.execute("SELECT user_id, number, status FROM tickets WHERE channel_id = ?", (interaction.channel.id,))
        row = c.fetchone()
        if not row:
            conn.close()
            return await interaction.response.send_message("❌ Это не тикет.", ephemeral=True)
        uid, num, status = row
        if status == "closed":
            conn.close()
            return await interaction.response.send_message("❌ Тикет уже закрыт.", ephemeral=True)
        c.execute("UPDATE tickets SET status = 'closed' WHERE channel_id = ?", (interaction.channel.id,))
        conn.commit(); conn.close()
        cat = interaction.guild.get_channel(TICKET_CLOSED_CATEGORY_ID)
        user = interaction.guild.get_member(uid)
        ow = {
            interaction.guild.default_role: discord.PermissionOverwrite(read_messages=False),
            user: discord.PermissionOverwrite(read_messages=True, send_messages=False) if user else None,
            interaction.guild.get_role(ADMIN_ROLE_ID): discord.PermissionOverwrite(read_messages=True, send_messages=True),
            interaction.guild.get_role(PROJECT_ROLE_ID): discord.PermissionOverwrite(read_messages=True, send_messages=True),
            interaction.guild.get_role(S_MEMBER_ROLE_ID): discord.PermissionOverwrite(read_messages=True, send_messages=True),
            interaction.guild.get_role(TICKET_DELETE_ROLE_ID): discord.PermissionOverwrite(read_messages=True, send_messages=True),
        }
        ow = {k: v for k, v in ow.items() if v is not None}
        await interaction.channel.edit(name=f"ticket-closed-{num:05d}", category=cat, overwrites=ow)
        await interaction.response.send_message(f"🔒 Тикет закрыт.")
        await bot_log(f"Тикет #{num:05d} закрыт {interaction.user.mention}")

    @discord.ui.button(label="🔓 Открыть тикет", style=discord.ButtonStyle.primary, custom_id="ticket_reopen")
    async def reopen_ticket(self, interaction, button):
        conn = db(); c = conn.cursor()
        c.execute("SELECT user_id, number, status, accepted_by FROM tickets WHERE channel_id = ?", (interaction.channel.id,))
        row = c.fetchone()
        if not row:
            conn.close()
            return await interaction.response.send_message("❌ Это не тикет.", ephemeral=True)
        uid, num, status, accepted_by = row
        is_owner = interaction.user.id == uid
        is_staff = has_any_role(interaction.user, [ADMIN_ROLE_ID, PROJECT_ROLE_ID, S_MEMBER_ROLE_ID])
        if not (is_owner or is_staff):
            conn.close()
            return await interaction.response.send_message("❌ Нет прав.", ephemeral=True)
        if status != "closed":
            conn.close()
            return await interaction.response.send_message("❌ Тикет не закрыт.", ephemeral=True)
        new_status = 'accepted' if accepted_by else 'open'
        c.execute("UPDATE tickets SET status = ? WHERE channel_id = ?", (new_status, interaction.channel.id))
        conn.commit(); conn.close()
        cat_id = TICKET_ACCEPTED_CATEGORY_ID if new_status == 'accepted' else TICKET_FREE_CATEGORY_ID
        cat = interaction.guild.get_channel(cat_id)
        user = interaction.guild.get_member(uid)
        ow = {
            interaction.guild.default_role: discord.PermissionOverwrite(read_messages=False),
            user: discord.PermissionOverwrite(read_messages=True, send_messages=True, attach_files=True) if user else None,
            interaction.guild.get_role(ADMIN_ROLE_ID): discord.PermissionOverwrite(read_messages=True, send_messages=True),
            interaction.guild.get_role(PROJECT_ROLE_ID): discord.PermissionOverwrite(read_messages=True, send_messages=True),
            interaction.guild.get_role(S_MEMBER_ROLE_ID): discord.PermissionOverwrite(read_messages=True, send_messages=True),
            interaction.guild.get_role(TICKET_DELETE_ROLE_ID): discord.PermissionOverwrite(read_messages=True, send_messages=True),
        }
        ow = {k: v for k, v in ow.items() if v is not None}
        prefix = "ticket-accepted" if new_status == 'accepted' else "ticket-A"
        await interaction.channel.edit(name=f"{prefix}{num:05d}", category=cat, overwrites=ow)
        await interaction.response.send_message("🔓 Тикет открыт.")
        emb = discord.Embed(title="🔓 Тикет открыт", description=f"{user.mention if user else 'Участник'}, тикет снова активен.", color=discord.Color.green())
        await interaction.channel.send(embed=emb, view=TicketControlView())
        await bot_log(f"Тикет #{num:05d} переоткрыт {interaction.user.mention}")

    @discord.ui.button(label="🗑️ Удалить", style=discord.ButtonStyle.secondary, custom_id="ticket_delete")
    async def delete_ticket(self, interaction, button):
        has_delete = discord.utils.get(interaction.user.roles, id=TICKET_DELETE_ROLE_ID) is not None
        has_admin = has_any_role(interaction.user, [PROJECT_ROLE_ID, S_MEMBER_ROLE_ID])
        if not (has_delete or has_admin):
            return await interaction.response.send_message("❌ Нет прав для удаления тикета.", ephemeral=True)
        conn = db(); c = conn.cursor()
        c.execute("SELECT number FROM tickets WHERE channel_id = ?", (interaction.channel.id,))
        row = c.fetchone()
        if not row:
            conn.close()
            return await interaction.response.send_message("❌ Это не тикет.", ephemeral=True)
        num = row[0]
        c.execute("DELETE FROM tickets WHERE channel_id = ?", (interaction.channel.id,))
        conn.commit(); conn.close()
        await interaction.response.send_message("🗑️ Удаляю тикет…")
        await bot_log(f"Тикет #{num:05d} УДАЛЁН {interaction.user.mention}")
        await asyncio.sleep(2)
        try: await interaction.channel.delete()
        except: pass
    def __init__(self): super().__init__(timeout=None)

    @discord.ui.button(label="✅ Взять тикет", style=discord.ButtonStyle.success, custom_id="ticket_accept")
    async def accept(self, interaction, button):
        if not has_any_role(interaction.user, [ADMIN_ROLE_ID, PROJECT_ROLE_ID, S_MEMBER_ROLE_ID]):
            return await interaction.response.send_message("❌ Нет прав.", ephemeral=True)
        conn = db(); c = conn.cursor()
        c.execute("SELECT user_id, number, status, accepted_by FROM tickets WHERE channel_id = ?", (interaction.channel.id,))
        row = c.fetchone()
        if not row:
            conn.close()
            return await interaction.response.send_message("❌ Это не тикет.", ephemeral=True)
        uid, num, status, accepted_by = row
        if accepted_by:
            conn.close()
            return await interaction.response.send_message(f"❌ Тикет уже взят <@{accepted_by}>.", ephemeral=True)
        c.execute("UPDATE tickets SET status = 'accepted', accepted_by = ? WHERE channel_id = ?", (interaction.user.id, interaction.channel.id))
        conn.commit(); conn.close()
        cat = interaction.guild.get_channel(TICKET_ACCEPTED_CATEGORY_ID)
        await interaction.channel.edit(name=f"ticket-accepted-{num:05d}", category=cat)
        await interaction.response.send_message(f"✅ Тикет взят {interaction.user.mention}.")
        await bot_log(f"Тикет #{num:05d} взят {interaction.user.mention}")

    @discord.ui.button(label="🔒 Закрыть тикет", style=discord.ButtonStyle.danger, custom_id="ticket_close")
    async def close(self, interaction, button):
        if not has_any_role(interaction.user, [ADMIN_ROLE_ID, PROJECT_ROLE_ID, S_MEMBER_ROLE_ID]):
            return await interaction.response.send_message("❌ Нет прав.", ephemeral=True)
        conn = db(); c = conn.cursor()
        c.execute("SELECT user_id, number, status FROM tickets WHERE channel_id = ?", (interaction.channel.id,))
        row = c.fetchone()
        if not row:
            conn.close()
            return await interaction.response.send_message("❌ Это не тикет.", ephemeral=True)
        uid, num, status = row
        if status == "closed":
            conn.close()
            return await interaction.response.send_message("❌ Тикет уже закрыт.", ephemeral=True)
        c.execute("UPDATE tickets SET status = 'closed' WHERE channel_id = ?", (interaction.channel.id,))
        conn.commit(); conn.close()
        cat = interaction.guild.get_channel(TICKET_CLOSED_CATEGORY_ID)
        user = interaction.guild.get_member(uid)
        ow = {
            interaction.guild.default_role: discord.PermissionOverwrite(read_messages=False),
            user: discord.PermissionOverwrite(read_messages=True, send_messages=False) if user else None,
            interaction.guild.get_role(ADMIN_ROLE_ID): discord.PermissionOverwrite(read_messages=True, send_messages=True),
            interaction.guild.get_role(PROJECT_ROLE_ID): discord.PermissionOverwrite(read_messages=True, send_messages=True),
            interaction.guild.get_role(S_MEMBER_ROLE_ID): discord.PermissionOverwrite(read_messages=True, send_messages=True),
        }
        ow = {k: v for k, v in ow.items() if v is not None}
        await interaction.channel.edit(name=f"ticket-closed-{num:05d}", category=cat, overwrites=ow)
        await interaction.response.send_message(f"🔒 Тикет закрыт.")
        await bot_log(f"Тикет #{num:05d} закрыт {interaction.user.mention}")

    @discord.ui.button(label="🗑️ Удалить", style=discord.ButtonStyle.secondary, custom_id="ticket_delete")
    async def delete_ticket(self, interaction, button):
        has_delete = discord.utils.get(interaction.user.roles, id=TICKET_DELETE_ROLE_ID) is not None
        has_admin = has_any_role(interaction.user, [PROJECT_ROLE_ID, S_MEMBER_ROLE_ID])
        if not (has_delete or has_admin):
            return await interaction.response.send_message("❌ Нет прав для удаления тикета.", ephemeral=True)
        conn = db(); c = conn.cursor()
        c.execute("SELECT number FROM tickets WHERE channel_id = ?", (interaction.channel.id,))
        row = c.fetchone()
        if not row:
            conn.close()
            return await interaction.response.send_message("❌ Это не тикет.", ephemeral=True)
        num = row[0]
        c.execute("DELETE FROM tickets WHERE channel_id = ?", (interaction.channel.id,))
        conn.commit(); conn.close()
        await interaction.response.send_message("🗑️ Удаляю тикет…")
        await bot_log(f"Тикет #{num:05d} УДАЛЁН {interaction.user.mention}")
        await asyncio.sleep(2)
        try: await interaction.channel.delete()
        except: pass

class TicketView(discord.ui.View):
    def __init__(self): super().__init__(timeout=None)

    @discord.ui.button(label="📩 Открыть тикет", style=discord.ButtonStyle.primary, custom_id="open_ticket_btn")
    async def open_ticket(self, interaction, button):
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
                        f"❌ У вас есть закрытый тикет: <#{ch_id}>. Перейдите в него и нажмите **«🔓 Открыть тикет»**.",
                        ephemeral=True)
                return await interaction.response.send_message(f"❌ У вас уже есть тикет: <#{ch_id}>", ephemeral=True)
            else:
                # канал удалили вручную — чистим БД и идём дальше
                c.execute("DELETE FROM tickets WHERE channel_id = ?", (ch_id,))
                conn.commit()
        c.execute("INSERT OR IGNORE INTO ticket_counter (id, last_number) VALUES (1, 0)")
        c.execute("UPDATE ticket_counter SET last_number = last_number + 1 WHERE id = 1")
        c.execute("SELECT last_number FROM ticket_counter WHERE id = 1")
        num = c.fetchone()[0]; conn.commit(); conn.close()
        cat = guild.get_channel(TICKET_FREE_CATEGORY_ID)
        overwrites = {
            guild.default_role: discord.PermissionOverwrite(read_messages=False),
            user: discord.PermissionOverwrite(read_messages=True, send_messages=True, attach_files=True),
            guild.get_role(ADMIN_ROLE_ID): discord.PermissionOverwrite(read_messages=True, send_messages=True),
            guild.get_role(PROJECT_ROLE_ID): discord.PermissionOverwrite(read_messages=True, send_messages=True),
            guild.get_role(S_MEMBER_ROLE_ID): discord.PermissionOverwrite(read_messages=True, send_messages=True),
            guild.get_role(TICKET_DELETE_ROLE_ID): discord.PermissionOverwrite(read_messages=True, send_messages=True),
        }
        ch = await guild.create_text_channel(f"ticket-A{num:05d}", category=cat, overwrites=overwrites)
        conn = db(); c = conn.cursor()
        c.execute("INSERT INTO tickets (channel_id, user_id, number, status, created_at) VALUES (?, ?, ?, 'open', ?)", (ch.id, user.id, num, datetime.utcnow().isoformat()))
        conn.commit(); conn.close()
        await ch.send(f"{user.mention}\n{TICKET_HELP_TEXT}", view=TicketControlView())
        await interaction.response.send_message(f"✅ Тикет создан: {ch.mention}", ephemeral=True)
        await bot_log(f"Тикет #{num:05d} создан {user.mention}")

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
    if not row: conn.close(); return await ctx.send("❌ Это не тикет.")
    uid, num, status = row
    if status == "closed": conn.close(); return await ctx.send("❌ Уже закрыт.")
    c.execute("UPDATE tickets SET status = 'closed' WHERE channel_id = ?", (ctx.channel.id,))
    conn.commit(); conn.close()
    cat = ctx.guild.get_channel(TICKET_CLOSED_CATEGORY_ID)
    user = ctx.guild.get_member(uid)
    ow = {
        ctx.guild.default_role: discord.PermissionOverwrite(read_messages=False),
        user: discord.PermissionOverwrite(read_messages=True, send_messages=False) if user else None,
        ctx.guild.get_role(ADMIN_ROLE_ID): discord.PermissionOverwrite(read_messages=True, send_messages=True),
        ctx.guild.get_role(PROJECT_ROLE_ID): discord.PermissionOverwrite(read_messages=True, send_messages=True),
        ctx.guild.get_role(S_MEMBER_ROLE_ID): discord.PermissionOverwrite(read_messages=True, send_messages=True),
    }
    ow = {k: v for k, v in ow.items() if v is not None}
    await ctx.channel.edit(name=f"ticket-closed-{num:05d}", category=cat, overwrites=ow)
    await ctx.send(f"🔒 Тикет закрыт.")

@bot.command(name='deleteticket')
async def delete_ticket_cmd(ctx):
    has_delete = discord.utils.get(ctx.author.roles, id=TICKET_DELETE_ROLE_ID) is not None
    has_admin = has_any_role(ctx.author, [PROJECT_ROLE_ID, S_MEMBER_ROLE_ID])
    if not (has_delete or has_admin):
        return await ctx.send("❌ Нет прав для удаления тикета.")
    conn = db(); c = conn.cursor()
    c.execute("SELECT number FROM tickets WHERE channel_id = ?", (ctx.channel.id,))
    row = c.fetchone()
    if not row:
        conn.close()
        return await ctx.send("❌ Это не тикет.")
    num = row[0]
    c.execute("DELETE FROM tickets WHERE channel_id = ?", (ctx.channel.id,))
    conn.commit(); conn.close()
    await ctx.send("🗑️ Удаляю тикет…")
    await bot_log(f"Тикет #{num:05d} УДАЛЁН {ctx.author.mention}")
    await asyncio.sleep(2)
    try: await ctx.channel.delete()
    except: pass

@bot.command(name='ticketstats')
async def ticketstats(ctx):
    if not has_any_role(ctx.author, [ADMIN_ROLE_ID, PROJECT_ROLE_ID, S_MEMBER_ROLE_ID]):
        return await ctx.send("❌ Нет прав.")
    conn = db(); c = conn.cursor()
    c.execute("SELECT status, COUNT(*) FROM tickets GROUP BY status")
    rows = c.fetchall(); conn.close()
    e = discord.Embed(title="📊 Статистика тикетов", color=discord.Color.blurple())
    for status, count in rows:
        e.add_field(name=status, value=count, inline=True)
    await ctx.send(embed=e)

@bot.command(name='checkticket')
@admin_check()
async def check_ticket(ctx):
    await ctx.send("# Доброго времени суток участник сервера GoneX RP.\nНа данный момент ваш тикет рассматривается администратором.\nВскоре вы получите ответ на ваш тикет, вам требуется только подождать.\nНаберитесь терпения и уважения к администрации проекта.\nОжидайте! <3")

@bot.command(name='acceptticket')
@admin_check()
async def accept_ticket(ctx, member: discord.Member):
    await member.add_roles(ctx.guild.get_role(WHITELIST_ROLE_ID))
    await ctx.send("# Уважаемый участник сервера GoneX RP.\nВаш тикет был рассмотрен, вердикт администратора которого проверял ваш тикет одобрителен!\nВаш тикет получает статус - \"Одобрено\" и вскоре будет закрыт.")

@bot.command(name='deacceptticket')
@admin_check()
async def deaccept_ticket(ctx):
    await ctx.send("# Уважаемый участник сервера GoneX RP.\nВаш тикет был успешно проверен администрацией проекта GoneX RP.\nВаш тикет получает статус - \"Отказ\". Дождитесь сообщения администратора по причине отказа.\nНаберитесь терпения!")

@bot.command(name='tickethelp')
@admin_check()
async def ticket_help(ctx):
    await ctx.send("во первых нужно ознакомится с каналами :\n<#1278079345067425883>\n<#1283008960705724437>\nдалее вам нужно скопировать форму прохода (1-ое сообщение в канале - <#1279891904032669888>).\nдалее вам нужно создать анкету в канале - <#1284953074292490312>, и заполнить её.")

# --- EVENT MASTER ---
@bot.command(name='evmhearing')
@evm_check()
async def evm_hearing(ctx, *, text: str):
    ch = bot.get_channel(HEARING_CHANNEL_ID)
    if not ch: return await ctx.send("❌ Канал не найден.")
    emb = discord.Embed(title="📻 Слухи по рации 150gc-550gc", description=text, color=discord.Color.gold())
    if ctx.message.attachments:
        emb.set_image(url=ctx.message.attachments[0].url)
    await ch.send(embed=emb)
    try: await ctx.message.delete()
    except: pass

@bot.command(name='evmpoll')
@evm_check()
async def evm_poll(ctx, *, args: str):
    parts = [p.strip() for p in args.split("|")]
    if len(parts) < 3:
        return await ctx.send("❌ Формат: `!evmpoll Вопрос | Вариант1 | Вариант2 | ...`")
    question = parts[0]; options = parts[1:]
    if len(options) > 10: return await ctx.send("❌ Максимум 10 вариантов.")
    emojis = ["1️⃣","2️⃣","3️⃣","4️⃣","5️⃣","6️⃣","7️⃣","8️⃣","9️⃣","🔟"]
    desc = "\n".join(f"{emojis[i]} {opt}" for i, opt in enumerate(options))
    e = discord.Embed(title=f"📊 {question}", description=desc, color=discord.Color.gold())
    e.set_footer(text=f"Опрос от {ctx.author.display_name}")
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
    if amount <= 0: return await ctx.send("Сумма должна быть положительной.")
    if get_balance(ctx.author.id) < amount: return await ctx.send("Мало денег.")
    update_balance(ctx.author.id, -amount); update_faction_balance("Снежные Барсы", amount)
    await ctx.send(f"✅ {amount}$ в казну Барсов.")

@bot.command(name='take_brc')
async def take_brc(ctx, amount: int):
    if not discord.utils.get(ctx.author.roles, id=ROLE_BRC): return await ctx.send("Вы не в Барсах.")
    if not has_any_role(ctx.author, [LEADER_SYS_ID, DEPUTY_SYS_ID]): return await ctx.send("Только лидер/зам.")
    if amount <= 0: return await ctx.send("Сумма должна быть положительной.")
    if get_faction_balance("Снежные Барсы") < amount: return await ctx.send("Мало в казне.")
    update_faction_balance("Снежные Барсы", -amount); update_balance(ctx.author.id, amount)
    await ctx.send(f"💸 Снято {amount}$.")

@bot.command(name='invite_brc')
async def inv_brc(ctx, m: discord.Member):
    if not discord.utils.get(ctx.author.roles, id=ROLE_BRC): return await ctx.send("Вы не в Барсах.")
    if not has_any_role(ctx.author, [LEADER_SYS_ID, DEPUTY_SYS_ID]): return await ctx.send("Только лидер/зам.")
    await m.add_roles(ctx.guild.get_role(ROLE_BRC)); await ctx.send(f"✅ {m.mention} в Барсах.")

@bot.command(name='kick_brc')
async def kick_brc(ctx, m: discord.Member):
    if not discord.utils.get(ctx.author.roles, id=ROLE_BRC): return await ctx.send("Вы не в Барсах.")
    if not has_any_role(ctx.author, [LEADER_SYS_ID, DEPUTY_SYS_ID]): return await ctx.send("Только лидер/зам.")
    await m.remove_roles(ctx.guild.get_role(ROLE_BRC)); await ctx.send(f"❌ {m.mention} исключён.")

@bot.command(name='contracts_brc')
async def contracts_brc(ctx):
    if discord.utils.get(ctx.author.roles, id=ROLE_BRC) is None: return
    conn = db(); c = conn.cursor()
    c.execute("SELECT id, title, reward, taken_by FROM contracts"); rows = c.fetchall(); conn.close()
    if not rows: return await ctx.send("📄 Контрактов нет.")
    lines = [f"`#{i}` **{t}** — {r}$ — {'✅ взят' if tb else '🟢 свободен'}" for i, t, r, tb in rows]
    await ctx.send("📄 **Контракты:**\n" + "\n".join(lines))

@bot.command(name='acceptcontract_brc')
async def acc_brc(ctx, cid: int):
    if discord.utils.get(ctx.author.roles, id=ROLE_BRC) is None: return
    conn = db(); c = conn.cursor()
    c.execute("SELECT taken_by, title, reward, message_id FROM contracts WHERE id = ?", (cid,))
    row = c.fetchone()
    if not row: conn.close(); return await ctx.send("Не найден.")
    if row[0]: conn.close(); return await ctx.send("Уже взят.")
    c.execute("UPDATE contracts SET taken_by = ? WHERE id = ?", (ctx.author.id, cid)); conn.commit(); conn.close()
    await ctx.send(f"✅ {ctx.author.mention} взял контракт #{cid}.")
    ch = bot.get_channel(CONTRACT_CHANNEL_ID)
    if ch and row[3]:
        try:
            msg = await ch.fetch_message(row[3])
            emb = discord.Embed(title=f"📄 Контракт #{cid}", description=f"**{row[1]}**\nНаграда: **{row[2]}$**\nСтатус: ✅ взят ({ctx.author.mention})", color=discord.Color.red())
            await msg.edit(embed=emb)
        except: pass

@bot.command(name='mp_brc')
async def mp_brc(ctx):
    if discord.utils.get(ctx.author.roles, id=ROLE_BRC) is None: return
    await ctx.send("📅 Событий нет.")

@bot.command(name='mpcreate_brc')
async def mpc_brc(ctx, *, event: str):
    if not discord.utils.get(ctx.author.roles, id=ROLE_BRC): return await ctx.send("Вы не в Барсах.")
    if not has_any_role(ctx.author, [LEADER_SYS_ID, DEPUTY_SYS_ID]): return await ctx.send("Только лидер/зам.")
    await ctx.send(f"📅 Событие Барсов: **{event}**")

@bot.command(name='balance_as')
async def bal_as(ctx):
    if discord.utils.get(ctx.author.roles, id=ROLE_AS) is None: return
    await ctx.send(f"🏦 Казна Ас-Сайф: **{get_faction_balance('Ас-Сайф')}$**")

@bot.command(name='pay_as')
async def pay_as(ctx, amount: int):
    if discord.utils.get(ctx.author.roles, id=ROLE_AS) is None: return
    if amount <= 0: return await ctx.send("Сумма должна быть положительной.")
    if get_balance(ctx.author.id) < amount: return await ctx.send("Мало денег.")
    update_balance(ctx.author.id, -amount); update_faction_balance("Ас-Сайф", amount)
    await ctx.send(f"✅ {amount}$ в казну Ас-Сайф.")

@bot.command(name='take_as')
async def take_as(ctx, amount: int):
    if not discord.utils.get(ctx.author.roles, id=ROLE_AS): return await ctx.send("Вы не в Ас-Сайф.")
    if not has_any_role(ctx.author, [LEADER_SYS_ID, DEPUTY_SYS_ID]): return await ctx.send("Только лидер/зам.")
    if amount <= 0: return await ctx.send("Сумма должна быть положительной.")
    if get_faction_balance("Ас-Сайф") < amount: return await ctx.send("Мало в казне.")
    update_faction_balance("Ас-Сайф", -amount); update_balance(ctx.author.id, amount)
    await ctx.send(f"💸 Снято {amount}$.")

@bot.command(name='invite_as')
async def inv_as(ctx, m: discord.Member):
    if not discord.utils.get(ctx.author.roles, id=ROLE_AS): return await ctx.send("Вы не в Ас-Сайф.")
    if not has_any_role(ctx.author, [LEADER_SYS_ID, DEPUTY_SYS_ID]): return await ctx.send("Только лидер/зам.")
    await m.add_roles(ctx.guild.get_role(ROLE_AS)); await ctx.send(f"✅ {m.mention} в Ас-Сайф.")

@bot.command(name='kick_as')
async def kick_as(ctx, m: discord.Member):
    if not discord.utils.get(ctx.author.roles, id=ROLE_AS): return await ctx.send("Вы не в Ас-Сайф.")
    if not has_any_role(ctx.author, [LEADER_SYS_ID, DEPUTY_SYS_ID]): return await ctx.send("Только лидер/зам.")
    await m.remove_roles(ctx.guild.get_role(ROLE_AS)); await ctx.send(f"❌ {m.mention} исключён.")

@bot.command(name='mp_as')
async def mp_as(ctx):
    if discord.utils.get(ctx.author.roles, id=ROLE_AS) is None: return
    await ctx.send("📅 Событий нет.")

@bot.command(name='mpcreate_as')
async def mpc_as(ctx, *, event: str):
    if not discord.utils.get(ctx.author.roles, id=ROLE_AS): return await ctx.send("Вы не в Ас-Сайф.")
    if not has_any_role(ctx.author, [LEADER_SYS_ID, DEPUTY_SYS_ID]): return await ctx.send("Только лидер/зам.")
    await ctx.send(f"📅 Событие Ас-Сайф: **{event}**")

@bot.command(name='balance_kang')
async def bal_kang(ctx):
    if discord.utils.get(ctx.author.roles, id=ROLE_KANG) is None: return
    await ctx.send(f"🏦 Казна KANG: **{get_faction_balance('KANG')}$**")

@bot.command(name='pay_kang')
async def pay_kang(ctx, amount: int):
    if discord.utils.get(ctx.author.roles, id=ROLE_KANG) is None: return
    if amount <= 0: return await ctx.send("Сумма должна быть положительной.")
    if get_balance(ctx.author.id) < amount: return await ctx.send("Мало денег.")
    update_balance(ctx.author.id, -amount); update_faction_balance("KANG", amount)
    await ctx.send(f"✅ {amount}$ в казну KANG.")

@bot.command(name='take_kang')
async def take_kang(ctx, amount: int):
    if not discord.utils.get(ctx.author.roles, id=ROLE_KANG): return await ctx.send("Вы не в KANG.")
    if not has_any_role(ctx.author, [LEADER_SYS_ID, DEPUTY_SYS_ID]): return await ctx.send("Только лидер/зам.")
    if amount <= 0: return await ctx.send("Сумма должна быть положительной.")
    if get_faction_balance("KANG") < amount: return await ctx.send("Мало в казне.")
    update_faction_balance("KANG", -amount); update_balance(ctx.author.id, amount)
    await ctx.send(f"💸 Снято {amount}$.")

@bot.command(name='invite_kang')
async def inv_kang(ctx, m: discord.Member):
    if not discord.utils.get(ctx.author.roles, id=ROLE_KANG): return await ctx.send("Вы не в KANG.")
    if not has_any_role(ctx.author, [LEADER_SYS_ID, DEPUTY_SYS_ID]): return await ctx.send("Только лидер/зам.")
    await m.add_roles(ctx.guild.get_role(ROLE_KANG)); await ctx.send(f"✅ {m.mention} в KANG.")

@bot.command(name='kick_kang')
async def kick_kang(ctx, m: discord.Member):
    if not discord.utils.get(ctx.author.roles, id=ROLE_KANG): return await ctx.send("Вы не в KANG.")
    if not has_any_role(ctx.author, [LEADER_SYS_ID, DEPUTY_SYS_ID]): return await ctx.send("Только лидер/зам.")
    await m.remove_roles(ctx.guild.get_role(ROLE_KANG)); await ctx.send(f"❌ {m.mention} исключён.")

@bot.command(name='mp_kang')
async def mp_kang(ctx):
    if discord.utils.get(ctx.author.roles, id=ROLE_KANG) is None: return
    await ctx.send("📅 Событий нет.")

@bot.command(name='mpcreate_kang')
async def mpc_kang(ctx, *, event: str):
    if not discord.utils.get(ctx.author.roles, id=ROLE_KANG): return await ctx.send("Вы не в KANG.")
    if not has_any_role(ctx.author, [LEADER_SYS_ID, DEPUTY_SYS_ID]): return await ctx.send("Только лидер/зам.")
    await ctx.send(f"📅 Событие KANG: **{event}**")

# --- ПОЛЬЗОВАТЕЛЬСКАЯ ФРАКЦИЯ ---
@bot.command(name='balance_user')
async def bal_user(ctx):
    if discord.utils.get(ctx.author.roles, id=USER_FACTION_ROLE_ID) is None: return
    ufname, _ = get_user_faction_info()
    await ctx.send(f"🏦 Казна «{ufname}»: **{get_faction_balance('Пользовательская')}$**")

@bot.command(name='pay_user')
async def pay_user(ctx, amount: int):
    if discord.utils.get(ctx.author.roles, id=USER_FACTION_ROLE_ID) is None: return
    if amount <= 0: return await ctx.send("Сумма должна быть положительной.")
    if get_balance(ctx.author.id) < amount: return await ctx.send("Мало денег.")
    update_balance(ctx.author.id, -amount); update_faction_balance("Пользовательская", amount)
    await ctx.send(f"✅ {amount}$ в казну польз. фракции.")

@bot.command(name='take_user')
async def take_user(ctx, amount: int):
    if not discord.utils.get(ctx.author.roles, id=USER_FACTION_ROLE_ID): return await ctx.send("Вы не в польз. фракции.")
    if not has_any_role(ctx.author, [LEADER_USER_ID, DEPUTY_USER_ID]): return await ctx.send("Только лидер/зам.")
    if amount <= 0: return await ctx.send("Сумма должна быть положительной.")
    if get_faction_balance("Пользовательская") < amount: return await ctx.send("Мало в казне.")
    update_faction_balance("Пользовательская", -amount); update_balance(ctx.author.id, amount)
    await ctx.send(f"💸 Снято {amount}$.")

@bot.command(name='invite_user')
async def inv_user(ctx, m: discord.Member):
    if not has_any_role(ctx.author, [LEADER_USER_ID, DEPUTY_USER_ID]): return await ctx.send("Только лидер/зам.")
    await m.add_roles(ctx.guild.get_role(USER_FACTION_ROLE_ID)); await ctx.send(f"✅ {m.mention} принят в польз. фракцию.")

@bot.command(name='kick_user')
async def kick_user(ctx, m: discord.Member):
    if not has_any_role(ctx.author, [LEADER_USER_ID, DEPUTY_USER_ID]): return await ctx.send("Только лидер/зам.")
    await m.remove_roles(ctx.guild.get_role(USER_FACTION_ROLE_ID)); await ctx.send(f"❌ {m.mention} исключён.")

@bot.command(name='roster')
async def roster(ctx):
    if not has_any_role(ctx.author, [LEADER_USER_ID, DEPUTY_USER_ID, PROJECT_ROLE_ID, S_MEMBER_ROLE_ID]):
        return await ctx.send("❌ Только лидер/зам пользовательской фракции.")
    members = [m for m in ctx.guild.members if discord.utils.get(m.roles, id=USER_FACTION_ROLE_ID)]
    leaders = [m for m in members if discord.utils.get(m.roles, id=LEADER_USER_ID)]
    deputies = [m for m in members if discord.utils.get(m.roles, id=DEPUTY_USER_ID)]
    fighters = [m for m in members if m not in leaders and m not in deputies]
    fname, fdesc = get_user_faction_info()
    e = discord.Embed(title=f"🏴 Состав «{fname}»", description=fdesc, color=discord.Color.dark_red())
    e.add_field(name="👑 Лидер", value="\n".join(m.mention for m in leaders) or "—", inline=False)
    e.add_field(name="🥈 Замы", value="\n".join(m.mention for m in deputies) or "—", inline=False)
    e.add_field(name=f"⚔️ Бойцы ({len(fighters)})", value="\n".join(m.mention for m in fighters[:25]) or "—", inline=False)
    e.set_footer(text=f"Всего участников: {len(members)}")
    await ctx.send(embed=e)

@bot.command(name='faction_setname')
async def faction_setname(ctx, *, name: str):
    if not (discord.utils.get(ctx.author.roles, id=LEADER_USER_ID) or has_any_role(ctx.author, [PROJECT_ROLE_ID, S_MEMBER_ROLE_ID])):
        return await ctx.send("❌ Только лидер пользовательской фракции.")
    if len(name) > 60: return await ctx.send("❌ Максимум 60 символов.")
    set_user_faction_info(name=name)
    await ctx.send(f"✅ Название фракции: **{name}**.")
    await bot_log(f"faction_setname: {ctx.author.mention} → {name}")

@bot.command(name='faction_setdesc')
async def faction_setdesc(ctx, *, desc: str):
    if not (discord.utils.get(ctx.author.roles, id=LEADER_USER_ID) or has_any_role(ctx.author, [PROJECT_ROLE_ID, S_MEMBER_ROLE_ID])):
        return await ctx.send("❌ Только лидер пользовательской фракции.")
    if len(desc) > 500: return await ctx.send("❌ Максимум 500 символов.")
    set_user_faction_info(description=desc)
    await ctx.send(f"✅ Описание фракции обновлено.")
    await bot_log(f"faction_setdesc: {ctx.author.mention}")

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
            await interaction.response.edit_message(content="💥 **БУМ!** Вы подорвались на мине!", view=self.game)
            self.game.stop()
        else:
            self.label = "✅"; self.style = discord.ButtonStyle.success; self.disabled = True
            self.game.safe += 1
            if self.game.safe >= self.game.total_safe:
                for child in self.game.children:
                    if isinstance(child, SaperCell) and (child.x, child.y) in self.game.bombs:
                        child.label = "💥"; child.style = discord.ButtonStyle.danger
                await interaction.response.edit_message(content="🎉 **Победа!** Все мины обезврежены!", view=self.game)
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
    await ctx.send("💣 **Сапёр** — 5x5, 5 мин. Кликайте по клеткам!", view=SaperGame())

# --- РАССЫЛКА В ЛС ---
@bot.command(name='dmwhitelist')
@is_project_team()
async def dm_whitelist(ctx):
    await ctx.send("📨 Начинаю рассылку участникам без роли whitelist…")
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
    await ctx.send(f"✅ Рассылка завершена.\nОтправлено: **{sent}**\nНе удалось: **{failed}**\nПропущено: **{skipped}**")
    await bot_log(f"dmwhitelist: {ctx.author.mention} | sent={sent} failed={failed} skipped={skipped}")

# --- BLACKJACK ---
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
    while total > 21 and aces:
        total -= 10; aces -= 1
    return total

def bj_fmt(cards): return " ".join(cards)

class BlackjackView(discord.ui.View):
    def __init__(self, user_id):
        super().__init__(timeout=120); self.user_id = user_id

    @discord.ui.button(label="🃏 Взять", style=discord.ButtonStyle.primary)
    async def hit(self, interaction, button):
        if interaction.user.id != self.user_id:
            return await interaction.response.send_message("Это не ваша игра.", ephemeral=True)
        conn = db(); c = conn.cursor()
        c.execute("SELECT bet, player_cards, dealer_cards, deck FROM blackjack_games WHERE user_id = ?", (self.user_id,))
        row = c.fetchone()
        if not row:
            conn.close()
            return await interaction.response.send_message("Игра не найдена.", ephemeral=True)
        bet, pcards, dcards, deck = row
        p = pcards.split(","); d = dcards.split(","); deck = deck.split(",")
        p.append(deck.pop()); pv = bj_value(p)
        if pv > 21:
            c.execute("DELETE FROM blackjack_games WHERE user_id = ?", (self.user_id,)); conn.commit(); conn.close()
            await interaction.response.edit_message(content=f"💥 **Перебор!** У вас {bj_fmt(p)} = **{pv}**\nВы проиграли **{bet}$**.", embed=None, view=None)
            return
        if pv == 21:
            c.execute("DELETE FROM blackjack_games WHERE user_id = ?", (self.user_id,)); conn.commit(); conn.close()
            await interaction.response.edit_message(content="У вас 21! Дилер играет…", embed=None, view=None)
            await self.finish(interaction, p, d, deck, bet)
            return
        c.execute("UPDATE blackjack_games SET player_cards = ?, deck = ? WHERE user_id = ?", (",".join(p), ",".join(deck), self.user_id))
        conn.commit(); conn.close()
        e = discord.Embed(title="🃏 Blackjack", color=discord.Color.green())
        e.add_field(name="Ваши карты", value=f"{bj_fmt(p)} = **{pv}**", inline=False)
        e.add_field(name="Дилер", value=f"{d[0]} ?", inline=False)
        e.add_field(name="Ставка", value=f"{bet}$", inline=False)
        await interaction.response.edit_message(embed=e, view=self)

    @discord.ui.button(label="✋ Стоп", style=discord.ButtonStyle.secondary)
    async def stand(self, interaction, button):
        if interaction.user.id != self.user_id:
            return await interaction.response.send_message("Это не ваша игра.", ephemeral=True)
        conn = db(); c = conn.cursor()
        c.execute("SELECT bet, player_cards, dealer_cards, deck FROM blackjack_games WHERE user_id = ?", (self.user_id,))
        row = c.fetchone()
        if not row:
            conn.close()
            return await interaction.response.send_message("Игра не найдена.", ephemeral=True)
        bet, pcards, dcards, deck = row
        p = pcards.split(","); d = dcards.split(","); deck = deck.split(",")
        c.execute("DELETE FROM blackjack_games WHERE user_id = ?", (self.user_id,)); conn.commit(); conn.close()
        await interaction.response.edit_message(content="Дилер играет…", embed=None, view=None)
        await self.finish(interaction, p, d, deck, bet)

    async def finish(self, interaction, p, d, deck, bet):
        while bj_value(d) < 17: d.append(deck.pop())
        pv = bj_value(p); dv = bj_value(d)
        if dv > 21:
            result = f"🎉 **Дилер перебрал!** У вас {bj_fmt(p)} = {pv}, у дилера {bj_fmt(d)} = {dv}\nВы выиграли **{bet}$**."
            update_balance(self.user_id, bet)
        elif pv > dv:
            result = f"🎉 **Вы выиграли!** У вас {bj_fmt(p)} = {pv}, у дилера {bj_fmt(d)} = {dv}\nВы выиграли **{bet}$**."
            update_balance(self.user_id, bet)
        elif pv == dv:
            result = f"🤝 **Ничья.** У вас {bj_fmt(p)} = {pv}, у дилера {bj_fmt(d)} = {dv}\nСтавка возвращена."
            update_balance(self.user_id, bet)
        else:
            result = f"😢 **Вы проиграли.** У вас {bj_fmt(p)} = {pv}, у дилера {bj_fmt(d)} = {dv}\nВы потеряли **{bet}$**."
        e = discord.Embed(title="🃏 Итог Blackjack", description=result, color=discord.Color.gold())
        try: await interaction.edit_original_response(embed=e, view=None)
        except: await interaction.followup.send(embed=e)

@bot.command(name='blackjack')
async def blackjack(ctx, bet: int):
    if bet < 1 or bet > 100: return await ctx.send("❌ Ставка должна быть от 1 до 100$.")
    if bj_get_count(ctx.author.id) >= 5: return await ctx.send("❌ Вы уже сыграли 5 раз сегодня.")
    if get_balance(ctx.author.id) < bet: return await ctx.send(f"❌ Недостаточно средств. Баланс: {get_balance(ctx.author.id)}$")
    conn = db(); c = conn.cursor()
    c.execute("SELECT user_id FROM blackjack_games WHERE user_id = ?", (ctx.author.id,))
    if c.fetchone():
        conn.close(); return await ctx.send("❌ У вас уже есть активная игра.")
    deck = bj_new_deck()
    p = [deck.pop(), deck.pop()]; d = [deck.pop(), deck.pop()]
    if bj_value(p) == 21:
        update_balance(ctx.author.id, int(bet * 1.5)); bj_inc_count(ctx.author.id); conn.close()
        await ctx.send(embed=discord.Embed(title="🃏 Блэкджек!", description=f"Ваши карты: {bj_fmt(p)} = **21**\nВыиграли **{int(bet*1.5)}$** (3:2)!", color=discord.Color.gold()))
        return
    c.execute("INSERT INTO blackjack_games (user_id, bet, player_cards, dealer_cards, deck) VALUES (?, ?, ?, ?, ?)",
              (ctx.author.id, bet, ",".join(p), ",".join(d), ",".join(deck)))
    conn.commit(); conn.close()
    update_balance(ctx.author.id, -bet); bj_inc_count(ctx.author.id)
    e = discord.Embed(title="🃏 Blackjack", color=discord.Color.green())
    e.add_field(name="Ваши карты", value=f"{bj_fmt(p)} = **{bj_value(p)}**", inline=False)
    e.add_field(name="Дилер", value=f"{d[0]} ?", inline=False)
    e.add_field(name="Ставка", value=f"{bet}$", inline=False)
    e.set_footer(text=f"Осталось игр сегодня: {5 - bj_get_count(ctx.author.id)}")
    await ctx.send(embed=e, view=BlackjackView(ctx.author.id))

# --- ЗАПУСК ---
bot.run(TOKEN)