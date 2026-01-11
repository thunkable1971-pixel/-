import discord
from discord.ext import commands
import sqlite3
import aiosqlite
import asyncio

class TicketView(discord.ui.View):
    def __init__(self, bot):
        super().__init__(timeout=None)
        self.bot = bot
        self.db_path = "database.db"

    async def get_user_ticket(self, user_id):
        async with aiosqlite.connect(self.db_path) as db:
            async with db.execute("SELECT channel_id FROM tickets WHERE user_id = ?", (user_id,)) as cursor:
                result = await cursor.fetchone()
                return result[0] if result else None

    async def add_ticket(self, channel_id, user_id):
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("INSERT INTO tickets (channel_id, user_id) VALUES (?, ?)", (channel_id, user_id))
            await db.commit()

    @discord.ui.button(label="فتح تذكرة", style=discord.ButtonStyle.green, custom_id="create_ticket_btn", emoji="📩")
    async def create_ticket(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.defer(ephemeral=True)
        
        # Check DB for existing ticket
        old_channel_id = await self.get_user_ticket(interaction.user.id)
        if old_channel_id:
            channel = interaction.guild.get_channel(old_channel_id)
            if channel:
                await interaction.followup.send(f"⚠️ لديك تذكرة مفتوحة بالفعل: {channel.mention}", ephemeral=True)
                return
            else:
                # Clean up stale record
                async with aiosqlite.connect(self.db_path) as db:
                    await db.execute("DELETE FROM tickets WHERE channel_id = ?", (old_channel_id,))
                    await db.commit()

        guild = interaction.guild
        category = discord.utils.get(guild.categories, name="قائمة التذاكر")
        if not category:
            category = await guild.create_category("قائمة التذاكر")
            
        overwrites = {
            guild.default_role: discord.PermissionOverwrite(read_messages=False),
            interaction.user: discord.PermissionOverwrite(read_messages=True, send_messages=True),
            guild.me: discord.PermissionOverwrite(read_messages=True, send_messages=True)
        }
        
        channel = await guild.create_text_channel(
            name=f"تذكرة-{interaction.user.id}",
            category=category,
            overwrites=overwrites
        )
        
        embed = discord.Embed(
            title="🎫 تذكرة جديدة",
            description=f"مرحبًا {interaction.user.mention}\nيرجى كتابة مشكلتك هنا وسيقوم الدعم بالرد عليك قريباً.",
            color=discord.Color.blue()
        )
        await channel.send(embed=embed, view=CloseTicketView(self.bot))
        await self.add_ticket(channel.id, interaction.user.id)
        
        await interaction.followup.send(f"✅ تم إنشاء التذكرة: {channel.mention}", ephemeral=True)

class CloseTicketView(discord.ui.View):
    def __init__(self, bot):
        super().__init__(timeout=None)
        self.bot = bot
        self.db_path = "database.db"

    @discord.ui.button(label="إغلاق التذكرة", style=discord.ButtonStyle.red, custom_id="close_ticket_btn", emoji="🔒")
    async def close_ticket(self, interaction: discord.Interaction, button: discord.ui.Button):
        # Only admins or ticket opener (conceptually, but here 5s warning for all)
        await interaction.response.send_message("⚠️ سيتم إغلاق التذكرة ومسح السجل خلال 5 ثواني...")
        
        channel_id = interaction.channel.id
        
        # Remove from DB
        await asyncio.sleep(5)
        try:
            async with aiosqlite.connect(self.db_path) as db:
                await db.execute("DELETE FROM tickets WHERE channel_id = ?", (channel_id,))
                await db.commit()
            
            await interaction.channel.delete()
        except Exception as e:
            print(f"Error closing ticket: {e}")

class Tickets(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @commands.Cog.listener()
    async def on_ready(self):
        self.bot.add_view(TicketView(self.bot))
        self.bot.add_view(CloseTicketView(self.bot))
        print("[OK] Tickets Logic (DB Mode) Ready")

    @commands.command(name="تذاكر", aliases=["tickets", "setup_tickets"])
    @commands.has_permissions(administrator=True)
    async def setup_tickets(self, ctx):
        embed = discord.Embed(
            title="📩 الدعم الفني والمساعدة",
            description="إذا كان لديك سؤال أو واجهت مشكلة، اضغط على الزر أدناه لفتح تذكرة.",
            color=discord.Color.green()
        )
        embed.set_footer(text="سيتم فتح قناة خاصة لك")
        await ctx.send(embed=embed, view=TicketView(self.bot))

async def setup(bot):
    await bot.add_cog(Tickets(bot))
