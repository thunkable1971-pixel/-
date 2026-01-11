import discord
from discord.ext import commands
import aiosqlite
import asyncio
from datetime import datetime, timedelta
from collections import defaultdict

class PremiumFeatures(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.premium_cache = {}  # Cache premium status

    async def is_premium(self, guild_id):
        """Check if guild has premium (with caching)"""
        if guild_id in self.premium_cache:
            cached_time, is_prem = self.premium_cache[guild_id]
            # Cache for 5 minutes
            if (datetime.now() - cached_time).seconds < 300:
                return is_prem
        
        # Check from database
        premium_cog = self.bot.get_cog('Premium')
        if premium_cog:
            is_prem = await premium_cog.check_premium(guild_id)
            self.premium_cache[guild_id] = (datetime.now(), is_prem)
            return is_prem
        return False

    async def get_premium_owner(self, guild_id):
        """Get the current owner of premium subscription"""
        async with aiosqlite.connect(self.bot.db_path) as db:
            async with db.execute(
                "SELECT owner_id FROM premium_subscriptions WHERE guild_id = ? AND status = 'active'",
                (guild_id,)
            ) as cursor:
                row = await cursor.fetchone()
                return row[0] if row else None

    async def is_premium_owner(self, ctx):
        """Check if user is the premium owner"""
        owner_id = await self.get_premium_owner(ctx.guild.id)
        return ctx.author.id == owner_id

    @commands.command(name="تغيير_صورة_البوت", aliases=["change_bot_avatar", "bot_avatar"])
    @commands.has_permissions(administrator=True)
    async def change_bot_avatar(self, ctx, image_url: str = None):
        """تغيير صورة البوت (Premium فقط)"""
        if not await self.is_premium(ctx.guild.id):
            await ctx.send("🔒 **هذه الميزة متاحة فقط للاشتراك Premium!**")
            return
        
        if not image_url and not ctx.message.attachments:
            await ctx.send("❌ **يرجى إرفاق صورة أو إرسال رابط الصورة.**")
            return
        
        try:
            import aiohttp
            
            # Get image URL
            if ctx.message.attachments:
                image_url = ctx.message.attachments[0].url
            
            # Download image
            async with aiohttp.ClientSession() as session:
                async with session.get(image_url) as resp:
                    if resp.status != 200:
                        await ctx.send("❌ **فشل في تحميل الصورة.**")
                        return
                    image_data = await resp.read()
            
            # Change bot avatar
            await self.bot.user.edit(avatar=image_data)
            
            # Save to database
            async with aiosqlite.connect(self.bot.db_path) as db:
                await db.execute(
                    "UPDATE premium_subscriptions SET custom_bot_avatar = ? WHERE guild_id = ?",
                    (image_url, ctx.guild.id)
                )
                await db.commit()
            
            await ctx.send("✅ **تم تغيير صورة البوت بنجاح!**")
            
        except discord.HTTPException as e:
            await ctx.send(f"❌ **خطأ من Discord:** {e}")
        except Exception as e:
            await ctx.send(f"❌ **حدث خطأ:** {e}")

    @commands.command(name="تغيير_اسم_البوت", aliases=["change_bot_name", "bot_name"])
    @commands.has_permissions(administrator=True)
    async def change_bot_name(self, ctx, *, new_name: str):
        """تغيير اسم البوت في هذا السيرفر فقط (Premium فقط)"""
        if not await self.is_premium(ctx.guild.id):
            await ctx.send("🔒 **هذه الميزة متاحة فقط للاشتراك Premium!**")
            return
        
        try:
            # Change bot's nickname in THIS server only
            await ctx.guild.me.edit(nick=new_name)
            
            # Save to database
            async with aiosqlite.connect(self.bot.db_path) as db:
                await db.execute(
                    "UPDATE premium_subscriptions SET custom_bot_name = ? WHERE guild_id = ?",
                    (new_name, ctx.guild.id)
                )
                await db.commit()
            
            embed = discord.Embed(
                title="✅ تم تغيير اسم البوت",
                description=f"**الاسم الجديد:** `{new_name}`\n\n⚠️ **ملاحظة:** الاسم تغير في هذا السيرفر فقط!",
                color=discord.Color.gold()
            )
            await ctx.send(embed=embed)
            
        except discord.Forbidden:
            await ctx.send("❌ **ليس لدي صلاحية لتغيير اسمي في هذا السيرفر.**")
        except Exception as e:
            await ctx.send(f"❌ **حدث خطأ:** {e}")

    @commands.command(name="إعادة_اسم_البوت", aliases=["reset_bot_name"])
    @commands.has_permissions(administrator=True)
    async def reset_bot_name(self, ctx):
        """إعادة اسم البوت للاسم الأصلي (Premium فقط)"""
        if not await self.is_premium(ctx.guild.id):
            await ctx.send("🔒 **هذه الميزة متاحة فقط للاشتراك Premium!**")
            return
        
        try:
            # Reset nickname to None (original bot name)
            await ctx.guild.me.edit(nick=None)
            
            # Update database
            async with aiosqlite.connect(self.bot.db_path) as db:
                await db.execute(
                    "UPDATE premium_subscriptions SET custom_bot_name = NULL WHERE guild_id = ?",
                    (ctx.guild.id,)
                )
                await db.commit()
            
            await ctx.send(f"✅ **تم إعادة اسم البوت إلى:** `{self.bot.user.name}`")
            
        except Exception as e:
            await ctx.send(f"❌ **حدث خطأ:** {e}")

    @commands.command(name="احصائيات_متقدمة", aliases=["advanced_stats", "member_analytics"])
    async def advanced_stats(self, ctx, member: discord.Member = None):
        """إحصائيات متقدمة للعضو (Premium فقط)"""
        if not await self.is_premium(ctx.guild.id):
            await ctx.send("🔒 **هذه الميزة متاحة فقط للاشتراك Premium!**")
            return
        
        member = member or ctx.author
        
        try:
            # Get leveling data
            async with aiosqlite.connect(self.bot.db_path) as db:
                async with db.execute(
                    "SELECT xp, level, coins FROM users WHERE id = ?",
                    (member.id,)
                ) as cursor:
                    user_data = await cursor.fetchone()
            
            xp = user_data[0] if user_data else 0
            level = user_data[1] if user_data else 1
            coins = user_data[2] if user_data else 0
            
            # Calculate activity score
            messages_sent = xp // 15  # Approximate
            
            # Calculate rank in server
            async with aiosqlite.connect(self.bot.db_path) as db:
                async with db.execute(
                    "SELECT COUNT(*) FROM users WHERE xp > ?",
                    (xp,)
                ) as cursor:
                    rank = (await cursor.fetchone())[0] + 1
            
            embed = discord.Embed(
                title=f"📊 إحصائيات متقدمة - {member.display_name}",
                color=discord.Color.gold()
            )
            embed.set_thumbnail(url=member.display_avatar.url)
            
            # Basic info
            embed.add_field(name="🆔 المعرف", value=f"`{member.id}`", inline=True)
            embed.add_field(name="📅 انضم في", value=member.joined_at.strftime("%Y-%m-%d"), inline=True)
            embed.add_field(name="🎂 الحساب منذ", value=member.created_at.strftime("%Y-%m-%d"), inline=True)
            
            # Activity stats
            embed.add_field(name="⭐ المستوى", value=f"`{level}`", inline=True)
            embed.add_field(name="✨ XP", value=f"`{xp:,}`", inline=True)
            embed.add_field(name="🏆 الترتيب", value=f"`#{rank}`", inline=True)
            
            # Engagement
            embed.add_field(name="💬 الرسائل (تقريبي)", value=f"`{messages_sent:,}`", inline=True)
            embed.add_field(name="💰 العملات", value=f"`{coins:,}`", inline=True)
            embed.add_field(name="🎭 الرتب", value=f"`{len(member.roles)-1}`", inline=True)
            
            # Time in server
            days_in_server = (datetime.now() - member.joined_at.replace(tzinfo=None)).days
            embed.add_field(name="⏱️ الأيام في السيرفر", value=f"`{days_in_server}`", inline=True)
            
            # Activity score (0-100)
            activity_score = min(100, (messages_sent // 10) + (level * 5))
            embed.add_field(name="📈 نقاط النشاط", value=f"`{activity_score}/100`", inline=True)
            
            # Top role
            top_role = member.top_role
            embed.add_field(name="👑 أعلى رتبة", value=top_role.mention, inline=True)
            
            embed.set_footer(text="💎 Premium Feature", icon_url=ctx.guild.icon.url if ctx.guild.icon else None)
            
            await ctx.send(embed=embed)
            
        except Exception as e:
            await ctx.send(f"❌ **حدث خطأ:** {e}")

    @commands.command(name="تغيير_البادئة", aliases=["change_prefix", "setprefix", "بادئة"])
    @commands.has_permissions(administrator=True)
    async def change_prefix(self, ctx, new_prefix: str):
        """تغيير بادئة البوت في هذا السيرفر (Premium فقط)"""
        if not await self.is_premium(ctx.guild.id):
            await ctx.send("🔒 **هذه الميزة متاحة فقط للاشتراك Premium!**")
            return
        
        if len(new_prefix) > 5:
            await ctx.send("❌ **البادئة يجب أن تكون 5 أحرف أو أقل!**")
            return
        
        try:
            async with aiosqlite.connect(self.bot.db_path) as db:
                async with db.execute(
                    "SELECT prefix FROM settings WHERE guild_id = ?",
                    (ctx.guild.id,)
                ) as cursor:
                    exists = await cursor.fetchone()
                
                if exists:
                    await db.execute(
                        "UPDATE settings SET prefix = ? WHERE guild_id = ?",
                        (new_prefix, ctx.guild.id)
                    )
                else:
                    await db.execute(
                        "INSERT INTO settings (guild_id, prefix) VALUES (?, ?)",
                        (ctx.guild.id, new_prefix)
                    )
                
                await db.commit()
            
            self.bot.prefix_cache[ctx.guild.id] = new_prefix
            
            embed = discord.Embed(
                title="✅ تم تغيير البادئة",
                description=f"**البادئة الجديدة:** `{new_prefix}`\n\n**مثال:** `{new_prefix}مساعدة`",
                color=discord.Color.gold()
            )
            embed.set_footer(text="💎 Premium Feature")
            
            await ctx.send(embed=embed)
            
        except Exception as e:
            await ctx.send(f"❌ **حدث خطأ:** {e}")

    @commands.command(name="نقل_ملكية_البريميوم", aliases=["transfer_premium", "نقل_البريميوم", "transfer_ownership"])
    async def transfer_premium_ownership(self, ctx, new_owner: discord.Member):
        """نقل ملكية البوت المدفوع لعضو آخر (المالك الحالي فقط)"""
        # Check if guild has premium
        if not await self.is_premium(ctx.guild.id):
            await ctx.send("🔒 **هذا السيرفر لا يملك اشتراك Premium!**")
            return
        
        # Check if user is current owner
        if not await self.is_premium_owner(ctx):
            owner_id = await self.get_premium_owner(ctx.guild.id)
            owner_mention = f"<@{owner_id}>" if owner_id else "غير معروف"
            await ctx.send(f"❌ **فقط المالك الحالي للبريميوم يمكنه نقل الملكية!**\n**المالك الحالي:** {owner_mention}")
            return
        
        # Verify new owner is not a bot
        if new_owner.bot:
            await ctx.send("❌ **لا يمكن نقل الملكية لبوت!**")
            return
        
        # Verify new owner is not the same as current owner
        if new_owner.id == ctx.author.id:
            await ctx.send("❌ **أنت المالك الحالي بالفعل!**")
            return
        
        # Confirm transfer
        confirm_embed = discord.Embed(
            title="⚠️ تأكيد نقل الملكية",
            description=f"**هل أنت متأكد من نقل ملكية البريميوم إلى {new_owner.mention}؟**\n\n"
                       f"⚠️ **تحذير:** بعد النقل، لن تتمكن من:\n"
                       f"• تغيير إعدادات البوت المدفوعة\n"
                       f"• الوصول إلى لوحة التحكم المدفوعة\n"
                       f"• نقل الملكية مرة أخرى\n\n"
                       f"**فقط المالك الجديد سيتمكن من ذلك!**\n\n"
                       f"**اكتب `نعم` للتأكيد أو `لا` للإلغاء**",
            color=discord.Color.orange()
        )
        await ctx.send(embed=confirm_embed)
        
        # Wait for confirmation
        def check(m):
            return m.author == ctx.author and m.channel == ctx.channel and m.content.lower() in ['نعم', 'yes', 'لا', 'no']
        
        try:
            msg = await self.bot.wait_for('message', check=check, timeout=30.0)
            
            if msg.content.lower() in ['لا', 'no']:
                await ctx.send("❌ **تم إلغاء نقل الملكية.**")
                return
            
            # Transfer ownership
            async with aiosqlite.connect(self.bot.db_path) as db:
                await db.execute(
                    "UPDATE premium_subscriptions SET owner_id = ? WHERE guild_id = ?",
                    (new_owner.id, ctx.guild.id)
                )
                await db.commit()
            
            # Success message
            success_embed = discord.Embed(
                title="✅ تم نقل الملكية بنجاح!",
                description=f"**المالك الجديد:** {new_owner.mention}\n\n"
                           f"🎉 {new_owner.mention} الآن يمكنه:\n"
                           f"• تغيير إعدادات البوت المدفوعة\n"
                           f"• الوصول إلى لوحة التحكم المدفوعة\n"
                           f"• نقل الملكية لشخص آخر\n\n"
                           f"**المالك السابق:** {ctx.author.mention}",
                color=discord.Color.green()
            )
            success_embed.set_footer(text="💎 Premium Feature")
            
            await ctx.send(embed=success_embed)
            
            # Notify new owner
            try:
                notify_embed = discord.Embed(
                    title="🎉 أصبحت مالك البريميوم!",
                    description=f"**{ctx.author.mention} قام بنقل ملكية البريميوم إليك في سيرفر `{ctx.guild.name}`!**\n\n"
                               f"الآن يمكنك:\n"
                               f"• استخدام جميع أوامر البريميوم\n"
                               f"• تغيير إعدادات البوت\n"
                               f"• الوصول إلى لوحة التحكم المدفوعة\n"
                               f"• نقل الملكية لشخص آخر إذا أردت",
                    color=discord.Color.gold()
                )
                notify_embed.set_footer(text="💎 Premium Feature")
                await new_owner.send(embed=notify_embed)
            except:
                pass  # If DM fails, that's okay
                
        except asyncio.TimeoutError:
            await ctx.send("❌ **انتهى الوقت! تم إلغاء نقل الملكية.**")
            return
        except Exception as e:
            await ctx.send(f"❌ **حدث خطأ:** {e}")

    @commands.command(name="إعادة_البادئة", aliases=["reset_prefix"])
    @commands.has_permissions(administrator=True)
    async def reset_prefix(self, ctx):
        """إعادة البادئة إلى الافتراضية ! (Premium فقط)"""
        if not await self.is_premium(ctx.guild.id):
            await ctx.send("🔒 **هذه الميزة متاحة فقط للاشتراك Premium!**")
            return
        
        try:
            async with aiosqlite.connect(self.bot.db_path) as db:
                await db.execute(
                    "UPDATE settings SET prefix = '!' WHERE guild_id = ?",
                    (ctx.guild.id,)
                )
                await db.commit()
            
            self.bot.prefix_cache[ctx.guild.id] = "!"
            
            await ctx.send("✅ **تم إعادة البادئة إلى:** `!`")
            
        except Exception as e:
            await ctx.send(f"❌ **حدث خطأ:** {e}")

async def setup(bot):
    await bot.add_cog(PremiumFeatures(bot))
