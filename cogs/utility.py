import discord
from discord.ext import commands
import time
import json
import os

class Utility(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @commands.command(name="بنج", aliases=["ping"])
    async def ping(self, ctx):
        start = time.perf_counter()
        msg = await ctx.send("جاري القياس...")
        end = time.perf_counter()
        duration = (end - start) * 1000
        import os
        pid = os.getpid()
        await msg.edit(content=f"🏓 **بونج!** [PID: {pid}] | التأخير: {round(self.bot.latency * 1000)}ms | الاستجابة: {round(duration)}ms")

    @commands.command(name="معلومات", aliases=["userinfo", "user", "id"])
    async def userinfo(self, ctx, member: discord.Member = None):
        """عرض معلومات شاملة عن عضو"""
        member = member or ctx.author
        
        # timestamps
        created_ts = int(member.created_at.timestamp())
        joined_ts = int(member.joined_at.timestamp()) if member.joined_at else None
        
        embed = discord.Embed(
            title=f"بطاقة تعريف: {member.display_name}", 
            color=member.color or discord.Color.default()
        )
        embed.set_thumbnail(url=member.display_avatar.url)
        # Check for banner if available (requires fetching usually, but let's stick to simple props first or try fetch)
        # member.banner might not be populated without fetching user, let's keep it simple or try generic access
        
        # Basic Info
        embed.add_field(name="👤 العضو", value=f"{member.mention}\n`{member.name}`", inline=True)
        embed.add_field(name="🆔 الآيدي", value=f"`{member.id}`", inline=True)
        
        # Dates
        embed.add_field(
            name="📅 تاريخ إنشاء الحساب", 
            value=f"<t:{created_ts}:F>\n(<t:{created_ts}:R>)", 
            inline=False
        )
        if joined_ts:
            embed.add_field(
                name="📥 تاريخ الانضمام للسيرفر", 
                value=f"<t:{joined_ts}:F>\n(<t:{joined_ts}:R>)", 
                inline=False
            )
            
        # Roles
        roles = [r for r in member.roles if r.name != "@everyone"]
        roles.reverse() # High to low
        
        role_count = len(roles)
        top_role = member.top_role.mention if roles else "لا يوجد"
        
        embed.add_field(name="🔰 أعلى رتبة", value=top_role, inline=True)
        embed.add_field(name="📊 عدد الرتب", value=f"{role_count} رتبة", inline=True)
        
        # List roles if not too many
        if roles:
            roles_str = " ".join([r.mention for r in roles[:15]]) # Limit to 15
            if len(roles) > 15:
                roles_str += f"\n...و {len(roles)-15} رتبة أخرى"
            embed.add_field(name="📜 قائمة الرتب", value=roles_str, inline=False)
            
        # Footer
        embed.set_footer(text=f"طلب بواسطة: {ctx.author.name}", icon_url=ctx.author.display_avatar.url)
        
        await ctx.send(embed=embed)

    @commands.command(name="سيرفر", aliases=["serverinfo", "server"])
    async def serverinfo(self, ctx):
        """عرض معلومات شاملة عن السيرفر"""
        guild = ctx.guild
        
        # timestamps
        created_ts = int(guild.created_at.timestamp())
        
        # stats
        online_members = len([m for m in guild.members if m.status != discord.Status.offline])
        voice_members = sum(len(vc.members) for vc in guild.voice_channels)
        text_channels = len(guild.text_channels)
        voice_channels = len(guild.voice_channels)
        
        embed = discord.Embed(
            title=f"معلومات السيرفر: {guild.name}", 
            color=discord.Color.gold()
        )
        if guild.icon:
            embed.set_thumbnail(url=guild.icon.url)
        if guild.banner:
            embed.set_image(url=guild.banner.url)
            
        # Owner & ID
        embed.add_field(name="👑 المالك", value=f"{guild.owner.mention}", inline=True)
        embed.add_field(name="🆔 الآيدي", value=f"`{guild.id}`", inline=True)
        
        # Date
        embed.add_field(
            name="📅 تاريخ الإنشاء", 
            value=f"<t:{created_ts}:F>\n(<t:{created_ts}:R>)", 
            inline=False
        )
        
        # Members Stats
        embed.add_field(
            name="👥 الأعضاء", 
            value=f"الكل: **{guild.member_count}**\nمتصل: **{online_members}** 🟢\nفي صوتي: **{voice_members}** 🔊", 
            inline=True
        )
        
        # Channels & Roles
        embed.add_field(
            name="📊 الإحصائيات", 
            value=f"الرتب: **{len(guild.roles)}** 🔰\nكتابية: **{text_channels}** 💬\nصوتية: **{voice_channels}** 🔊", 
            inline=True
        )
        
        # Features (Boosts)
        embed.add_field(
            name="💎 البوستات", 
            value=f"المستوى: **{guild.premium_tier}**\nعدد البوستات: **{guild.premium_subscription_count}**", 
            inline=False
        )

        embed.set_footer(text=f"طلب بواسطة: {ctx.author.name}", icon_url=ctx.author.display_avatar.url)
        await ctx.send(embed=embed)

    @commands.command(name="حالة", aliases=["status", "botstatus"])
    async def status(self, ctx):
        """عرض حالة البوت والمشاكل الحالية"""
        import platform
        import sys
        import sqlite3
        
        embed = discord.Embed(title="📊 حالة البوت العامة", color=discord.Color.blue())
        
        # 1. System Info
        embed.add_field(name="نظام التشغيل", value=f"{platform.system()} {platform.release()}")
        embed.add_field(name="Python", value=platform.python_version())
        embed.add_field(name="Discord.py", value=discord.__version__)
        
        # 2. Ping
        ping = round(self.bot.latency * 1000)
        embed.add_field(name="سرعة الاستجابة", value=f"{ping}ms")
        
        # 3. Database Check
        try:
            conn = sqlite3.connect("database.db")
            c = conn.cursor()
            c.execute("SELECT 1")
            conn.close()
            db_status = "✅ متصل"
        except Exception as e:
            db_status = f"❌ خطأ: {str(e)}"
        embed.add_field(name="قاعدة البيانات", value=db_status)
        
        # 4. Dashboard Status
        dash_cog = self.bot.get_cog("Dashboard")
        dash_status = "✅ يعمل" if dash_cog else "❌ غير محمل"
        embed.add_field(name="لوحة التحكم", value=dash_status)
        
        # 5. Extension Errors
        if hasattr(self.bot, 'loading_errors') and self.bot.loading_errors:
            error_text = ""
            for ext, err in self.bot.loading_errors.items():
                error_text += f"**{ext}:** `{err}`\n"
            embed.add_field(name="⚠️ مشاكل التحميل", value=error_text, inline=False)
        else:
            embed.add_field(name="✅ ملفات النظام", value="جميع الملفات تعمل بنجاح", inline=False)
            
        embed.set_footer(text=f"طلب بواسطة: {ctx.author.name}", icon_url=ctx.author.display_avatar.url)
        await ctx.send(embed=embed)

    @commands.command(name="الادارة", aliases=["admins", "staff", "الإدارة"])
    async def show_admins(self, ctx):
        """عرض قائمة الإدارة"""
        import sqlite3
        
        try:
            conn = sqlite3.connect(self.bot.db_path)
            c = conn.cursor()
            c.execute("SELECT role_id FROM admin_roles WHERE guild_id = ?", (ctx.guild.id,))
            rows = c.fetchall()
            conn.close()
            
            if not rows:
                await ctx.send("❌ **لم يتم تعيين رتب إدارة بعد.**\nاستخدم `!إضافة_إدارة @رتبة` لإضافة رتبة.")
                return

            admin_roles = []
            for row in rows:
                role = ctx.guild.get_role(row[0])
                if role:
                    admin_roles.append(role)
            
            # Sort by hierarchy (descending)
            admin_roles.sort(key=lambda r: r.position, reverse=True)
            
            if not admin_roles:
                await ctx.send("⚠️ **توجد رتب مسجلة لكن لم يتم العثور عليها في السيرفر (قد تكون حذفت).**")
                return

            embed = discord.Embed(title=f"👑 طاقم الإدارة - {ctx.guild.name}", color=discord.Color.gold())
            if ctx.guild.icon:
                embed.set_thumbnail(url=ctx.guild.icon.url)
            
            for role in admin_roles:
                members = role.members
                # Filter out bots? Maybe keep them if they have the role. 
                # Let's list everyone.
                
                if not members:
                    value = "لا يوجد أعضاء"
                else:
                    # Sort members by hierarchy or join date? Join date is good.
                    members.sort(key=lambda m: m.joined_at or discord.utils.utcnow())
                    value = "\n".join([f"• {m.mention}" for m in members])
                
                embed.add_field(name=f"🛡️ {role.name}", value=value, inline=False)
            
            embed.set_footer(text=f"طلب بواسطة: {ctx.author.name}", icon_url=ctx.author.display_avatar.url)
            await ctx.send(embed=embed)
            
        except Exception as e:
            await ctx.send(f"❌ **حدث خطأ:** {e}")

    @commands.command(name="صورة", aliases=["avatar", "صورة_بروفايل", "افاتار"])
    async def avatar(self, ctx, member: discord.Member = None):
        """عرض صورة البروفايل للمستخدم"""
        member = member or ctx.author
        
        embed = discord.Embed(
            title=f"🖼️ صورة البروفايل - {member.display_name}",
            color=member.color
        )
        
        avatar_url = member.display_avatar.url
        embed.set_image(url=avatar_url)
        embed.add_field(name="🔗 رابط الصورة", value=f"[اضغط هنا]({avatar_url})", inline=False)
        
        await ctx.send(embed=embed)

    @commands.command(name="ايقونة", aliases=["servericon", "icon", "ايقونة_السيرفر"])
    async def server_icon(self, ctx):
        """عرض أيقونة السيرفر"""
        guild = ctx.guild
        
        if not guild.icon:
            await ctx.send("❌ **هذا السيرفر ليس لديه أيقونة.**")
            return
        
        embed = discord.Embed(
            title=f"🖼️ أيقونة السيرفر - {guild.name}",
            color=discord.Color.blue()
        )
        
        icon_url = guild.icon.url
        embed.set_image(url=icon_url)
        embed.add_field(name="🔗 رابط الأيقونة", value=f"[اضغط هنا]({icon_url})", inline=False)
        
        await ctx.send(embed=embed)

    @commands.command(name="صورة_عشوائية", aliases=["randomimage", "random_pic", "صورة_رندم"])
    async def random_image(self, ctx, category: str = "cat"):
        """عرض صورة عشوائية (cat, dog, fox, panda)"""
        import aiohttp
        
        apis = {
            "cat": "https://api.thecatapi.com/v1/images/search",
            "dog": "https://dog.ceo/api/breeds/image/random",
            "fox": "https://randomfox.ca/floof/",
            "panda": "https://some-random-api.com/animal/panda"
        }
        
        category = category.lower()
        if category not in apis:
            await ctx.send(f"❌ **الفئة غير موجودة!** استخدم: `cat`, `dog`, `fox`, `panda`")
            return
        
        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(apis[category]) as resp:
                    if resp.status == 200:
                        data = await resp.json()
                        
                        if category == "cat":
                            image_url = data[0]["url"]
                        elif category == "dog":
                            image_url = data["message"]
                        elif category == "fox":
                            image_url = data["image"]
                        elif category == "panda":
                            image_url = data["image"]
                        
                        embed = discord.Embed(
                            title=f"🎲 صورة عشوائية - {category.upper()}",
                            color=discord.Color.random()
                        )
                        embed.set_image(url=image_url)
                        embed.set_footer(text=f"طلب بواسطة {ctx.author.display_name}")
                        
                        await ctx.send(embed=embed)
                    else:
                        await ctx.send("❌ **فشل في جلب الصورة. حاول مرة أخرى.**")
        except Exception as e:
            await ctx.send(f"❌ **حدث خطأ:** {e}")



async def setup(bot):
    await bot.add_cog(Utility(bot))
