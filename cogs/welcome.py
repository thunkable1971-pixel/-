import discord
from discord.ext import commands
import aiosqlite
from datetime import datetime

class Welcome(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @commands.Cog.listener()
    async def on_member_join(self, member):
        """Send welcome message when a member joins"""
        try:
            # Get welcome settings from database
            async with aiosqlite.connect(self.bot.db_path) as db:
                async with db.execute(
                    "SELECT welcome_channel_id, welcome_message FROM welcome_settings WHERE guild_id = ?",
                    (member.guild.id,)
                ) as cursor:
                    settings = await cursor.fetchone()
            
            if not settings or not settings[0]:
                return  # No welcome channel set
            
            welcome_channel_id, custom_message = settings
            channel = member.guild.get_channel(welcome_channel_id)
            
            if not channel:
                return  # Channel not found
            
            # Get member count
            member_count = member.guild.member_count
            
            # Create welcome embed
            embed = discord.Embed(
                title="🎉 مرحباً بك في السيرفر!",
                description=custom_message.format(
                    mention=member.mention,
                    name=member.name,
                    id=member.id,
                    count=member_count
                ) if custom_message else f"مرحباً {member.mention}! 🎉",
                color=discord.Color.green(),
                timestamp=datetime.now()
            )
            
            # Set member avatar as thumbnail
            embed.set_thumbnail(url=member.display_avatar.url)
            
            # Add member information fields
            embed.add_field(
                name="👤 الاسم",
                value=f"`{member.name}`",
                inline=True
            )
            
            embed.add_field(
                name="🆔 المعرف",
                value=f"`{member.id}`",
                inline=True
            )
            
            embed.add_field(
                name="📊 رقم العضو",
                value=f"`#{member_count}`",
                inline=True
            )
            
            embed.add_field(
                name="📅 تاريخ إنشاء الحساب",
                value=member.created_at.strftime("%Y-%m-%d"),
                inline=True
            )
            
            embed.add_field(
                name="🎯 انضم في",
                value=datetime.now().strftime("%Y-%m-%d %H:%M"),
                inline=True
            )
            
            embed.set_footer(
                text=f"{member.guild.name}",
                icon_url=member.guild.icon.url if member.guild.icon else None
            )
            
            # Send welcome message
            await channel.send(f"👋 {member.mention}", embed=embed)
            
        except Exception as e:
            print(f"[ERR] Welcome message failed: {e}")

    @commands.command(name="تعيين_قناة_الترحيب", aliases=["set_welcome", "welcome_channel"])
    @commands.has_permissions(administrator=True)
    async def set_welcome_channel(self, ctx, channel: discord.TextChannel = None):
        """تعيين قناة الترحيب بالأعضاء الجدد"""
        channel = channel or ctx.channel
        
        try:
            async with aiosqlite.connect(self.bot.db_path) as db:
                # Check if settings exist
                async with db.execute(
                    "SELECT guild_id FROM welcome_settings WHERE guild_id = ?",
                    (ctx.guild.id,)
                ) as cursor:
                    exists = await cursor.fetchone()
                
                if exists:
                    await db.execute(
                        "UPDATE welcome_settings SET welcome_channel_id = ? WHERE guild_id = ?",
                        (channel.id, ctx.guild.id)
                    )
                else:
                    await db.execute(
                        "INSERT INTO welcome_settings (guild_id, welcome_channel_id) VALUES (?, ?)",
                        (ctx.guild.id, channel.id)
                    )
                
                await db.commit()
            
            embed = discord.Embed(
                title="✅ تم تعيين قناة الترحيب",
                description=f"سيتم إرسال رسائل الترحيب في {channel.mention}",
                color=discord.Color.green()
            )
            await ctx.send(embed=embed)
            
        except Exception as e:
            await ctx.send(f"❌ **حدث خطأ:** {e}")

    @commands.command(name="رسالة_الترحيب", aliases=["welcome_message", "set_welcome_msg"])
    @commands.has_permissions(administrator=True)
    async def set_welcome_message(self, ctx, *, message: str):
        """تخصيص رسالة الترحيب
        
        المتغيرات المتاحة:
        {mention} - منشن العضو
        {name} - اسم العضو
        {id} - معرف العضو
        {count} - رقم العضو في السيرفر
        """
        try:
            async with aiosqlite.connect(self.bot.db_path) as db:
                # Check if settings exist
                async with db.execute(
                    "SELECT guild_id FROM welcome_settings WHERE guild_id = ?",
                    (ctx.guild.id,)
                ) as cursor:
                    exists = await cursor.fetchone()
                
                if exists:
                    await db.execute(
                        "UPDATE welcome_settings SET welcome_message = ? WHERE guild_id = ?",
                        (message, ctx.guild.id)
                    )
                else:
                    await db.execute(
                        "INSERT INTO welcome_settings (guild_id, welcome_message) VALUES (?, ?)",
                        (ctx.guild.id, message)
                    )
                
                await db.commit()
            
            embed = discord.Embed(
                title="✅ تم تعيين رسالة الترحيب",
                description=f"**الرسالة الجديدة:**\n{message}",
                color=discord.Color.green()
            )
            embed.add_field(
                name="💡 المتغيرات المتاحة",
                value="`{mention}` `{name}` `{id}` `{count}`",
                inline=False
            )
            await ctx.send(embed=embed)
            
        except Exception as e:
            await ctx.send(f"❌ **حدث خطأ:** {e}")

    @commands.command(name="اختبار_الترحيب", aliases=["test_welcome"])
    @commands.has_permissions(administrator=True)
    async def test_welcome(self, ctx):
        """اختبار رسالة الترحيب"""
        # Simulate member join event
        await self.on_member_join(ctx.author)
        await ctx.send("✅ **تم إرسال رسالة الترحيب التجريبية!**", delete_after=5)

    @commands.command(name="إيقاف_الترحيب", aliases=["disable_welcome"])
    @commands.has_permissions(administrator=True)
    async def disable_welcome(self, ctx):
        """إيقاف نظام الترحيب"""
        try:
            async with aiosqlite.connect(self.bot.db_path) as db:
                await db.execute(
                    "DELETE FROM welcome_settings WHERE guild_id = ?",
                    (ctx.guild.id,)
                )
                await db.commit()
            
            await ctx.send("✅ **تم إيقاف نظام الترحيب.**")
            
        except Exception as e:
            await ctx.send(f"❌ **حدث خطأ:** {e}")

async def setup(bot):
    await bot.add_cog(Welcome(bot))
