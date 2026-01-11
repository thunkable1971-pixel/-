import discord
from discord.ext import commands
import datetime
import asyncio

class Moderation(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.spam_control = {} 

    async def check_hierarchy(self, ctx, target: discord.Member):
        """Helper to check if the author can perform an action on the target based on role hierarchy."""
        if target.id == ctx.author.id:
            await ctx.send("🚫 **لا يمكنك القيام بهذا الإجراء على نفسك!**")
            return False
        
        if target.id == ctx.guild.owner_id:
            await ctx.send("🚫 **لا يمكنك القيام بهذا الإجراء على صاحب السيرفر!**")
            return False

        if ctx.author.id != ctx.guild.owner_id:
            if target.top_role >= ctx.author.top_role:
                await ctx.send("🚫 **هذا الأمر لا يمكنك القيام به لأنه في نفس مرتبتك أو أعلى منها!**")
                return False
        
        if target.top_role >= ctx.guild.me.top_role:
            await ctx.send("🚫 **لا يمكنني القيام بهذا الإجراء لأن رتبة العضو أعلى من رتبتي!**")
            return False
            
        return True

    # Anti-Link Listener
    @commands.Cog.listener()
    async def on_message(self, message):
        if message.author.bot or not message.guild:
            return

        # Exclusivity Check
        if not await self.bot.is_guild_allowed(message.guild):
            return

        # Anti-Link
        # Removed duplicate link handling; automod handles links now

        # Anti-Spam
        now = datetime.datetime.now().timestamp()
        uid = message.author.id
        
        if uid not in self.spam_control:
            self.spam_control[uid] = []
            
        self.spam_control[uid].append(now)
        self.spam_control[uid] = [t for t in self.spam_control[uid] if now - t < 5]
        
        if len(self.spam_control[uid]) > 5:
            if not message.author.guild_permissions.administrator:
                try:
                    await message.channel.send(f"{message.author.mention} 🚫 **توقف عن السبام!**", delete_after=5)
                except:
                    pass


    # Commands
    @commands.command(name="طرد", aliases=["kick"])
    @commands.has_permissions(kick_members=True)
    async def kick(self, ctx, member: discord.Member, *, reason="بدون سبب"):
        """طرد عضو من السيرفر"""
        if not await self.check_hierarchy(ctx, member):
            return
            
        try:
            await member.kick(reason=reason)
            await ctx.send(f"👢 **تم طرد {member}**. السبب: {reason}")
        except discord.Forbidden:
            await ctx.send("❌ **ليس لدي صلاحية لطرد هذا العضو.**")
        except Exception as e:
            await ctx.send(f"❌ **حدث خطأ:** {e}")

    @commands.command(name="حظر", aliases=["ban"])
    @commands.has_permissions(ban_members=True)
    async def ban(self, ctx, member: discord.Member, *, reason="بدون سبب"):
        """حظر عضو من السيرفر"""
        if not await self.check_hierarchy(ctx, member):
            return
            
        try:
            await member.ban(reason=reason)
            await ctx.send(f"⛔ **تم حظر {member}**. السبب: {reason}")
        except discord.Forbidden:
            await ctx.send("❌ **ليس لدي صلاحية لحظر هذا العضو.**")
        except Exception as e:
            await ctx.send(f"❌ **حدث خطأ:** {e}")

    @commands.command(name="اسكت", aliases=["mute", "timeout"])
    @commands.has_permissions(moderate_members=True)
    async def mute(self, ctx, member: discord.Member, duration: int = 10, *, reason="بدون سبب"):
        """إسكات عضو لمدة معينة (بالدقائق)"""
        if not await self.check_hierarchy(ctx, member):
            return
            
        try:
            until = discord.utils.utcnow() + datetime.timedelta(minutes=duration)
            await member.timeout(until, reason=reason)
            await ctx.send(f"🔇 **تم إسكات {member} لمدة {duration} دقيقة.** السبب: {reason}")
        except discord.Forbidden:
            await ctx.send("❌ **ليس لدي صلاحية لإسكات هذا العضو.**")
        except Exception as e:
            await ctx.send(f"❌ **حدث خطأ:** {e}")

    @commands.command(name="تكلم", aliases=["unmute", "untimeout"])
    @commands.has_permissions(moderate_members=True)
    async def unmute(self, ctx, member: discord.Member, *, reason="فك إسكات"):
        """فك الإسكات عن عضو"""
        if not await self.check_hierarchy(ctx, member):
            return
            
        try:
            await member.timeout(None, reason=reason)
            await ctx.send(f"🔊 **تم فك الإسكات عن {member}.**")
        except discord.Forbidden:
            await ctx.send("❌ **ليس لدي صلاحية لفك إسكات هذا العضو.**")
        except Exception as e:
            await ctx.send(f"❌ **حدث خطأ:** {e}")

    @commands.command(name="مسح", aliases=["clear"])
    @commands.has_permissions(manage_messages=True)
    async def clear(self, ctx, amount: int):
        """مسح عدد معين من الرسائل"""
        try:
            deleted = await ctx.channel.purge(limit=amount + 1)
            await ctx.send(f"扫 **تم مسح {len(deleted)-1} رسالة.**", delete_after=3)
        except discord.Forbidden:
            await ctx.send("❌ **ليس لدي صلاحية لمسح الرسائل.**")
        except Exception as e:
            await ctx.send(f"❌ **حدث خطأ:** {e}")

    @commands.command(name="قفل", aliases=["lock"])
    @commands.has_permissions(manage_channels=True)
    async def lock(self, ctx):
        """قفل القناة"""
        try:
            await ctx.channel.set_permissions(ctx.guild.default_role, send_messages=False)
            await ctx.send("🔒 **تم قفل الروم.**")
        except discord.Forbidden:
            await ctx.send("❌ **ليس لدي صلاحية لتعديل صلاحيات القناة.**")

    @commands.command(name="فتح", aliases=["unlock"])
    @commands.has_permissions(manage_channels=True)
    async def unlock(self, ctx):
        """فتح القناة"""
        try:
            await ctx.channel.set_permissions(ctx.guild.default_role, send_messages=True)
            await ctx.send("🔓 **تم فتح الروم.**")
        except discord.Forbidden:
            await ctx.send("❌ **ليس لدي صلاحية لتعديل صلاحيات القناة.**")

    @commands.command(name="رتبة", aliases=["role", "roles", "اعطاء-رتبة"])
    @commands.has_permissions(manage_roles=True)
    async def role(self, ctx, member: discord.Member, role: discord.Role):
        """إعطاء أو سحب رتبة من عضو"""
        # Hierarchy checks
        if ctx.author.id != ctx.guild.owner_id:
            if role >= ctx.author.top_role:
                await ctx.send("🚫 **لا يمكنك التحكم برتبة أعلى منك أو مساوية لك!**")
                return

        if role >= ctx.guild.me.top_role:
            await ctx.send("🚫 **لا يمكنني إعطاء هذه الرتبة لأنها أعلى من رتبتي!**")
            return

        try:
            if role in member.roles:
                await member.remove_roles(role)
                await ctx.send(f"✅ **تم سحب رتبة {role.name} من {member.mention}.**")
            else:
                await member.add_roles(role)
                await ctx.send(f"✅ **تم إعطاء رتبة {role.name} لـ {member.mention}.**")
        except discord.Forbidden:
            await ctx.send("❌ **ليس لدي صلاحية لتعديل الرتب.**")
        except Exception as e:
            await ctx.send(f"❌ **حدث خطأ:** {e}")

    @commands.command(name="إضافة_إدارة", aliases=["addadmin", "adminadd", "تعيين_إدارة", "اضافة_ادارة", "تعيين_ادارة", "اداري"])
    @commands.has_permissions(administrator=True)
    async def add_admin_role(self, ctx, role: discord.Role):
        """إضافة رتبة إلى قائمة رتب الإدارة"""
        import sqlite3
        
        try:
            conn = sqlite3.connect(self.bot.db_path)
            c = conn.cursor()
            
            # Check if exists
            c.execute("SELECT 1 FROM admin_roles WHERE guild_id = ? AND role_id = ?", (ctx.guild.id, role.id))
            if c.fetchone():
                await ctx.send(f"⚠️ **الرتبة {role.name} موجودة بالفعل في قائمة الإدارة.**")
            else:
                c.execute("INSERT INTO admin_roles (guild_id, role_id) VALUES (?, ?)", (ctx.guild.id, role.id))
                conn.commit()
                await ctx.send(f"✅ **تم إضافة رتبة {role.name} إلى قائمة الإدارة بنجاح.**")
                
            conn.close()
        except Exception as e:
            await ctx.send(f"❌ **حدث خطأ:** {e}")

    @commands.command(name="حذف_إدارة", aliases=["removeadmin", "admindel", "حذف_ادارة"])
    @commands.has_permissions(administrator=True)
    async def remove_admin_role(self, ctx, role: discord.Role):
        """حذف رتبة من قائمة رتب الإدارة"""
        import sqlite3
        
        try:
            conn = sqlite3.connect(self.bot.db_path)
            c = conn.cursor()
            
            c.execute("DELETE FROM admin_roles WHERE guild_id = ? AND role_id = ?", (ctx.guild.id, role.id))
            changes = conn.total_changes
            conn.commit()
            conn.close()
            
            if changes > 0:
                await ctx.send(f"✅ **تم حذف رتبة {role.name} من قائمة الإدارة.**")
            else:
                await ctx.send(f"⚠️ **الرتبة {role.name} ليست في قائمة الإدارة.**")
                
        except Exception as e:
            await ctx.send(f"❌ **حدث خطأ:** {e}")

    @commands.command(name="تحذير", aliases=["warn", "warning"])
    @commands.has_permissions(manage_messages=True)
    async def warn(self, ctx, member: discord.Member, *, reason="بدون سبب"):
        """إعطاء تحذير لعضو"""
        if not await self.check_hierarchy(ctx, member):
            return
        
        import aiosqlite
        from datetime import datetime, timedelta
        
        try:
            async with aiosqlite.connect(self.bot.db_path) as db:
                timestamp = datetime.now().isoformat()
                await db.execute(
                    "INSERT INTO warnings (guild_id, user_id, moderator_id, reason, timestamp) VALUES (?, ?, ?, ?, ?)",
                    (ctx.guild.id, member.id, ctx.author.id, reason, timestamp)
                )
                await db.commit()
                
                async with db.execute(
                    "SELECT COUNT(*) FROM warnings WHERE guild_id = ? AND user_id = ? AND active = 1",
                    (ctx.guild.id, member.id)
                ) as cursor:
                    row = await cursor.fetchone()
                    total_warnings = row[0] if row else 0
            
            embed = discord.Embed(
                title="⚠️ تحذير",
                description=f"**العضو:** {member.mention}\n**السبب:** {reason}\n**المشرف:** {ctx.author.mention}",
                color=discord.Color.orange()
            )
            embed.add_field(name="📊 إجمالي التحذيرات", value=f"{total_warnings}", inline=False)
            
            timeout_duration = None
            if total_warnings >= 7:
                timeout_duration = 1440
                embed.add_field(name="🔇 إجراء تلقائي", value="تم إسكات العضو لمدة يوم", inline=False)
            elif total_warnings >= 5:
                timeout_duration = 60
                embed.add_field(name="🔇 إجراء تلقائي", value="تم إسكات العضو لمدة ساعة", inline=False)
            elif total_warnings >= 3:
                timeout_duration = 10
                embed.add_field(name="🔇 إجراء تلقائي", value="تم إسكات العضو لمدة 10 دقائق", inline=False)
            
            await ctx.send(embed=embed)
            
            if timeout_duration:
                try:
                    until = discord.utils.utcnow() + timedelta(minutes=timeout_duration)
                    await member.timeout(until, reason=f"تحذيرات تلقائية ({total_warnings} تحذيرات)")
                except discord.Forbidden:
                    await ctx.send("⚠️ **لا يمكنني إسكات هذا العضو.**")
            
        except Exception as e:
            await ctx.send(f"❌ **حدث خطأ:** {e}")

    @commands.command(name="التحذيرات", aliases=["warnings", "warns"])
    @commands.has_permissions(manage_messages=True)
    async def warnings(self, ctx, member: discord.Member):
        """عرض جميع تحذيرات عضو"""
        import aiosqlite
        from datetime import datetime
        
        try:
            async with aiosqlite.connect(self.bot.db_path) as db:
                async with db.execute(
                    "SELECT id, reason, moderator_id, timestamp FROM warnings WHERE guild_id = ? AND user_id = ? AND active = 1 ORDER BY timestamp DESC",
                    (ctx.guild.id, member.id)
                ) as cursor:
                    warnings_list = await cursor.fetchall()
            
            if not warnings_list:
                await ctx.send(f"✅ **{member.mention} ليس لديه أي تحذيرات.**")
                return
            
            embed = discord.Embed(
                title=f"📋 تحذيرات {member.name}",
                description=f"**إجمالي التحذيرات:** {len(warnings_list)}",
                color=discord.Color.red()
            )
            
            for i, (warn_id, reason, mod_id, timestamp) in enumerate(warnings_list[:10], 1):
                moderator = ctx.guild.get_member(mod_id)
                mod_name = moderator.name if moderator else f"ID: {mod_id}"
                
                try:
                    dt = datetime.fromisoformat(timestamp)
                    time_str = dt.strftime("%Y-%m-%d %H:%M")
                except:
                    time_str = "غير معروف"
                
                embed.add_field(
                    name=f"⚠️ تحذير #{warn_id}",
                    value=f"**السبب:** {reason}\n**المشرف:** {mod_name}\n**التاريخ:** {time_str}",
                    inline=False
                )
            
            if len(warnings_list) > 10:
                embed.set_footer(text=f"عرض 10 من {len(warnings_list)} تحذيرات")
            
            await ctx.send(embed=embed)
            
        except Exception as e:
            await ctx.send(f"❌ **حدث خطأ:** {e}")

    @commands.command(name="حذف_تحذير", aliases=["delwarn", "removewarn"])
    @commands.has_permissions(administrator=True)
    async def delete_warning(self, ctx, warning_id: int):
        """حذف تحذير معين"""
        import aiosqlite
        
        try:
            async with aiosqlite.connect(self.bot.db_path) as db:
                async with db.execute(
                    "SELECT user_id FROM warnings WHERE id = ? AND guild_id = ?",
                    (warning_id, ctx.guild.id)
                ) as cursor:
                    row = await cursor.fetchone()
                
                if not row:
                    await ctx.send(f"❌ **لم يتم العثور على تحذير برقم {warning_id}.**")
                    return
                
                await db.execute(
                    "UPDATE warnings SET active = 0 WHERE id = ? AND guild_id = ?",
                    (warning_id, ctx.guild.id)
                )
                await db.commit()
            
            await ctx.send(f"✅ **تم حذف التحذير #{warning_id} بنجاح.**")
            
        except Exception as e:
            await ctx.send(f"❌ **حدث خطأ:** {e}")

    @commands.command(name="مسح_تحذيرات", aliases=["clearwarns", "resetwarns"])
    @commands.has_permissions(administrator=True)
    async def clear_warnings(self, ctx, member: discord.Member):
        """مسح جميع تحذيرات عضو"""
        import aiosqlite
        
        try:
            async with aiosqlite.connect(self.bot.db_path) as db:
                async with db.execute(
                    "SELECT COUNT(*) FROM warnings WHERE guild_id = ? AND user_id = ? AND active = 1",
                    (ctx.guild.id, member.id)
                ) as cursor:
                    row = await cursor.fetchone()
                    count = row[0] if row else 0
                
                if count == 0:
                    await ctx.send(f"ℹ️ **{member.mention} ليس لديه تحذيرات نشطة.**")
                    return
                
                await db.execute(
                    "UPDATE warnings SET active = 0 WHERE guild_id = ? AND user_id = ?",
                    (ctx.guild.id, member.id)
                )
                await db.commit()
            
            await ctx.send(f"✅ **تم مسح {count} تحذير من {member.mention}.**")
            
        except Exception as e:
            await ctx.send(f"❌ **حدث خطأ:** {e}")

    @commands.command(name="تغيير_اسم", aliases=["nick", "nickname", "setnick", "اسم"])
    @commands.has_permissions(manage_nicknames=True)
    async def set_nickname(self, ctx, member: discord.Member, *, name: str = None):
        """تغيير اسم عضو في السيرفر (اتركه فارغاً لإعادة الاسم الأصلي)"""
        if not await self.check_hierarchy(ctx, member):
            return
            
        try:
            await member.edit(nick=name)
            if name:
                await ctx.send(f"✅ **تم تغيير اسم {member.mention} إلى `{name}`**")
            else:
                await ctx.send(f"✅ **تم إعادة الاسم الأصلي للعضو {member.mention}**")
        except discord.Forbidden:
            await ctx.send("❌ **ليس لدي صلاحية لتغيير اسم هذا العضو.**")
        except Exception as e:
            await ctx.send(f"❌ **حدث خطأ:** {e}")

async def setup(bot):
    await bot.add_cog(Moderation(bot))
