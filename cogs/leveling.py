import discord
from discord.ext import commands
import aiosqlite
import random
import time
import datetime

class Leveling(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.cooldowns = {}
        self.settings_cache = {} # guild_id: {disabled_cogs: []}
        self.cache_last_updated = {} # guild_id: timestamp
        self.voice_joins = {} # user_id: timestamp

    @commands.Cog.listener()
    async def on_message(self, message):
        if message.author.bot or not message.guild:
            return

        # Check cache for disabled cogs
        guild_id = message.guild.id
        
        # Exclusivity Check
        if not await self.bot.is_guild_allowed(message.guild):
            return
        
        current_time = time.time()
        
        # Refresh cache every 5 minutes or if not exists
        if guild_id not in self.settings_cache or current_time - self.cache_last_updated.get(guild_id, 0) > 300:
            try:
                async with aiosqlite.connect(self.bot.db_path) as db:
                    async with db.execute("SELECT disabled_cogs FROM settings WHERE guild_id=?", (guild_id,)) as cursor:
                        result = await cursor.fetchone()
                        disabled = result[0].split(',') if result and result[0] else []
                        self.settings_cache[guild_id] = disabled
                        self.cache_last_updated[guild_id] = current_time
            except Exception as e:
                print(f"[ERR] Leveling cache refresh failed: {e}")
                self.settings_cache[guild_id] = [] # Fallback
        
        if "leveling" in self.settings_cache.get(guild_id, []):
            return

        # Cooldown check: 60 seconds between XP gains
        user_key = f"{message.guild.id}-{message.author.id}"
        if user_key in self.cooldowns and current_time - self.cooldowns[user_key] < 60:
            return
        
        self.cooldowns[user_key] = current_time

        xp_gain = random.randint(5, 15)
        # Use server-specific add_xp
        leveled_up, new_level, new_xp = await self.add_xp(message.guild.id, message.author.id, xp_gain)
        
        if leveled_up:
            # Auto-assign level roles
            await self.assign_level_role(message.guild, message.author, new_level)
            
            # Check for specific leveling channel
            channel_to_send = message.channel
            async with aiosqlite.connect(self.bot.db_path) as db:
                async with db.execute("SELECT channel_id FROM leveling_settings WHERE guild_id=?", (guild_id,)) as cursor:
                    row = await cursor.fetchone()
                    if row:
                        ch = message.guild.get_channel(row[0])
                        if ch:
                            channel_to_send = ch
            
            try:
                # Calculate next level requirements
                next_level_xp = new_level * 100
                
                # Create Progress Bar
                percent = min(new_xp / next_level_xp, 1.0)
                bars = int(percent * 10)
                progress_bar = "🟦" * bars + "⬜" * (10 - bars)
                
                embed = discord.Embed(
                    title="🎉 مبروك! ترقية مستوى جديدة!",
                    description=f"تهانينا {message.author.mention}! لقد وصلت إلى **المستوى {new_level}**!",
                    color=discord.Color.gold()
                )
                embed.set_thumbnail(url=message.author.display_avatar.url)
                
                embed.add_field(name="📈 المستوى الحالي", value=str(new_level), inline=True)
                embed.add_field(name="✨ الخبرة الحالية", value=f"{new_xp} / {next_level_xp}", inline=True)
                embed.add_field(name="🚀 التقدم للمستوى القادم", value=f"{progress_bar} ({int(percent*100)}%)", inline=False)
                
                # Check if this is a milestone level (10, 20, 30, etc.)
                if new_level % 10 == 0 and new_level <= 100:
                    embed.add_field(name="🎖️ رتبة جديدة!", value=f"حصلت على رتبة **لفل {new_level}**!", inline=False)
                
                embed.set_footer(text=f"استمر في التفاعل للوصول إلى المستوى {new_level + 1}!")
                embed.timestamp = datetime.datetime.now()
                
                await channel_to_send.send(content=message.author.mention, embed=embed)
            except Exception as e:
                print(f"[ERR] Failed to send level up message: {e}")

        # Update Total Messages Count
        try:
            async with aiosqlite.connect(self.bot.db_path) as db:
                await db.execute("""
                    INSERT INTO guild_stats (guild_id, total_messages) VALUES (?, 1)
                    ON CONFLICT(guild_id) DO UPDATE SET total_messages = total_messages + 1
                """, (guild_id,))
                await db.commit()
        except Exception as e:
            print(f"[ERR] Failed to update message stats: {e}")

    @commands.Cog.listener()
    async def on_voice_state_update(self, member, before, after):
        if member.bot:
            return

        # User joined a voice channel
        if before.channel is None and after.channel is not None:
            self.voice_joins[member.id] = time.time()
            
        # User left a voice channel
        elif before.channel is not None and after.channel is None:
            if member.id in self.voice_joins:
                join_time = self.voice_joins.pop(member.id)
                duration = int(time.time() - join_time)
                
                if duration > 0:
                    await self.update_voice_stats(member.guild.id, member.id, duration)

        # User switched channels (optional: treat as continuous or split?)
        # For simplicity, we just keep tracking if they are still in a channel.
        # But if they switch guilds (unlikely in one event), or just channels in same guild.
        # If they switch channels, 'before' and 'after' are both not None. We do nothing.
    
    async def update_voice_stats(self, guild_id, user_id, duration):
        try:
            async with aiosqlite.connect(self.bot.db_path) as db:
                # Update user stats
                await db.execute("""
                    INSERT INTO guild_voice_stats (guild_id, user_id, total_seconds) VALUES (?, ?, ?)
                    ON CONFLICT(guild_id, user_id) DO UPDATE SET total_seconds = total_seconds + ?
                """, (guild_id, user_id, duration, duration))
                
                # Update global guild stats
                await db.execute("""
                    INSERT INTO guild_stats (guild_id, total_voice_seconds) VALUES (?, ?)
                    ON CONFLICT(guild_id) DO UPDATE SET total_voice_seconds = total_voice_seconds + ?
                """, (guild_id, duration, duration))
                
                await db.commit()
        except Exception as e:
            print(f"[ERR] Failed to update voice stats: {e}")

    async def add_xp(self, guild_id, user_id, xp_amount):
        async with aiosqlite.connect(self.bot.db_path) as db:
            # Check server specific table
            async with db.execute("SELECT xp, level FROM guild_levels WHERE guild_id=? AND user_id=?", (guild_id, user_id)) as cursor:
                user_data = await cursor.fetchone()
                
                leveled_up = False
                
                if user_data is None:
                    # Start at level 1, 0 XP
                    await db.execute("INSERT INTO guild_levels (guild_id, user_id, xp, level) VALUES (?, ?, ?, 1)", (guild_id, user_id, xp_amount))
                    new_level = 1
                    new_xp = xp_amount
                else:
                    current_xp, current_level = user_data
                    new_xp = current_xp + xp_amount
                    new_level = current_level
                    
                    # Level up logic: next level requires current_level * 100 XP
                    # (Simple formula, can be adjusted)
                    required_xp = new_level * 100
                    while new_xp >= required_xp:
                        new_xp -= required_xp
                        new_level += 1
                        required_xp = new_level * 100
                        leveled_up = True
                    
                    await db.execute("UPDATE guild_levels SET xp=?, level=? WHERE guild_id=? AND user_id=?", (new_xp, new_level, guild_id, user_id))
            
            await db.commit()
        return leveled_up, new_level, new_xp
    
    async def assign_level_role(self, guild, member, level):
        """Assign level role to member (10, 20, 30... 100)"""
        # Only assign roles at milestones (10, 20, 30, etc.)
        if level % 10 != 0 or level > 100:
            return
        
        role_name = f"لفل {level}"
        
        try:
            # Check if role exists
            role = discord.utils.get(guild.roles, name=role_name)
            
            # Create role if it doesn't exist
            if not role:
                # Color gradient from green (10) to gold (100)
                hue = int(120 - (level / 100) * 60)  # 120 (green) to 60 (gold)
                color = discord.Color.from_hsv(hue / 360, 0.8, 0.9)
                
                role = await guild.create_role(
                    name=role_name,
                    color=color,
                    reason=f"رتبة تلقائية للمستوى {level}"
                )
                print(f"[INFO] Created role: {role_name} in {guild.name}")
            
            # Add new role (keep previous roles)
            if role not in member.roles:
                await member.add_roles(role, reason=f"وصل إلى المستوى {level}")
                print(f"[INFO] Assigned {role_name} to {member.name}")
                
        except discord.Forbidden:
            print(f"[ERR] No permission to manage roles in {guild.name}")
        except Exception as e:
            print(f"[ERR] Failed to assign level role: {e}")

    @commands.command(name="تحديد_روم_اللفل", aliases=["setlevelchannel", "set_level_channel"])
    @commands.has_permissions(administrator=True)
    async def set_level_channel(self, ctx, channel: discord.TextChannel = None):
        """تحديد القناة التي يتم إرسال إشعارات اللفل فيها"""
        channel = channel or ctx.channel
        
        async with aiosqlite.connect(self.bot.db_path) as db:
            await db.execute("INSERT OR REPLACE INTO leveling_settings (guild_id, channel_id) VALUES (?, ?)", (ctx.guild.id, channel.id))
            await db.commit()
            
        await ctx.send(f"✅ **تم تحديد قناة إشعارات اللفل:** {channel.mention}")

    @commands.command(name="الغاء_روم_اللفل", aliases=["resetlevelchannel"])
    @commands.has_permissions(administrator=True)
    async def reset_level_channel(self, ctx):
        """إلغاء القناة المخصصة للفل (سترسل في نفس القناة)"""
        async with aiosqlite.connect(self.bot.db_path) as db:
            await db.execute("DELETE FROM leveling_settings WHERE guild_id=?", (ctx.guild.id,))
            await db.commit()
            
        await ctx.send("✅ **تم إلغاء القناة المخصصة. سيتم إرسال الإشعارات في نفس قناة الدردشة.**")

    @commands.command(name="مستوى", aliases=["rank", "xp", "لفل"])
    async def rank(self, ctx, member: discord.Member = None):
        member = member or ctx.author
        async with aiosqlite.connect(self.bot.db_path) as db:
            async with db.execute("SELECT xp, level FROM guild_levels WHERE guild_id=? AND user_id=?", (ctx.guild.id, member.id)) as cursor:
                data = await cursor.fetchone()
        
        if data:
            xp, level = data
            required_xp = level * 100
            
            # Create a simple progress bar
            percent = min(xp / required_xp, 1.0)
            bars = int(percent * 10)
            progress = "🟦" * bars + "⬜" * (10 - bars)
            
            embed = discord.Embed(title=f"رتبة - {member.name}", color=discord.Color.blue())
            if member.avatar:
                embed.set_thumbnail(url=member.display_avatar.url)
                
            embed.add_field(name="المستوى", value=str(level), inline=True)
            embed.add_field(name="XP", value=f"{xp} / {required_xp}", inline=True)
            embed.add_field(name="التقدم", value=f"{progress} ({int(percent*100)}%)", inline=False)
            
            # Rank position query (optional but cool)
            async with db.execute("SELECT COUNT(*) FROM guild_levels WHERE guild_id=? AND level > ? OR (level = ? AND xp > ?)", (ctx.guild.id, level, level, xp)) as cursor:
                result = await cursor.fetchone()
                rank_pos = result[0] + 1
            
            embed.set_footer(text=f"الترتيب بالسيرفر: #{rank_pos}")
            
            await ctx.send(embed=embed)
        else:
            await ctx.send("❌ **ليس لديك رتبة بعد في هذا السيرفر.**\nتفاعل في الشات لتبدأ!")

    @commands.command(name="توب", aliases=["leaderboard", "top"])
    async def leaderboard(self, ctx):
        async with aiosqlite.connect(self.bot.db_path) as db:
            async with db.execute("SELECT user_id, level, xp FROM guild_levels WHERE guild_id=? ORDER BY level DESC, xp DESC LIMIT 10", (ctx.guild.id,)) as cursor:
                data = await cursor.fetchall()
        
        if not data:
            return await ctx.send("❌ **لا يوجد بيانات لهذا السيرفر بعد.**")

        embed = discord.Embed(title=f"🏆 قائمة المتصدرين - {ctx.guild.name}", color=discord.Color.gold())
        description = ""
        
        for index, entry in enumerate(data, 1):
            user_id, level, xp = entry
            user = ctx.guild.get_member(user_id)
            if not user:
                 # Try fetching if not in cache (less likely needed for top 10 but safe)
                 try:
                     user = await self.bot.fetch_user(user_id)
                     name = user.name
                 except:
                     name = f"مستخدم مغادر ({user_id})"
            else:
                name = user.display_name
                
            medal = "🥇" if index == 1 else "🥈" if index == 2 else "🥉" if index == 3 else f"#{index}"
            description += f"**{medal}** {name} • Lvl **{level}** • XP **{xp}**\n"
            
        embed.description = description
        await ctx.send(embed=embed)

async def setup(bot):
    await bot.add_cog(Leveling(bot))
