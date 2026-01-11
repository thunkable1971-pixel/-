import discord
from discord.ext import commands
import sqlite3

class CustomCommands(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
    
    def get_custom_commands(self, guild_id):
        conn = sqlite3.connect("database.db")
        c = conn.cursor()
        c.execute("SELECT command_name, response FROM custom_commands WHERE guild_id=?", (guild_id,))
        commands_list = c.fetchall()
        conn.close()
        return {cmd[0]: cmd[1] for cmd in commands_list}
    
    @commands.Cog.listener()
    async def on_message(self, message):
        if message.author.bot or not message.guild:
            return

        # Exclusivity Check
        if not await self.bot.is_guild_allowed(message.guild):
            return

        
        # Get prefix
        conn = sqlite3.connect("database.db")
        c = conn.cursor()
        c.execute("SELECT prefix FROM settings WHERE guild_id=?", (message.guild.id,))
        result = c.fetchone()
        conn.close()
        prefix = result[0] if result else "!"
        

        
        # Determine if message starts with prefix or not
        if prefix and message.content.startswith(prefix):
            content = message.content[len(prefix):].strip()
        else:
            # Try as prefixless
            content = message.content.strip()
        
        # Get command name
        command_name = content.split()[0] if content else ""
        
        if not command_name:
            return
        
        # Check if it's already a built-in command (to prevent double response)
        if self.bot.get_command(command_name):
            return
            
        # Check if it's an alias in the cache (to prevent double response)
        guild_cache = self.bot.command_aliases_cache.get(message.guild.id, {})
        if command_name in guild_cache:
            return
        
        # Check if it's a custom command
        custom_commands = self.get_custom_commands(message.guild.id)
        if command_name in custom_commands:
            response = custom_commands[command_name]
            # Replace placeholders
            response = response.replace("{user}", message.author.mention)
            response = response.replace("{server}", message.guild.name)
            response = response.replace("{channel}", message.channel.mention)
            await message.channel.send(response)

async def setup(bot):
    await bot.add_cog(CustomCommands(bot))
