import discord
from discord.ext import commands
import aiosqlite
import os
from datetime import datetime, timedelta

class Premium(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    async def check_premium(self, guild_id):
        """Check if a guild has active premium subscription"""
        try:
            async with aiosqlite.connect(self.bot.db_path) as db:
                async with db.execute(
                    "SELECT status, end_date FROM premium_subscriptions WHERE guild_id = ?",
                    (guild_id,)
                ) as cursor:
                    row = await cursor.fetchone()
                    if not row:
                        return False
                    
                    status, end_date = row
                    if status != 'active':
                        return False
                    
                    # Check if subscription expired
                    if end_date:
                        end = datetime.fromisoformat(end_date)
                        if datetime.now() > end:
                            # Expire the subscription
                            await db.execute(
                                "UPDATE premium_subscriptions SET status = 'expired' WHERE guild_id = ?",
                                (guild_id,)
                            )
                            await db.commit()
                            return False
                    
                    return True
        except Exception as e:
            print(f"[ERR] Premium check failed: {e}")
            return False

    @commands.command(name="premium_add", aliases=["add_premium", "اضافة_بريميوم"])
    @commands.is_owner()
    async def add_premium(self, ctx, guild_id: int, duration_days: int = 30):
        """إضافة اشتراك premium لسيرفر (المالك فقط)"""
        try:
            start_date = datetime.now()
            end_date = start_date + timedelta(days=duration_days)
            
            # Get guild owner
            guild = self.bot.get_guild(guild_id)
            owner_id = guild.owner_id if guild else None
            
            async with aiosqlite.connect(self.bot.db_path) as db:
                await db.execute("""
                    INSERT INTO premium_subscriptions 
                    (guild_id, subscription_type, start_date, end_date, status, added_by, owner_id)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(guild_id) DO UPDATE SET
                        subscription_type = excluded.subscription_type,
                        start_date = excluded.start_date,
                        end_date = excluded.end_date,
                        status = excluded.status,
                        added_by = excluded.added_by,
                        owner_id = excluded.owner_id
                """, (
                    guild_id,
                    'manual',
                    start_date.isoformat(),
                    end_date.isoformat(),
                    'active',
                    ctx.author.id,
                    owner_id
                ))
                await db.commit()
            
            guild = self.bot.get_guild(guild_id)
            guild_name = guild.name if guild else f"Guild {guild_id}"
            owner = guild.owner if guild else None
            
            # Generate invite link for premium bot
            premium_client_id = os.getenv("PREMIUM_CLIENT_ID")
            invite_link = f"https://discord.com/api/oauth2/authorize?client_id={premium_client_id}&permissions=8&scope=bot%20applications.commands" if premium_client_id else None
            
            embed = discord.Embed(
                title="✅ تم إضافة Premium",
                description=f"**السيرفر:** {guild_name}\n**المدة:** {duration_days} يوم\n**ينتهي في:** {end_date.strftime('%Y-%m-%d')}",
                color=discord.Color.gold()
            )
            
            if invite_link:
                embed.add_field(name="🔗 رابط دعوة البوت المدفوع", value=f"[اضغط هنا للإضافة]({invite_link})", inline=False)
                
            await ctx.send(embed=embed)
            
            # Send DM to owner if possible
            if owner and invite_link:
                try:
                    dm_embed = discord.Embed(
                        title="🎉 مبروك! تم تفعيل Premium",
                        description=f"تم تفعيل اشتراك Premium لسيرفرك **{guild_name}** بنجاح!\n\n"
                                   f"**المدة:** {duration_days} يوم\n"
                                   f"**ينتهي في:** {end_date.strftime('%Y-%m-%d')}\n\n"
                                   f"🚀 **الخطوة التالية:** قم بإضافة البوت المدفوع لسيرفرك عبر الرابط أدناه:",
                        color=discord.Color.gold()
                    )
                    
                    view = discord.ui.View()
                    view.add_item(discord.ui.Button(label="إضافة البوت المدفوع", url=invite_link, style=discord.ButtonStyle.link, emoji="👑"))
                    
                    await owner.send(embed=dm_embed, view=view)
                except Exception as e:
                    print(f"[ERR] Failed to send DM to owner {owner.id}: {e}")
            
        except Exception as e:
            await ctx.send(f"❌ **حدث خطأ:** {e}")

    @commands.command(name="premium_remove", aliases=["remove_premium", "حذف_بريميوم"])
    @commands.is_owner()
    async def remove_premium(self, ctx, guild_id: int):
        """إزالة اشتراك premium من سيرفر (المالك فقط)"""
        try:
            async with aiosqlite.connect(self.bot.db_path) as db:
                await db.execute(
                    "UPDATE premium_subscriptions SET status = 'cancelled' WHERE guild_id = ?",
                    (guild_id,)
                )
                await db.commit()
            
            guild = self.bot.get_guild(guild_id)
            guild_name = guild.name if guild else f"Guild {guild_id}"
            
            await ctx.send(f"✅ **تم إلغاء Premium من:** {guild_name}")
            
        except Exception as e:
            await ctx.send(f"❌ **حدث خطأ:** {e}")

    @commands.command(name="premium_list", aliases=["list_premium", "قائمة_بريميوم"])
    @commands.is_owner()
    async def list_premium(self, ctx):
        """عرض قائمة جميع الاشتراكات (المالك فقط)"""
        try:
            async with aiosqlite.connect(self.bot.db_path) as db:
                async with db.execute(
                    "SELECT guild_id, subscription_type, end_date, status FROM premium_subscriptions ORDER BY end_date DESC"
                ) as cursor:
                    rows = await cursor.fetchall()
            
            if not rows:
                await ctx.send("📋 **لا توجد اشتراكات premium حالياً.**")
                return
            
            embed = discord.Embed(
                title="💎 قائمة اشتراكات Premium",
                color=discord.Color.gold()
            )
            
            active_count = 0
            for guild_id, sub_type, end_date, status in rows:
                guild = self.bot.get_guild(guild_id)
                guild_name = guild.name if guild else f"Unknown ({guild_id})"
                
                status_emoji = "✅" if status == 'active' else "❌"
                end_str = end_date[:10] if end_date else "دائم"
                
                embed.add_field(
                    name=f"{status_emoji} {guild_name}",
                    value=f"النوع: {sub_type}\nينتهي: {end_str}\nالحالة: {status}",
                    inline=True
                )
                
                if status == 'active':
                    active_count += 1
            
            embed.set_footer(text=f"المجموع: {len(rows)} | النشط: {active_count}")
            await ctx.send(embed=embed)
            
        except Exception as e:
            await ctx.send(f"❌ **حدث خطأ:** {e}")

    @commands.command(name="premium_stats", aliases=["احصائيات_بريميوم"])
    @commands.is_owner()
    async def premium_stats(self, ctx):
        """إحصائيات الاشتراكات (المالك فقط)"""
        try:
            async with aiosqlite.connect(self.bot.db_path) as db:
                # Total subscriptions
                async with db.execute("SELECT COUNT(*) FROM premium_subscriptions") as cursor:
                    total = (await cursor.fetchone())[0]
                
                # Active subscriptions
                async with db.execute("SELECT COUNT(*) FROM premium_subscriptions WHERE status = 'active'") as cursor:
                    active = (await cursor.fetchone())[0]
                
                # Expired
                async with db.execute("SELECT COUNT(*) FROM premium_subscriptions WHERE status = 'expired'") as cursor:
                    expired = (await cursor.fetchone())[0]
            
            embed = discord.Embed(
                title="📊 إحصائيات Premium",
                color=discord.Color.gold()
            )
            embed.add_field(name="المجموع الكلي", value=f"```{total}```", inline=True)
            embed.add_field(name="النشط", value=f"```{active}```", inline=True)
            embed.add_field(name="المنتهي", value=f"```{expired}```", inline=True)
            
            await ctx.send(embed=embed)
            
        except Exception as e:
            await ctx.send(f"❌ **حدث خطأ:** {e}")

    @commands.command(name="premium_check", aliases=["check_premium", "فحص_بريميوم", "اشتراكي"])
    async def check_premium_cmd(self, ctx):
        """فحص حالة premium للسيرفر مع عرض الأيام المتبقية"""
        is_premium = await self.check_premium(ctx.guild.id)
        
        if is_premium:
            # Get detailed subscription info
            try:
                async with aiosqlite.connect(self.bot.db_path) as db:
                    async with db.execute(
                        "SELECT subscription_type, start_date, end_date, added_by FROM premium_subscriptions WHERE guild_id = ?",
                        (ctx.guild.id,)
                    ) as cursor:
                        row = await cursor.fetchone()
                
                if row:
                    sub_type, start_date, end_date, added_by = row
                    
                    # Calculate remaining days
                    if end_date:
                        end = datetime.fromisoformat(end_date)
                        now = datetime.now()
                        remaining = (end - now).days
                        
                        if remaining < 0:
                            remaining_text = "منتهي"
                            color = discord.Color.red()
                        elif remaining <= 7:
                            remaining_text = f"⚠️ {remaining} يوم متبقي"
                            color = discord.Color.orange()
                        else:
                            remaining_text = f"✅ {remaining} يوم متبقي"
                            color = discord.Color.gold()
                        
                        expiry_text = end.strftime("%Y-%m-%d")
                    else:
                        remaining_text = "∞ دائم"
                        expiry_text = "لا ينتهي"
                        color = discord.Color.gold()
                    
                    embed = discord.Embed(
                        title="💎 Premium Active",
                        description="هذا السيرفر لديه اشتراك Premium نشط!",
                        color=color
                    )
                    
                    embed.add_field(name="📦 نوع الاشتراك", value=f"`{sub_type}`", inline=True)
                    embed.add_field(name="⏰ المدة المتبقية", value=remaining_text, inline=True)
                    embed.add_field(name="📅 ينتهي في", value=expiry_text, inline=True)
                    
                    if start_date:
                        start = datetime.fromisoformat(start_date)
                        embed.add_field(name="🎯 بدأ في", value=start.strftime("%Y-%m-%d"), inline=True)
                    
                    embed.set_footer(text=f"السيرفر: {ctx.guild.name}", icon_url=ctx.guild.icon.url if ctx.guild.icon else None)
                    
                else:
                    embed = discord.Embed(
                        title="💎 Premium Active",
                        description="هذا السيرفر لديه اشتراك Premium نشط!",
                        color=discord.Color.gold()
                    )
            except Exception as e:
                embed = discord.Embed(
                    title="💎 Premium Active",
                    description=f"هذا السيرفر لديه اشتراك Premium نشط!\n\n❌ خطأ في جلب التفاصيل: {e}",
                    color=discord.Color.gold()
                )
        else:
            embed = discord.Embed(
                title="🔒 Free Version",
                description="هذا السيرفر يستخدم النسخة المجانية.\n\nللحصول على Premium، تواصل مع مالك البوت!",
                color=discord.Color.blue()
            )
            embed.add_field(
                name="✨ ميزات Premium",
                value="• تخصيص البوت\n• إحصائيات متقدمة\n• حماية من الهجمات\n• دعم مخصص",
                inline=False
            )
        
        await ctx.send(embed=embed)

    @commands.command(name="موقع_البريميوم", aliases=["premium_site", "موقع_برايم", "premium_link"])
    async def premium_site(self, ctx):
        """الحصول على رابط موقع البوت لإدارة البريميوم"""
        
        import socket
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.settimeout(0.1)
            try:
                s.connect(("8.8.8.8", 80))
                local_ip = s.getsockname()[0]
            except:
                local_ip = "127.0.0.1"
            finally:
                s.close()
        except:
            local_ip = "127.0.0.1"
        
        embed = discord.Embed(
            title="👑 FALCON BOT | موقع البريميوم",
            description="ادخل للموقع لإدارة اشتراك البريميوم الخاص بك",
            color=discord.Color.gold()
        )
        
        embed.add_field(
            name="🔗 رابط الموقع",
            value=f"http://{local_ip}:5000/premium",
            inline=False
        )
        
        embed.add_field(
            name="✨ ماذا يمكنك فعله؟",
            value=(
                "• عرض حالة البريميوم\n"
                "• معرفة الأيام المتبقية\n"
                "• رؤية جميع المميزات\n"
                "• إدارة الاشتراك"
            ),
            inline=False
        )
        
        embed.set_footer(text="💡 تأكد من الاتصال بنفس الشبكة")
        
        view = discord.ui.View()
        view.add_item(
            discord.ui.Button(
                label="فتح الموقع",
                url=f"http://{local_ip}:5000/premium",
                style=discord.ButtonStyle.link,
                emoji="👑"
            )
        )
        
        await ctx.send(embed=embed, view=view)

async def setup(bot):
    await bot.add_cog(Premium(bot))
