import discord
from discord.ext import commands
import aiosqlite
import re

class AutoMod(commands.Cog):
    """نظام الحماية التلقائية - فلترة الكلمات والروابط"""
    
    def __init__(self, bot):
        self.bot = bot
        self.db_path = bot.db_path
        
    async def get_automod_settings(self, guild_id):
        """جلب إعدادات الحماية للسيرفر"""
        async with aiosqlite.connect(self.db_path) as db:
            async with db.execute(
                "SELECT anti_links FROM automod_settings WHERE guild_id = ?", 
                (guild_id,)
            ) as cursor:
                row = await cursor.fetchone()
                if row:
                    return {'anti_links': bool(row[0])}
                return {'anti_links': False}
    
    async def get_blacklisted_words(self, guild_id):
        """جلب قائمة الكلمات الممنوعة"""
        async with aiosqlite.connect(self.db_path) as db:
            async with db.execute(
                "SELECT word FROM blacklisted_words WHERE guild_id = ?",
                (guild_id,)
            ) as cursor:
                words = await cursor.fetchall()
                return [word[0].lower() for word in words]
    
    @commands.Cog.listener()
    async def on_message(self, message):
        """فحص الرسائل تلقائياً"""
        # تجاهل رسائل البوتات والرسائل الخاصة
        if message.author.bot or not message.guild:
            return
            
        # تجاهل المسؤولين والمشرفين
        if message.author.guild_permissions.administrator:
            return

        # Exclusivity Check
        if not await self.bot.is_guild_allowed(message.guild):
            return
            
        content_lower = message.content.lower()
        
        # 1. فحص الكلمات الممنوعة
        blacklist = await self.get_blacklisted_words(message.guild.id)
        for word in blacklist:
            if word in content_lower:
                try:
                    await message.delete()
                    warning = await message.channel.send(
                        f"⚠️ {message.author.mention} **تم حذف رسالتك لاحتوائها على كلمة ممنوعة!**"
                    )
                    await warning.delete(delay=5)
                    return
                except:
                    pass
        
        # 2. فحص الروابط
        settings = await self.get_automod_settings(message.guild.id)
        if settings['anti_links']:
            # البحث عن روابط (http, https, discord.gg, etc.)
            link_pattern = r'(https?://|www\.|discord\.gg/|discord\.com/invite/)'
            if re.search(link_pattern, content_lower):
                try:
                    await message.delete()
                    warning = await message.channel.send(
                        f"🔗 {message.author.mention} **الروابط ممنوعة في هذا السيرفر!**"
                    )
                    await warning.delete(delay=5)
                    return
                except:
                    pass

    # --- أوامر إدارة الكلمات الممنوعة ---
    
    @commands.command(name="إضافة_كلمة_ممنوعة", aliases=["add_blacklist", "منع_كلمة"])
    @commands.has_permissions(administrator=True)
    async def add_blacklist(self, ctx, *, word: str):
        """إضافة كلمة للقائمة السوداء"""
        word = word.lower().strip()
        
        async with aiosqlite.connect(self.db_path) as db:
            try:
                await db.execute(
                    "INSERT INTO blacklisted_words (guild_id, word) VALUES (?, ?)",
                    (ctx.guild.id, word)
                )
                await db.commit()
                
                embed = discord.Embed(
                    title="✅ تمت الإضافة",
                    description=f"تم إضافة الكلمة `{word}` للقائمة السوداء",
                    color=discord.Color.green()
                )
                await ctx.send(embed=embed)
            except:
                await ctx.send("⚠️ هذه الكلمة موجودة بالفعل في القائمة!")
    
    @commands.command(name="حذف_كلمة_ممنوعة", aliases=["remove_blacklist", "إلغاء_منع"])
    @commands.has_permissions(administrator=True)
    async def remove_blacklist(self, ctx, *, word: str):
        """حذف كلمة من القائمة السوداء"""
        word = word.lower().strip()
        
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute(
                "DELETE FROM blacklisted_words WHERE guild_id = ? AND word = ?",
                (ctx.guild.id, word)
            )
            await db.commit()
            
            embed = discord.Embed(
                title="✅ تم الحذف",
                description=f"تم حذف الكلمة `{word}` من القائمة السوداء",
                color=discord.Color.green()
            )
            await ctx.send(embed=embed)
    
    @commands.command(name="قائمة_الكلمات_الممنوعة", aliases=["blacklist", "الكلمات_الممنوعة"])
    @commands.has_permissions(administrator=True)
    async def list_blacklist(self, ctx):
        """عرض قائمة الكلمات الممنوعة"""
        words = await self.get_blacklisted_words(ctx.guild.id)
        
        if not words:
            await ctx.send("📭 **لا توجد كلمات ممنوعة حالياً.**")
            return
        
        embed = discord.Embed(
            title="📋 قائمة الكلمات الممنوعة",
            description="\n".join([f"• `{word}`" for word in words]),
            color=discord.Color.red()
        )
        embed.set_footer(text=f"المجموع: {len(words)} كلمة")
        await ctx.send(embed=embed)
    
    # --- أوامر حماية الروابط ---
    
    @commands.command(name="تفعيل_حماية_الروابط", aliases=["enable_antilink", "منع_الروابط"])
    @commands.has_permissions(administrator=True)
    async def enable_antilink(self, ctx):
        """تفعيل حماية الروابط"""
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute(
                "INSERT OR REPLACE INTO automod_settings (guild_id, anti_links) VALUES (?, ?)",
                (ctx.guild.id, 1)
            )
            await db.commit()
        
        embed = discord.Embed(
            title="🔗 تم تفعيل حماية الروابط",
            description="سيتم حذف أي رسالة تحتوي على روابط تلقائياً",
            color=discord.Color.green()
        )
        await ctx.send(embed=embed)
    
    @commands.command(name="إيقاف_حماية_الروابط", aliases=["disable_antilink", "إلغاء_منع_الروابط"])
    @commands.has_permissions(administrator=True)
    async def disable_antilink(self, ctx):
        """إيقاف حماية الروابط"""
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute(
                "INSERT OR REPLACE INTO automod_settings (guild_id, anti_links) VALUES (?, ?)",
                (ctx.guild.id, 0)
            )
            await db.commit()
        
        embed = discord.Embed(
            title="🔓 تم إيقاف حماية الروابط",
            description="يمكن الآن إرسال الروابط بحرية",
            color=discord.Color.orange()
        )
        await ctx.send(embed=embed)
    
    @commands.command(name="حالة_الحماية", aliases=["automod_status", "حالة_الحماية_التلقائية"])
    @commands.has_permissions(administrator=True)
    async def automod_status(self, ctx):
        """عرض حالة نظام الحماية"""
        settings = await self.get_automod_settings(ctx.guild.id)
        words = await self.get_blacklisted_words(ctx.guild.id)
        
        embed = discord.Embed(
            title="🛡️ حالة نظام الحماية التلقائية",
            color=discord.Color.blue()
        )
        
        # حالة حماية الروابط
        link_status = "🟢 مفعل" if settings['anti_links'] else "🔴 معطل"
        embed.add_field(name="حماية الروابط", value=link_status, inline=True)
        
        # عدد الكلمات الممنوعة
        embed.add_field(name="الكلمات الممنوعة", value=f"{len(words)} كلمة", inline=True)
        
        await ctx.send(embed=embed)

async def setup(bot):
    await bot.add_cog(AutoMod(bot))
