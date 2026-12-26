# ============================================================
# helpers.py — хелперы, проверки, логи
# ============================================================
import discord, asyncio, re, sys as _sys
from discord.ext import commands
from config import *

# --- Безопасный traceback ---
def _print_exc_safe():
    if _sys.exc_info()[0] is not None:
        import traceback
        traceback.print_exc()

# --- Логи ---
async def bot_log(text):
    from bot import bot  # ленивый импорт
    ch = bot.get_channel(BOT_LOG_CHANNEL_ID)
    if ch:
        try: await ch.send(f"📋 {text}")
        except: pass

async def faction_news(text, embed=None):
    from bot import bot
    ch = bot.get_channel(FACTION_NEWS_CHANNEL_ID)
    if ch:
        try:
            if embed: await ch.send(embed=embed)
            else: await ch.send(text)
        except: pass

# --- Проверки ролей ---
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
    async def p(ctx): return has_any_role(ctx.author, [PROJECT_ROLE_ID, S_MEMBER_ROLE_ID, D_MEMBER_ROLE_ID])
    return commands.check(p)

def admin_check():
    async def p(ctx): return has_any_role(ctx.author, [ADMIN_ROLE_ID, PROJECT_ROLE_ID, S_MEMBER_ROLE_ID, D_MEMBER_ROLE_ID])
    return commands.check(p)

def curator_admin_check():
    async def p(ctx): return has_any_role(ctx.author, [CURATOR_ADMIN_ID, PROJECT_ROLE_ID, S_MEMBER_ROLE_ID, D_MEMBER_ROLE_ID])
    return commands.check(p)

def curator_sys_check():
    async def p(ctx): return has_any_role(ctx.author, [CURATOR_SYS_ID, PROJECT_ROLE_ID, S_MEMBER_ROLE_ID, D_MEMBER_ROLE_ID])
    return commands.check(p)

def curator_user_check():
    async def p(ctx): return has_any_role(ctx.author, [CURATOR_USER_ID, PROJECT_ROLE_ID, S_MEMBER_ROLE_ID, D_MEMBER_ROLE_ID])
    return commands.check(p)

def evm_check():
    async def p(ctx): return has_any_role(ctx.author, [EVENT_MASTER_ROLE_ID, PROJECT_ROLE_ID, S_MEMBER_ROLE_ID, D_MEMBER_ROLE_ID])
    return commands.check(p)

def is_kp():
    async def p(ctx): return has_any_role(ctx.author, [PROJECT_ROLE_ID])
    return commands.check(p)

def is_leadership():
    async def p(ctx): return has_any_role(ctx.author, [D_MEMBER_ROLE_ID, PROJECT_ROLE_ID, S_MEMBER_ROLE_ID])
    return commands.check(p)

# --- Безопасное редактирование канала (429) ---
_CHANNEL_EDIT_LOCKS = {}

async def safe_channel_edit(channel, **kwargs):
    need = False
    if "name" in kwargs and channel.name != kwargs["name"]: need = True
    if "category" in kwargs and channel.category != kwargs["category"]: need = True
    if "topic" in kwargs and getattr(channel, "topic", None) != kwargs["topic"]: need = True
    if "overwrites" in kwargs: need = True
    if not need:
        return channel

    lock = _CHANNEL_EDIT_LOCKS.setdefault(channel.id, asyncio.Lock())
    async with lock:
        for attempt in range(3):
            try:
                return await channel.edit(**kwargs)
            except discord.HTTPException as e:
                if e.status == 429:
                    retry = getattr(e, "retry_after", 5) or 5
                    wait = min(retry, 60)
                    print(f"[EDIT] 429 на канале {channel.id}, ждём {wait:.0f}с (попытка {attempt+1}/3)")
                    await asyncio.sleep(wait)
                    continue
                raise
        print(f"[EDIT] Не удалось отредактировать канал {channel.id} после 3 попыток")
        return None

# --- Парсер длительности ---
def parse_duration(s):
    m = re.match(r'^(\d+)([smhd])$', s.strip().lower())
    if not m: return None
    val, unit = int(m.group(1)), m.group(2)
    return val * {'s': 1, 'm': 60, 'h': 3600, 'd': 86400}[unit]

# --- Фракции ---
def in_faction(member, key):
    if key == "user": return discord.utils.get(member.roles, id=USER_FACTION_ROLE_ID) is not None
    return discord.utils.get(member.roles, id=FACTIONS[key]["role"]) is not None

def is_faction_leader(member, key):
    if key == "user": return discord.utils.get(member.roles, id=LEADER_USER_ID) is not None
    return discord.utils.get(member.roles, id=LEADER_SYS_ID) is not None and in_faction(member, key)

def is_faction_deputy(member, key):
    if key == "user": return discord.utils.get(member.roles, id=DEPUTY_USER_ID) is not None
    return discord.utils.get(member.roles, id=DEPUTY_SYS_ID) is not None and in_faction(member, key)

def faction_name(key):
    from database import get_user_faction_info
    if key == "user": return get_user_faction_info()[0]
    return FACTIONS[key]["name"]

def user_command_channel_only():
    """Разрешает команду только в #чат-команд для обычных пользователей."""
    from config import COMMANDS_CHANNEL_ID, ADMIN_ROLE_ID, PROJECT_ROLE_ID, S_MEMBER_ROLE_ID, \
        CURATOR_SYS_ID, CURATOR_USER_ID, CURATOR_ADMIN_ID, EVENT_MASTER_ROLE_ID, TICKET_DELETE_ROLE_ID
    async def predicate(ctx):
        if has_any_role(ctx.author, [
            ADMIN_ROLE_ID, PROJECT_ROLE_ID, S_MEMBER_ROLE_ID,
            CURATOR_SYS_ID, CURATOR_USER_ID, CURATOR_ADMIN_ID,
            EVENT_MASTER_ROLE_ID, TICKET_DELETE_ROLE_ID,
        ]):
            return True
        if ctx.channel.id == COMMANDS_CHANNEL_ID:
            return True
        raise commands.CheckFailure("only_commands_channel")
    return commands.check(predicate)
    
def is_as_member(member):
    return discord.utils.get(member.roles, id=ROLE_AS) is not None

def is_as_leader_or_deputy(member):
    if not is_as_member(member): return False
    return (discord.utils.get(member.roles, id=LEADER_SYS_ID) is not None or
            discord.utils.get(member.roles, id=DEPUTY_SYS_ID) is not None)