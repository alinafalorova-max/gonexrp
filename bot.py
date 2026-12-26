# ============================================================
# bot.py — точка входа GoneX RP Bot
# ============================================================
import discord
from discord.ext import commands
import sqlite3, random, asyncio
from datetime import datetime, timedelta

from config import *
from database import *
from helpers import *

# ============================================================
# БОТ
# ============================================================
intents = discord.Intents.default()
intents.message_content = True
intents.members = True
bot = commands.Bot(command_prefix='!', intents=intents, help_command=None)

temp_voices = {}

# ============================================================
# ОБРАБОТЧИК ОШИБОК
# ============================================================
@bot.event
async def on_command_error(ctx, error):
    if isinstance(error, commands.CommandNotFound): return
    if isinstance(error, commands.CheckFailure):
        if str(error) == "only_commands_channel":
            try:
                await ctx.send(f"❌ Команды пишутся только в <#{COMMANDS_CHANNEL_ID}>.", delete_after=10)
            except: pass
            return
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
    _print_exc_safe()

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
# НОВОЕ: Ежедневная награда за захваченные точки
# ============================================================
async def capture_reward_loop():
    await bot.wait_until_ready()
    while not bot.is_closed():
        try:
            now = datetime.utcnow()
            target = now.replace(hour=10, minute=0, second=0, microsecond=0)
            if target <= now:
                target += timedelta(days=1)
            await asyncio.sleep((target - now).total_seconds())

            conn = db(); c = conn.cursor()
            c.execute("SELECT point, faction_type, faction_id, last_reward FROM captured_points")
            rows = c.fetchall()
            today = datetime.utcnow().date().isoformat()
            total = 0
            for point, ftype, fid, last_reward in rows:
                if last_reward == today:
                    continue
                if ftype == "user":
                    # 500$ в казну пользовательской фракции
                    conn2 = db(); cc = conn2.cursor()
                    cc.execute("UPDATE custom_factions SET balance = balance + ? WHERE id = ?", (CAPTURE_REWARD_USER_FACTION, fid))
                    conn2.commit(); conn2.close()
                    total += CAPTURE_REWARD_USER_FACTION
                else:
                    # system: 1000$ — но куда? Нужно знать key.
                    # Пока: попробуем по leader_id? У нас нет leader_id. Добавляем в faction_key?
                    # Простейший вариант: начисляем в «общую» казну system-фракций? Нет, так не пойдёт.
                    # TODO: сохранять faction_key при !capture. Пока — просто пропускаем (или логируем).
                    pass
                c.execute("UPDATE captured_points SET last_reward = ? WHERE point = ?", (today, point))
            conn.commit(); conn.close()
            if total > 0:
                await bot_log(f"capture_reward: +{total}$ (пользовательские фракции)")
        except Exception as e:
            print(f"[CAPTURE] {e}")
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
        bot.add_view(RadioPanelView())
        bot.add_view(TicketFormView())
        print('[READY] Views OK')
    except Exception as e: print(f'[READY] Views ошибка: {e}')
    try:
        await restore_temp_voices()
        print('[READY] Войсы OK')
    except Exception as e: print(f'[READY] Войсы ошибка: {e}')
    if not hasattr(bot, "_weekly_task"):
        bot._weekly_task = bot.loop.create_task(weekly_top_loop())
        bot._rotation_task = bot.loop.create_task(admin_rotation_loop())
        bot._capture_task = bot.loop.create_task(capture_reward_loop())
    if not hasattr(bot, "_drug_task"):
        bot._drug_task = bot.loop.create_task(drug_effect_loop())
    try: await bot.change_presence(activity=discord.Game(name="!panel - Все команды | GoneX RP"))
    except: pass
    print(f'[READY] Бот {bot.user} запущен!')

@bot.event
async def on_message(message):
    if hasattr(bot, "_snoop_channel") and bot._snoop_channel == message.channel.id:
        try:
            u = bot.get_user(bot._snoop_user)
            if u: await u.send(f"🕵️ [{message.channel.mention}] {message.author}: {message.content}")
        except: pass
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

@bot.event
async def on_member_remove(member):
    try:
        conn = db(); c = conn.cursor()
        c.execute("UPDATE users SET balance = ? WHERE user_id = ?", (DEFAULT_BALANCE, member.id))
        conn.commit(); conn.close()
        await bot_log(f"Участник ушёл: {member} ({member.id}) — баланс обнулён до {DEFAULT_BALANCE}$")
        audit("member_leave_balance_reset", member.id, details=f"balance -> {DEFAULT_BALANCE}")
    except Exception as e:
        print(f"[MEMBER_REMOVE] {e}")

@bot.event
async def on_member_update(before, after):
    try:
        had_wl = discord.utils.get(before.roles, id=WHITELIST_ROLE_ID) is not None
        has_wl = discord.utils.get(after.roles, id=WHITELIST_ROLE_ID) is not None
        if had_wl and not has_wl:
            conn = db(); c = conn.cursor()
            c.execute("UPDATE users SET balance = ? WHERE user_id = ?", (DEFAULT_BALANCE, after.id))
            conn.commit(); conn.close()
            await bot_log(f"С {after.mention} снята роль Whitelist — баланс обнулён до {DEFAULT_BALANCE}$")
            audit("whitelist_removed_balance_reset", after.id, details=f"balance -> {DEFAULT_BALANCE}")
    except Exception as e:
        print(f"[MEMBER_UPDATE] {e}")

# ============================================================
# RPK
# ============================================================
@bot.command(name='rpk')
@admin_check()
async def rpk_cmd(ctx, member: discord.Member, *, reason: str = "не указана"):
    if member.id == ctx.author.id:
        return await ctx.send("❌ Нельзя применить к себе.")
    if member.id == bot.user.id:
        return await ctx.send("❌ Нельзя применить к боту.")

    old_nick = member.display_name
    new_nick = f"RPK {old_nick}"[:32]

    wl_role = ctx.guild.get_role(WHITELIST_ROLE_ID)
    had_wl = wl_role and discord.utils.get(member.roles, id=WHITELIST_ROLE_ID)
    if had_wl:
        try:
            await member.remove_roles(wl_role, reason=f"RPK by {ctx.author}: {reason}")
        except Exception as e:
            print(f"[RPK] не удалось снять Whitelist: {e}")

    try:
        await member.edit(nick=new_nick, reason=f"RPK by {ctx.author}: {reason}")
    except Exception as e:
        print(f"[RPK] не удалось сменить ник: {e}")

    try:
        conn = db(); c = conn.cursor()
        c.execute("INSERT OR IGNORE INTO users (user_id, balance) VALUES (?, ?)", (member.id, DEFAULT_BALANCE))
        c.execute("UPDATE users SET balance = ? WHERE user_id = ?", (DEFAULT_BALANCE, member.id))
        conn.commit(); conn.close()
    except Exception as e:
        print(f"[RPK] не удалось обнулить баланс: {e}")

    log_ch = bot.get_channel(RPK_LOG_CHANNEL_ID)
    if log_ch:
        try:
            emb = discord.Embed(
                title="💀 RPK — Role Play Kill",
                description=f"Персонаж {member.mention} убит по РП.",
                color=discord.Color.dark_red(),
                timestamp=datetime.utcnow(),
            )
            emb.add_field(name="Персонаж", value=f"{member.mention} (`{member.id}`)", inline=True)
            emb.add_field(name="Убил", value=ctx.author.mention, inline=True)
            emb.add_field(name="Причина", value=reason, inline=False)
            emb.add_field(name="Whitelist", value="снят ✅" if had_wl else "отсутствовал ⚠️", inline=True)
            emb.add_field(name="Ник", value=f"`{old_nick}` → `{new_nick}`", inline=False)
            emb.add_field(name="Баланс", value=f"→ **{DEFAULT_BALANCE}$**", inline=True)
            emb.set_footer(text="GoneX RP • RPK System")
            await log_ch.send(embed=emb)
        except Exception as e:
            print(f"[RPK] лог не отправлен: {e}")

    await ctx.send(
        f"💀 {member.mention} — **RPK**. "
        f"Whitelist: {'снят' if had_wl else 'не было'} · "
        f"Ник → `{new_nick}` · "
        f"Баланс → **{DEFAULT_BALANCE}$** · "
        f"Причина: **{reason}**"
    )
    await bot_log(f"RPK: {ctx.author.mention} → {member.mention} | {reason} | nick={new_nick} | balance→{DEFAULT_BALANCE}")
    audit("rpk", ctx.author.id, member.id, f"{reason} | nick→{new_nick} | balance→{DEFAULT_BALANCE}")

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
# ВОЙС-ПАНЕЛЬ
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
# ТИКЕТЫ — ВЬЮ/МОДАЛКИ
# ============================================================
def build_ticket_overwrites(guild, user, allow_user_send=True):
    ow = {guild.default_role: discord.PermissionOverwrite(read_messages=False)}
    if user:
        ow[user] = discord.PermissionOverwrite(
            read_messages=True,
            read_message_history=True,
            send_messages=allow_user_send,
            attach_files=allow_user_send,
        )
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
            await interaction.response.send_message("📝 Заметка сохранена.", ephemeral=True)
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

def _reopen_db_update(channel_id):
    conn = db(); c = conn.cursor()
    c.execute("UPDATE tickets SET status='open', accepted_by=NULL WHERE channel_id=?", (channel_id,))
    conn.commit(); conn.close()

class TicketControlView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)
    async def on_error(self, interaction, error, item):
        print(f"[VIEW ERROR] {getattr(item, 'custom_id', item)}: {error}")
        _print_exc_safe()
        try:
            msg = f"❌ Ошибка кнопки: `{type(error).__name__}: {error}`"
            if interaction.response.is_done():
                await interaction.followup.send(msg, ephemeral=True)
            else:
                await interaction.response.send_message(msg, ephemeral=True)
        except: pass
    async def _row(self, interaction):
        try:
            conn = db(); c = conn.cursor()
            c.execute("SELECT user_id, number, status, accepted_by FROM tickets WHERE channel_id = ?", (interaction.channel.id,))
            r = c.fetchone(); conn.close(); return r
        except Exception as e:
            print(f"[TICKET] row error: {e}"); return None

    @discord.ui.button(label="✅ Взять", style=discord.ButtonStyle.success, custom_id="ticket_accept")
    async def accept(self, interaction, button):
        if not has_any_role(interaction.user, [ADMIN_ROLE_ID, PROJECT_ROLE_ID, S_MEMBER_ROLE_ID]):
            return await interaction.response.send_message("❌ Нет прав.", ephemeral=True)
        row = await self._row(interaction)
        if not row:
            return await interaction.response.send_message("❌ Это не тикет.", ephemeral=True)
        uid, num, status, accepted_by = row
        if status == "closed":
            return await interaction.response.send_message("❌ Тикет закрыт. Сначала **🔓 Открыть**.", ephemeral=True)
        if accepted_by and accepted_by != interaction.user.id:
            return await interaction.response.send_message(f"❌ Уже взят <@{accepted_by}>.", ephemeral=True)
        try:
            cat = interaction.guild.get_channel(TICKET_ACCEPTED_CATEGORY_ID)
            if isinstance(cat, discord.CategoryChannel):
                await safe_channel_edit(
                    interaction.channel,
                    name=f"ticket-accepted-{(num or 0):05d}",
                    category=cat,
                )
            conn = db(); c = conn.cursor()
            c.execute("UPDATE tickets SET status='accepted', accepted_by=? WHERE channel_id=?", (interaction.user.id, interaction.channel.id))
            conn.commit(); conn.close()
            await interaction.response.send_message(f"✅ Взят {interaction.user.mention}.")
            await bot_log(f"Тикет #{num:05d} взят {interaction.user.mention}")
            audit("ticket_accept", interaction.user.id, interaction.channel.id, num)
        except Exception as e:
            print(f"[ACCEPT] {e}")
            try: await interaction.response.send_message(f"❌ {e}", ephemeral=True)
            except: pass

    @discord.ui.button(label="🔒 Закрыть", style=discord.ButtonStyle.danger, custom_id="ticket_close")
    async def close(self, interaction, button):
        if not has_any_role(interaction.user, [ADMIN_ROLE_ID, PROJECT_ROLE_ID, S_MEMBER_ROLE_ID]):
            return await interaction.response.send_message("❌ Нет прав.", ephemeral=True)
        row = await self._row(interaction)
        if not row:
            return await interaction.response.send_message("❌ Это не тикет.", ephemeral=True)
        uid, num, status, accepted_by = row
        if status == "closed":
            return await interaction.response.send_message("❌ Уже закрыт.", ephemeral=True)
        cat = interaction.guild.get_channel(TICKET_CLOSED_CATEGORY_ID)
        if not isinstance(cat, discord.CategoryChannel):
            return await interaction.response.send_message(f"❌ Категория закрытых не найдена (ID: `{TICKET_CLOSED_CATEGORY_ID}`).", ephemeral=True)
        try:
            user = interaction.guild.get_member(uid)
            ow = build_ticket_overwrites(interaction.guild, user, allow_user_send=False)
            await safe_channel_edit(
                interaction.channel,
                name=f"ticket-closed-{(num or 0):05d}",
                category=cat,
                overwrites=ow,
            )
            conn = db(); c = conn.cursor()
            c.execute("UPDATE tickets SET status='closed', accepted_by=NULL WHERE channel_id=?", (interaction.channel.id,))
            conn.commit(); conn.close()
            await interaction.response.send_message("🔒 Закрыт. Автор видит историю, но писать не может. Кнопка **🔓 Открыть** вернёт доступ.")
            await bot_log(f"Тикет #{num:05d} закрыт {interaction.user.mention}")
            audit("ticket_close", interaction.user.id, interaction.channel.id, num)
            if user and accepted_by:
                try:
                    emb = discord.Embed(title="⭐ Оцените работу администратора",
                        description="Нажмите кнопку — оценка конфиденциальна.", color=discord.Color.gold())
                    await user.send(embed=emb, view=RatingView(accepted_by, num))
                except: pass
        except discord.Forbidden:
            try: await interaction.response.send_message("❌ Нет прав. Дай боту `Manage Channels` в категории.", ephemeral=True)
            except: pass
        except Exception as e:
            print(f"[CLOSE] {type(e).__name__}: {e}")
            try: await interaction.response.send_message(f"❌ Ошибка: `{type(e).__name__}: {e}`", ephemeral=True)
            except: pass

    @discord.ui.button(label="🔓 Открыть", style=discord.ButtonStyle.primary, custom_id="ticket_reopen")
    async def reopen_ticket(self, interaction, button):
        row = await self._row(interaction)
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
            return await interaction.response.send_message(f"❌ Категория открытых не найдена (ID: `{TICKET_FREE_CATEGORY_ID}`).", ephemeral=True)
        try:
            user = interaction.guild.get_member(uid)
            ow = build_ticket_overwrites(interaction.guild, user, allow_user_send=True)
            await asyncio.gather(
                safe_channel_edit(
                    interaction.channel,
                    name=f"ticket-A{(num or 0):05d}",
                    category=cat,
                    overwrites=ow,
                ),
                asyncio.to_thread(_reopen_db_update, interaction.channel.id),
            )
            await interaction.response.send_message("🔓 Открыт. Тикет свободен для любого админа.")
            emb = discord.Embed(title="🔓 Тикет открыт",
                description=f"{user.mention if user else 'Участник'}, тикет снова активен.",
                color=discord.Color.green())
            await interaction.channel.send(embed=emb, view=TicketControlView())
            await bot_log(f"Тикет #{num:05d} переоткрыт {interaction.user.mention}")
            audit("ticket_reopen", interaction.user.id, interaction.channel.id, num)
        except discord.Forbidden:
            try: await interaction.response.send_message("❌ Нет прав. Дай боту `Manage Channels` в категории.", ephemeral=True)
            except: pass
        except Exception as e:
            print(f"[REOPEN] {type(e).__name__}: {e}")
            try: await interaction.response.send_message(f"❌ Ошибка: `{type(e).__name__}: {e}`", ephemeral=True)
            except: pass

    @discord.ui.button(label="🗑️ Удалить", style=discord.ButtonStyle.secondary, custom_id="ticket_delete")
    async def delete_ticket(self, interaction, button):
        has_delete = discord.utils.get(interaction.user.roles, id=TICKET_DELETE_ROLE_ID) is not None
        has_admin = has_any_role(interaction.user, [PROJECT_ROLE_ID, S_MEMBER_ROLE_ID])
        if not (has_delete or has_admin):
            return await interaction.response.send_message("❌ Нет прав.", ephemeral=True)
        row = await self._row(interaction)
        if not row:
            return await interaction.response.send_message("❌ Это не тикет.", ephemeral=True)
        num = row[1]
        try:
            conn = db(); c = conn.cursor()
            c.execute("DELETE FROM tickets WHERE channel_id = ?", (interaction.channel.id,))
            c.execute("DELETE FROM ticket_notes WHERE channel_id = ?", (interaction.channel.id,))
            conn.commit(); conn.close()
            await interaction.response.send_message("🗑️ Удаляю…")
            await bot_log(f"Тикет #{num:05d} УДАЛЁН {interaction.user.mention}")
            audit("ticket_delete", interaction.user.id, interaction.channel.id, num)
            try: await interaction.channel.delete()
            except Exception as e: print(f"[DELETE] {e}")
        except Exception as e:
            print(f"[DELETE] {e}")
            try: await interaction.response.send_message(f"❌ {e}", ephemeral=True)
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
        row = await self._row(interaction)
        if not row:
            return await interaction.response.send_message("❌ Это не тикет.", ephemeral=True)
        num = row[1]
        try:
            conn = db(); c = conn.cursor()
            c.execute("UPDATE tickets SET escalated_to = ? WHERE channel_id = ?", (CURATOR_ADMIN_ID, interaction.channel.id))
            conn.commit(); conn.close()
            await safe_channel_edit(
                interaction.channel,
                name=f"ticket-escalated-{(num or 0):05d}",
            )
            await interaction.response.send_message("🚨 Эскалирован куратору админов.")
            try: await interaction.channel.send(f"<@&{CURATOR_ADMIN_ID}> — требуется вмешательство.")
            except: pass
            await bot_log(f"Тикет #{num:05d} ЭСКАЛИРОВАН {interaction.user.mention}")
            audit("ticket_escalate", interaction.user.id, interaction.channel.id, num)
        except Exception as e:
            print(f"[ESCALATE] {e}")
            try: await interaction.response.send_message(f"❌ {e}", ephemeral=True)
            except: pass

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
                        conn.close()
                        return await interaction.response.send_message(
                            f"❌ У вас есть закрытый тикет: <#{ch_id}>. Нажмите **🔓 Открыть** в нём.",
                            ephemeral=True)
                    else:
                        conn.close()
                        return await interaction.response.send_message(f"❌ У вас уже есть активный тикет: <#{ch_id}>", ephemeral=True)
                else:
                    c.execute("DELETE FROM tickets WHERE channel_id = ?", (ch_id,)); conn.commit()

            c.execute("INSERT OR IGNORE INTO ticket_counter (id, last_number) VALUES (1, 0)")
            c.execute("UPDATE ticket_counter SET last_number = last_number + 1 WHERE id = 1")
            c.execute("SELECT last_number FROM ticket_counter WHERE id = 1")
            num = c.fetchone()[0]; conn.commit(); conn.close()

            cat = guild.get_channel(TICKET_FREE_CATEGORY_ID)
            if not isinstance(cat, discord.CategoryChannel):
                return await interaction.response.send_message("❌ Категория тикетов не найдена.", ephemeral=True)

            overwrites = build_ticket_overwrites(guild, user, allow_user_send=True)
            ch = await guild.create_text_channel(f"ticket-A{num:05d}", category=cat, overwrites=overwrites)

            conn = db(); c = conn.cursor()
            c.execute("INSERT INTO tickets (channel_id, user_id, number, status, created_at) VALUES (?, ?, ?, 'open', ?)",
                      (ch.id, user.id, num, datetime.utcnow().isoformat()))
            conn.commit(); conn.close()

            await ch.send(f"{user.mention}\n{TICKET_HELP_TEXT}", view=TicketControlView())
            await ch.send("📋 **Выберите форму обращения:**", view=TicketFormView())
            await interaction.response.send_message(f"✅ Тикет создан: {ch.mention}", ephemeral=True)
            await bot_log(f"Тикет #{num:05d} создан {user.mention}")
            audit("ticket_create", user.id, ch.id, num)
        except Exception as e:
            print(f"[OPEN] {e}")
            _print_exc_safe()
            try:
                if not interaction.response.is_done():
                    await interaction.response.send_message(f"❌ Ошибка: {e}", ephemeral=True)
            except: pass

# ============================================================
# ПАНЕЛЬ
# ============================================================
class PanelSelect(discord.ui.Select):
    def __init__(self, author):
        self.author = author
        options = [discord.SelectOption(label="👤 Пользователь", value="user", description="Экономика, инфо, игры, войс")]
        if has_any_role(author, [WHITELIST_ROLE_ID, ADMIN_ROLE_ID, PROJECT_ROLE_ID, S_MEMBER_ROLE_ID, D_MEMBER_ROLE_ID]):
            options.append(discord.SelectOption(label="🛡️ Администратор", value="admin", description="Варны, mute, тикеты, смены"))
        if has_any_role(author, [PROJECT_ROLE_ID, S_MEMBER_ROLE_ID, D_MEMBER_ROLE_ID]):
            options.append(discord.SelectOption(label="👑 Проект / S-Member", value="project", description="Управление доступами, wipe"))
        if has_any_role(author, [S_MEMBER_ROLE_ID, PROJECT_ROLE_ID, D_MEMBER_ROLE_ID]):
            options.append(discord.SelectOption(label="💎 S-Member", value="smember", description="smgive, wipe"))
        if has_any_role(author, [EVENT_MASTER_ROLE_ID, PROJECT_ROLE_ID, D_MEMBER_ROLE_ID]):
            options.append(discord.SelectOption(label="🎉 Event Master", value="evm", description="evmhearing, evmpoll"))
        if has_any_role(author, [CURATOR_SYS_ID, PROJECT_ROLE_ID, S_MEMBER_ROLE_ID, D_MEMBER_ROLE_ID]):
            options.append(discord.SelectOption(label="⚙️ Куратор системных", value="cs", description="Казна, лидеры, контракты, точки"))
        if has_any_role(author, [CURATOR_USER_ID, PROJECT_ROLE_ID, S_MEMBER_ROLE_ID, D_MEMBER_ROLE_ID]):
            options.append(discord.SelectOption(label="🎭 Куратор пользовательских", value="cu", description="Лидеры, замы, войны, фракции"))
        if has_any_role(author, [CURATOR_ADMIN_ID, PROJECT_ROLE_ID, S_MEMBER_ROLE_ID, D_MEMBER_ROLE_ID]):
            options.append(discord.SelectOption(label="🧑‍⚖️ Куратор админов", value="ca", description="Админы, варны, статистика"))
        if has_any_role(author, [ROLE_BRC]):
            options.append(discord.SelectOption(label="🐆 Снежные Барсы", value="brc", description="Контракты, казна, события"))
        if has_any_role(author, [ROLE_AS]):
            options.append(discord.SelectOption(label="🗡️ Ас-Сайф", value="as", description="Казна, события, наркотики"))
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
                "`!balance` · `!pay @user 100 Причина` · `!daily` · `!rich`\n\n"
                "**ℹ️ Инфо:**\n"
                "`!profile [@user]` · `!serverinfo` · `!ping`\n\n"
                "**🎮 Игры:**\n"
                "`!blackjack 50` — блэкджек (кнопки: Ещё / Стоп)\n\n"
                "**🎫 Тикеты:**\n"
                "`!tickethelp` · `!rate_ticket` · `!forms`\n\n"
                "**📻 Рации:**\n"
                "`!r200panel` — панель раций (200/190 Гц, от себя / анонимно)\n\n"
                "**💊 Наркотики:**\n"
                "`!invdrugs` — инвентарь\n"
                "`!usedrug <наркотик> <граммы>` — использовать\n"
                "`!selldrug @user <наркотик> <граммы> <цена>` — продать\n\n"
                "**🏴 Кланы:**\n"
                "`!leave_faction` — покинуть фракцию\n\n"
                f"**🎙️ Войс:** зайди в <#{VOICE_TRIGGER_ID}>"
            ),
            "admin": (
                "🛡️ **Администратор**\n\n"
                "**⚠️ Варны игрокам:**\n"
                "`!warn` — панель выдачи\n"
                "`!remwarn @user` · `!warns` · `!history @user`\n\n"
                "**🔇 Модерация:**\n"
                "`!mute @user 10m` · `!unmute @user` · `!clear 20`\n\n"
                "**👔 Смена:**\n"
                "`!duty start` · `!duty end` · `!dutylist`\n\n"
                "**💀 RPK:**\n"
                "`!rpk @user Причина` — Whitelist снять, ник → RPK, баланс → 100$\n\n"
                "**🎫 Тикеты:**\n"
                "`!ticketmanager` · `!ticketstats` · `!closeticket` · `!deleteticket` · `!ticketnotes` · `!checkticket` · `!acceptticket @user` · `!deacceptticket` · `!checkticketconfig`\n\n"
                "**Кнопки в тикете:** ✅ Взять · 🔒 Закрыть · 🔓 Открыть · 🗑️ Удалить · 📝 Заметка · ↪️ Передать · 🚨 Эскалация"
            ),
            "project": (
                "👑 **Проект / S-Member / D-Member**\n\n"
                "**📋 Списки:** `!ocurslist` · `!oadminlist` · `!curlist`\n"
                "**⚙️ Доступы:** `!oaddcs/!oremcs` · `!oaddcu/!oremcu` · `!oaddca/!oremca` · `!oaddsm/!oremsm` · `!oevmgive/!oevmrem`\n"
                "**💎 S-Member:** `!smgive @user 500` · `!smtake @user 500` · `!wipe confirm`\n"
                "**📨 Рассылка:** `!dmwhitelist Текст` · `!dmnowhitelist Текст` · `!spamls`\n"
                "**👑 КП:** `!kp` (панель) · `!kpwipe` · `!kpsay` · `!kpmember` · `!kpserverinfo` · `!kpsnoop` · `!kpclear` · `!kpshutdown`\n"
                "**🛡️ Руководство:** `!aduty` (панель) · `!task` · `!tasklist` · `!taskdone <id>` · `!resetstats`"
            ),
            "smember": (
                "💎 **S-Member**\n\n"
                "`!smgive @user 500 Причина`\n"
                "`!smtake @user 500 Причина`\n"
                "`!wipe confirm`\n"
                "`!dmwhitelist Текст` / `!dmnowhitelist Текст`\n"
                "`!spamls`\n"
                "`!aduty` · `!task` · `!resetstats`\n"
                "Все `!o…` доступны"
            ),
            "evm": (
                "🎉 **Event Master**\n\n"
                "`!evmhearing Текст` — слухи по рации\n"
                "`!evmpoll Вопрос | Вар1 | Вар2` — опрос"
            ),
            "cs": (
                "⚙️ **Куратор системных**\n\n"
                "**💰 Казна:** `!csaddmoney_brc 1000` · `!csaddmoney_as 1000` · `!csaddmoney_kang 1000`\n"
                "**👑 Лидеры:** `!csleaders` · `!csgiveleader_brc/as/kang @user` · `!csgivedeputy_brc/as/kang @user` · `!csremoveleader @user`\n"
                "**📄 Контракты:** `!addcontract_brc Название 500` · `!cscontractplus_brc 1`\n"
                "**⚔️ Войны:** `!cswars` · `!cswar @l1 @l2` · `!csoffwar @l1 @l2`\n"
                "**🎯 Точки:** `!capture` (панель) · `!capturenull Точка` · `!points`\n"
                "**💊 Склад Ас-Сайф:** `!csgiveing_as <ингредиент> <граммы>`\n"
                "**📊 Стата:** `!factionstats`"
            ),
            "cu": (
                "🎭 **Куратор пользовательских**\n\n"
                "`!cugiveleader @user` — выдать лидера + создать фракцию\n"
                "`!cugivezleader @user` — выдать зама\n"
                "`!curemoveleader @user` — снять все роли фракции\n"
                "`!curemoveleader-z @user` — снять зама\n"
                "`!curemovefaction` — панель удаления фракции\n"
                "`!cuwars` · `!cuwar @l1 @l2 Территория` · `!cuoffwar @l1 @l2`\n"
                "`!fwarn` (панель) · `!fwarns` · `!fremovewarn <id>` — варны фракциям (0/5)\n"
                "`!factionstats`"
            ),
            "ca": (
                "🧑‍⚖️ **Куратор админов**\n\n"
                "**👑 Админы:** `!caaddadmin @user` · `!caremadmin @user` · `!calistadmin`\n"
                "**⚠️ Варны админам (0/5):** `!awarn` (панель) · `!awarns` · `!ahistory @user` · `!aremovewarn @user`\n"
                "**⚠️ Варны лидерам (0/5):** `!lwarn` (панель) · `!lwarns` · `!lhistory @user` · `!lremovewarn @user`\n"
                "**📊 Досье:** `!admincheck @user` · `!adminstats` · `!admin_of_the_week`\n"
                "**🚨 Жалобы:** `!adminreports` · `!closereport <id>`\n"
                "**📝 Отработки:** `!task` · `!tasklist` · `!taskdone <id>`\n"
                "**🧹 Сброс:** `!resetstats` / `!resetstats @user`"
            ),
            "brc": (
                "🐆 **Снежные Барсы**\n\n"
                "**💼 Всем:** `!balance_brc` · `!pay_brc 100` · `!contracts_brc` · `!acceptcontract_brc 1` · `!mp_brc` · `!mpjoin <id>` · `!mplist <id>`\n"
                "**👑 Лидер/зам:** `!take_brc 100` · `!invite_brc @user` · `!kick_brc @user` · `!mpcreate_brc Название` · `!mpend_brc`"
            ),
            "as": (
                "🗡️ **Ас-Сайф**\n\n"
                "**💼 Всем:** `!balance_as` · `!pay_as 100` · `!mp_as` · `!mpjoin <id>` · `!mplist <id>`\n"
                "**💊 Наркотики:** `!wh_as` (склад) · `!invdrugs` (инвентарь) · `!usedrug <наркотик> <граммы>` · `!selldrug @user <наркотик> <граммы> <цена>`\n"
                "**👑 Лидер/зам:** `!take_as 100` · `!invite_as @user` · `!kick_as @user` · `!mpcreate_as Название` · `!mpend_as` · `!createdrug <наркотик> [граммы]`"
            ),
            "kang": (
                "🔥 **KANG**\n\n"
                "**💼 Всем:** `!balance_kang` · `!pay_kang 100` · `!mp_kang` · `!mpjoin <id>` · `!mplist <id>`\n"
                "**👑 Лидер/зам:** `!take_kang 100` · `!invite_kang @user` · `!kick_kang @user` · `!mpcreate_kang Название` · `!mpend_kang`"
            ),
            "user_f": (
                "🏴 **Пользовательская фракция**\n\n"
                "**💼 Всем:** `!balance_user` · `!pay_user 100` · `!faction_info` · `!roster` · `!mp_user` · `!mpjoin <id>` · `!mplist <id>`\n"
                "**👑 Лидер/зам:** `!take_user 100` · `!invite_user @user` · `!kick_user @user` · `!mpcreate_user Название` · `!mpend_user`\n"
                "**⭐ Лидер:** `!faction_setname Название` · `!faction_setdesc Описание`\n"
                "**🚪 Выйти:** `!leave_faction`"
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
# ПОЛЬЗОВАТЕЛЬСКИЕ КОМАНДЫ (ограничены #чат-команд)
# ============================================================
@bot.command(name='balance')
@user_command_channel_only()
async def balance(ctx):
    await ctx.send(f"💰 {ctx.author.mention}, баланс: **{get_balance(ctx.author.id)}$**")

@bot.command(name='pay')
@user_command_channel_only()
async def pay(ctx, target: discord.Member, amount: int, *, reason: str):
    if amount <= 0: return await ctx.send("Сумма > 0.")
    if target.id == ctx.author.id: return await ctx.send("Нельзя перевести самому себе.")
    if get_balance(ctx.author.id) < amount: return await ctx.send("Недостаточно.")
    update_balance(ctx.author.id, -amount); update_balance(target.id, amount)
    await ctx.send(f"✅ {ctx.author.mention} → {target.mention}: **{amount}$**. {reason}")
    await bot_log(f"pay: {ctx.author.mention} → {target.mention} | {amount}$")
    audit("pay", ctx.author.id, target.id, f"{amount}$: {reason}")

@bot.command(name='daily')
@user_command_channel_only()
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
@user_command_channel_only()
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
@user_command_channel_only()
async def ping(ctx):
    await ctx.send(f"🏓 **{round(bot.latency * 1000)} мс**")

@bot.command(name='serverinfo')
@user_command_channel_only()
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
@user_command_channel_only()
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

# ============================================================
# BLACKJACK — с кнопками + подкрутка карт (только для LUCKY_USER_ID)
# ============================================================
class BlackjackView(discord.ui.View):
    def __init__(self, user, bet: int, deck: list, user_total: int, bot_total: int):
        super().__init__(timeout=120)
        self.user = user
        self.bet = bet
        self.deck = deck
        self.user_total = user_total
        self.bot_total = bot_total
        self.finished = False
        self.is_lucky = (user.id == LUCKY_USER_ID)

    async def _finish(self, interaction, msg: str):
        self.finished = True
        self.stop()
        for child in self.children:
            child.disabled = True
        await interaction.response.edit_message(content=msg, view=self)

    def _lucky_card(self) -> int:
        """Подкрутка карты: чтобы сумма была 18–21, но перебор ВОЗМОЖЕН если жадничать."""
        if self.user_total >= 17:
            return random.choice([2, 3, 4, 5, 6])
        if self.user_total >= 12:
            return random.choice([4, 5, 6, 7, 8])
        return random.choice([6, 7, 8, 9, 10])

    def _lucky_win(self) -> bool:
        """70% шанс победы (только если он НЕ перебрал и у бота НЕ больше)."""
        return self.is_lucky and random.random() < LUCKY_WIN_CHANCE

    @discord.ui.button(label="🃏 Ещё", style=discord.ButtonStyle.primary)
    async def hit(self, interaction, button):
        if interaction.user.id != self.user.id:
            return await interaction.response.send_message("❌ Это не ваша игра.", ephemeral=True)
        if self.finished:
            return

        if self.is_lucky:
            card = self._lucky_card()
        else:
            card = self.deck.pop()

        self.user_total += card

        # ПЕРЕБОР = ПРОИГРЫШ. ВСЕГДА. БЕЗ ИСКЛЮЧЕНИЙ.
        if self.user_total > 21:
            update_balance(self.user.id, -self.bet)
            await self._finish(
                interaction,
                f"🎴 Вы: **{self.user_total}** (перебор)\n😢 Поражение. -{self.bet}$"
            )
            return

        await interaction.response.edit_message(
            content=f"🎴 Вы: **{self.user_total}**, бот: **{self.bot_total}**\n\n🃏 Ещё или ✋ Стоп?",
            view=self,
        )

    @discord.ui.button(label="✋ Стоп", style=discord.ButtonStyle.danger)
    async def stand(self, interaction, button):
        if interaction.user.id != self.user.id:
            return await interaction.response.send_message("❌ Это не ваша игра.", ephemeral=True)
        if self.finished:
            return

        # Бот добирает до 17+
        while self.bot_total < 17:
            self.bot_total += self.deck.pop()

        # ⚠️ Сначала проверяем ПЕРЕБОР ИГРОКА (уже невозможно — мы в stand, но на всякий)
        if self.user_total > 21:
            update_balance(self.user.id, -self.bet)
            await self._finish(
                interaction,
                f"🎴 Вы: **{self.user_total}** (перебор)\n😢 Поражение. -{self.bet}$"
            )
            return

        # ⚠️ Перебор БОТА — победа игрока (честно)
        if self.bot_total > 21:
            update_balance(self.user.id, self.bet)
            await self._finish(
                interaction,
                f"🎴 Вы: **{self.user_total}**, бот: **{self.bot_total}** (перебор)\n🎉 Победа! +{self.bet}$"
            )
            return

        # ⚠️ У БОТА БОЛЬШЕ — ПРОИГРЫШ (даже для счастливого!)
        # НО: счастливый может "вытянуть" 70% победу ТОЛЬКО если у него >= у бота
        # (т.е. подкрутка работает только когда он не проигрывает по очкам)
        if self.user_total > self.bot_total:
            update_balance(self.user.id, self.bet)
            await self._finish(
                interaction,
                f"🎴 Вы: **{self.user_total}**, бот: **{self.bot_total}**\n🎉 Победа! +{self.bet}$"
            )
            return

        if self.user_total == self.bot_total:
            # при равенстве — 70% шанс для счастливого выиграть, иначе ничья
            if self._lucky_win():
                update_balance(self.user.id, self.bet)
                await self._finish(
                    interaction,
                    f"🎴 Вы: **{self.user_total}**, бот: **{self.bot_total}**\n🎉 Победа! +{self.bet}$"
                )
            else:
                await self._finish(
                    interaction,
                    f"🎴 Вы: **{self.user_total}**, бот: **{self.bot_total}**\n🤝 Ничья."
                )
            return

        # У БОТА БОЛЬШЕ — ПРОИГРЫШ ВСЕГДА (даже для счастливого)
        update_balance(self.user.id, -self.bet)
        await self._finish(
            interaction,
            f"🎴 Вы: **{self.user_total}**, бот: **{self.bot_total}**\n😢 Поражение. -{self.bet}$"
        )


@bot.command(name='blackjack')
@user_command_channel_only()
async def blackjack(ctx, bet: int = 10):
    if bet < 1 or bet > 100000:
        return await ctx.send("❌ Ставка 1–100000$.")
    if get_balance(ctx.author.id) < bet:
        return await ctx.send("❌ Мало денег.")
    deck = list(range(2, 12)) * 4
    random.shuffle(deck)
    user_total = deck.pop() + deck.pop()
    bot_total = deck.pop() + deck.pop()
    view = BlackjackView(ctx.author, bet, deck, user_total, bot_total)
    await ctx.send(
        f"🎴 Вы: **{user_total}**, бот: **{bot_total}**\n\n🃏 Ещё или ✋ Стоп?",
        view=view,
    )

# ============================================================
# РАЦИИ — статичная панель (как ticketmanager)
# ============================================================
import time

_RADIO_COOLDOWN_SEND = {}    # user_id -> timestamp последней отправки
RADIO_SEND_COOLDOWN = 10     # сек между отправками

class RadioModal(discord.ui.Modal):
    def __init__(self, freq: str, channel_id: int, title: str, anonymous: bool = False):
        super().__init__(title=title)
        self.freq = freq
        self.channel_id = channel_id
        self.anonymous = anonymous
        self.msg_input = discord.ui.TextInput(label="Сообщение", style=discord.TextStyle.paragraph, max_length=500, required=True)
        self.img_input = discord.ui.TextInput(label="Ссылка на изображение (необязательно)", style=discord.TextStyle.short, max_length=500, required=False)
        self.add_item(self.msg_input)
        self.add_item(self.img_input)

    async def on_submit(self, interaction):
        now = time.time()
        last = _RADIO_COOLDOWN_SEND.get(interaction.user.id, 0)
        if now - last < RADIO_SEND_COOLDOWN:
            wait = RADIO_SEND_COOLDOWN - (now - last)
            return await interaction.response.send_message(f"⏳ Подождите **{wait:.1f}с**.", ephemeral=True)
        _RADIO_COOLDOWN_SEND[interaction.user.id] = now

        ch = interaction.client.get_channel(self.channel_id)
        if not ch:
            return await interaction.response.send_message("❌ Канал рации не найден.", ephemeral=True)
        text = f"***Частота {self.freq}Гц*** *- {self.msg_input.value}*"
        if not self.anonymous:
            text = f"*От {interaction.user.mention}*\n" + text
        emb = discord.Embed(description=text, color=discord.Color.gold())
        if self.img_input.value:
            emb.set_image(url=self.img_input.value)
        try:
            await ch.send(embed=emb)
            await interaction.response.send_message(f"📻 Отправлено на {self.freq} Гц.", ephemeral=True)
            await bot_log(f"Рация {self.freq}Гц: {interaction.user.mention} → {ch.mention}" + (" (анон)" if self.anonymous else ""))
        except Exception as e:
            await interaction.response.send_message(f"❌ Ошибка: {e}", ephemeral=True)


# ============================================================
# ПАНЕЛЬ РАЦИЙ — !r200panel
# ============================================================
class RadioPanelView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    async def _check_cooldown(self, interaction) -> bool:
        now = time.time()
        last = _RADIO_COOLDOWN_SEND.get(interaction.user.id, 0)
        if now - last < RADIO_SEND_COOLDOWN:
            wait = RADIO_SEND_COOLDOWN - (now - last)
            await interaction.response.send_message(f"⏳ Подождите **{wait:.1f}с**.", ephemeral=True)
            return False
        return True

    @discord.ui.button(label="📻 200 Гц (от себя)", style=discord.ButtonStyle.primary, custom_id="radio_200_self")
    async def radio_200_self(self, interaction, button):
        if not has_any_role(interaction.user, [WHITELIST_ROLE_ID, PROJECT_ROLE_ID, S_MEMBER_ROLE_ID, D_MEMBER_ROLE_ID]):
            return await interaction.response.send_message("❌ Нужна роль Whitelist.", ephemeral=True)
        if not await self._check_cooldown(interaction):
            return
        await interaction.response.send_modal(RadioModal("200", R200_CHANNEL_ID, "Рация 200Гц (от себя)", anonymous=False))

    @discord.ui.button(label="📻 200 Гц (анонимно)", style=discord.ButtonStyle.secondary, custom_id="radio_200_anon")
    async def radio_200_anon(self, interaction, button):
        if not has_any_role(interaction.user, [WHITELIST_ROLE_ID, PROJECT_ROLE_ID, S_MEMBER_ROLE_ID, D_MEMBER_ROLE_ID]):
            return await interaction.response.send_message("❌ Нужна роль Whitelist.", ephemeral=True)
        if not await self._check_cooldown(interaction):
            return
        await interaction.response.send_modal(RadioModal("200", R200_CHANNEL_ID, "Рация 200Гц (анонимно)", anonymous=True))

    @discord.ui.button(label="📻 190 Гц (от себя)", style=discord.ButtonStyle.danger, custom_id="radio_190_self")
    async def radio_190_self(self, interaction, button):
        if not has_any_role(interaction.user, [ROLE_KANG, PROJECT_ROLE_ID, S_MEMBER_ROLE_ID, D_MEMBER_ROLE_ID]):
            return await interaction.response.send_message("❌ Нужна роль KANG.", ephemeral=True)
        if not await self._check_cooldown(interaction):
            return
        await interaction.response.send_modal(RadioModal("190", R190_CHANNEL_ID, "Рация 190Гц (от себя)", anonymous=False))

    @discord.ui.button(label="📻 190 Гц (анонимно)", style=discord.ButtonStyle.secondary, custom_id="radio_190_anon")
    async def radio_190_anon(self, interaction, button):
        if not has_any_role(interaction.user, [ROLE_KANG, PROJECT_ROLE_ID, S_MEMBER_ROLE_ID, D_MEMBER_ROLE_ID]):
            return await interaction.response.send_message("❌ Нужна роль KANG.", ephemeral=True)
        if not await self._check_cooldown(interaction):
            return
        await interaction.response.send_modal(RadioModal("190", R190_CHANNEL_ID, "Рация 190Гц (анонимно)", anonymous=True))


@bot.command(name='r200panel')
@admin_check()
async def r200panel_cmd(ctx):
    """Создать статичную панель раций."""
    emb = discord.Embed(
        title="📻 Рации GoneX RP",
        description=(
            "Нажмите на кнопку ниже, чтобы отправить сообщение.\n\n"
            "• **200 Гц** — Whitelist\n"
            "• **190 Гц** — KANG"
        ),
        color=discord.Color.gold(),
    )
    await ctx.send(embed=emb, view=RadioPanelView())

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

# ============================================================
# ВАРНЫ ИГРОКАМ — панель (лимит 3 / 5 для VIP)
# ============================================================
class PlayerWarnModal(discord.ui.Modal, title="Выдать варн игроку"):
    def __init__(self, target: discord.Member):
        super().__init__()
        self.target = target
        self.reason_input = discord.ui.TextInput(
            label="Причина",
            style=discord.TextStyle.paragraph,
            max_length=500,
            required=True,
        )
        self.add_item(self.reason_input)

    async def on_submit(self, interaction):
        target = self.target
        max_w = 5 if discord.utils.get(target.roles, id=VIP_ROLE_ID) else 3

        conn = db(); c = conn.cursor()
        c.execute(
            "INSERT INTO warns (user_id, mod_id, reason, created_at) VALUES (?, ?, ?, ?)",
            (target.id, interaction.user.id, self.reason_input.value, datetime.utcnow().isoformat()),
        )
        conn.commit()
        c.execute("SELECT COUNT(*) FROM warns WHERE user_id = ? AND active = 1", (target.id,))
        cnt = c.fetchone()[0]
        conn.close()

        # --- эмбед в лог-канал ---
        ch = bot.get_channel(WARN_LOG_CHANNEL_ID)
        if ch:
            emb = discord.Embed(
                title="⚠️ Варн игроку",
                color=discord.Color.orange(),
            )
            emb.set_thumbnail(url=target.display_avatar.url)
            emb.add_field(name="Кому", value=target.mention, inline=True)
            emb.add_field(name="Кто", value=interaction.user.mention, inline=True)
            emb.add_field(name="Счёт", value=f"**{cnt}/{max_w}**", inline=True)
            emb.add_field(name="Причина", value=self.reason_input.value, inline=False)
            emb.set_footer(text=f"ID: {target.id}")
            await ch.send(embed=emb)

        # --- лимит ---
        if cnt >= max_w:
            rr = [r for r in target.roles if r.name != "@everyone" and not r.managed]
            if rr:
                try:
                    await target.remove_roles(*rr, reason=f"{max_w} варнов")
                except: pass
            await interaction.response.send_message(
                embed=discord.Embed(
                    title="🚫 Лимит достигнут",
                    description=f"{target.mention} — **{cnt}/{max_w}**.\nВсе роли сняты.",
                    color=discord.Color.red(),
                ),
                ephemeral=True,
            )
        else:
            await interaction.response.send_message(
                embed=discord.Embed(
                    title="⚠️ Варн выдан",
                    description=f"{target.mention} — **{cnt}/{max_w}**.",
                    color=discord.Color.orange(),
                ),
                ephemeral=True,
            )
        await bot_log(f"warn: {interaction.user.mention} → {target.mention} | {self.reason_input.value[:50]}")
        audit("warn", interaction.user.id, target.id, self.reason_input.value)


class PlayerWarnUserSelect(discord.ui.UserSelect):
    def __init__(self):
        super().__init__(placeholder="Кому выдать варн?")
    async def callback(self, interaction):
        await interaction.response.send_modal(PlayerWarnModal(self.values[0]))


class PlayerWarnView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=60)
        self.add_item(PlayerWarnUserSelect())


@bot.command(name='warn')
@admin_check()
async def warn_panel_cmd(ctx):
    """Панель выдачи варна игроку."""
    emb = discord.Embed(
        title="⚠️ Выдача варна",
        description="Выберите игрока из списка ниже.",
        color=discord.Color.orange(),
    )
    await ctx.send(embed=emb, view=PlayerWarnView())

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
    result = await safe_channel_edit(
        ctx.channel,
        name=f"ticket-closed-{(num or 0):05d}",
        category=cat,
        overwrites=ow,
    )
    if result is None:
        conn.close(); return await ctx.send("❌ Не удалось закрыть тикет (rate limit). Попробуйте позже.")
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
@user_command_channel_only()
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
@user_command_channel_only()
async def ticket_help(ctx):
    await ctx.send(TICKET_HELP_TEXT)

@bot.command(name='checkticketconfig')
@admin_check()
async def check_ticket_config(ctx):
    for name, cid in [
        ("TICKET_FREE_CATEGORY_ID", TICKET_FREE_CATEGORY_ID),
        ("TICKET_ACCEPTED_CATEGORY_ID", TICKET_ACCEPTED_CATEGORY_ID),
        ("TICKET_CLOSED_CATEGORY_ID", TICKET_CLOSED_CATEGORY_ID),
    ]:
        ch = ctx.guild.get_channel(cid)
        if ch is None:
            await ctx.send(f"❌ `{name}` = `{cid}` — не найден")
        elif not isinstance(ch, discord.CategoryChannel):
            await ctx.send(f"⚠️ `{name}` = `{cid}` — это **{type(ch).__name__}**, а не категория!")
        else:
            await ctx.send(f"✅ `{name}` — категория «{ch.name}»")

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

@bot.command(name='smtake')
async def sm_take(ctx, member: discord.Member, amount: int, *, reason: str = "не указана"):
    if not has_any_role(ctx.author, [S_MEMBER_ROLE_ID, PROJECT_ROLE_ID]):
        return await ctx.send("❌ Только S-Member или Проект.")
    if amount <= 0:
        return await ctx.send("❌ Сумма должна быть > 0.")
    bal = get_balance(member.id)
    if bal < amount:
        update_balance(member.id, -bal)
        await ctx.send(
            f"⚠️ {ctx.author.mention} забрал **{bal}$** у {member.mention} "
            f"(запрошено {amount}$, на счёте было только {bal}$). {reason}"
        )
        await bot_log(f"smtake: {ctx.author.mention} → {member.mention} | снято {bal}$ (запрос {amount}$)")
        audit("smtake", ctx.author.id, member.id, f"{bal}$/{amount}$: {reason}")
        return
    update_balance(member.id, -amount)
    await ctx.send(f"💸 {ctx.author.mention} забрал **{amount}$** у {member.mention}. {reason}")
    await bot_log(f"smtake: {ctx.author.mention} → {member.mention} | -{amount}$")
    audit("smtake", ctx.author.id, member.id, f"{amount}$: {reason}")

@bot.command(name='wipe')
async def wipe_cmd(ctx, confirm: str = ""):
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
                "**Не затрагивается:** роли, доступы, фракции, тикеты, варны.\n\n"
                "Для подтверждения: `!wipe confirm`"
            ), color=discord.Color.red())
        return await ctx.send(embed=emb)
    try:
        conn = db(); c = conn.cursor()
        c.execute("UPDATE users SET balance = ?", (DEFAULT_BALANCE,))
        c.execute("UPDATE factions SET balance = 0")
        c.execute("DELETE FROM contracts")
        c.execute("DELETE FROM faction_events")
        c.execute("DELETE FROM faction_event_participants")
        c.execute("DELETE FROM as_warehouse")
        c.execute("DELETE FROM user_drugs")
        c.execute("DELETE FROM active_drugs")
        c.execute("DELETE FROM captured_points")
        conn.commit(); conn.close()
        await ctx.send(f"✅ **WIPE выполнен.** Балансы → {DEFAULT_BALANCE}$, казны → 0$, контракты и события удалены.")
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

@bot.command(name='dmnowhitelist')
@is_project_team()
async def dmnowhitelist_cmd(ctx, *, text: str):
    role = ctx.guild.get_role(WHITELIST_ROLE_ID)
    if not role:
        return await ctx.send("❌ Роль Whitelist не найдена.")
    ok = 0; fail = 0
    targets = [m for m in ctx.guild.members
               if not m.bot and role not in m.roles]
    if not targets:
        return await ctx.send("ℹ️ Нет участников без Whitelist.")
    msg = await ctx.send(f"📨 Рассылка **{len(targets)}** участникам без Whitelist…")
    for m in targets:
        try:
            await m.send(text)
            ok += 1
        except Exception:
            fail += 1
        await asyncio.sleep(0.25)
    await msg.edit(content=f"✅ Рассылка: **{ok}** доставлено, **{fail}** ошибок (закрытые ЛС).")
    await bot_log(f"dmnowhitelist: {ctx.author.mention} → {ok} доставлено, {fail} ошибок")
    audit("dmnowhitelist", ctx.author.id, details=f"{ok}/{fail}")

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
    if not row: conn.close(); return await ctx.send("❌ Контракт не найден.")
    title, reward, taken_by, completed = row
    if completed: conn.close(); return await ctx.send("❌ Контракт уже завершён.")
    if not taken_by: conn.close(); return await ctx.send("❌ Контракт ещё никто не взял.")
    c.execute("UPDATE contracts SET completed = 1 WHERE id = ?", (contract_id,)); conn.commit(); conn.close()
    update_faction_balance("Снежные Барсы", reward)
    await ctx.send(f"✅ Контракт #{contract_id} «{title}» завершён. **{reward}$** в казну Барсов.")
    await bot_log(f"contractplus: #{contract_id} «{title}» +{reward}$ в казну Барсов")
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
# НОВОЕ: !capture / !capturenull
# ============================================================
# ============================================================
# !capture — панель (город + фракция)
# ============================================================
class CaptureCitySelect(discord.ui.Select):
    def __init__(self):
        opts = [discord.SelectOption(label=c, value=c) for c in CAPTURE_POINTS]
        super().__init__(placeholder="Выберите город…", options=opts, min_values=1, max_values=1)

    async def callback(self, interaction):
        city = self.values[0]
        await interaction.response.send_message(
            f"🏙️ Город: **{city}**\nТеперь выберите фракцию:",
            view=CaptureFactionView(city),
            ephemeral=True,
        )


class CaptureFactionSelect(discord.ui.Select):
    def __init__(self, city: str):
        self.city = city
        opts = []
        # системные фракции
        for k, v in FACTIONS.items():
            opts.append(discord.SelectOption(
                label=f"{v['emoji']} {v['name']}",
                value=f"sys:{k}",
            ))
        # пользовательские фракции
        conn = db(); c = conn.cursor()
        c.execute("SELECT id, name FROM custom_factions ORDER BY id")
        rows = c.fetchall(); conn.close()
        for fid, fname in rows:
            opts.append(discord.SelectOption(
                label=f"🏴 #{fid} {fname}",
                value=f"user:{fid}",
            ))
        if not opts:
            opts = [discord.SelectOption(label="Нет фракций", value="none")]
        super().__init__(placeholder="Выберите фракцию…", options=opts[:25], min_values=1, max_values=1)

    async def callback(self, interaction):
        if self.values[0] == "none":
            return await interaction.response.send_message("❌ Фракций нет.", ephemeral=True)
        val = self.values[0]
        conn = db(); c = conn.cursor()

        # проверка: точка уже захвачена?
        c.execute("SELECT faction_type, faction_id, faction_key FROM captured_points WHERE point = ?", (self.city,))
        old = c.fetchone()

        if val.startswith("sys:"):
            key = val.split(":", 1)[1]
            fname = FACTIONS[key]["name"]
            if old:
                c.execute(
                    "UPDATE captured_points SET faction_type = 'system', faction_id = NULL, faction_key = ?, captured_at = ?, last_reward = NULL WHERE point = ?",
                    (key, datetime.utcnow().isoformat(), self.city),
                )
                action = "перезахвачена"
            else:
                c.execute(
                    "INSERT INTO captured_points (point, faction_type, faction_key, captured_at) VALUES (?, 'system', ?, ?)",
                    (self.city, key, datetime.utcnow().isoformat()),
                )
                action = "захвачена"
            conn.commit(); conn.close()
            await interaction.response.edit_message(
                content=f"🏴 Точка **{self.city}** {action}: {FACTIONS[key]['emoji']} **{fname}**",
                view=None,
            )
            await bot_log(f"capture: {interaction.user.mention} → {self.city} → {fname}")
            audit("capture", interaction.user.id, None, f"{self.city} → {key}")
            return

        # пользовательская фракция
        fid = int(val.split(":", 1)[1])
        c.execute("SELECT name FROM custom_factions WHERE id = ?", (fid,))
        row = c.fetchone()
        if not row:
            conn.close()
            return await interaction.response.send_message("❌ Фракция не найдена.", ephemeral=True)
        fname = row[0]
        if old:
            c.execute(
                "UPDATE captured_points SET faction_type = 'user', faction_id = ?, faction_key = NULL, captured_at = ?, last_reward = NULL WHERE point = ?",
                (fid, datetime.utcnow().isoformat(), self.city),
            )
            action = "перезахвачена"
        else:
            c.execute(
                "INSERT INTO captured_points (point, faction_type, faction_id, captured_at) VALUES (?, 'user', ?, ?)",
                (self.city, fid, datetime.utcnow().isoformat()),
            )
            action = "захвачена"
        conn.commit(); conn.close()
        await interaction.response.edit_message(
            content=f"🏴 Точка **{self.city}** {action}: 🏴 **{fname}**",
            view=None,
        )
        await bot_log(f"capture: {interaction.user.mention} → {self.city} → user-faction #{fid}")
        audit("capture", interaction.user.id, fid, f"{self.city} → user #{fid}")


class CaptureFactionView(discord.ui.View):
    def __init__(self, city: str):
        super().__init__(timeout=120)
        self.add_item(CaptureFactionSelect(city))


class CaptureView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=180)
        self.add_item(CaptureCitySelect())


@bot.command(name='capture')
@curator_sys_check()
async def capture_cmd(ctx):
    """Панель захвата точки: город → фракция."""
    emb = discord.Embed(
        title="🎯 Захват точки",
        description="Выберите город, затем фракцию, которой он принадлежит.",
        color=discord.Color.blurple(),
    )
    await ctx.send(embed=emb, view=CaptureView())


@bot.command(name='capturenull')
@curator_sys_check()
async def capturenull_cmd(ctx, *, point: str):
    if point not in CAPTURE_POINTS:
        return await ctx.send(f"❌ Точка не найдена.")
    conn = db(); c = conn.cursor()
    c.execute("SELECT point FROM captured_points WHERE point = ?", (point,))
    if not c.fetchone():
        conn.close(); return await ctx.send(f"⚠️ Точка **{point}** и так свободна.")
    c.execute("DELETE FROM captured_points WHERE point = ?", (point,))
    conn.commit(); conn.close()
    await ctx.send(f"🏳️ Точка **{point}** освобождена.")


@bot.command(name='points')
async def points_cmd(ctx):
    conn = db(); c = conn.cursor()
    c.execute("SELECT point, faction_type, faction_id, faction_key FROM captured_points")
    rows = c.fetchall()
    captured = {p: (ft, fid, fk) for p, ft, fid, fk in rows}
    conn.close()

    emb = discord.Embed(title="🗺️ Точки захвата", color=discord.Color.blurple())
    captured_lines = []
    free_lines = []

    for p in CAPTURE_POINTS:
        if p in captured:
            ft, fid, fk = captured[p]
            if ft == "user":
                conn2 = db(); cc = conn2.cursor()
                cc.execute("SELECT name FROM custom_factions WHERE id = ?", (fid,))
                r = cc.fetchone(); conn2.close()
                fname = r[0] if r else f"#{fid}"
                captured_lines.append(f"🟥 **{p}** — 🏴 {fname}")
            elif ft == "system" and fk and fk in FACTIONS:
                captured_lines.append(f"🟥 **{p}** — {FACTIONS[fk]['emoji']} {FACTIONS[fk]['name']}")
            else:
                # fallback: если faction_key не сохранён
                captured_lines.append(f"🟥 **{p}** — ⚔️ системная фракция")
        else:
            free_lines.append(f"🟩 **{p}**")

    emb.add_field(name="Захваченные", value="\n".join(captured_lines) or "—", inline=False)
    emb.add_field(name="Свободные", value="\n".join(free_lines) or "—", inline=False)
    await ctx.send(embed=emb)

# ============================================================
# НАРКОТИКИ — СКЛАД АС-САЙФ
# ============================================================
def get_warehouse_item(item: str) -> int:
    conn = db(); c = conn.cursor()
    c.execute("SELECT amount FROM as_warehouse WHERE item = ?", (item,))
    row = c.fetchone(); conn.close()
    return row[0] if row else 0

def add_warehouse_item(item: str, amount: int):
    conn = db(); c = conn.cursor()
    c.execute("INSERT OR IGNORE INTO as_warehouse (item, amount) VALUES (?, 0)", (item,))
    c.execute("UPDATE as_warehouse SET amount = amount + ? WHERE item = ?", (amount, item))
    conn.commit(); conn.close()

def remove_warehouse_item(item: str, amount: int) -> bool:
    conn = db(); c = conn.cursor()
    c.execute("SELECT amount FROM as_warehouse WHERE item = ?", (item,))
    row = c.fetchone()
    if not row or row[0] < amount:
        conn.close(); return False
    c.execute("UPDATE as_warehouse SET amount = amount - ? WHERE item = ?", (amount, item))
    conn.commit(); conn.close(); return True

def get_user_drugs(user_id: int) -> dict:
    conn = db(); c = conn.cursor()
    c.execute("SELECT drug, grams FROM user_drugs WHERE user_id = ? AND grams > 0", (user_id,))
    rows = c.fetchall(); conn.close()
    return {drug: grams for drug, grams in rows}

def add_user_drug(user_id: int, drug: str, grams: int):
    conn = db(); c = conn.cursor()
    c.execute("INSERT OR IGNORE INTO user_drugs (user_id, drug, grams) VALUES (?, ?, 0)", (user_id, drug))
    c.execute("UPDATE user_drugs SET grams = grams + ? WHERE user_id = ? AND drug = ?", (grams, user_id, drug))
    conn.commit(); conn.close()

def remove_user_drug(user_id: int, drug: str, grams: int) -> bool:
    conn = db(); c = conn.cursor()
    c.execute("SELECT grams FROM user_drugs WHERE user_id = ? AND drug = ?", (user_id, drug))
    row = c.fetchone()
    if not row or row[0] < grams:
        conn.close(); return False
    c.execute("UPDATE user_drugs SET grams = grams - ? WHERE user_id = ? AND drug = ?", (grams, user_id, drug))
    conn.commit(); conn.close(); return True

def get_active_drug(user_id: int) -> list:
    conn = db(); c = conn.cursor()
    c.execute("SELECT id, drug, ends_at FROM active_drugs WHERE user_id = ? AND active = 1", (user_id,))
    rows = c.fetchall(); conn.close()
    return rows

# --- Команда склада ---
@bot.command(name='wh_as')
async def wh_as_cmd(ctx):
    if not has_any_role(ctx.author, [ROLE_AS, PROJECT_ROLE_ID, S_MEMBER_ROLE_ID, D_MEMBER_ROLE_ID]):
        return await ctx.send("❌ Только для Ас-Сайф.")
    emb = discord.Embed(title="📦 Склад фракции Ас-Сайф", color=discord.Color.dark_green())
    ing_lines = []
    for key, data in INGREDIENTS.items():
        amt = get_warehouse_item(key)
        if amt > 0:
            ing_lines.append(f"{data['emoji']} {data['name']}: **{amt}г**")
    emb.add_field(name="Ингредиенты", value="\n".join(ing_lines) or "—", inline=False)

    drug_lines = []
    for key, data in DRUGS.items():
        amt = get_warehouse_item(f"drug_{key}")
        if amt > 0:
            drug_lines.append(f"{data['emoji']} {data['name']}: **{amt}г**")
    emb.add_field(name="Готовая продукция", value="\n".join(drug_lines) or "—", inline=False)

    if not ing_lines and not drug_lines:
        emb.description = "Склад пуст. Куратор системных может выдать ингредиенты: `!csgiveing_as`"
    await ctx.send(embed=emb)

# --- Выдача ингредиентов куратором ---
@bot.command(name='csgiveing_as')
@curator_sys_check()
async def csgiveing_as_cmd(ctx, ingredient: str, amount: int):
    ingredient = ingredient.lower()
    if ingredient not in INGREDIENTS:
        return await ctx.send(f"❌ Неизвестный ингредиент. Доступные: {', '.join(INGREDIENTS.keys())}")
    if amount <= 0:
        return await ctx.send("❌ Сумма > 0.")
    add_warehouse_item(ingredient, amount)
    await ctx.send(f"✅ {INGREDIENTS[ingredient]['emoji']} {INGREDIENTS[ingredient]['name']} — **+{amount}г** на склад Ас-Сайф.")
    await bot_log(f"csgiveing_as: {ctx.author.mention} → {ingredient} +{amount}г")
    audit("csgiveing_as", ctx.author.id, details=f"{ingredient} +{amount}г")

@bot.command(name='csremoveing_as')
@curator_sys_check()
async def csremoveing_as_cmd(ctx, item: str, amount: int = None):
    """Забрать ингредиент или наркотик со склада Ас-Сайф."""
    item = item.lower()
    conn = db(); c = conn.cursor()

    # Проверяем: ингредиент или наркотик?
    if item in INGREDIENTS:
        key = item
        label = f"{INGREDIENTS[item]['emoji']} {INGREDIENTS[item]['name']}"
        table_key = item
    elif item in DRUGS:
        key = f"drug_{item}"
        label = f"{DRUGS[item]['emoji']} {DRUGS[item]['name']}"
        table_key = key
    else:
        conn.close()
        return await ctx.send(f"❌ Неизвестный предмет. Доступные ингредиенты: `{', '.join(INGREDIENTS.keys())}`\nНаркотики: `{', '.join(DRUGS.keys())}`")

    c.execute("SELECT amount FROM as_warehouse WHERE item = ?", (table_key,))
    row = c.fetchone()
    if not row or row[0] <= 0:
        conn.close()
        return await ctx.send(f"❌ На складе нет **{label}**.")

    have = row[0]
    if amount is None or amount <= 0:
        amount = have  # если не указано — забрать всё
    if amount > have:
        conn.close()
        return await ctx.send(f"❌ На складе только **{have}г** {label}.")

    c.execute("UPDATE as_warehouse SET amount = amount - ? WHERE item = ?", (amount, table_key))
    conn.commit(); conn.close()
    await ctx.send(f"🗑️ Со склада забрано: {label} — **{amount}г**. Осталось: **{have - amount}г**.")
    await bot_log(f"csremoveing_as: {ctx.author.mention} → {table_key} -{amount}г")
    audit("csremoveing_as", ctx.author.id, details=f"{table_key} -{amount}г")

@bot.command(name='asinglist')
async def asinglist_cmd(ctx):
    """Список ингредиентов и рецептов для Ас-Сайф."""
    emb = discord.Embed(
        title="🧪 Ингредиенты и рецепты (Ас-Сайф)",
        description="Куратор системных выдаёт ингредиенты командой:\n`!csgiveing_as <ингредиент> <граммы>`",
        color=discord.Color.dark_green(),
    )

    # --- ингредиенты ---
    ing_lines = []
    for key, data in INGREDIENTS.items():
        ing_lines.append(f"{data['emoji']} `{key}` — {data['name']}")
    emb.add_field(name="📦 Ингредиенты", value="\n".join(ing_lines), inline=False)

    # --- рецепты ---
    recipe_lines = []
    for drug, recipe in DRUG_RECIPES.items():
        parts = [f"{INGREDIENTS[i]['name']} ×{amt}г" for i, amt in recipe.items()]
        recipe_lines.append(f"{DRUGS[drug]['emoji']} **{DRUGS[drug]['name']}** — " + ", ".join(parts))
    emb.add_field(name="🧪 Рецепты (на 100г)", value="\n".join(recipe_lines), inline=False)

    emb.set_footer(text="!createdrug <наркотик> [граммы] — сварить (лидер/зам Ас-Сайф)")
    await ctx.send(embed=emb)

# --- Крафт наркотиков ---
@bot.command(name='createdrug')
async def createdrug_cmd(ctx, drug: str, grams: int = DRUG_BATCH_GRAMS):
    if not is_as_leader_or_deputy(ctx.author):
        return await ctx.send("❌ Только лидер или зам Ас-Сайф.")
    drug = drug.lower()
    if drug not in DRUGS:
        return await ctx.send(f"❌ Неизвестный наркотик. Доступные: {', '.join(DRUGS.keys())}")
    if grams <= 0 or grams % DRUG_BATCH_GRAMS != 0:
        return await ctx.send(f"❌ Количество должно быть кратно {DRUG_BATCH_GRAMS}г.")

    batches = grams // DRUG_BATCH_GRAMS
    recipe = DRUG_RECIPES[drug]
    # проверка ингредиентов
    for ing, amt in recipe.items():
        need = amt * batches
        have = get_warehouse_item(ing)
        if have < need:
            return await ctx.send(f"❌ Не хватает **{INGREDIENTS[ing]['name']}**: нужно {need}г, есть {have}г.")

    # списываем ингредиенты
    for ing, amt in recipe.items():
        remove_warehouse_item(ing, amt * batches)
    add_warehouse_item(f"drug_{drug}", grams)

    emb = discord.Embed(
        title="🧪 Крафт успешен",
        description=f"Создано: {DRUGS[drug]['emoji']} **{DRUGS[drug]['name']}** — **{grams}г**",
        color=discord.Color.green(),
    )
    await ctx.send(embed=emb)
    await bot_log(f"createdrug: {ctx.author.mention} → {drug} {grams}г")
    audit("createdrug", ctx.author.id, details=f"{drug} {grams}г")

# --- Использование наркотика ---
@bot.command(name='usedrug')
@user_command_channel_only()
async def usedrug_cmd(ctx, drug: str, grams: int = 1):
    drug = drug.lower()
    if drug not in DRUGS:
        return await ctx.send(f"❌ Неизвестный наркотик. Доступные: {', '.join(DRUGS.keys())}")
    if grams <= 0:
        return await ctx.send("❌ Граммы > 0.")
    if not remove_user_drug(ctx.author.id, drug, grams):
        return await ctx.send(f"❌ У вас нет {DRUGS[drug]['name']} в таком количестве.")

    # активируем эффект
    minutes = DRUGS[drug]["minutes"]
    ends_at = (datetime.utcnow() + timedelta(minutes=minutes)).isoformat()
    conn = db(); c = conn.cursor()
    c.execute("INSERT INTO active_drugs (user_id, drug, started_at, ends_at, active) VALUES (?, ?, ?, ?, 1)",
              (ctx.author.id, drug, datetime.utcnow().isoformat(), ends_at))
    conn.commit(); conn.close()

    emb = discord.Embed(
        title="💊 Наркотик использован",
        description=f"{ctx.author.mention} употребил **{DRUGS[drug]['name']}** ({grams}г).\n"
                    f"Действие: **{minutes} минут**.\n"
                    f"Правила отключены до: `{ends_at[:19].replace('T', ' ')}`",
        color=discord.Color.purple(),
    )
    await ctx.send(embed=emb)
    await bot_log(f"usedrug: {ctx.author.mention} → {drug} {grams}г | до {ends_at[:19]}")
    audit("usedrug", ctx.author.id, details=f"{drug} {grams}г")

# --- Продажа наркотиков ---
@bot.command(name='selldrug')
@user_command_channel_only()
async def selldrug_cmd(ctx, target: discord.Member, drug: str, grams: int, price: int):
    drug = drug.lower()
    if drug not in DRUGS:
        return await ctx.send(f"❌ Неизвестный наркотик.")
    if grams <= 0 or price <= 0:
        return await ctx.send("❌ Граммы и цена > 0.")
    if target.id == ctx.author.id:
        return await ctx.send("❌ Нельзя продать самому себе.")
    if not remove_user_drug(ctx.author.id, drug, grams):
        return await ctx.send(f"❌ У вас нет {DRUGS[drug]['name']} в таком количестве.")
    if get_balance(target.id) < price:
        # возвращаем наркотик
        add_user_drug(ctx.author.id, drug, grams)
        return await ctx.send("❌ У покупателя недостаточно денег.")
    update_balance(target.id, -price)
    update_balance(ctx.author.id, price)
    add_user_drug(target.id, drug, grams)
    await ctx.send(f"✅ {ctx.author.mention} продал {DRUGS[drug]['emoji']} **{DRUGS[drug]['name']}** ({grams}г) → {target.mention} за **{price}$**.")
    await bot_log(f"selldrug: {ctx.author.mention} → {target.mention} | {drug} {grams}г за {price}$")
    audit("selldrug", ctx.author.id, target.id, f"{drug} {grams}г / {price}$")

# --- Инвентарь наркотиков ---
@bot.command(name='invdrugs')
@user_command_channel_only()
async def invdrugs_cmd(ctx, member: discord.Member = None):
    member = member or ctx.author
    drugs = get_user_drugs(member.id)
    emb = discord.Embed(title=f"💊 Инвентарь {member.display_name}", color=discord.Color.purple())
    if not drugs:
        emb.description = "Пусто."
    else:
        lines = []
        for drug, grams in drugs.items():
            lines.append(f"{DRUGS[drug]['emoji']} **{DRUGS[drug]['name']}** — {grams}г")
        emb.description = "\n".join(lines)
    # активные эффекты
    active = get_active_drug(member.id)
    if active:
        act_lines = []
        for _, drug, ends_at in active:
            act_lines.append(f"• {DRUGS[drug]['emoji']} {DRUGS[drug]['name']} — до `{ends_at[:19].replace('T', ' ')}`")
        emb.add_field(name="Активные эффекты", value="\n".join(act_lines), inline=False)
    await ctx.send(embed=emb)

# --- Фоновый цикл окончания действия наркотиков ---
async def drug_effect_loop():
    await bot.wait_until_ready()
    while not bot.is_closed():
        try:
            conn = db(); c = conn.cursor()
            c.execute("SELECT id, user_id, drug, ends_at FROM active_drugs WHERE active = 1")
            rows = c.fetchall()
            now = datetime.utcnow()
            for aid, uid, drug, ends_at in rows:
                try:
                    end_dt = datetime.fromisoformat(ends_at)
                except:
                    continue
                if now >= end_dt:
                    c.execute("UPDATE active_drugs SET active = 0 WHERE id = ?", (aid,))
                    # уведомление в чат-команд
                    ch = bot.get_channel(COMMANDS_CHANNEL_ID)
                    if ch:
                        emb = discord.Embed(
                            description=f"💊 Действие **{DRUGS[drug]['name']}** у <@{uid}> закончилось. Правила снова действуют.",
                            color=discord.Color.greyple(),
                        )
                        try: await ch.send(embed=emb)
                        except: pass
                    # если больше нет активных — уведомление
                    c.execute("SELECT COUNT(*) FROM active_drugs WHERE user_id = ? AND active = 1", (uid,))
                    cnt = c.fetchone()[0]
                    if cnt == 0 and ch:
                        emb = discord.Embed(
                            description=f"💊 У <@{uid}> больше нет активных наркотиков. Правила полностью восстановлены.",
                            color=discord.Color.green(),
                        )
                        try: await ch.send(embed=emb)
                        except: pass
            conn.commit(); conn.close()
        except Exception as e:
            print(f"[DRUG] {e}")
        await asyncio.sleep(30)

# ============================================================
# КУРАТОР ПОЛЬЗОВАТЕЛЬСКИХ
# ============================================================
@bot.command(name='cugiveleader')
@curator_user_check()
async def cu_gl(ctx, m: discord.Member):
    """Выдать лидерку пользовательской фракции + создать новую фракцию."""
    try:
        await m.add_roles(ctx.guild.get_role(LEADER_USER_ID), ctx.guild.get_role(USER_FACTION_ROLE_ID))
        conn = db(); c = conn.cursor()
        # если уже лидер — не создаём дубль
        c.execute("SELECT id FROM custom_factions WHERE leader_id = ?", (m.id,))
        row = c.fetchone()
        if row:
            fid = row[0]
        else:
            fname = f"Фракция {m.display_name}"[:50]
            c.execute(
                "INSERT INTO custom_factions (name, description, leader_id, deputy_id, balance, warns, created_at) "
                "VALUES (?, ?, ?, NULL, 0, 0, ?)",
                (fname, "Описание не задано.", m.id, datetime.utcnow().isoformat())
            )
            fid = c.lastrowid
            c.execute("INSERT OR IGNORE INTO custom_faction_members (faction_id, user_id, joined_at) VALUES (?, ?, ?)",
                      (fid, m.id, datetime.utcnow().isoformat()))
        conn.commit(); conn.close()
        await ctx.send(f"👑 {m.mention} — Лидер пользовательской фракции #{fid}.")
        await bot_log(f"cugiveleader: {ctx.author.mention} → {m.mention} | фракция #{fid}")
        audit("give_leader_user", ctx.author.id, m.id, f"faction #{fid}")
    except Exception as e:
        await ctx.send(f"❌ {e}")

@bot.command(name='cugivezleader')
@curator_user_check()
async def cu_gzl(ctx, m: discord.Member):
    try:
        await m.add_roles(ctx.guild.get_role(DEPUTY_USER_ID), ctx.guild.get_role(USER_FACTION_ROLE_ID))
        conn = db(); c = conn.cursor()
        c.execute("SELECT id FROM custom_factions WHERE deputy_id = ?", (m.id,))
        row = c.fetchone()
        if row:
            fid = row[0]
        else:
            c.execute("SELECT id FROM custom_factions WHERE deputy_id IS NULL ORDER BY id LIMIT 1")
            row = c.fetchone()
            if not row:
                conn.close()
                return await ctx.send("❌ Нет фракции без зама. Сначала создай лидера (`!cugiveleader`).")
            fid = row[0]
            c.execute("UPDATE custom_factions SET deputy_id = ? WHERE id = ?", (m.id, fid))
            c.execute("INSERT OR IGNORE INTO custom_faction_members (faction_id, user_id, joined_at) VALUES (?, ?, ?)",
                      (fid, m.id, datetime.utcnow().isoformat()))
        conn.commit(); conn.close()
        await ctx.send(f"🥈 {m.mention} — Зам пользовательской фракции #{fid}.")
    except Exception as e:
        await ctx.send(f"❌ {e}")

@bot.command(name='curemoveleader')
@curator_user_check()
async def cu_rem_all(ctx, m: discord.Member):
    rr = [r for r in m.roles if r.id in [LEADER_USER_ID, DEPUTY_USER_ID, USER_FACTION_ROLE_ID]]
    if not rr: return await ctx.send(f"ℹ️ У {m.mention} нет ролей пользовательской фракции.")
    try:
        await m.remove_roles(*rr, reason=f"{ctx.author}: curemoveleader")
        await ctx.send(f"❌ У {m.mention} забраны все роли фракции: {', '.join(r.name for r in rr)}")
        audit("curemoveleader", ctx.author.id, m.id, ",".join(str(r.id) for r in rr))
    except Exception as e: await ctx.send(f"❌ {e}")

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
# УДАЛЕНИЕ ПОЛЬЗОВАТЕЛЬСКОЙ ФРАКЦИИ (куратор)
# ============================================================
class FactionDeleteSelect(discord.ui.Select):
    def __init__(self):
        conn = db(); c = conn.cursor()
        c.execute("SELECT id, name, leader_id FROM custom_factions ORDER BY id")
        rows = c.fetchall(); conn.close()
        opts = []
        for fid, fname, lid in rows:
            opts.append(discord.SelectOption(
                label=f"#{fid} {fname}",
                value=str(fid),
                description=f"Лидер: <@{lid}>" if lid else "без лидера",
            ))
        if not opts:
            opts = [discord.SelectOption(label="Нет фракций", value="none")]
        super().__init__(placeholder="Какую фракцию удалить?", options=opts[:25])

    async def callback(self, interaction):
        if self.values[0] == "none":
            return await interaction.response.send_message("❌ Фракций нет.", ephemeral=True)
        fid = int(self.values[0])
        await interaction.response.send_message(
            f"⚠️ Удалить фракцию **#{fid}**? Это снимет роль у всех участников.",
            view=FactionDeleteConfirmView(fid),
            ephemeral=True,
        )


class FactionDeleteConfirmView(discord.ui.View):
    def __init__(self, faction_id: int):
        super().__init__(timeout=60)
        self.faction_id = faction_id

    @discord.ui.button(label="✅ Удалить", style=discord.ButtonStyle.danger)
    async def confirm(self, interaction, button):
        conn = db(); c = conn.cursor()
        c.execute("SELECT name, leader_id FROM custom_factions WHERE id = ?", (self.faction_id,))
        row = c.fetchone()
        if not row:
            conn.close()
            return await interaction.response.send_message("❌ Фракция не найдена.", ephemeral=True)
        fname, lid = row

        role = interaction.guild.get_role(USER_FACTION_ROLE_ID)
        removed = 0
        if role:
            conn2 = db(); cc = conn2.cursor()
            cc.execute("SELECT user_id FROM custom_faction_members WHERE faction_id = ?", (self.faction_id,))
            members = [r[0] for r in cc.fetchall()]
            conn2.close()
            for uid in members:
                m = interaction.guild.get_member(uid)
                if m:
                    try:
                        await m.remove_roles(role, reason=f"Фракция #{self.faction_id} удалена")
                        removed += 1
                    except: pass

        c.execute("DELETE FROM custom_factions WHERE id = ?", (self.faction_id,))
        c.execute("DELETE FROM custom_faction_members WHERE faction_id = ?", (self.faction_id,))
        c.execute("DELETE FROM faction_invites WHERE faction_id = ?", (self.faction_id,))
        conn.commit(); conn.close()

        # ВАЖНО: сначала response, потом followup
        await interaction.response.send_message(
            f"🗑️ Фракция **{fname}** удалена. Снято ролей: {removed}.",
            ephemeral=True,
        )
        await bot_log(f"FACTION DELETE: {interaction.user.mention} удалил «{fname}» (#{self.faction_id})")
        audit("faction_delete", interaction.user.id, details=f"#{self.faction_id} {fname}")

    @discord.ui.button(label="❌ Отмена", style=discord.ButtonStyle.secondary)
    async def cancel(self, interaction, button):
        await interaction.response.send_message("❌ Отменено.", ephemeral=True)


class FactionDeleteView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=120)
        self.add_item(FactionDeleteSelect())

@bot.command(name='curemovefaction')
@curator_user_check()
async def curemovefaction_cmd(ctx):
    """Панель удаления пользовательской фракции."""
    emb = discord.Embed(
        title="🗑️ Удаление пользовательской фракции",
        description="Выберите фракцию. Роль снимется у всех её участников.",
        color=discord.Color.red(),
    )
    await ctx.send(embed=emb, view=FactionDeleteView())

# ============================================================
# БЫСТРЫЕ ФОРМЫ В ТИКЕТАХ
# ============================================================
FORM_PASSAGE = """**📝 Проход на сервер**

Чтобы пройти на сервер, заполните форму ниже:

**1. Имя и фамилия вашего персонажа и его возраст**
Укажите Имя и Фамилию персонажа, затем его образ.
Пример: `Кэнесси Ваут 32` / `Kennesy Waut 32`

**2. Умеете играть РП?**
Ответьте: да / нет.

**3. Ваш уровень игры**
Выберите один вариант: Новичок / Опытный / Мастер.
(Уровень игры — это не уровень отыгровки РП.)

**4. Как вы сюда попали?**
Откуда пришли: пригласили / другое.

**5. Этапы жизни**
• Ранний возраст (0–18), родители, знания
• Деятельность до апокалипсиса, как попал в апокалипсис

**6. Знание правил сервера по 10-балльной шкале**
Ответ по форме: `X/10`

**7. Знаете лор сервера?**
«Да» — читали лор и готовы. «Нет» — прочитайте лор, иначе откажут."""

FORM_REPORT = """**📢 Жалоба**

Чтобы подать жалобу на игрока или администратора, заполните форму:

**1. Ваш ник**
Укажите пингом. Пример: `@Анида Беломор`

**2. Ник нарушителя**
Имя пользователя на сервере или скриншот. Пример: `Ханна Могила 27`

**3. Пункт правил нарушения**
Укажите номер пункта правил (канал `📋┃правила-и-сайт-сервера`).
⚠️ Администрация может попросить доказательства. Без доказательств заявку отклонят, при повторной подаче — блокировка аккаунта.
Доказательства можно прикрепить сразу в 3-м пункте.
❗ Доказательства не должны вести на сторонние сайты или файлы, требующие скачивания."""

FORM_FACTION = """**🏴 Пользовательская фракция**

Чтобы создать пользовательскую фракцию, заполните форму:

**1. Игровое имя вашего персонажа**
Укажите пингом. Пример: `@Дрейк Эхлаут`

**2. Название вашей фракции**
Как вы называетесь.

**3. Описание вашей фракции**
Опишите фракцию.

**4. Лор вашей фракции**
История создания вашей фракции."""

FORM_TEXTS = {
    "passage": ("📝 Проход", FORM_PASSAGE, discord.Color.green()),
    "report":  ("📢 Жалоба", FORM_REPORT, discord.Color.red()),
    "faction": ("🏴 Фракция", FORM_FACTION, discord.Color.purple()),
}


class TicketFormSelect(discord.ui.Select):
    def __init__(self):
        opts = [
            discord.SelectOption(label="📝 Проход", value="passage", description="Форма для прохода на сервер"),
            discord.SelectOption(label="📢 Жалоба", value="report", description="Форма жалобы на игрока/админа"),
            discord.SelectOption(label="🏴 Пользовательская фракция", value="faction", description="Форма создания фракции"),
        ]
        super().__init__(placeholder="Выберите форму…", options=opts, min_values=1, max_values=1)

    async def callback(self, interaction):
        key = self.values[0]
        title, text, color = FORM_TEXTS[key]
        emb = discord.Embed(title=title, description=text, color=color)
        await interaction.response.send_message(embed=emb, ephemeral=True)


class TicketFormView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)
        self.add_item(TicketFormSelect())


@bot.command(name='forms')
async def forms_cmd(ctx):
    """Панель быстрых форм (для тикета)."""
    emb = discord.Embed(
        title="📋 Быстрые формы",
        description="Выберите тип обращения — бот пришлёт форму.",
        color=discord.Color.blurple(),
    )
    await ctx.send(embed=emb, view=TicketFormView())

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

@bot.command(name='calistadmin')
@curator_admin_check()
async def ca_listadmin(ctx):
    a = [m.mention for m in ctx.guild.members if discord.utils.get(m.roles, id=ADMIN_ROLE_ID)]
    await ctx.send("🛡️ **Администраторы:**\n" + ("\n".join(a) if a else "Нет"))

# ============================================================
# ВАРНЫ ЛИДЕРАМ (отдельно от админов)
# ============================================================
MAX_LEADER_WARNS = 5

class LeaderWarnModal(discord.ui.Modal, title="Выдать варн лидеру"):
    def __init__(self, target: discord.Member):
        super().__init__()
        self.target = target
        self.reason_input = discord.ui.TextInput(label="Причина", style=discord.TextStyle.paragraph, max_length=500, required=True)
        self.add_item(self.reason_input)

    async def on_submit(self, interaction):
        target = self.target
        conn = db(); c = conn.cursor()
        c.execute("INSERT INTO leader_warns (user_id, mod_id, reason, created_at) VALUES (?, ?, ?, ?)",
                  (target.id, interaction.user.id, self.reason_input.value, datetime.utcnow().isoformat()))
        conn.commit()
        c.execute("SELECT COUNT(*) FROM leader_warns WHERE user_id = ? AND active = 1", (target.id,))
        cnt = c.fetchone()[0]; conn.close()
        ch = bot.get_channel(WARN_LOG_CHANNEL_ID)
        if ch:
            emb = discord.Embed(title="⚠️ Варн лидеру", description=f"**Кому:** {target.mention}\n**Кто:** {interaction.user.mention}\n**Причина:** {self.reason_input.value}\n**Счёт:** {cnt}/{MAX_LEADER_WARNS}", color=discord.Color.dark_orange())
            await ch.send(embed=emb)
        if cnt >= MAX_LEADER_WARNS:
            to_remove = []
            for rid in [LEADER_SYS_ID, LEADER_USER_ID, DEPUTY_SYS_ID, DEPUTY_USER_ID]:
                r = interaction.guild.get_role(rid)
                if r and discord.utils.get(target.roles, id=rid):
                    to_remove.append(r)
            if to_remove:
                try: await target.remove_roles(*to_remove, reason=f"{MAX_LEADER_WARNS} варнов")
                except: pass
            await interaction.response.send_message(f"🚫 {target.mention} — {cnt}/{MAX_LEADER_WARNS}. Лидерские роли сняты.", ephemeral=True)
        else:
            await interaction.response.send_message(f"⚠️ {target.mention} — {cnt}/{MAX_LEADER_WARNS}.", ephemeral=True)


class LeaderWarnSelect(discord.ui.UserSelect):
    def __init__(self):
        super().__init__(placeholder="Кому выдать варн лидеру?")
    async def callback(self, interaction):
        target = self.values[0]
        if not has_any_role(target, [LEADER_SYS_ID, LEADER_USER_ID, DEPUTY_SYS_ID, DEPUTY_USER_ID]):
            return await interaction.response.send_message("❌ Это не лидер/зам.", ephemeral=True)
        await interaction.response.send_modal(LeaderWarnModal(target))


class LeaderWarnView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=60)
        self.add_item(LeaderWarnSelect())


@bot.command(name='lwarn')
@curator_admin_check()
async def lwarn_cmd(ctx):
    await ctx.send("⚠️ Выберите лидера/зама:", view=LeaderWarnView())


@bot.command(name='lwarns')
@curator_admin_check()
async def lwarns_cmd(ctx):
    conn = db(); c = conn.cursor()
    c.execute("SELECT user_id, COUNT(*) FROM leader_warns WHERE active = 1 GROUP BY user_id ORDER BY COUNT(*) DESC LIMIT 20")
    rows = c.fetchall(); conn.close()
    if not rows: return await ctx.send("✅ Варнов лидеров нет.")
    emb = discord.Embed(title="⚠️ Варны лидеров", color=discord.Color.dark_orange())
    for uid, cnt in rows:
        m = ctx.guild.get_member(uid)
        emb.add_field(name=m.display_name if m else str(uid), value=f"{cnt}/{MAX_LEADER_WARNS}", inline=True)
    await ctx.send(embed=emb)


@bot.command(name='lhistory')
@curator_admin_check()
async def lhistory_cmd(ctx, member: discord.Member):
    conn = db(); c = conn.cursor()
    c.execute("SELECT mod_id, reason, active, created_at FROM leader_warns WHERE user_id = ? ORDER BY id DESC", (member.id,))
    rows = c.fetchall(); conn.close()
    if not rows: return await ctx.send("📜 Пусто.")
    lines = []
    for mod_id, reason, active, cr in rows[:20]:
        m = ctx.guild.get_member(mod_id)
        lines.append(f"{'🔴' if active else '🟢'} | {(cr or '')[:10]} | {m.mention if m else mod_id} | {reason}")
    await ctx.send(embed=discord.Embed(title=f"📜 История {member.display_name}", description="\n".join(lines), color=discord.Color.orange()))


@bot.command(name='lremovewarn')
@curator_admin_check()
async def lremovewarn_cmd(ctx, member: discord.Member, *, reason: str = "—"):
    conn = db(); c = conn.cursor()
    c.execute("SELECT id FROM leader_warns WHERE user_id = ? AND active = 1 ORDER BY id DESC LIMIT 1", (member.id,))
    row = c.fetchone()
    if not row: conn.close(); return await ctx.send(f"❌ Нет варнов.")
    c.execute("UPDATE leader_warns SET active = 0 WHERE id = ?", (row[0],)); conn.commit(); conn.close()
    await ctx.send(f"✅ Снят варн с {member.mention}. {reason}")

# ============================================================
# !aduty — ПАНЕЛЬ РУКОВОДЯЩЕГО СОСТАВА (D-Member+)
# ============================================================
class ADutyView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=180)

    @discord.ui.button(label="👔 Начать смену", style=discord.ButtonStyle.success, custom_id="aduty_start")
    async def start(self, interaction, button):
        conn = db(); c = conn.cursor()
        c.execute("SELECT id FROM duty_log WHERE admin_id = ? AND ended_at IS NULL", (interaction.user.id,))
        if c.fetchone():
            conn.close()
            return await interaction.response.send_message("❌ Вы уже на смене.", ephemeral=True)
        c.execute("INSERT INTO duty_log (admin_id, started_at) VALUES (?, ?)",
                  (interaction.user.id, datetime.utcnow().isoformat()))
        conn.commit(); conn.close()
        await interaction.response.send_message("✅ Смена начата.", ephemeral=True)
        await bot_log(f"aduty start: {interaction.user.mention}")

    @discord.ui.button(label="🛑 Закончить смену", style=discord.ButtonStyle.danger, custom_id="aduty_end")
    async def end(self, interaction, button):
        conn = db(); c = conn.cursor()
        c.execute("SELECT id, started_at FROM duty_log WHERE admin_id = ? AND ended_at IS NULL ORDER BY id DESC LIMIT 1",
                  (interaction.user.id,))
        row = c.fetchone()
        if not row:
            conn.close()
            return await interaction.response.send_message("❌ Вы не на смене.", ephemeral=True)
        c.execute("UPDATE duty_log SET ended_at = ? WHERE id = ?",
                  (datetime.utcnow().isoformat(), row[0]))
        conn.commit(); conn.close()
        start = datetime.fromisoformat(row[1])
        dur = datetime.utcnow() - start
        await interaction.response.send_message(f"✅ Смена завершена. Длительность: **{str(dur).split('.')[0]}**", ephemeral=True)
        await bot_log(f"aduty end: {interaction.user.mention} ({str(dur).split('.')[0]})")

    @discord.ui.button(label="📋 Кто на смене", style=discord.ButtonStyle.primary, custom_id="aduty_list")
    async def list_duty(self, interaction, button):
        conn = db(); c = conn.cursor()
        c.execute("SELECT admin_id, started_at FROM duty_log WHERE ended_at IS NULL")
        rows = c.fetchall(); conn.close()
        if not rows:
            return await interaction.response.send_message("😴 Никто не на смене.", ephemeral=True)
        lines = []
        for aid, st in rows:
            m = interaction.guild.get_member(aid)
            lines.append(f"🟢 {m.mention if m else aid} — с {st[11:16]}")
        await interaction.response.send_message("**На смене:**\n" + "\n".join(lines), ephemeral=True)

    @discord.ui.button(label="📊 Статистика админов", style=discord.ButtonStyle.secondary, custom_id="aduty_stats")
    async def stats(self, interaction, button):
        conn = db(); c = conn.cursor()
        c.execute("SELECT accepted_by, COUNT(*) FROM tickets WHERE accepted_by IS NOT NULL AND status IN ('closed','accepted') GROUP BY accepted_by ORDER BY COUNT(*) DESC LIMIT 10")
        rows = c.fetchall(); conn.close()
        if not rows:
            return await interaction.response.send_message("Нет данных.", ephemeral=True)
        lines = []
        for i, (aid, cnt) in enumerate(rows, 1):
            m = interaction.guild.get_member(aid)
            lines.append(f"`{i}.` {m.mention if m else aid} — **{cnt}** тикетов")
        await interaction.response.send_message(embed=discord.Embed(title="📊 Топ по тикетам", description="\n".join(lines), color=discord.Color.blurple()), ephemeral=True)

    @discord.ui.button(label="⚠️ Варны админов", style=discord.ButtonStyle.secondary, custom_id="aduty_warns")
    async def warns(self, interaction, button):
        conn = db(); c = conn.cursor()
        c.execute("SELECT user_id, COUNT(*) FROM admin_warns WHERE active = 1 GROUP BY user_id ORDER BY COUNT(*) DESC LIMIT 15")
        rows = c.fetchall(); conn.close()
        if not rows:
            return await interaction.response.send_message("✅ Варнов нет.", ephemeral=True)
        lines = []
        for uid, cnt in rows:
            m = interaction.guild.get_member(uid)
            lines.append(f"{m.mention if m else uid} — **{cnt}/5**")
        await interaction.response.send_message(embed=discord.Embed(title="⚠️ Варны админов", description="\n".join(lines), color=discord.Color.red()), ephemeral=True)

    @discord.ui.button(label="📝 Отработки", style=discord.ButtonStyle.secondary, custom_id="aduty_tasks")
    async def tasks(self, interaction, button):
        conn = db(); c = conn.cursor()
        c.execute("SELECT id, admin_id, task, deadline FROM admin_tasks WHERE status = 'active' ORDER BY id DESC LIMIT 20")
        rows = c.fetchall(); conn.close()
        if not rows:
            return await interaction.response.send_message("✅ Активных отработок нет.", ephemeral=True)
        lines = []
        for tid, aid, task, dl in rows:
            m = interaction.guild.get_member(aid)
            lines.append(f"`#{tid}` {m.mention if m else aid} — {task[:60]}" + (f" (до {dl[:10]})" if dl else ""))
        await interaction.response.send_message(embed=discord.Embed(title="📝 Отработки", description="\n".join(lines), color=discord.Color.orange()), ephemeral=True)


@bot.command(name='aduty')
@is_leadership()
async def aduty_cmd(ctx):
    """Панель руководящего состава (D-Member, S-Member, КП)."""
    emb = discord.Embed(
        title="🛡️ Панель руководства",
        description="Управление сменами, статистикой и отработками.",
        color=discord.Color.dark_gold(),
    )
    await ctx.send(embed=emb, view=ADutyView())

# ============================================================
# ОТРАБОТКИ (для куратора админов / КП)
# ============================================================
class TaskModal(discord.ui.Modal, title="Назначить отработку"):
    def __init__(self, target: discord.Member):
        super().__init__()
        self.target = target
        self.task_input = discord.ui.TextInput(label="Отработка", style=discord.TextStyle.paragraph, max_length=500, required=True)
        self.deadline_input = discord.ui.TextInput(label="Дедлайн (ГГГГ-ММ-ДД, необязательно)", style=discord.TextStyle.short, max_length=10, required=False)
        self.add_item(self.task_input)
        self.add_item(self.deadline_input)

    async def on_submit(self, interaction):
        conn = db(); c = conn.cursor()
        c.execute("INSERT INTO admin_tasks (admin_id, assigned_by, task, deadline, created_at) VALUES (?, ?, ?, ?, ?)",
                  (self.target.id, interaction.user.id, self.task_input.value,
                   self.deadline_input.value or None, datetime.utcnow().isoformat()))
        tid = c.lastrowid
        conn.commit(); conn.close()
        emb = discord.Embed(
            title="📝 Назначена отработка",
            description=f"**Кому:** {self.target.mention}\n**Кто:** {interaction.user.mention}\n**Задача:** {self.task_input.value}" +
                        (f"\n**Дедлайн:** {self.deadline_input.value}" if self.deadline_input.value else ""),
            color=discord.Color.orange(),
        )
        await interaction.response.send_message(embed=emb, ephemeral=True)
        try:
            await self.target.send(embed=emb)
        except: pass
        await bot_log(f"task #{tid}: {interaction.user.mention} → {self.target.mention}")
        audit("task_assign", interaction.user.id, self.target.id, self.task_input.value)


class TaskUserSelect(discord.ui.UserSelect):
    def __init__(self):
        super().__init__(placeholder="Кому назначить отработку?")
    async def callback(self, interaction):
        await interaction.response.send_modal(TaskModal(self.values[0]))


class TaskView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=60)
        self.add_item(TaskUserSelect())


@bot.command(name='task')
@curator_admin_check()
async def task_cmd(ctx):
    """Назначить отработку администратору."""
    await ctx.send("📝 Выберите, кому назначить отработку:", view=TaskView())


@bot.command(name='tasklist')
@curator_admin_check()
async def tasklist_cmd(ctx):
    """Список активных отработок."""
    conn = db(); c = conn.cursor()
    c.execute("SELECT id, admin_id, task, deadline FROM admin_tasks WHERE status = 'active' ORDER BY id DESC LIMIT 30")
    rows = c.fetchall(); conn.close()
    if not rows:
        return await ctx.send("✅ Активных отработок нет.")
    lines = []
    for tid, aid, task, dl in rows:
        m = ctx.guild.get_member(aid)
        lines.append(f"`#{tid}` {m.mention if m else aid} — {task[:80]}" + (f" (до {dl[:10]})" if dl else ""))
    await ctx.send(embed=discord.Embed(title="📝 Отработки", description="\n".join(lines), color=discord.Color.orange()))


@bot.command(name='taskdone')
@curator_admin_check()
async def taskdone_cmd(ctx, task_id: int):
    """Отметить отработку выполненной."""
    conn = db(); c = conn.cursor()
    c.execute("UPDATE admin_tasks SET status = 'done' WHERE id = ?", (task_id,))
    conn.commit(); conn.close()
    await ctx.send(f"✅ Отработка #{task_id} выполнена.")
    audit("task_done", ctx.author.id, details=str(task_id))

# ============================================================
# КП-ПАНЕЛЬ — ВСЯ МОЩЬ
# ============================================================
class KPPanelView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=300)

    @discord.ui.button(label="💰 Выдать деньги всем", style=discord.ButtonStyle.success, custom_id="kp_massgive")
    async def massgive(self, interaction, button):
        await interaction.response.send_modal(KPMassGiveModal())

    @discord.ui.button(label="🎭 Выдать роль всем", style=discord.ButtonStyle.primary, custom_id="kp_massrole")
    async def massrole(self, interaction, button):
        await interaction.response.send_modal(KPMassRoleModal())

    @discord.ui.button(label="📢 Глобальный анонс", style=discord.ButtonStyle.primary, custom_id="kp_announce")
    async def announce(self, interaction, button):
        await interaction.response.send_modal(KPAnnounceModal())

    @discord.ui.button(label="🧹 Wipe экономики", style=discord.ButtonStyle.danger, custom_id="kp_wipe")
    async def wipe(self, interaction, button):
        await interaction.response.send_message(
            "⚠️ Wipe **всей** экономики. Подтверди: `!kpwipe confirm`",
            ephemeral=True,
        )

    @discord.ui.button(label="🔨 Масс-кик", style=discord.ButtonStyle.danger, custom_id="kp_masskick")
    async def masskick(self, interaction, button):
        await interaction.response.send_modal(KPMassKickModal())

    @discord.ui.button(label="🕵️ Слежка (DM-лог)", style=discord.ButtonStyle.secondary, custom_id="kp_snoop")
    async def snoop(self, interaction, button):
        await interaction.response.send_message(
            "🕵️ Слежка активна: все сообщения в этом канале будут дублироваться в ЛС КП (пока не выключишь).\n"
            "Используй `!snoop off` для выключения.",
            ephemeral=True,
        )
        bot._snoop_channel = interaction.channel.id
        bot._snoop_user = interaction.user.id


class KPMassGiveModal(discord.ui.Modal, title="Выдать деньги всем"):
    def __init__(self):
        super().__init__()
        self.amount = discord.ui.TextInput(
            label="Сумма",
            style=discord.TextStyle.short,
            max_length=10,
            custom_id="kp_massgive_amount",
        )
        self.reason = discord.ui.TextInput(
            label="Причина",
            style=discord.TextStyle.short,
            max_length=200,
            required=False,
            custom_id="kp_massgive_reason",
        )
        self.add_item(self.amount)
        self.add_item(self.reason)

    async def on_submit(self, interaction):
        try:
            amt = int(self.amount.value)
        except ValueError:
            return await interaction.response.send_message("❌ Неверная сумма.", ephemeral=True)
        conn = db(); c = conn.cursor()
        c.execute("UPDATE users SET balance = balance + ?", (amt,))
        conn.commit(); conn.close()
        await interaction.response.send_message(
            f"✅ Всем выдано по **{amt}$**. Причина: {self.reason.value or '—'}",
            ephemeral=True,
        )
        await bot_log(f"KP MASSGIVE: {interaction.user.mention} выдал всем по {amt}$")


class KPMassRoleModal(discord.ui.Modal, title="Выдать роль всем"):
    role_id = discord.ui.TextInput(label="ID роли", style=discord.TextStyle.short, max_length=25)
    def __init__(self):
        super().__init__()
        self.add_item(self.role_id)
    async def on_submit(self, interaction):
        try: rid = int(self.role_id.value)
        except: return await interaction.response.send_message("❌ Неверный ID.", ephemeral=True)
        role = interaction.guild.get_role(rid)
        if not role: return await interaction.response.send_message("❌ Роль не найдена.", ephemeral=True)
        cnt = 0
        for m in interaction.guild.members:
            if not m.bot and role not in m.roles:
                try: await m.add_roles(role); cnt += 1
                except: pass
        await interaction.response.send_message(f"✅ Роль **{role.name}** выдана **{cnt}** участникам.", ephemeral=True)
        await bot_log(f"KP MASSROLE: {interaction.user.mention} выдал {role.name} ({cnt})")


class KPAnnounceModal(discord.ui.Modal, title="Глобальный анонс"):
    text = discord.ui.TextInput(label="Текст", style=discord.TextStyle.paragraph, max_length=1000)
    def __init__(self):
        super().__init__()
        self.add_item(self.text)
    async def on_submit(self, interaction):
        ch = bot.get_channel(FACTION_NEWS_CHANNEL_ID)
        if not ch: return await interaction.response.send_message("❌ Канал новостей не найден.", ephemeral=True)
        emb = discord.Embed(title="📢 ОБЪЯВЛЕНИЕ", description=self.text.value, color=discord.Color.gold())
        emb.set_footer(text=f"От: {interaction.user}")
        await ch.send(embed=emb)
        await interaction.response.send_message("✅ Анонс отправлен.", ephemeral=True)


class KPMassKickModal(discord.ui.Modal, title="Масс-кик"):
    def __init__(self):
        super().__init__()
        self.role_id = discord.ui.TextInput(label="ID роли", style=discord.TextStyle.short, max_length=25, custom_id="kp_kick_role")
        self.reason = discord.ui.TextInput(label="Причина", style=discord.TextStyle.short, max_length=200, custom_id="kp_kick_reason")
        self.add_item(self.role_id)
        self.add_item(self.reason)

    async def on_submit(self, interaction):
        try:
            rid = int(self.role_id.value)
        except ValueError:
            return await interaction.response.send_message("❌ Неверный ID.", ephemeral=True)
        role = interaction.guild.get_role(rid)
        if not role:
            return await interaction.response.send_message("❌ Роль не найдена.", ephemeral=True)
        cnt = 0
        for m in role.members:
            if m.id == bot.user.id:
                continue
            try:
                await m.kick(reason=f"KP masskick: {self.reason.value}")
                cnt += 1
            except: pass
        await interaction.response.send_message(f"👢 Кикнуто: **{cnt}**.", ephemeral=True)


@bot.command(name='kp')
@is_kp()
async def kp_panel_cmd(ctx):
    """Панель КП (Команда Проекта)."""
    emb = discord.Embed(
        title="👑 КП-ПАНЕЛЬ",
        description="Абсолютная власть над сервером.",
        color=discord.Color.gold(),
    )
    await ctx.send(embed=emb, view=KPPanelView())


# КП может влиять на всё
@bot.command(name='kpwipe')
@is_kp()
async def kpwipe_cmd(ctx, confirm: str = ""):
    if confirm.lower() != "confirm":
        return await ctx.send("⚠️ Wipe экономики. Подтверди: `!kpwipe confirm`")
    conn = db(); c = conn.cursor()
    c.execute("UPDATE users SET balance = ?", (DEFAULT_BALANCE,))
    c.execute("UPDATE factions SET balance = 0")
    conn.commit(); conn.close()
    await ctx.send("✅ Wipe выполнен.")


@bot.command(name='kpsay')
@is_kp()
async def kpsay_cmd(ctx, channel: discord.TextChannel, *, text: str):
    """КП может написать от имени бота в любой канал."""
    await channel.send(text)
    await ctx.send("✅ Отправлено.", ephemeral=True)


@bot.command(name='kpmember')
@is_kp()
async def kpmember_cmd(ctx, member: discord.Member):
    """Полная информация о пользователе."""
    conn = db(); c = conn.cursor()
    c.execute("SELECT balance FROM users WHERE user_id = ?", (member.id,))
    r = c.fetchone(); bal = r[0] if r else DEFAULT_BALANCE
    c.execute("SELECT COUNT(*) FROM warns WHERE user_id = ? AND active = 1", (member.id,))
    w = c.fetchone()[0]
    c.execute("SELECT COUNT(*) FROM admin_warns WHERE user_id = ? AND active = 1", (member.id,))
    aw = c.fetchone()[0]
    conn.close()
    roles = [r.mention for r in member.roles if r.name != "@everyone"]
    emb = discord.Embed(title=f"👤 {member}", color=discord.Color.dark_gold())
    emb.set_thumbnail(url=member.display_avatar.url)
    emb.add_field(name="ID", value=f"`{member.id}`", inline=True)
    emb.add_field(name="💰 Баланс", value=f"{bal}$", inline=True)
    emb.add_field(name="⚠️ Варны", value=f"{w}", inline=True)
    emb.add_field(name="⚠️ Админ-варны", value=f"{aw}/5", inline=True)
    emb.add_field(name="🎭 Роли", value=" ".join(roles[:30]) or "—", inline=False)
    emb.set_footer(text=f"Создан: {member.created_at.strftime('%d.%m.%Y')}")
    await ctx.send(embed=emb)


@bot.command(name='kpserverinfo')
@is_kp()
async def kpserverinfo_cmd(ctx):
    g = ctx.guild
    emb = discord.Embed(title=f"📊 {g.name}", color=discord.Color.gold())
    emb.add_field(name="Участники", value=g.member_count, inline=True)
    emb.add_field(name="Боты", value=sum(1 for m in g.members if m.bot), inline=True)
    emb.add_field(name="Онлайн", value=sum(1 for m in g.members if m.status != discord.Status.offline), inline=True)
    emb.add_field(name="Каналы", value=len(g.channels), inline=True)
    emb.add_field(name="Роли", value=len(g.roles), inline=True)
    emb.add_field(name="Бусты", value=g.premium_subscription_count, inline=True)
    await ctx.send(embed=emb)


@bot.command(name='kpsnoop')
@is_kp()
async def kpsnoop_cmd(ctx, action: str = "on"):
    if action == "off":
        bot._snoop_channel = None
        return await ctx.send("🕵️ Слежка выключена.")
    bot._snoop_channel = ctx.channel.id
    bot._snoop_user = ctx.author.id
    await ctx.send(f"🕵️ Слежка включена за {ctx.channel.mention}. Отправь `!kpsnoop off` для выключения.")


@bot.command(name='kpclear')
@is_kp()
async def kpclear_cmd(ctx, amount: int = 100):
    if amount < 1 or amount > 1000:
        return await ctx.send("1-1000.")
    deleted = await ctx.channel.purge(limit=amount + 1)
    await ctx.send(f"🧹 Удалено {len(deleted) - 1}.", delete_after=5)


@bot.command(name='kpshutdown')
@is_kp()
async def kpshutdown_cmd(ctx):
    """Полный выключение бота (КП)."""
    await ctx.send("🛑 Выключение бота через 5 секунд…")
    await asyncio.sleep(5)
    await bot.close()

# ============================================================
# СБРОС СТАТИСТИКИ АДМИНИСТРАЦИИ
# ============================================================
@bot.command(name='resetstats')
@curator_admin_check()
async def resetstats_cmd(ctx, member: discord.Member = None):
    """Сброс статистики админа (или всей администрации). Только куратор админов / КП / D-Member."""
    if member:
        conn = db(); c = conn.cursor()
        c.execute("DELETE FROM admin_ratings WHERE admin_id = ?", (member.id,))
        c.execute("DELETE FROM duty_log WHERE admin_id = ?", (member.id,))
        c.execute("DELETE FROM admin_duty WHERE admin_id = ?", (member.id,))
        c.execute("UPDATE admin_tasks SET status = 'cancelled' WHERE admin_id = ? AND status = 'active'", (member.id,))
        conn.commit(); conn.close()
        await ctx.send(f"🧹 Статистика {member.mention} сброшена.")
        audit("resetstats", ctx.author.id, member.id)
        return
    await ctx.send(
        "⚠️ Сброс **ВСЕЙ** статистики администрации. Подтверди: `!resetstats confirm` (30 сек)"
    )
    def check(m):
        return m.author.id == ctx.author.id and m.content.strip().lower() == "!resetstats confirm"
    try:
        await bot.wait_for("message", timeout=30, check=check)
    except asyncio.TimeoutError:
        return await ctx.send("❌ Отменено.")
    conn = db(); c = conn.cursor()
    c.execute("DELETE FROM admin_ratings")
    c.execute("DELETE FROM duty_log")
    c.execute("DELETE FROM admin_duty")
    c.execute("UPDATE admin_tasks SET status = 'cancelled' WHERE status = 'active'")
    conn.commit(); conn.close()
    await ctx.send("🧹 **Статистика всей администрации сброшена.**")
    await bot_log(f"RESETSTATS: {ctx.author.mention} сбросил статистику администрации")
    audit("resetstats_all", ctx.author.id)

@bot.command(name='admincheck')
@curator_admin_check()
async def admincheck_cmd(ctx, member: discord.Member = None):
    if not member: return await ctx.send("❌ Укажите админа: `!admincheck @user`")
    conn = db(); c = conn.cursor()
    c.execute("SELECT COUNT(*) FROM admin_ratings WHERE admin_id = ?", (member.id,)); ratings_cnt = c.fetchone()[0] or 0
    c.execute("SELECT AVG(rating) FROM admin_ratings WHERE admin_id = ?", (member.id,)); avg = c.fetchone()[0]
    c.execute("SELECT COUNT(*) FROM tickets WHERE accepted_by = ? AND status IN ('closed','accepted')", (member.id,)); tickets_closed = c.fetchone()[0] or 0
    c.execute("SELECT COUNT(*) FROM admin_warns WHERE user_id = ? AND active = 1", (member.id,)); warns_active = c.fetchone()[0] or 0
    c.execute("SELECT started_at, ended_at FROM duty_log WHERE admin_id = ?", (member.id,)); duty_rows = c.fetchall()
    total_secs = 0
    for st, en in duty_rows:
        try:
            start = datetime.fromisoformat(st); end = datetime.fromisoformat(en) if en else datetime.utcnow()
            total_secs += (end - start).total_seconds()
        except: pass
    conn.close()
    e = discord.Embed(title=f"🧑‍⚖️ Досье: {member.display_name}", color=discord.Color.blurple())
    e.set_thumbnail(url=member.display_avatar.url)
    e.add_field(name="🎫 Тикетов закрыто", value=str(tickets_closed), inline=True)
    e.add_field(name="⚠️ Варны", value=f"{warns_active}/{MAX_ADMIN_WARNS}", inline=True)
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
        description=f"{m.mention if m else aid}\nЗакрыто тикетов: **{cnt}**\nСредняя оценка: ⭐ **{round(r[0],1) if r[0] else '—'}**",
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
# ВАРНЫ ПОЛЬЗОВАТЕЛЬСКИМ ФРАКЦИЯМ (0/5)
# ============================================================
MAX_FACTION_WARNS = 5

class FactionWarnSelect(discord.ui.Select):
    def __init__(self):
        conn = db(); c = conn.cursor()
        c.execute("SELECT id, name, warns FROM custom_factions ORDER BY id")
        rows = c.fetchall(); conn.close()
        opts = []
        for fid, fname, warns in rows:
            opts.append(discord.SelectOption(label=f"#{fid} {fname} ({warns}/{MAX_FACTION_WARNS})", value=str(fid)))
        if not opts:
            opts = [discord.SelectOption(label="Нет фракций", value="none")]
        super().__init__(placeholder="Выберите фракцию…", options=opts[:25])

    async def callback(self, interaction):
        if self.values[0] == "none":
            return await interaction.response.send_message("❌ Фракций нет.", ephemeral=True)
        fid = int(self.values[0])
        await interaction.response.send_modal(FactionWarnModal(fid))


class FactionWarnModal(discord.ui.Modal, title="Варн пользовательской фракции"):
    def __init__(self, faction_id):
        super().__init__()
        self.faction_id = faction_id
        self.reason_input = discord.ui.TextInput(label="Причина", style=discord.TextStyle.paragraph, max_length=500, required=True)
        self.add_item(self.reason_input)

    async def on_submit(self, interaction):
        conn = db(); c = conn.cursor()
        c.execute("SELECT name, warns, leader_id FROM custom_factions WHERE id = ?", (self.faction_id,))
        row = c.fetchone()
        if not row:
            conn.close()
            return await interaction.response.send_message("❌ Фракция не найдена.", ephemeral=True)
        fname, warns, leader_id = row
        warns = (warns or 0) + 1
        c.execute("UPDATE custom_factions SET warns = ? WHERE id = ?", (warns, self.faction_id))
        conn.commit(); conn.close()

        ch = bot.get_channel(WARN_LOG_CHANNEL_ID)
        if ch:
            emb = discord.Embed(
                title="⚠️ Варн фракции",
                description=f"**Фракция:** {fname} (#{self.faction_id})\n**Кто:** {interaction.user.mention}\n**Причина:** {self.reason_input.value}\n**Счёт:** {warns}/{MAX_FACTION_WARNS}",
                color=discord.Color.red(),
            )
            await ch.send(embed=emb)

        if warns >= MAX_FACTION_WARNS:
            # расформировать: снять роль у всех, удалить из БД
            role = interaction.guild.get_role(USER_FACTION_ROLE_ID)
            removed = 0
            if role:
                for m in list(role.members):
                    # проверим, что он в этой фракции
                    conn2 = db(); cc = conn2.cursor()
                    cc.execute("SELECT 1 FROM custom_faction_members WHERE faction_id = ? AND user_id = ?", (self.faction_id, m.id))
                    if cc.fetchone():
                        try:
                            await m.remove_roles(role, reason=f"Фракция #{self.faction_id} расформирована")
                            removed += 1
                        except: pass
                        cc.execute("DELETE FROM custom_faction_members WHERE faction_id = ? AND user_id = ?", (self.faction_id, m.id))
                        conn2.commit()
                    conn2.close()
            # удалить фракцию
            conn = db(); c = conn.cursor()
            c.execute("DELETE FROM custom_factions WHERE id = ?", (self.faction_id,))
            c.execute("DELETE FROM faction_invites WHERE faction_id = ?", (self.faction_id,))
            conn.commit(); conn.close()
            await interaction.response.send_message(
                f"🚫 Фракция **{fname}** расформирована ({MAX_FACTION_WARNS}/{MAX_FACTION_WARNS}). Снято ролей: {removed}.",
                ephemeral=True
            )
            await bot_log(f"FACTION DISBAND (5/5 warns): {fname} (#{self.faction_id})")
            audit("faction_disband_warns", interaction.user.id, details=f"#{self.faction_id}")
        else:
            await interaction.response.send_message(
                f"⚠️ Фракция **{fname}** — варн ({warns}/{MAX_FACTION_WARNS}).", ephemeral=True
            )


class FactionWarnView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=60)
        self.add_item(FactionWarnSelect())


@bot.command(name='fwarn')
@curator_user_check()
async def fwarn_cmd(ctx):
    """Панель выдачи варна пользовательской фракции."""
    await ctx.send("⚠️ Выберите фракцию для варна:", view=FactionWarnView())


@bot.command(name='fwarns')
@curator_user_check()
async def fwarns_cmd(ctx):
    """Список пользовательских фракций с варнами."""
    conn = db(); c = conn.cursor()
    c.execute("SELECT id, name, warns FROM custom_factions ORDER BY warns DESC")
    rows = c.fetchall(); conn.close()
    if not rows:
        return await ctx.send("✅ Фракций нет.")
    emb = discord.Embed(title="⚠️ Варны фракций", color=discord.Color.red())
    for fid, fname, warns in rows:
        emb.add_field(name=f"#{fid} {fname}", value=f"**{warns or 0}/{MAX_FACTION_WARNS}**", inline=True)
    await ctx.send(embed=emb)


@bot.command(name='fremovewarn')
@curator_user_check()
async def fremovewarn_cmd(ctx, faction_id: int):
    """Снять 1 варн с фракции."""
    conn = db(); c = conn.cursor()
    c.execute("SELECT name, warns FROM custom_factions WHERE id = ?", (faction_id,))
    row = c.fetchone()
    if not row:
        conn.close(); return await ctx.send("❌ Фракция не найдена.")
    fname, warns = row
    warns = max(0, (warns or 0) - 1)
    c.execute("UPDATE custom_factions SET warns = ? WHERE id = ?", (warns, faction_id))
    conn.commit(); conn.close()
    await ctx.send(f"✅ Фракция **{fname}** — снят варн ({warns}/{MAX_FACTION_WARNS}).")

# ============================================================
# ВАРНЫ АДМИНОВ / ЛИДЕРОВ — 0/5, через панель
# ============================================================
MAX_ADMIN_WARNS = 5

class AdminWarnModal(discord.ui.Modal, title="Выдать варн админу/лидеру"):
    def __init__(self, target: discord.Member):
        super().__init__()
        self.target = target
        self.reason_input = discord.ui.TextInput(
            label="Причина", style=discord.TextStyle.paragraph, max_length=500, required=True
        )
        self.add_item(self.reason_input)

    async def on_submit(self, interaction):
        target = self.target
        conn = db(); c = conn.cursor()
        c.execute("INSERT INTO admin_warns (user_id, mod_id, reason, created_at) VALUES (?, ?, ?, ?)",
                  (target.id, interaction.user.id, self.reason_input.value, datetime.utcnow().isoformat()))
        conn.commit()
        c.execute("SELECT COUNT(*) FROM admin_warns WHERE user_id = ? AND active = 1", (target.id,))
        cnt = c.fetchone()[0]; conn.close()

        ch = bot.get_channel(WARN_LOG_CHANNEL_ID)
        if ch:
            emb = discord.Embed(
                title="⚠️ Варн админу/лидеру",
                description=(
                    f"**Кому:** {target.mention}\n"
                    f"**Кто:** {interaction.user.mention}\n"
                    f"**Причина:** {self.reason_input.value}\n"
                    f"**Счёт:** {cnt}/{MAX_ADMIN_WARNS}"
                ),
                color=discord.Color.red(),
            )
            await ch.send(embed=emb)

        if cnt >= MAX_ADMIN_WARNS:
            to_remove = []
            for rid in [ADMIN_ROLE_ID, CURATOR_ADMIN_ID, LEADER_SYS_ID, LEADER_USER_ID, DEPUTY_SYS_ID, DEPUTY_USER_ID]:
                r = interaction.guild.get_role(rid)
                if r and discord.utils.get(target.roles, id=rid):
                    to_remove.append(r)
            if to_remove:
                try: await target.remove_roles(*to_remove, reason=f"{MAX_ADMIN_WARNS} варнов")
                except: pass
            await interaction.response.send_message(
                f"🚫 {target.mention} — {cnt}/{MAX_ADMIN_WARNS}. Роли сняты.", ephemeral=True
            )
        else:
            await interaction.response.send_message(
                f"⚠️ {target.mention} — варн ({cnt}/{MAX_ADMIN_WARNS}).", ephemeral=True
            )
        await bot_log(f"admin_warn: {interaction.user.mention} → {target.mention} | {self.reason_input.value[:50]}")
        audit("admin_warn", interaction.user.id, target.id, self.reason_input.value)


class AdminWarnUserSelect(discord.ui.UserSelect):
    def __init__(self):
        super().__init__(placeholder="Кому выдать варн?")
    async def callback(self, interaction):
        target = self.values[0]
        is_admin = has_any_role(target, [ADMIN_ROLE_ID, CURATOR_ADMIN_ID])
        is_leader = has_any_role(target, [LEADER_SYS_ID, LEADER_USER_ID, DEPUTY_SYS_ID, DEPUTY_USER_ID])
        if not (is_admin or is_leader):
            return await interaction.response.send_message(
                "❌ Этот пользователь не админ и не лидер.", ephemeral=True
            )
        await interaction.response.send_modal(AdminWarnModal(target))


class AdminWarnView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=60)
        self.add_item(AdminWarnUserSelect())


@bot.command(name='awarn')
@curator_admin_check()
async def awarn_cmd(ctx):
    """Панель выдачи варна админу/лидеру."""
    await ctx.send(
        "⚠️ Выберите, кому выдать варн (админ/лидер):",
        view=AdminWarnView(),
    )


@bot.command(name='awarns')
@curator_admin_check()
async def awarns_list_cmd(ctx):
    """Список всех админских варнов (0/5)."""
    conn = db(); c = conn.cursor()
    c.execute("SELECT user_id, COUNT(*) FROM admin_warns WHERE active = 1 GROUP BY user_id ORDER BY COUNT(*) DESC LIMIT 20")
    rows = c.fetchall(); conn.close()
    if not rows:
        return await ctx.send("✅ Варнов нет.")
    emb = discord.Embed(title="⚠️ Варны админов/лидеров", color=discord.Color.red())
    for uid, cnt in rows:
        m = ctx.guild.get_member(uid)
        emb.add_field(name=m.display_name if m else str(uid), value=f"**{cnt}/{MAX_ADMIN_WARNS}**", inline=True)
    await ctx.send(embed=emb)


@bot.command(name='ahistory')
@curator_admin_check()
async def ahistory_cmd(ctx, member: discord.Member):
    """История варнов админа/лидера."""
    conn = db(); c = conn.cursor()
    c.execute("SELECT mod_id, reason, active, created_at FROM admin_warns WHERE user_id = ? ORDER BY id DESC", (member.id,))
    rows = c.fetchall(); conn.close()
    if not rows:
        return await ctx.send(f"📜 У {member.mention} нет истории варнов.")
    emb = discord.Embed(title=f"📜 История {member.display_name}", color=discord.Color.orange())
    lines = []
    for mod_id, reason, active, cr in rows[:20]:
        m = ctx.guild.get_member(mod_id)
        status = "🔴" if active else "🟢"
        date = (cr or "")[:10] or "—"
        lines.append(f"{status} | {date} | {m.mention if m else mod_id} | {reason}")
    emb.description = "\n".join(lines)
    await ctx.send(embed=emb)


@bot.command(name='aremovewarn')
@curator_admin_check()
async def aremovewarn_cmd(ctx, member: discord.Member, *, reason: str = "не указана"):
    """Снять последний варн с админа/лидера."""
    conn = db(); c = conn.cursor()
    c.execute("SELECT id FROM admin_warns WHERE user_id = ? AND active = 1 ORDER BY id DESC LIMIT 1", (member.id,))
    row = c.fetchone()
    if not row:
        conn.close()
        return await ctx.send(f"❌ У {member.mention} нет активных варнов.")
    c.execute("UPDATE admin_warns SET active = 0 WHERE id = ?", (row[0],))
    conn.commit(); conn.close()
    await ctx.send(f"✅ С {member.mention} снят варн. {reason}")

# ============================================================
# ФРАКЦИИ — общие хелперы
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

# BRC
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

# AS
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

# KANG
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

# USER FACTION — клан-механика
@bot.command(name='balance_user')
async def bal_user(ctx): await _faction_balance_cmd(ctx, "user")
@bot.command(name='pay_user')
async def pay_user(ctx, amount: int): await _faction_pay_cmd(ctx, "user", amount)
@bot.command(name='take_user')
async def take_user(ctx, amount: int): await _faction_take_cmd(ctx, "user", amount)

@bot.command(name='invite_user')
async def inv_user(ctx, m: discord.Member):
    if not (discord.utils.get(ctx.author.roles, id=LEADER_USER_ID)
            or discord.utils.get(ctx.author.roles, id=DEPUTY_USER_ID)):
        return await ctx.send("❌ Только лидер или зам пользовательской фракции.")
    conn = db(); c = conn.cursor()
    c.execute("SELECT id, name FROM custom_factions WHERE leader_id = ? OR deputy_id = ? LIMIT 1",
              (ctx.author.id, ctx.author.id))
    row = c.fetchone()
    if not row:
        conn.close()
        return await ctx.send("❌ Вы не лидер/зам ни одной фракции.")
    fid, fname = row

    if discord.utils.get(m.roles, id=USER_FACTION_ROLE_ID):
        conn.close()
        return await ctx.send(f"❌ {m.mention} уже состоит в пользовательской фракции.")

    c.execute("SELECT id FROM faction_invites WHERE faction_id = ? AND user_id = ?", (fid, m.id))
    if c.fetchone():
        conn.close()
        return await ctx.send(f"⚠️ Приглашение уже отправлено {m.mention}.")

    c.execute("INSERT INTO faction_invites (faction_id, user_id, invited_by, created_at) VALUES (?, ?, ?, ?)",
              (fid, m.id, ctx.author.id, datetime.utcnow().isoformat()))
    conn.commit(); conn.close()

    emb = discord.Embed(
        title="📨 Приглашение в фракцию",
        description=f"Вас приглашают в **{fname}**.\nПригласил: {ctx.author.mention}\n\nПринять или отклонить?",
        color=discord.Color.blurple(),
    )
    view = InviteView(fid, m.id, ctx.author.id)
    try:
        await m.send(embed=emb, view=view)
        await ctx.send(f"✅ Приглашение отправлено {m.mention} в ЛС.")
    except discord.Forbidden:
        await ctx.send(f"❌ Не удалось отправить ЛС {m.mention} (закрыты ЛС).")
        conn = db(); c = conn.cursor()
        c.execute("DELETE FROM faction_invites WHERE faction_id = ? AND user_id = ?", (fid, m.id))
        conn.commit(); conn.close()

@bot.command(name='kick_user')
async def kick_user(ctx, m: discord.Member): await _faction_kick_cmd(ctx, "user", m)

@bot.command(name='leave_faction')
@user_command_channel_only()
async def leave_faction(ctx):
    if not discord.utils.get(ctx.author.roles, id=USER_FACTION_ROLE_ID):
        return await ctx.send("❌ Вы не в пользовательской фракции.")
    conn = db(); c = conn.cursor()
    c.execute("DELETE FROM custom_faction_members WHERE user_id = ?", (ctx.author.id,))
    conn.commit(); conn.close()
    try:
        await ctx.author.remove_roles(ctx.guild.get_role(USER_FACTION_ROLE_ID))
        rr = [r for r in ctx.author.roles if r.id in [LEADER_USER_ID, DEPUTY_USER_ID]]
        if rr:
            await ctx.author.remove_roles(*rr)
        await ctx.send(f"✅ {ctx.author.mention} покинул пользовательскую фракцию.")
        audit("leave_faction", ctx.author.id)
    except Exception as e:
        await ctx.send(f"❌ {e}")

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
    lines = []
    for m in role.members:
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
# СОБЫТИЯ ФРАКЦИЙ
# ============================================================
async def _event_list(ctx, key):
    if not in_faction(ctx.author, key): return await ctx.send("❌ Вы не в этой фракции.")
    fname = faction_name(key)
    conn = db(); c = conn.cursor()
    c.execute("SELECT id, name, created_at FROM faction_events WHERE faction = ? AND active = 1 ORDER BY id DESC", (fname,))
    rows = c.fetchall(); conn.close()
    if not rows: return await ctx.send("📅 Активных событий нет.")
    lines = [f"`#{i}` **{n}** — создано {cr[:10]}" for i, n, cr in rows]
    await ctx.send(embed=discord.Embed(title=f"📅 События «{fname}»", description="\n".join(lines), color=discord.Color.gold()))

async def _event_create(ctx, key, name):
    if not in_faction(ctx.author, key): return await ctx.send("❌ Вы не в этой фракции.")
    if not (is_faction_leader(ctx.author, key) or is_faction_deputy(ctx.author, key)):
        return await ctx.send("❌ Только лидер/зам.")
    fname = faction_name(key)
    conn = db(); c = conn.cursor()
    c.execute("INSERT INTO faction_events (faction, creator_id, name, created_at) VALUES (?, ?, ?, ?)",
              (fname, ctx.author.id, name, datetime.utcnow().isoformat()))
    eid = c.lastrowid; conn.commit(); conn.close()
    emb = discord.Embed(
        title=f"📢 Новое событие: {fname}",
        description=f"**{name}**\n\nСоздал: {ctx.author.mention}\nID: `#{eid}`\n\nЗаписаться: `!mpjoin {eid}`",
        color=discord.Color.gold())
    await faction_news("", embed=emb)
    await ctx.send(f"✅ Событие #{eid} создано: **{name}**\nЗаписаться: `!mpjoin {eid}`")

async def _event_end(ctx, key):
    if not in_faction(ctx.author, key): return await ctx.send("❌ Вы не в этой фракции.")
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
        color=discord.Color.dark_green())
    await faction_news("", embed=emb)

@bot.command(name='mp_brc')
async def mp_brc(ctx): await _event_list(ctx, "brc")
@bot.command(name='mpcreate_brc')
async def mpc_brc(ctx, *, name: str): await _event_create(ctx, "brc", name)
@bot.command(name='mpend_brc')
async def mpend_brc(ctx): await _event_end(ctx, "brc")

@bot.command(name='mp_as')
async def mp_as(ctx): await _event_list(ctx, "as")
@bot.command(name='mpcreate_as')
async def mpc_as(ctx, *, name: str): await _event_create(ctx, "as", name)
@bot.command(name='mpend_as')
async def mpend_as(ctx): await _event_end(ctx, "as")

@bot.command(name='mp_kang')
async def mp_kang(ctx): await _event_list(ctx, "kang")
@bot.command(name='mpcreate_kang')
async def mpc_kang(ctx, *, name: str): await _event_create(ctx, "kang", name)
@bot.command(name='mpend_kang')
async def mpend_kang(ctx): await _event_end(ctx, "kang")

@bot.command(name='mp_user')
async def mp_user(ctx): await _event_list(ctx, "user")
@bot.command(name='mpcreate_user')
async def mpc_user(ctx, *, name: str): await _event_create(ctx, "user", name)
@bot.command(name='mpend_user')
async def mpend_user(ctx): await _event_end(ctx, "user")

@bot.command(name='mpjoin')
async def mpjoin_cmd(ctx, event_id: int):
    conn = db(); c = conn.cursor()
    c.execute("SELECT faction, name, active FROM faction_events WHERE id = ?", (event_id,))
    row = c.fetchone()
    if not row: conn.close(); return await ctx.send("❌ Событие не найдено.")
    fname, name, active = row
    if not active: conn.close(); return await ctx.send("❌ Событие уже завершено.")
    try:
        c.execute("INSERT INTO faction_event_participants (event_id, user_id, joined_at) VALUES (?, ?, ?)",
                  (event_id, ctx.author.id, datetime.utcnow().isoformat()))
        conn.commit()
        await ctx.send(f"✅ {ctx.author.mention} записался на **{name}** ({fname}).")
    except sqlite3.IntegrityError:
        await ctx.send("ℹ️ Вы уже записаны.")
    finally:
        conn.close()

@bot.command(name='mplist')
async def mplist_cmd(ctx, event_id: int):
    conn = db(); c = conn.cursor()
    c.execute("SELECT faction, name FROM faction_events WHERE id = ?", (event_id,))
    row = c.fetchone()
    if not row: conn.close(); return await ctx.send("❌ Событие не найдено.")
    fname, name = row
    c.execute("SELECT user_id, joined_at FROM faction_event_participants WHERE event_id = ?", (event_id,))
    parts = c.fetchall(); conn.close()
    if not parts: return await ctx.send(f"📅 **{name}** ({fname}): участников нет.")
    lines = []
    for uid, ja in parts:
        m = ctx.guild.get_member(uid)
        lines.append(f"• {m.mention if m else uid} (с {ja[11:16]})")
    await ctx.send(embed=discord.Embed(title=f"📅 {name} — участники", description="\n".join(lines), color=discord.Color.gold()))

# ============================================================
# НОВОЕ: InviteView (принять/отклонить приглашение в клан)
# ============================================================
class InviteView(discord.ui.View):
    def __init__(self, faction_id, user_id, invited_by):
        super().__init__(timeout=86400)
        self.faction_id = faction_id
        self.user_id = user_id
        self.invited_by = invited_by

    @discord.ui.button(label="✅ Принять", style=discord.ButtonStyle.success)
    async def accept(self, interaction, button):
        if interaction.user.id != self.user_id:
            return await interaction.response.send_message("❌ Это не для вас.", ephemeral=True)
        try:
            await interaction.user.add_roles(interaction.guild.get_role(USER_FACTION_ROLE_ID))
        except Exception as e:
            return await interaction.response.send_message(f"❌ {e}", ephemeral=True)
        conn = db(); c = conn.cursor()
        c.execute("DELETE FROM faction_invites WHERE faction_id = ? AND user_id = ?", (self.faction_id, self.user_id))
        c.execute("INSERT OR IGNORE INTO custom_faction_members (faction_id, user_id, joined_at) VALUES (?, ?, ?)",
                  (self.faction_id, self.user_id, datetime.utcnow().isoformat()))
        conn.commit(); conn.close()
        await interaction.response.edit_message(content="✅ Вы приняли приглашение!", embed=None, view=None)
        await bot_log(f"Пользователь {interaction.user.mention} вступил в фракцию #{self.faction_id}")

    @discord.ui.button(label="❌ Отклонить", style=discord.ButtonStyle.danger)
    async def decline(self, interaction, button):
        if interaction.user.id != self.user_id:
            return await interaction.response.send_message("❌ Это не для вас.", ephemeral=True)
        conn = db(); c = conn.cursor()
        c.execute("DELETE FROM faction_invites WHERE faction_id = ? AND user_id = ?", (self.faction_id, self.user_id))
        conn.commit(); conn.close()
        await interaction.response.edit_message(content="❌ Вы отклонили приглашение.", embed=None, view=None)
# ============================================================
# ИНСТРУКЦИИ
# ============================================================
@bot.command(name='help_player')
async def help_player(ctx):
    e = discord.Embed(title="📖 Инструкция для ИГРОКА — GoneX RP", description=(
        "**Добро пожаловать на GoneX RP!**\n\n"
        "🎫 **Начало игры**\n"
        "1. Открой тикет\n"
        "2. Заполни анкету\n"
        "3. Дождись одобрения и роли Whitelist\n"
        "4. Вступи в фракцию\n\n"
        "💰 **Экономика**\n"
        "`!balance` · `!daily` · `!pay @user 100` · `!rich`\n\n"
        "🏴 **Фракции**\n"
        "`!balance_brc/_as/_kang/_user` — казна\n"
        "`!pay_brc 100` — пополнить\n"
        "`!mp_brc` — события\n"
        "`!mpjoin <id>` / `!mplist <id>` — записаться / участники\n\n"
        "📻 **Рации**\n"
        "`!r200` — 200 Гц (Whitelist)\n"
        "`!r190` — 190 Гц (KANG)\n\n"
        "🎙️ **Войс** — зайди в канал создания\n"
        "⭐ **Оценка админа** — в ЛС после закрытия тикета\n\n"
        "📋 Полный список — `!panel`"
    ), color=discord.Color.blue())
    await ctx.send(embed=e)

@bot.command(name='help_admin')
async def help_admin(ctx):
    if not has_any_role(ctx.author, [ADMIN_ROLE_ID, PROJECT_ROLE_ID, S_MEMBER_ROLE_ID, WHITELIST_ROLE_ID]):
        return await ctx.send("❌ Только для администрации.")
    e = discord.Embed(title="📖 Инструкция для АДМИНИСТРАТОРА — GoneX RP", description=(
        "🎫 **Тикеты**\n"
        "`!ticketmanager` — панель\n"
        "Кнопки: ✅ Взять · 🔒 Закрыть · 🔓 Открыть · 🗑️ Удалить · 📝 Заметка · ↪️ Передать · 🚨 Эскалация\n"
        "`!ticketstats` · `!ticketnotes` · `!closeticket` · `!deleteticket`\n\n"
        "⚠️ **Варны**\n"
        "`!warn @user Причина` · `!remwarn` · `!warns` · `!history @user`\n\n"
        "🔇 **Модерация**\n"
        "`!mute @user 10m` · `!unmute` · `!clear 20`\n\n"
        "👔 **Смены**\n"
        "`!duty start` · `!duty end` · `!dutylist`\n\n"
        "💀 **RPK**\n"
        "`!rpk @user Причина` — Whitelist снять, ник → RPK, баланс → 100$\n\n"
        "⚠️ **Правила:** не снимай тикет без причины, бери паузы, действия логируются.\n\n"
        "📋 Полный список — `!panel`"
    ), color=discord.Color.red())
    await ctx.send(embed=e)

@bot.command(name='help_project')
async def help_project(ctx):
    if not has_any_role(ctx.author, [PROJECT_ROLE_ID, S_MEMBER_ROLE_ID, CURATOR_SYS_ID, CURATOR_USER_ID, CURATOR_ADMIN_ID]):
        return await ctx.send("❌ Только для проекта и кураторов.")
    e = discord.Embed(title="📖 Инструкция для ПРОЕКТА / S-MEMBER / КУРАТОРОВ", description=(
        "👑 **Проект / S-Member**\n"
        "`!ocurslist` · `!oadminlist` · `!curlist`\n"
        "`!oaddcs/!oremcs @user` · `!oaddcu/!oremcu` · `!oaddca/!oremca`\n"
        "`!oaddsm/!oremsm` · `!oevmgive/!oevmrem`\n"
        "`!dmwhitelist Текст` · `!dmnowhitelist Текст`\n"
        "`!spamls`\n\n"
        "💎 **S-Member**\n"
        "`!smgive @user 500` · `!smtake @user 500` · `!wipe confirm`\n\n"
        "⚙️ **Куратор системных**\n"
        "`!csaddmoney_brc/as/kang` · `!csgiveleader_*` · `!csgivedeputy_*` · `!csremoveleader`\n"
        "`!addcontract_brc` · `!cscontractplus_brc`\n"
        "`!cswars/cswar/csoffwar` · `!factionstats`\n"
        "`!capture @лидер Точка` · `!capturenull @лидер Точка`\n\n"
        "🎭 **Куратор пользовательских**\n"
        "`!cugiveleader` · `!cugivezleader` · `!curemoveleader` · `!curemoveleader-z`\n"
        "`!cuwars/cuwar/cuoffwar` · `!factionstats`\n\n"
        "🧑‍⚖️ **Куратор админов**\n"
        "`!caaddadmin/caremadmin` · `!calistadmin` · `!cawarn/caremwarn`\n"
        "`!admincheck` · `!adminstats` · `!admin_of_the_week`\n"
        "`!adminreports` · `!closereport <id>`\n\n"
        "📋 Полный список — `!panel`"
    ), color=discord.Color.purple())
    await ctx.send(embed=e)

@bot.command(name='spamls')
@is_project_team()
async def spamls_cmd(ctx):
    text = (
        "Привет, у тебя нету роли @whitelist на сервере GoneX RP, "
        "заходи или выходи. https://discord.gg/JGC7S74fhN"
    )
    await ctx.send(f"⚠️ {ctx.author.mention}, подтверди: `!spamls confirm` (30 сек)")

    def check(m):
        return m.author.id == ctx.author.id and m.content.strip().lower() == "!spamls confirm"

    try:
        await bot.wait_for("message", timeout=30, check=check)
    except asyncio.TimeoutError:
        return await ctx.send("❌ Отменено.")

    msg = await ctx.send("📨 Рассылка запущена…")
    ok = fail = skipped = 0
    for m in ctx.guild.members:
        if m.bot or discord.utils.get(m.roles, id=WHITELIST_ROLE_ID):
            skipped += 1
            continue
        try:
            await m.send(text); ok += 1
        except Exception: fail += 1
        await asyncio.sleep(1.2)

    await msg.edit(content=f"✅ Отправлено: {ok}, ошибок: {fail}, пропущено: {skipped}")

# ============================================================
# ЗАПУСК
# ============================================================
if __name__ == "__main__":
    if not TOKEN:
        print("[FATAL] DISCORD_BOT_TOKEN не задан!")
        raise SystemExit(1)
    bot.run(TOKEN)