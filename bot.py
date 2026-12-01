import discord
from discord.ext import commands
import sqlite3
import random
import os
from pathlib import Path

DATA_DIR = Path(os.environ.get("DATA_DIR", "/app/data"))
DATA_DIR.mkdir(parents=True, exist_ok=True)
DB_PATH = DATA_DIR / "gonex.db"

# --- КОНФИГУРАЦИЯ ---
import os
print("TOKEN loaded:", bool(TOKEN))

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
TICKET_CATEGORY_ID = 1284952913973739520
CLOSED_TICKET_CATEGORY_ID = 1446587460510285926
HEARING_CHANNEL_ID = 1445796989748121600

# --- БОТ ---
intents = discord.Intents.default()
intents.message_content = True
intents.members = True
bot = commands.Bot(command_prefix='!', intents=intents, help_command=None)

# --- БАЗА ДАННЫХ ---
def init_db():
    conn = sqlite3.connect(DB_PATH); c = conn.cursor()
    c.execute('''CREATE TABLE IF NOT EXISTS users (user_id INTEGER PRIMARY KEY, balance INTEGER DEFAULT 100)''')
    c.execute('''CREATE TABLE IF NOT EXISTS factions (name TEXT PRIMARY KEY, balance INTEGER DEFAULT 0)''')
    c.execute('''CREATE TABLE IF NOT EXISTS warns (id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, mod_id INTEGER, reason TEXT, active BOOLEAN DEFAULT 1)''')
    c.execute('''CREATE TABLE IF NOT EXISTS contracts (id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT, reward INTEGER, taken_by INTEGER DEFAULT NULL, message_id INTEGER DEFAULT NULL)''')
    c.execute('''CREATE TABLE IF NOT EXISTS wars (id INTEGER PRIMARY KEY AUTOINCREMENT, leader1 INTEGER, leader2 INTEGER, territory TEXT DEFAULT NULL, active BOOLEAN DEFAULT 1)''')
    c.execute('''CREATE TABLE IF NOT EXISTS ticket_counter (id INTEGER PRIMARY KEY, last_number INTEGER DEFAULT 0)''')
    c.execute('''CREATE TABLE IF NOT EXISTS tickets (channel_id INTEGER PRIMARY KEY, user_id INTEGER, number INTEGER, status TEXT)''')
    conn.commit(); conn.close()

def get_balance(u):
    conn = sqlite3.connect(DB_PATH); c = conn.cursor()
    c.execute("INSERT OR IGNORE INTO users (user_id, balance) VALUES (?, 100)", (u,))
    c.execute("SELECT balance FROM users WHERE user_id = ?", (u,))
    r = c.fetchone()[0]; conn.commit(); conn.close(); return r

def update_balance(u, a):
    conn = sqlite3.connect(DB_PATH); c = conn.cursor()
    c.execute("INSERT OR IGNORE INTO users (user_id, balance) VALUES (?, 100)", (u,))
    c.execute("UPDATE users SET balance = balance + ? WHERE user_id = ?", (a, u))
    conn.commit(); conn.close()

def get_faction_balance(n):
    conn = sqlite3.connect(DB_PATH); c = conn.cursor()
    c.execute("INSERT OR IGNORE INTO factions (name, balance) VALUES (?, 0)", (n,))
    c.execute("SELECT balance FROM factions WHERE name = ?", (n,))
    r = c.fetchone()[0]; conn.commit(); conn.close(); return r

def update_faction_balance(n, a):
    conn = sqlite3.connect(DB_PATH); c = conn.cursor()
    c.execute("INSERT OR IGNORE INTO factions (name, balance) VALUES (?, 0)", (n,))
    c.execute("UPDATE factions SET balance = balance + ? WHERE name = ?", (a, n))
    conn.commit(); conn.close()

# --- ПРОВЕРКИ ---
def has_any_role(m, ids):
    return any(discord.utils.get(m.roles, id=i) for i in ids)

def has_role(rid):
    async def p(ctx): return discord.utils.get(ctx.author.roles, id=rid) is not None
    return commands.check(p)

def is_project_team():
    async def p(ctx): return has_any_role(ctx.author, [PROJECT_ROLE_ID, S_MEMBER_ROLE_ID])
    return commands.check(p)

# --- СОБЫТИЯ ---
@bot.event
async def on_ready():
    init_db()
    bot.add_view(TicketView())
    await bot.change_presence(activity=discord.Game(name="!list - Все команды | Администратор"))
    print(f'Бот {bot.user} запущен!')

# --- ГЛАВНЫЙ !list ---
@bot.command(name='list')
async def list_commands(ctx):
    a = ctx.author
    e = discord.Embed(title="📋 Ваши доступные команды", color=discord.Color.blue())
    found = False

    if has_any_role(a, [WHITELIST_ROLE_ID, ADMIN_ROLE_ID, PROJECT_ROLE_ID, S_MEMBER_ROLE_ID, CURATOR_SYS_ID, CURATOR_USER_ID, CURATOR_ADMIN_ID, EVENT_MASTER_ROLE_ID]):
        e.add_field(name="👤 Пользователь", value="`!balance`, `!pay @user Сумма Причина`", inline=False); found = True
    if has_any_role(a, [WHITELIST_ROLE_ID, ADMIN_ROLE_ID, PROJECT_ROLE_ID]):
        e.add_field(name="🛡️ Администратор", value="`!alist` — команды админа", inline=False); found = True
    if has_any_role(a, [PROJECT_ROLE_ID, S_MEMBER_ROLE_ID]):
        e.add_field(name="👑 Команда Проекта / S-Member", value="`!olist` — команды\n`!curlist` — все кураторы", inline=False); found = True
    if has_any_role(a, [S_MEMBER_ROLE_ID, PROJECT_ROLE_ID]):
        e.add_field(name="💎 S-Member", value="`!smlist` — команды S-Member", inline=False); found = True
    if has_any_role(a, [EVENT_MASTER_ROLE_ID, PROJECT_ROLE_ID]):
        e.add_field(name="🎉 Event Master", value="`!evmlist` — команды ивент-мастера", inline=False); found = True
    if has_any_role(a, [CURATOR_SYS_ID, PROJECT_ROLE_ID, S_MEMBER_ROLE_ID]):
        e.add_field(name="⚙️ Куратор системных", value="`!cslist`", inline=False); found = True
    if has_any_role(a, [CURATOR_USER_ID, PROJECT_ROLE_ID, S_MEMBER_ROLE_ID]):
        e.add_field(name="🎭 Куратор пользовательских", value="`!culist`", inline=False); found = True
    if has_any_role(a, [CURATOR_ADMIN_ID, PROJECT_ROLE_ID, S_MEMBER_ROLE_ID]):
        e.add_field(name="🧑‍⚖️ Куратор админов", value="`!calist`", inline=False); found = True
    if discord.utils.get(a.roles, id=ROLE_BRC): e.add_field(name="🐆 Снежные Барсы", value="`!list_brc`", inline=False); found = True
    if discord.utils.get(a.roles, id=ROLE_AS): e.add_field(name="🗡️ Ас-Сайф", value="`!list_as`", inline=False); found = True
    if discord.utils.get(a.roles, id=ROLE_KANG): e.add_field(name="🔥 KANG", value="`!list_kang`", inline=False); found = True
    if discord.utils.get(a.roles, id=USER_FACTION_ROLE_ID): e.add_field(name="🏴 Пользовательская фракция", value="`!list_user`", inline=False); found = True
    if not found: e.description = "У вас нет доступа ни к одному разделу."
    await ctx.send(embed=e)

# --- СПИСКИ РАЗДЕЛОВ ---
@bot.command(name='olist')
@is_project_team()
async def o_list(ctx):
    e = discord.Embed(title="👑 Команды Проекта / S-Member", color=discord.Color.gold())
    e.add_field(name="Инфо", value="`!olist` — список\n`!ocurslist` — кураторы\n`!oadminlist` — админы\n`!curlist` — все кураторы", inline=False)
    e.add_field(name="Кураторы", value="`!oaddcs/!oremcs` — системных\n`!oaddcu/!oremcu` — пользовательских\n`!oaddca/!oremca` — админов", inline=False)
    e.add_field(name="Спец. роли", value="`!oaddsm/!oremsm` — S-Member\n`!oevmgive/!oevmrem` — Event Master", inline=False)
    await ctx.send(embed=e)

@bot.command(name='curlist')
@is_project_team()
async def cur_list(ctx):
    sc = [m.mention for m in ctx.guild.members if discord.utils.get(m.roles, id=CURATOR_SYS_ID)]
    uc = [m.mention for m in ctx.guild.members if discord.utils.get(m.roles, id=CURATOR_USER_ID)]
    ac = [m.mention for m in ctx.guild.members if discord.utils.get(m.roles, id=CURATOR_ADMIN_ID)]
    e = discord.Embed(title="👥 Все кураторы", color=discord.Color.purple())
    e.add_field(name="⚙️ Системных фракций", value="\n".join(sc) if sc else "Нет", inline=False)
    e.add_field(name="🎭 Пользовательских фракций", value="\n".join(uc) if uc else "Нет", inline=False)
    e.add_field(name="🧑‍⚖️ Админов", value="\n".join(ac) if ac else "Нет", inline=False)
    await ctx.send(embed=e)

@bot.command(name='cslist')
@has_role(CURATOR_SYS_ID)
async def cs_list(ctx):
    e = discord.Embed(title="⚙️ Куратор системных фракций", color=discord.Color.dark_blue())
    e.add_field(name="Деньги", value="`!csaddmoney_brc Сумма`\n`!csaddmoney_as Сумма`\n`!csaddmoney_kang Сумма`", inline=False)
    e.add_field(name="Лидеры", value="`!csleaders`\n`!csgiveleader_brc @user`\n`!csgiveleader_as @user`\n`!csgiveleader_kang @user`\n`!csremoveleader @user`", inline=False)
    e.add_field(name="Контракты", value="`!addcontract_brc Название Сумма`", inline=False)
    e.add_field(name="Войны", value="`!cswars` / `!cswar @l1 @l2` / `!csoffwar @l1 @l2`", inline=False)
    await ctx.send(embed=e)

@bot.command(name='culist')
@has_role(CURATOR_USER_ID)
async def cu_list(ctx):
    e = discord.Embed(title="🎭 Куратор пользовательских фракций", color=discord.Color.purple())
    e.add_field(name="Лидеры", value="`!cugiveleader @user`\n`!cugivezleader @user`\n`!curemoveleader-z @user`", inline=False)
    e.add_field(name="Войны", value="`!cuwars` / `!cuwar @l1 @l2 Территория` / `!cuoffwar @l1 @l2`", inline=False)
    await ctx.send(embed=e)

@bot.command(name='calist')
@has_role(CURATOR_ADMIN_ID)
async def ca_list(ctx):
    e = discord.Embed(title="🧑‍⚖️ Куратор админов", color=discord.Color.red())
    e.add_field(name="Админы", value="`!caaddadmin @user`\n`!caremadmin @user`\n`!calistadmin`", inline=False)
    e.add_field(name="Варны", value="`!cawarn @user Причина`\n`!caremwarn @user Причина`", inline=False)
    await ctx.send(embed=e)

@bot.command(name='alist')
@has_role(ADMIN_ROLE_ID)
async def admin_list(ctx):
    e = discord.Embed(title="🛡️ Администратор", color=discord.Color.orange())
    e.add_field(name="Варны", value="`!warn @user Причина`\n`!remwarn @user Причина`", inline=False)
    e.add_field(name="Тикеты", value="`!ticketmanager` — отправить кнопку\n`!checkticket` — рассмотрение\n`!acceptticket @user` — принять\n`!deacceptticket` — отказ\n`!closeticket` — закрыть тикет\n`!tickethelp` — инструкция", inline=False)
    await ctx.send(embed=e)

@bot.command(name='smlist')
async def sm_list(ctx):
    if not has_any_role(ctx.author, [S_MEMBER_ROLE_ID, PROJECT_ROLE_ID]):
        return await ctx.send(f"❌ Нет прав. Ваши роли: {[r.id for r in ctx.author.roles]}\nНужна роль: {S_MEMBER_ROLE_ID}")
    e = discord.Embed(title="💎 S-Member команды", color=discord.Color.gold())
    e.add_field(name="Деньги", value="`!smgive @user Сумма [Причина]` — выдать деньги", inline=False)
    e.add_field(name="Всё остальное", value="Все команды `!o` доступны — см. `!olist`", inline=False)
    await ctx.send(embed=e)

@bot.command(name='evmlist')
@has_role(EVENT_MASTER_ROLE_ID)
async def evm_list(ctx):
    e = discord.Embed(title="🎉 Event Master", color=discord.Color.gold())
    e.add_field(name="Слухи", value="`!evmhearing Текст` — слухи по рации (можно прикрепить фото)", inline=False)
    await ctx.send(embed=e)

@bot.command(name='list_brc')
async def list_brc(ctx):
    if discord.utils.get(ctx.author.roles, id=ROLE_BRC) is None: return await ctx.send("❌ Нет роли Снежных Барсов.")
    e = discord.Embed(title="🐆 Снежные Барсы", color=discord.Color.dark_blue())
    e.add_field(name="Общие", value="`!contracts_brc`\n`!acceptcontract_brc ID`\n`!balance_brc`\n`!mp_brc`\n`!pay_brc Сумма`", inline=False)
    if has_any_role(ctx.author, [LEADER_SYS_ID, DEPUTY_SYS_ID]):
        e.add_field(name="Лидерские", value="`!take_brc Сумма`\n`!invite_brc @user`\n`!kick_brc @user`\n`!mpcreate_brc`", inline=False)
    await ctx.send(embed=e)

@bot.command(name='list_as')
async def list_as(ctx):
    if discord.utils.get(ctx.author.roles, id=ROLE_AS) is None: return await ctx.send("❌ Нет роли Ас-Сайф.")
    e = discord.Embed(title="🗡️ Ас-Сайф", color=discord.Color.dark_green())
    e.add_field(name="Общие", value="`!balance_as`\n`!mp_as`\n`!pay_as Сумма`", inline=False)
    if has_any_role(ctx.author, [LEADER_SYS_ID, DEPUTY_SYS_ID]):
        e.add_field(name="Лидерские", value="`!take_as Сумма`\n`!invite_as @user`\n`!kick_as @user`\n`!mpcreate_as`", inline=False)
    await ctx.send(embed=e)

@bot.command(name='list_kang')
async def list_kang(ctx):
    if discord.utils.get(ctx.author.roles, id=ROLE_KANG) is None: return await ctx.send("❌ Нет роли KANG.")
    e = discord.Embed(title="🔥 KANG", color=discord.Color.dark_red())
    e.add_field(name="Общие", value="`!balance_kang`\n`!mp_kang`\n`!pay_kang Сумма`", inline=False)
    if has_any_role(ctx.author, [LEADER_SYS_ID, DEPUTY_SYS_ID]):
        e.add_field(name="Лидерские", value="`!take_kang Сумма`\n`!invite_kang @user`\n`!kick_kang @user`\n`!mpcreate_kang`", inline=False)
    await ctx.send(embed=e)

@bot.command(name='list_user')
async def list_user(ctx):
    if discord.utils.get(ctx.author.roles, id=USER_FACTION_ROLE_ID) is None: return await ctx.send("❌ Нет роли пользовательской фракции.")
    e = discord.Embed(title="🏴 Пользовательская фракция", color=discord.Color.teal())
    e.add_field(name="Общие", value="`!balance_user`\n`!pay_user Сумма`", inline=False)
    if has_any_role(ctx.author, [LEADER_USER_ID, DEPUTY_USER_ID]):
        e.add_field(name="Лидерские", value="`!take_user Сумма`\n`!invite_user @user`\n`!kick_user @user`", inline=False)
    await ctx.send(embed=e)

# --- ПОЛЬЗОВАТЕЛЬСКИЕ ---
@bot.command(name='balance')
async def balance(ctx): await ctx.send(f"💰 {ctx.author.mention}, ваш баланс: **{get_balance(ctx.author.id)}$**")

@bot.command(name='pay')
async def pay(ctx, target: discord.Member, amount: int, *, reason: str):
    if amount <= 0: return await ctx.send("Сумма должна быть положительной.")
    if get_balance(ctx.author.id) < amount: return await ctx.send("Недостаточно средств.")
    update_balance(ctx.author.id, -amount); update_balance(target.id, amount)
    await ctx.send(f"✅ {ctx.author.mention} перевёл **{amount}$** пользователю {target.mention}. Причина: {reason}")

# --- S-MEMBER ---
@bot.command(name='smgive')
async def sm_give(ctx, member: discord.Member, amount: int, *, reason: str = "не указана"):
    if not has_any_role(ctx.author, [S_MEMBER_ROLE_ID, PROJECT_ROLE_ID]):
        return await ctx.send("❌ Нет прав.")
    if amount <= 0: return await ctx.send("Сумма должна быть положительной.")
    update_balance(member.id, amount)
    await ctx.send(f"✅ {ctx.author.mention} выдал **{amount}$** пользователю {member.mention}. Причина: {reason}")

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
    await m.remove_roles(ctx.guild.get_role(CURATOR_USER_ID)); await ctx.send(f"❌ У {m.mention} забран доступ.")

@bot.command(name='oaddca')
@is_project_team()
async def o_add_ca(ctx, m: discord.Member):
    await m.add_roles(ctx.guild.get_role(CURATOR_ADMIN_ID)); await ctx.send(f"✅ {m.mention} — Куратор админов.")

@bot.command(name='oremca')
@is_project_team()
async def o_rem_ca(ctx, m: discord.Member):
    await m.remove_roles(ctx.guild.get_role(CURATOR_ADMIN_ID)); await ctx.send(f"❌ У {m.mention} забран доступ.")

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
@has_role(CURATOR_SYS_ID)
async def cs_add_money_brc(ctx, amount: int):
    update_faction_balance("Снежные Барсы", amount)
    await ctx.send(f"💸 Казна Снежных Барсов +{amount}$. Текущий: {get_faction_balance('Снежные Барсы')}$")

@bot.command(name='csaddmoney_as')
@has_role(CURATOR_SYS_ID)
async def cs_add_money_as(ctx, amount: int):
    update_faction_balance("Ас-Сайф", amount)
    await ctx.send(f"💸 Казна Ас-Сайф +{amount}$. Текущий: {get_faction_balance('Ас-Сайф')}$")

@bot.command(name='csaddmoney_kang')
@has_role(CURATOR_SYS_ID)
async def cs_add_money_kang(ctx, amount: int):
    update_faction_balance("KANG", amount)
    await ctx.send(f"💸 Казна KANG +{amount}$. Текущий: {get_faction_balance('KANG')}$")

@bot.command(name='addcontract_brc')
@has_role(CURATOR_SYS_ID)
async def add_contract_brc(ctx, title: str, reward: int):
    conn = sqlite3.connect(DB_PATH); c = conn.cursor()
    c.execute("INSERT INTO contracts (title, reward) VALUES (?, ?)", (title, reward))
    cid = c.lastrowid; conn.commit(); conn.close()
    ch = bot.get_channel(CONTRACT_CHANNEL_ID)
    if not ch: return await ctx.send("❌ Канал не найден.")
    emb = discord.Embed(title=f"📄 Контракт #{cid}", description=f"**{title}**\nНаграда: **{reward}$**\nСтатус: 🟢 свободен", color=discord.Color.green())
    emb.set_footer(text=f"Взять: !acceptcontract_brc {cid}")
    msg = await ch.send(embed=emb)
    conn = sqlite3.connect(DB_PATH); c = conn.cursor()
    c.execute("UPDATE contracts SET message_id = ? WHERE id = ?", (msg.id, cid)); conn.commit(); conn.close()
    await ctx.send(f"✅ Контракт #{cid} создан в <#{CONTRACT_CHANNEL_ID}>.")

@bot.command(name='csleaders')
@has_role(CURATOR_SYS_ID)
async def cs_leaders(ctx):
    l = [m.mention for m in ctx.guild.members if discord.utils.get(m.roles, id=LEADER_SYS_ID)]
    await ctx.send("👑 **Лидеры:**\n" + ("\n".join(l) if l else "Нет"))

@bot.command(name='csgiveleader_brc')
@has_role(CURATOR_SYS_ID)
async def cs_gl_brc(ctx, m: discord.Member):
    await m.add_roles(ctx.guild.get_role(LEADER_SYS_ID), ctx.guild.get_role(ROLE_BRC))
    await ctx.send(f"👑 {m.mention} — Лидер Снежных Барсов.")

@bot.command(name='csgiveleader_as')
@has_role(CURATOR_SYS_ID)
async def cs_gl_as(ctx, m: discord.Member):
    await m.add_roles(ctx.guild.get_role(LEADER_SYS_ID), ctx.guild.get_role(ROLE_AS))
    await ctx.send(f"👑 {m.mention} — Лидер Ас-Сайф.")

@bot.command(name='csgiveleader_kang')
@has_role(CURATOR_SYS_ID)
async def cs_gl_kang(ctx, m: discord.Member):
    await m.add_roles(ctx.guild.get_role(LEADER_SYS_ID), ctx.guild.get_role(ROLE_KANG))
    await ctx.send(f"👑 {m.mention} — Лидер KANG.")

@bot.command(name='csremoveleader')
@has_role(CURATOR_SYS_ID)
async def cs_remove_leader(ctx, m: discord.Member):
    rr = [r for r in m.roles if r.id in [LEADER_SYS_ID, DEPUTY_SYS_ID, ROLE_BRC, ROLE_AS, ROLE_KANG]]
    if rr: await m.remove_roles(*rr)
    await ctx.send(f"❌ У {m.mention} забраны лидерские доступы.")

@bot.command(name='cswars')
@has_role(CURATOR_SYS_ID)
async def cs_wars(ctx):
    conn = sqlite3.connect(DB_PATH); c = conn.cursor()
    c.execute("SELECT leader1, leader2 FROM wars WHERE active = 1"); w = c.fetchall(); conn.close()
    if not w: return await ctx.send("⚔️ Действующих войн нет.")
    lines = []
    for l1, l2 in w:
        m1 = ctx.guild.get_member(l1); m2 = ctx.guild.get_member(l2)
        lines.append(f"{m1.mention if m1 else l1} ⚔️ {m2.mention if m2 else l2}")
    await ctx.send("⚔️ **Войны:**\n" + "\n".join(lines))

@bot.command(name='cswar')
@has_role(CURATOR_SYS_ID)
async def cs_war(ctx, l1: discord.Member, l2: discord.Member):
    conn = sqlite3.connect(DB_PATH); c = conn.cursor()
    c.execute("INSERT INTO wars (leader1, leader2) VALUES (?, ?)", (l1.id, l2.id)); conn.commit(); conn.close()
    await ctx.send(f"⚔️ Война {l1.mention} ⚔️ {l2.mention} разрешена.")

@bot.command(name='csoffwar')
@has_role(CURATOR_SYS_ID)
async def cs_offwar(ctx, l1: discord.Member, l2: discord.Member):
    conn = sqlite3.connect(DB_PATH); c = conn.cursor()
    c.execute("UPDATE wars SET active = 0 WHERE leader1 = ? AND leader2 = ?", (l1.id, l2.id)); conn.commit(); conn.close()
    await ctx.send(f"🕊️ Война {l1.mention} ⚔️ {l2.mention} запрещена.")

# --- КУРАТОР ПОЛЬЗОВАТЕЛЬСКИХ ---
@bot.command(name='cugiveleader')
@has_role(CURATOR_USER_ID)
async def cu_gl(ctx, m: discord.Member):
    await m.add_roles(ctx.guild.get_role(LEADER_USER_ID), ctx.guild.get_role(USER_FACTION_ROLE_ID))
    await ctx.send(f"👑 {m.mention} — Лидер польз. фракции.")

@bot.command(name='cugivezleader')
@has_role(CURATOR_USER_ID)
async def cu_gzl(ctx, m: discord.Member):
    await m.add_roles(ctx.guild.get_role(DEPUTY_USER_ID), ctx.guild.get_role(USER_FACTION_ROLE_ID))
    await ctx.send(f"🥈 {m.mention} — Зам лидера польз. фракции.")

@bot.command(name='curemoveleader-z')
@has_role(CURATOR_USER_ID)
async def cu_rem(ctx, m: discord.Member):
    rr = [r for r in m.roles if r.id in [LEADER_USER_ID, DEPUTY_USER_ID, USER_FACTION_ROLE_ID]]
    if rr: await m.remove_roles(*rr)
    await ctx.send(f"❌ У {m.mention} забраны роли.")

@bot.command(name='cuwars')
@has_role(CURATOR_USER_ID)
async def cu_wars(ctx):
    conn = sqlite3.connect(DB_PATH); c = conn.cursor()
    c.execute("SELECT leader1, leader2, territory FROM wars WHERE active = 1"); w = c.fetchall(); conn.close()
    if not w: return await ctx.send("⚔️ Действующих войн нет.")
    lines = []
    for l1, l2, t in w:
        m1 = ctx.guild.get_member(l1); m2 = ctx.guild.get_member(l2)
        lines.append(f"{m1.mention if m1 else l1} ⚔️ {m2.mention if m2 else l2} — {t or 'без территории'}")
    await ctx.send("⚔️ **Войны:**\n" + "\n".join(lines))

@bot.command(name='cuwar')
@has_role(CURATOR_USER_ID)
async def cu_war(ctx, l1: discord.Member, l2: discord.Member, *, territory: str):
    conn = sqlite3.connect(DB_PATH); c = conn.cursor()
    c.execute("INSERT INTO wars (leader1, leader2, territory) VALUES (?, ?, ?)", (l1.id, l2.id, territory)); conn.commit(); conn.close()
    await ctx.send(f"⚔️ Война {l1.mention} ⚔️ {l2.mention} за **{territory}**.")

@bot.command(name='cuoffwar')
@has_role(CURATOR_USER_ID)
async def cu_offwar(ctx, l1: discord.Member, l2: discord.Member):
    conn = sqlite3.connect(DB_PATH); c = conn.cursor()
    c.execute("UPDATE wars SET active = 0 WHERE leader1 = ? AND leader2 = ?", (l1.id, l2.id)); conn.commit(); conn.close()
    await ctx.send(f"🕊️ Война {l1.mention} ⚔️ {l2.mention} запрещена.")

# --- КУРАТОР АДМИНОВ ---
@bot.command(name='caaddadmin')
@has_role(CURATOR_ADMIN_ID)
async def ca_add(ctx, m: discord.Member):
    await m.add_roles(ctx.guild.get_role(ADMIN_ROLE_ID)); await ctx.send(f"✅ {m.mention} — Администратор.")

@bot.command(name='caremadmin')
@has_role(CURATOR_ADMIN_ID)
async def ca_rem(ctx, m: discord.Member):
    await m.remove_roles(ctx.guild.get_role(ADMIN_ROLE_ID)); await ctx.send(f"❌ У {m.mention} забран доступ.")

@bot.command(name='cawarn')
@has_role(CURATOR_ADMIN_ID)
async def ca_warn(ctx, member: discord.Member, *, reason: str):
    max_w = 5 if discord.utils.get(member.roles, id=VIP_ROLE_ID) else 3
    conn = sqlite3.connect(DB_PATH); c = conn.cursor()
    c.execute("INSERT INTO warns (user_id, mod_id, reason) VALUES (?, ?, ?)", (member.id, ctx.author.id, reason))
    conn.commit()
    c.execute("SELECT COUNT(*) FROM warns WHERE user_id = ? AND active = 1", (member.id,))
    cnt = c.fetchone()[0]; conn.close()
    ch = bot.get_channel(WARN_LOG_CHANNEL_ID)
    if ch:
        await ch.send(f"Администратор {ctx.author.mention} выдал предупреждение администратору {member.mention}\n"
                      f"Причина : \"{reason}\"\n"
                      f"Администратор уже имеет {cnt}/{max_w} предупреждений.")
    if cnt >= max_w:
        await member.remove_roles(ctx.guild.get_role(ADMIN_ROLE_ID), reason=f"{max_w}/{max_w} варнов")
        await ctx.send(f"🚫 {member.mention} получил {cnt}/{max_w} варнов и снят с админа.")
    else:
        await ctx.send(f"⚠️ {member.mention} получил варн ({cnt}/{max_w}). Причина: {reason}")

@bot.command(name='caremwarn')
@has_role(CURATOR_ADMIN_ID)
async def ca_remwarn(ctx, member: discord.Member, *, reason: str):
    conn = sqlite3.connect(DB_PATH); c = conn.cursor()
    c.execute("SELECT id FROM warns WHERE user_id = ? AND active = 1 ORDER BY id DESC LIMIT 1", (member.id,))
    row = c.fetchone()
    if not row: conn.close(); return await ctx.send(f"❌ У {member.mention} нет активных варнов.")
    c.execute("UPDATE warns SET active = 0 WHERE id = ?", (row[0],)); conn.commit(); conn.close()
    await ctx.send(f"✅ С {member.mention} снят варн. Причина: {reason}")

@bot.command(name='calistadmin')
@has_role(CURATOR_ADMIN_ID)
async def ca_listadmin(ctx):
    a = [m.mention for m in ctx.guild.members if discord.utils.get(m.roles, id=ADMIN_ROLE_ID)]
    await ctx.send("🛡️ **Администраторы:**\n" + ("\n".join(a) if a else "Нет"))

# --- АДМИНИСТРАТОР ---
@bot.command(name='warn')
@has_role(ADMIN_ROLE_ID)
async def warn_user(ctx, member: discord.Member, *, reason: str):
    max_w = 5 if discord.utils.get(member.roles, id=VIP_ROLE_ID) else 3
    conn = sqlite3.connect(DB_PATH); c = conn.cursor()
    c.execute("INSERT INTO warns (user_id, mod_id, reason) VALUES (?, ?, ?)", (member.id, ctx.author.id, reason))
    conn.commit()
    c.execute("SELECT COUNT(*) FROM warns WHERE user_id = ? AND active = 1", (member.id,))
    cnt = c.fetchone()[0]; conn.close()

    ch = bot.get_channel(WARN_LOG_CHANNEL_ID)
    if ch:
        await ch.send(f"Администратор {ctx.author.mention} выдал предупреждение {member.mention}\n"
                      f"Причина : \"{reason}\"\n"
                      f"Игрок уже имеет {cnt}/{max_w} предупреждений.")

    if cnt >= max_w:
        rr = [r for r in member.roles if r.name != "@everyone" and not r.managed]
        if rr: await member.remove_roles(*rr, reason=f"{max_w}/{max_w} варнов")
        await ctx.send(f"🚫 {member.mention} получил {cnt}/{max_w} варнов и лишён всех ролей.")
    else:
        await ctx.send(f"✅ {member.mention} получил предупреждение ({cnt}/{max_w}). Причина: {reason}")

@bot.command(name='remwarn')
@has_role(ADMIN_ROLE_ID)
async def rem_warn_user(ctx, member: discord.Member, *, reason: str):
    conn = sqlite3.connect(DB_PATH); c = conn.cursor()
    c.execute("SELECT id FROM warns WHERE user_id = ? AND active = 1 ORDER BY id DESC LIMIT 1", (member.id,))
    row = c.fetchone()
    if not row: conn.close(); return await ctx.send(f"❌ У {member.mention} нет активных варнов.")
    c.execute("UPDATE warns SET active = 0 WHERE id = ?", (row[0],)); conn.commit(); conn.close()
    ch = bot.get_channel(WARN_LOG_CHANNEL_ID)
    if ch: await ch.send(f"Администратор {ctx.author.mention} снял предупреждение с {member.mention}\nПричина : \"{reason}\"")
    await ctx.send(f"✅ С {member.mention} снят варн. Причина: {reason}")

@bot.command(name='checkticket')
@has_role(ADMIN_ROLE_ID)
async def check_ticket(ctx):
    await ctx.send("# Доброго времени суток участник сервера GoneX RP.\n"
                   "На данный момент ваш тикет рассматривается администратором.\n"
                   "Вскоре вы получите ответ на ваш тикет, вам требуется только подождать.\n"
                   "Наберитесь терпения и уважения к администрации проекта.\n"
                   "Ожидайте! <3")

@bot.command(name='acceptticket')
@has_role(ADMIN_ROLE_ID)
async def accept_ticket(ctx, member: discord.Member):
    await member.add_roles(ctx.guild.get_role(WHITELIST_ROLE_ID))
    await ctx.send("# Уважаемый участник сервера GoneX RP.\n"
                   "Ваш тикет был рассмотрен, вердикт администратора которого проверял ваш тикет одобрителен!\n"
                   "Ваш тикет получает статус - \"Одобрено\" и вскоре будет закрыт.")

@bot.command(name='deacceptticket')
@has_role(ADMIN_ROLE_ID)
async def deaccept_ticket(ctx):
    await ctx.send("# Уважаемый участник сервера GoneX RP.\n"
                   "Ваш тикет был успешно проверен администрацией проекта GoneX RP.\n"
                   "Ваш тикет получает статус - \"Отказ\". Дождитесь сообщения администратора и просьба ничего не писать во время того как администратор ставит вас в известность по причине отказа.\n"
                   "Наберитесь терпения!")

TICKET_HELP_TEXT = ("# 🎫 Добро пожаловать в ваш тикет!\n\n"
                    "**Инструкция:**\n"
                    "1. Ознакомьтесь с каналами <#1278079345067425883> и <#1283008960705724437>.\n"
                    "2. Скопируйте форму прохода из канала <#1279891904032669888> (первое сообщение).\n"
                    "3. Заполните анкету в канале <#1284953074292490312>.\n\n"
                    "**Далее:**\n"
                    "• Опишите суть вашего вопроса/проблемы в этом канале.\n"
                    "• Дождитесь ответа администратора.\n"
                    "• Не пишите лишнего — администратор сам свяжется с вами.\n\n"
                    "**Закрыть тикет:** администратор может командой `!closeticket`.")

@bot.command(name='tickethelp')
@has_role(ADMIN_ROLE_ID)
async def ticket_help(ctx):
    await ctx.send("во первых нужно ознакомится с каналами и сайтами :\n"
                   "<#1278079345067425883>\n<#1283008960705724437>\n"
                   "далее вам нужно скопировать форму прохода, она находится самым 1-ым сообщением в канале - <#1279891904032669888>.\n"
                   "далее вам нужно создать анкету в канале - <#1284953074292490312>, как вы сейчас это сделали, и то что вы скопировали необходимо заполнить")

# --- EVENT MASTER ---
@bot.command(name='evmhearing')
@has_role(EVENT_MASTER_ROLE_ID)
async def evm_hearing(ctx, *, text: str):
    ch = bot.get_channel(HEARING_CHANNEL_ID)
    if not ch: return await ctx.send("❌ Канал не найден.")
    emb = discord.Embed(title="📻 Слухи по рации 150gc-550gc", description=text, color=discord.Color.gold())
    if ctx.message.attachments:
        emb.set_image(url=ctx.message.attachments[0].url)
    await ch.send(embed=emb)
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
    if get_balance(ctx.author.id) < amount: return await ctx.send("Мало денег.")
    update_balance(ctx.author.id, -amount); update_faction_balance("Снежные Барсы", amount)
    await ctx.send(f"✅ {amount}$ в казну Барсов.")

@bot.command(name='take_brc')
async def take_brc(ctx, amount: int):
    if not has_any_role(ctx.author, [LEADER_SYS_ID, DEPUTY_SYS_ID]): return await ctx.send("Только лидер/зам.")
    if get_faction_balance("Снежные Барсы") < amount: return await ctx.send("Мало в казне.")
    update_faction_balance("Снежные Барсы", -amount); update_balance(ctx.author.id, amount)
    await ctx.send(f"💸 Снято {amount}$ из казны Барсов.")

@bot.command(name='invite_brc')
async def inv_brc(ctx, m: discord.Member):
    if not has_any_role(ctx.author, [LEADER_SYS_ID, DEPUTY_SYS_ID]): return await ctx.send("Только лидер/зам.")
    await m.add_roles(ctx.guild.get_role(ROLE_BRC)); await ctx.send(f"✅ {m.mention} в Барсах.")

@bot.command(name='kick_brc')
async def kick_brc(ctx, m: discord.Member):
    if not has_any_role(ctx.author, [LEADER_SYS_ID, DEPUTY_SYS_ID]): return await ctx.send("Только лидер/зам.")
    await m.remove_roles(ctx.guild.get_role(ROLE_BRC)); await ctx.send(f"❌ {m.mention} исключён.")

@bot.command(name='contracts_brc')
async def contracts_brc(ctx):
    if discord.utils.get(ctx.author.roles, id=ROLE_BRC) is None: return
    conn = sqlite3.connect(DB_PATH); c = conn.cursor()
    c.execute("SELECT id, title, reward, taken_by FROM contracts"); rows = c.fetchall(); conn.close()
    if not rows: return await ctx.send("📄 Контрактов нет.")
    lines = [f"`#{i}` **{t}** — {r}$ — {'✅ взят' if tb else '🟢 свободен'}" for i, t, r, tb in rows]
    await ctx.send("📄 **Контракты:**\n" + "\n".join(lines))

@bot.command(name='acceptcontract_brc')
async def acc_brc(ctx, cid: int):
    if discord.utils.get(ctx.author.roles, id=ROLE_BRC) is None: return
    conn = sqlite3.connect(DB_PATH); c = conn.cursor()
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
    if not has_any_role(ctx.author, [LEADER_SYS_ID, DEPUTY_SYS_ID]): return await ctx.send("Только лидер/зам.")
    await ctx.send(f"📅 Событие Барсов: **{event}**")

@bot.command(name='balance_as')
async def bal_as(ctx):
    if discord.utils.get(ctx.author.roles, id=ROLE_AS) is None: return
    await ctx.send(f"🏦 Казна Ас-Сайф: **{get_faction_balance('Ас-Сайф')}$**")

@bot.command(name='pay_as')
async def pay_as(ctx, amount: int):
    if discord.utils.get(ctx.author.roles, id=ROLE_AS) is None: return
    if get_balance(ctx.author.id) < amount: return await ctx.send("Мало денег.")
    update_balance(ctx.author.id, -amount); update_faction_balance("Ас-Сайф", amount)
    await ctx.send(f"✅ {amount}$ в казну Ас-Сайф.")

@bot.command(name='take_as')
async def take_as(ctx, amount: int):
    if not has_any_role(ctx.author, [LEADER_SYS_ID, DEPUTY_SYS_ID]): return await ctx.send("Только лидер/зам.")
    if get_faction_balance("Ас-Сайф") < amount: return await ctx.send("Мало в казне.")
    update_faction_balance("Ас-Сайф", -amount); update_balance(ctx.author.id, amount)
    await ctx.send(f"💸 Снято {amount}$.")

@bot.command(name='invite_as')
async def inv_as(ctx, m: discord.Member):
    if not has_any_role(ctx.author, [LEADER_SYS_ID, DEPUTY_SYS_ID]): return await ctx.send("Только лидер/зам.")
    await m.add_roles(ctx.guild.get_role(ROLE_AS)); await ctx.send(f"✅ {m.mention} в Ас-Сайф.")

@bot.command(name='kick_as')
async def kick_as(ctx, m: discord.Member):
    if not has_any_role(ctx.author, [LEADER_SYS_ID, DEPUTY_SYS_ID]): return await ctx.send("Только лидер/зам.")
    await m.remove_roles(ctx.guild.get_role(ROLE_AS)); await ctx.send(f"❌ {m.mention} исключён.")

@bot.command(name='mp_as')
async def mp_as(ctx):
    if discord.utils.get(ctx.author.roles, id=ROLE_AS) is None: return
    await ctx.send("📅 Событий нет.")

@bot.command(name='mpcreate_as')
async def mpc_as(ctx, *, event: str):
    if not has_any_role(ctx.author, [LEADER_SYS_ID, DEPUTY_SYS_ID]): return await ctx.send("Только лидер/зам.")
    await ctx.send(f"📅 Событие Ас-Сайф: **{event}**")

@bot.command(name='balance_kang')
async def bal_kang(ctx):
    if discord.utils.get(ctx.author.roles, id=ROLE_KANG) is None: return
    await ctx.send(f"🏦 Казна KANG: **{get_faction_balance('KANG')}$**")

@bot.command(name='pay_kang')
async def pay_kang(ctx, amount: int):
    if discord.utils.get(ctx.author.roles, id=ROLE_KANG) is None: return
    if get_balance(ctx.author.id) < amount: return await ctx.send("Мало денег.")
    update_balance(ctx.author.id, -amount); update_faction_balance("KANG", amount)
    await ctx.send(f"✅ {amount}$ в казну KANG.")

@bot.command(name='take_kang')
async def take_kang(ctx, amount: int):
    if not has_any_role(ctx.author, [LEADER_SYS_ID, DEPUTY_SYS_ID]): return await ctx.send("Только лидер/зам.")
    if get_faction_balance("KANG") < amount: return await ctx.send("Мало в казне.")
    update_faction_balance("KANG", -amount); update_balance(ctx.author.id, amount)
    await ctx.send(f"💸 Снято {amount}$.")

@bot.command(name='invite_kang')
async def inv_kang(ctx, m: discord.Member):
    if not has_any_role(ctx.author, [LEADER_SYS_ID, DEPUTY_SYS_ID]): return await ctx.send("Только лидер/зам.")
    await m.add_roles(ctx.guild.get_role(ROLE_KANG)); await ctx.send(f"✅ {m.mention} в KANG.")

@bot.command(name='kick_kang')
async def kick_kang(ctx, m: discord.Member):
    if not has_any_role(ctx.author, [LEADER_SYS_ID, DEPUTY_SYS_ID]): return await ctx.send("Только лидер/зам.")
    await m.remove_roles(ctx.guild.get_role(ROLE_KANG)); await ctx.send(f"❌ {m.mention} исключён.")

@bot.command(name='mp_kang')
async def mp_kang(ctx):
    if discord.utils.get(ctx.author.roles, id=ROLE_KANG) is None: return
    await ctx.send("📅 Событий нет.")

@bot.command(name='mpcreate_kang')
async def mpc_kang(ctx, *, event: str):
    if not has_any_role(ctx.author, [LEADER_SYS_ID, DEPUTY_SYS_ID]): return await ctx.send("Только лидер/зам.")
    await ctx.send(f"📅 Событие KANG: **{event}**")

@bot.command(name='balance_user')
async def bal_user(ctx):
    if discord.utils.get(ctx.author.roles, id=USER_FACTION_ROLE_ID) is None: return
    await ctx.send(f"🏦 Казна польз. фракции: **{get_faction_balance('Пользовательская')}$**")

@bot.command(name='pay_user')
async def pay_user(ctx, amount: int):
    if discord.utils.get(ctx.author.roles, id=USER_FACTION_ROLE_ID) is None: return
    if get_balance(ctx.author.id) < amount: return await ctx.send("Мало денег.")
    update_balance(ctx.author.id, -amount); update_faction_balance("Пользовательская", amount)
    await ctx.send(f"✅ {amount}$ в казну польз. фракции.")

@bot.command(name='take_user')
async def take_user(ctx, amount: int):
    if not has_any_role(ctx.author, [LEADER_USER_ID, DEPUTY_USER_ID]): return await ctx.send("Только лидер/зам.")
    if get_faction_balance("Пользовательская") < amount: return await ctx.send("Мало в казне.")
    update_faction_balance("Пользовательская", -amount); update_balance(ctx.author.id, amount)
    await ctx.send(f"💸 Снято {amount}$.")

@bot.command(name='invite_user')
async def inv_user(ctx, m: discord.Member):
    if not has_any_role(ctx.author, [LEADER_USER_ID, DEPUTY_USER_ID]): return await ctx.send("Только лидер/зам.")
    await m.add_roles(ctx.guild.get_role(USER_FACTION_ROLE_ID)); await ctx.send(f"✅ {m.mention} в польз. фракции.")

@bot.command(name='kick_user')
async def kick_user(ctx, m: discord.Member):
    if not has_any_role(ctx.author, [LEADER_USER_ID, DEPUTY_USER_ID]): return await ctx.send("Только лидер/зам.")
    await m.remove_roles(ctx.guild.get_role(USER_FACTION_ROLE_ID)); await ctx.send(f"❌ {m.mention} исключён.")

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

# --- ТИКЕТ-СИСТЕМА ---
class TicketView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="📩 Открыть тикет", style=discord.ButtonStyle.primary, custom_id="open_ticket_btn")
    async def open_ticket(self, interaction: discord.Interaction, button: discord.ui.Button):
        guild = interaction.guild; user = interaction.user
        conn = sqlite3.connect(DB_PATH); c = conn.cursor()
        c.execute("SELECT channel_id FROM tickets WHERE user_id = ? AND status = 'open'", (user.id,))
        ex = c.fetchone()
        if ex:
            conn.close()
            return await interaction.response.send_message(f"❌ У вас уже есть открытый тикет: <#{ex[0]}>", ephemeral=True)

        c.execute("INSERT OR IGNORE INTO ticket_counter (id, last_number) VALUES (1, 0)")
        c.execute("UPDATE ticket_counter SET last_number = last_number + 1 WHERE id = 1")
        c.execute("SELECT last_number FROM ticket_counter WHERE id = 1")
        num = c.fetchone()[0]; conn.commit(); conn.close()

        cat = guild.get_channel(TICKET_CATEGORY_ID)
        overwrites = {
            guild.default_role: discord.PermissionOverwrite(read_messages=False),
            user: discord.PermissionOverwrite(read_messages=True, send_messages=True, attach_files=True),
            guild.get_role(ADMIN_ROLE_ID): discord.PermissionOverwrite(read_messages=True, send_messages=True),
            guild.get_role(PROJECT_ROLE_ID): discord.PermissionOverwrite(read_messages=True, send_messages=True),
            guild.get_role(S_MEMBER_ROLE_ID): discord.PermissionOverwrite(read_messages=True, send_messages=True),
        }
        ch = await guild.create_text_channel(f"ticket-A{num:05d}", category=cat, overwrites=overwrites)
        conn = sqlite3.connect(DB_PATH); c = conn.cursor()
        c.execute("INSERT INTO tickets (channel_id, user_id, number, status) VALUES (?, ?, ?, 'open')", (ch.id, user.id, num))
        conn.commit(); conn.close()
        await ch.send(f"{user.mention}\n{TICKET_HELP_TEXT}")
        await interaction.response.send_message(f"✅ Тикет создан: {ch.mention}", ephemeral=True)

@bot.command(name='ticketmanager')
async def ticket_manager(ctx):
    if not has_any_role(ctx.author, [ADMIN_ROLE_ID, PROJECT_ROLE_ID, S_MEMBER_ROLE_ID]):
        return await ctx.send("❌ Нет прав.")
    emb = discord.Embed(
        title="📩 Система тикетов GoneX RP",
        description="Нажмите кнопку ниже, чтобы открыть тикет.\nАдминистратор ответит вам в ближайшее время.",
        color=discord.Color.blue())
    await ctx.send(embed=emb, view=TicketView())

@bot.command(name='closeticket')
async def close_ticket(ctx):
    if not has_any_role(ctx.author, [ADMIN_ROLE_ID, PROJECT_ROLE_ID, S_MEMBER_ROLE_ID]):
        return await ctx.send("❌ Нет прав.")
    conn = sqlite3.connect(DB_PATH); c = conn.cursor()
    c.execute("SELECT user_id, number FROM tickets WHERE channel_id = ? AND status = 'open'", (ctx.channel.id,))
    row = c.fetchone()
    if not row: conn.close(); return await ctx.send("❌ Это не открытый тикет.")
    uid, num = row
    c.execute("UPDATE tickets SET status = 'closed' WHERE channel_id = ?", (ctx.channel.id,))
    conn.commit(); conn.close()
    cat = ctx.guild.get_channel(CLOSED_TICKET_CATEGORY_ID)
    user = ctx.guild.get_member(uid)
    ow = {
        ctx.guild.default_role: discord.PermissionOverwrite(read_messages=False),
        user: discord.PermissionOverwrite(read_messages=True, send_messages=False) if user else None,
        ctx.guild.get_role(ADMIN_ROLE_ID): discord.PermissionOverwrite(read_messages=True, send_messages=True),
        ctx.guild.get_role(PROJECT_ROLE_ID): discord.PermissionOverwrite(read_messages=True, send_messages=True),
        ctx.guild.get_role(S_MEMBER_ROLE_ID): discord.PermissionOverwrite(read_messages=True, send_messages=True),
    }
    ow = {k: v for k, v in ow.items() if v is not None}
    await ctx.channel.edit(category=cat, overwrites=ow)
    await ctx.send(f"🔒 Тикет **#{num:05d}** закрыт и перенесён.")

# --- ЗАПУСК ---
bot.run(TOKEN)