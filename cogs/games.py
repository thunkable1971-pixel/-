import discord
from discord.ext import commands
from discord import ui
import asyncio
import aiosqlite
import random
from datetime import timedelta
import sqlite3
import functools
from utils.ui_helper import UIHelper
from utils.wheel import generate_spin_gif
from utils.image_search import search_image, search_logo
from utils.geo import haversine, find_country, ALL_COUNTRIES
from utils.map_generator import MapGenerator
import json
import os
import asyncio
import time

# --- Load Brands Data ---
BRANDS_DATA = []
if os.path.exists("assets/brands.json"):
    with open("assets/brands.json", "r", encoding="utf-8") as f:
        BRANDS_DATA = json.load(f)
else:
    # Fallback if file missing
    BRANDS_DATA = [
        {"names": ["دسكورد", "discord"], "search_term": "discord logo icon"},
        {"names": ["جوجل", "google"], "search_term": "google logo"}
    ]

# --- Load Countries Data ---
COUNTRIES_DATA = []
if os.path.exists("assets/countries.json"):
    with open("assets/countries.json", "r", encoding="utf-8") as f:
        COUNTRIES_DATA = json.load(f)

# --- Roulette Battle Royale (New) ---
# --- View for Ruler to select victim ---
class EliminationView(ui.View):
    def __init__(self, ruler, targets):
        super().__init__(timeout=30)
        self.ruler = ruler
        self.targets = targets
        self.selected_victim = None
        
        # Use Buttons if targets count is manageable (<= 24 to leave room for Withdraw)
        if len(targets) <= 24:
            for idx, player in enumerate(targets):
                # Truncate name if too long
                label = f"{idx+1} - {player.display_name[:80]}"
                button = ui.Button(label=label, style=discord.ButtonStyle.secondary, custom_id=str(player.id)) # Use Secondary (Grey) to match screenshot
                button.callback = self.create_callback(player)
                self.add_item(button)
            
            # Withdraw Button
            quit_btn = ui.Button(label="انسحب", style=discord.ButtonStyle.danger, row=4)
            quit_btn.callback = self.withdraw_callback
            self.add_item(quit_btn)

            # Special decoration button (optional from screenshot)
            # dec_btn = ui.Button(label="طرد مرتين", style=discord.ButtonStyle.secondary, disabled=True, row=4)
            # self.add_item(dec_btn)

        else:
            # Fallback to Select Menu for large games
            options = [
                discord.SelectOption(label=p.display_name, value=str(p.id), emoji="💀") 
                for p in targets[:25]
            ]
            select = ui.Select(placeholder="اختر لاعباً لإقصائه...", min_values=1, max_values=1, options=options)
            select.callback = self.select_callback
            self.add_item(select)

    def create_callback(self, player):
        async def button_callback(interaction: discord.Interaction):
            if interaction.user.id != self.ruler.id:
                return await interaction.response.send_message("❌ لست الحاكم!", ephemeral=True)
            
            self.selected_victim = player
            await interaction.response.defer()
            self.stop()
        return button_callback

    async def withdraw_callback(self, interaction: discord.Interaction):
        if interaction.user.id != self.ruler.id:
            return await interaction.response.send_message("❌ لست الحاكم!", ephemeral=True)
        
        self.selected_victim = "withdraw"
        await interaction.response.defer()
        self.stop()

    async def select_callback(self, interaction: discord.Interaction):
        if interaction.user.id != self.ruler.id:
            return await interaction.response.send_message("❌ لست الحاكم!", ephemeral=True)
        
        victim_id = int(interaction.data['values'][0])
        for p in self.targets:
            if p.id == victim_id:
                self.selected_victim = p
                break
        
        await interaction.response.defer()
        self.stop()

# --- Roulette Battle Royale (New) ---
class RouletteLobbyView(ui.View):
    def __init__(self, bot, host, min_players=2):
        super().__init__(timeout=600)
        self.bot = bot
        self.host = host
        self.min_players = min_players
        self.players = {host.id: host}
        self.message = None
        self.game_started = False
        # Calculate end time (30 seconds from now)
        self.start_timestamp = discord.utils.utcnow() + timedelta(seconds=30)

    def get_content(self):
        names = [p.mention for p in self.players.values()]
        # Use Discord relative time formatting <t:TIMESTAMP:R>
        ts = int(self.start_timestamp.timestamp())
        
        status = f"⏳ **ستبدأ اللعبة تلقائياً:** <t:{ts}:R>" if not self.game_started else "🚀 **جاري البدء...**"
        
        return (
            f"👥 **اللاعبين ({len(self.players)})**: {', '.join(names)}\n"
            f"{status}"
        )

    async def start_countdown(self, message):
        self.message = message
        # Update message immediately to show the countdown
        try:
             await message.edit(content=self.get_content())
        except: pass

        # Wait until start time
        now = discord.utils.utcnow()
        wait_seconds = (self.start_timestamp - now).total_seconds()
        
        if wait_seconds > 0:
            await asyncio.sleep(wait_seconds)
            
        # Check if already started manually
        if self.game_started:
            return

        # Auto Start Logic
        if len(self.players) >= self.min_players:
            self.game_started = True
            self.stop() # Stop listening to buttons
            # We can't use interaction here, so we use the channel from the message
            try:
                # Disable buttons visually
                for child in self.children:
                    child.disabled = True
                await self.message.edit(content=self.get_content(), view=self)
                
                await self.run_game(self.message)
            except Exception as e:
                print(f"Auto Start Error: {e}")
        else:
            await self.message.channel.send(f"❌ لم يكتمل العدد المطلوب ({self.min_players})، تم إلغاء اللعبة.")
            try: await self.message.delete()
            except: pass
            self.stop()

    @ui.button(label="انضمام", style=discord.ButtonStyle.success)
    async def join(self, interaction: discord.Interaction, button: ui.Button):
        if self.game_started: return
        if interaction.user.id in self.players:
            return await interaction.response.send_message("أنت موجود بالفعل!", ephemeral=True)
        self.players[interaction.user.id] = interaction.user
        await interaction.response.edit_message(content=self.get_content(), view=self)

    @ui.button(label="خروج", style=discord.ButtonStyle.danger)
    async def leave(self, interaction: discord.Interaction, button: ui.Button):
        if self.game_started: return
        if interaction.user.id not in self.players:
            return await interaction.response.send_message("أنت لست في القائمة!", ephemeral=True)
        del self.players[interaction.user.id]
        await interaction.response.edit_message(content=self.get_content(), view=self)

    @ui.button(label="بدء فوراً", style=discord.ButtonStyle.primary)
    async def start(self, interaction: discord.Interaction, button: ui.Button):
        if interaction.user.id != self.host.id:
            return await interaction.response.send_message("المضيف فقط يمكنه البدء!", ephemeral=True)
        if len(self.players) < self.min_players:
            return await interaction.response.send_message(f"تحتاج {self.min_players} لاعبين على الأقل!", ephemeral=True)
        
        self.game_started = True
        await interaction.response.defer()
        self.stop()
        await self.run_game(interaction.message)

    async def run_game(self, source_obj):
        channel = source_obj.channel
        players_list = list(self.players.values())
        
        # Start message removed as requested
        # await channel.send(f"🎡 **بدأت الروليت!** ({len(players_list)} لاعبين)")
        await asyncio.sleep(2)
        
        round_num = 1
        while len(players_list) > 1:
            # Prepare names
            player_names = [p.display_name for p in players_list]
            
            # 1. Pick RULER randomly (The one who will spin/choose)
            ruler_idx = random.randrange(len(players_list))
            ruler = players_list[ruler_idx]
            
            # Generate Visuals
            status_msg = await channel.send(f"🔄 **الجولة {round_num}** ...")
            
            try:
                # 1. Image for Spinning (Generic or Bot Avatar) - To avoid spoilers
                if self.bot.user.display_avatar:
                    spin_avatar_url = self.bot.user.display_avatar.url
                else:
                    spin_avatar_url = None
                
                # 2. Image for Result (Ruler's Avatar)
                if ruler.display_avatar:
                    result_avatar_url = ruler.display_avatar.url
                else:
                    result_avatar_url = None
                    
                spin_image_bytes = None
                result_image_bytes = None

                try:
                    import aiohttp
                    async with aiohttp.ClientSession() as session:
                        # Fetch Spin Image
                        if spin_avatar_url:
                            async with session.get(spin_avatar_url) as resp:
                                if resp.status == 200:
                                    spin_image_bytes = await resp.read()
                        
                        # Fetch Result Image
                        if result_avatar_url:
                            async with session.get(result_avatar_url) as resp:
                                if resp.status == 200:
                                    result_image_bytes = await resp.read()
                except Exception as e:
                    print(f"Image Fetch Error: {e}")

                # Run CPU-bound task in executor
                print(f"DEBUG: Generating wheel for {len(player_names)} players...")
                # Pass both images: spin_center (generic), result_center (winner)
                func = functools.partial(generate_spin_gif, player_names, ruler_idx, spin_image_bytes, result_image_bytes)
                gif_io, png_io = await self.bot.loop.run_in_executor(None, func)
                
                # Send GIF
                gif_file = discord.File(gif_io, filename="spin.gif")
                spin_msg = await channel.send(file=gif_file)
                await status_msg.delete()
                
                # Wait for animation (3 seconds as requested + buffer)
                await asyncio.sleep(3.5)
                
                # Delete GIF 
                await spin_msg.delete()
                
                # Send Ruler Result
                png_file = discord.File(png_io, filename="result.png")
                await channel.send(content=f"👑 **{ruler.mention}**\nأمامك 30 ثانية لاختيار ضحية للإقصاء!", file=png_file)
                
                # 2. Ruler chooses Victim
                # Targets are everyone ELSE
                targets = [p for p in players_list if p.id != ruler.id]
                
                elim_view = EliminationView(ruler, targets)
                elim_msg = await channel.send(f"{ruler.mention} لديك 30 ثانية لاختيار لاعب لطرده", view=elim_view)
                
                # Wait for selection
                await elim_view.wait()
                
                # Check result
                victim = elim_view.selected_victim
                
                # Cleanup view message
                try: await elim_msg.delete() 
                except: pass
                
                if not victim:
                    # Timeout
                    victim = random.choice(targets)
                    await channel.send("⏰ انتهى الوقت! سيتم إقصاء شخص عشوائي...")
                elif victim == "withdraw":
                    # Ruler withdrew
                    victim = random.choice(targets)
                    await channel.send("🏳️ انسحب الحاكم من الاختيار! سيتم إقصاء شخص عشوائي...")
                
                # 3. Elimination
                
                # 3. Elimination
                await channel.send(f"🛑 **وقع الاختيار على {victim.mention} للإقصاء!**")
                await asyncio.sleep(1)
                await channel.send(embed=discord.Embed(description=f"💥 **BANG!** {victim.mention} تم طردك من العبة!", color=discord.Color.red()))
                
                players_list.remove(victim)
                try:
                    await victim.timeout(discord.utils.utcnow() + timedelta(minutes=1), reason="خسر في الروليت")
                except: pass
                
            except Exception as e:
                print(f"Game Logic Error: {e}")
                import traceback
                traceback.print_exc()
                await channel.send("⚠️ حدث خطأ, سيتم تخطي الجولة...")
                # Safety break to avoid infinite loop on error
                if len(players_list) > 1:
                     players_list.pop()

            round_num += 1
            await asyncio.sleep(3)

        winner = players_list[0]
        prize = 1000 * len(self.players) 
        
        embed = discord.Embed(
            title="🏆 الفائز في الروليت!",
            description=f"مبروك **{winner.mention}** النجاة!\n💰 الجائزة: `{prize}` عملة",
            color=discord.Color.gold()
        )
        await channel.send(embed=embed)
        
        async with aiosqlite.connect(self.bot.db_path) as db:
            await db.execute("UPDATE users SET coins = coins + ? WHERE id = ?", (prize, winner.id))
            await db.execute("INSERT OR IGNORE INTO roulette_stats (user_id) VALUES (?)", (winner.id,))
            await db.execute("UPDATE roulette_stats SET games_won = games_won + 1 WHERE user_id = ?", (winner.id,))
            await db.commit()

# --- Other Games (Restored) ---
class MafiaJoinView(ui.View):
    def __init__(self, host, bot):
        super().__init__(timeout=60)
        self.host = host
        self.bot = bot
        self.players = [host]
        self.min_players = 3
        
    @ui.button(label="انضمام", style=discord.ButtonStyle.green, emoji="👤")
    async def join(self, interaction: discord.Interaction, button: ui.Button):
        if interaction.user in self.players:
            await interaction.response.send_message("أنت موجود بالفعل في القائمة!", ephemeral=True)
            return
        
        self.players.append(interaction.user)
        embed = interaction.message.embeds[0]
        embed.set_field_at(0, name=f"اللاعبين ({len(self.players)})", value="\n".join([p.mention for p in self.players]), inline=False)
        await interaction.response.edit_message(embed=embed, view=self)

    @ui.button(label="بدء اللعبة", style=discord.ButtonStyle.blurple, emoji="🎮")
    async def start(self, interaction: discord.Interaction, button: ui.Button):
        if interaction.user != self.host:
            await interaction.response.send_message("المضيف فقط يمكنه بدء اللعبة!", ephemeral=True)
            return
        
        if len(self.players) < self.min_players:
            await interaction.response.send_message(f"تحتاج على الأقل إلى {self.min_players} لاعبين للبدء!", ephemeral=True)
            return
        
        self.stop()
        await interaction.response.send_message("تم بدء اللعبة! تحقق من الخاص لمعرفة دورك.", ephemeral=True)
        await self.run_game(interaction.channel)

    async def run_game(self, channel):
        random.shuffle(self.players)
        mafia = self.players[0]
        others = self.players[1:]
        
        try: await mafia.send("🕵️ دورك هو: **مافيا**\nهدفك هو البقاء دون أن يكتشفك أحد!")
        except: await channel.send(f"⚠️ {mafia.mention} الخاص مغلق.")

        for p in others:
            try: await p.send("👤 دورك هو: **مواطن**\nهدفك هو كشف المافيا!")
            except: pass

        embed = UIHelper.get_game_embed(title="🕵️ بدأت لعبة المافيا!", description="تم توزيع الأدوار. المافيا موجود بينكم الآن!", color=discord.Color.dark_red())
        await channel.send(embed=embed)
        await asyncio.sleep(5) 
        
        # Simple ending for demo
        await channel.send(f"🧐 المافيا كان: **{mafia.mention}**!")

class Games(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.db_path = "database.db"


    @commands.command()
    async def pinggames(self, ctx):
        await ctx.send("✅ Games Cog is loaded and working!")

    @commands.command(name="تجربة_روليت", aliases=["testroulette", "tr"])
    # @commands.is_owner() # Removed for debugging
    async def test_roulette(self, ctx):
        """بدء لعبة روليت للتجربة (لاعب واحد يكفي) - للمالك فقط"""
        print(f"DEBUG: Test Roulette invoked by {ctx.author}")
        
        # Ack message
        status_msg = await ctx.send("⏳ جاري تحضير لعبة التجربة...")
        
        try:
            view = RouletteLobbyView(self.bot, ctx.author, min_players=1)
            content_text = view.get_content()
            
            # Check file
            import os
            file_path = "assets/roulette.jpg"
            if not os.path.exists(file_path):
                 await status_msg.edit(content="⚠️ ملف الصورة غير موجود, جاري اللعب بدونه.")
                 msg = await ctx.send(content=content_text, view=view)
            else:
                try:
                    file = discord.File(file_path, filename="roulette.jpg")
                    msg = await ctx.send(content=content_text, file=file, view=view)
                    await status_msg.delete() 
                except Exception as file_err:
                    print(f"File Error: {file_err}")
                    msg = await status_msg.edit(content=content_text, view=view)
            
            # Start timer
            if msg:
                self.bot.loop.create_task(view.start_countdown(msg))
                
        except Exception as e:
            import traceback
            traceback.print_exc()
            await ctx.send(f"❌ حدث خطأ قاتل: {e}")

    @test_roulette.error
    async def test_roulette_error(self, ctx, error):
        if isinstance(error, commands.NotOwner):
             await ctx.send(f"🔒 هذا الأمر خاص بمالك البوت فقط!\n(ID الخاص بك: {ctx.author.id})")
        else:
             print(f"Test Roulette Error: {error}")

    @commands.group(name="روليت", aliases=["roulette", "r"], invoke_without_command=True)
    async def roulette(self, ctx):
        """بدء لوبي لعبة الروليت (Battle Royale)"""
        print(f"DEBUG: Roulette command invoked by {ctx.author}")
        
        # Ack message
        status_msg = await ctx.send("⏳ جاري تحضير اللعبة...")
        
        try:
            view = RouletteLobbyView(self.bot, ctx.author)
            content_text = view.get_content()
            
            # Check file
            import os
            file_path = "assets/roulette.jpg"
            if not os.path.exists(file_path):
                 await status_msg.edit(content="⚠️ ملف الصورة غير موجود, جاري اللعب بدونه.")
                 msg = await ctx.send(content=content_text, view=view)
            else:
                try:
                    file = discord.File(file_path, filename="roulette.jpg")
                    msg = await ctx.send(content=content_text, file=file, view=view)
                    await status_msg.delete() # Clean up status
                except Exception as file_err:
                    print(f"File Error: {file_err}")
                     # Fallback
                    msg = await status_msg.edit(content=content_text, view=view)
            
            # Start timer
            if msg:
                self.bot.loop.create_task(view.start_countdown(msg))
                
        except Exception as e:
            import traceback
            traceback.print_exc()
            await ctx.send(f"❌ حدث خطأ قاتل: {e}")

    @commands.command(name="مافيا", aliases=["mafia"])
    async def mafia(self, ctx):
        """بدء لعبة المافيا"""
        embed = UIHelper.get_game_embed(
            title="🕵️ لعبة المافيا - انضمام",
            description="اضغط على الزر أدناه للانضمام إلى اللعبة.",
            color=discord.Color.dark_red()
        )
        embed.add_field(name=f"اللاعبين (1)", value=ctx.author.mention, inline=False)
        view = MafiaJoinView(ctx.author, self.bot)
        await ctx.send(embed=embed, view=view)
        
    @commands.command(name="العاب", aliases=["games"])
    async def games_menu(self, ctx):
        embed = discord.Embed(title="🎮 قائمة الألعاب", description="الألعاب المتاحة:", color=discord.Color.blue())
        embed.add_field(name="🔥 روليت (باتل رويال)", value="`!روليت`", inline=True)
        embed.add_field(name="🕵️ مافيا", value="`!مافيا`", inline=True)
        embed.add_field(name="🧠 خمن الشعار", value="`!شعار`", inline=True)
        await ctx.send(embed=embed)

    @commands.command(name="خمن", aliases=["guess", "من"])
    async def guess_menu(self, ctx):
         await ctx.send("الألعاب المتاحة:\n`!شعار` - خمن الشعار\n`!دولة` - خمن الدولة")

    @commands.command(name="دولة", aliases=["country", "flag", "map"])
    @commands.cooldown(1, 10, commands.BucketType.user)
    async def guess_country(self, ctx):
        """لعبة تخمين الدولة من خلال صورة معلم سياحي (مع قياس المسافات)"""
        # Ensure we have target data
        if not COUNTRIES_DATA:
            return await ctx.send("❌ عذراً، بيانات الدول غير محملة.")

        # 1. Pick Target
        target_data = random.choice(COUNTRIES_DATA)
        # Find exact coords for target if not in COUNTRIES_DATA (it might have less info than ALL_COUNTRIES)
        # We try to look it up in ALL_COUNTRIES based on code or name
        target_geo = None
        for c in ALL_COUNTRIES:
            if c.get("code") == target_data.get("code") or target_data["names"][0] in c.get("names_ar", []):
                target_geo = c
                break
        
        target_name_ar = target_data['names'][0]
        # Use English name for better "street view" search results if available, else first name
        search_name = target_data.get("names_en", [target_data['names'][0]])[0]
        # generic search term to avoid famous landmarks
        search_term = f"{search_name} street view road photography" 
        # Alternatives: "rural road", "village street", "city street no text"

        status_msg = await ctx.send("✈️ **جاري السفر إلى مكان عشوائي...**")
        
        # 2. Fetch Image
        image_url = await search_image(search_term)
        if not image_url:
             return await status_msg.edit(content="❌ تعذر العثور على صورة.")

        embed = discord.Embed(title="🌍 أين هذا المكان؟", description="خمن الدولة من خلال الصورة (شارع/طبيعة)!", color=discord.Color.blue())
        embed.set_image(url=image_url)
        embed.set_footer(text="30 ثانية | سيتم حساب أقرب تخمين!")
        
        await status_msg.delete()
        game_msg = await ctx.send(embed=embed)

        # 3. Game Loop
        end_time = time.time() + 30
        guesses = {} # user_id -> {name, dist, obj}
        winner = None

        while time.time() < end_time:
            remaining = end_time - time.time()
            if remaining <= 0: break
            
            try:
                msg = await self.bot.wait_for('message', timeout=remaining, check=lambda m: m.channel == ctx.channel and not m.author.bot)
            except asyncio.TimeoutError:
                break

            content = msg.content.lower().strip()
            
            # Check Win
            if any(n in content for n in target_data['names']):
                winner = msg.author
                break
            
            # Check if it is a country guess (for proximity)
            if target_geo: # Only if we know where the target is
                guessed_geo, score = find_country(content)
                if guessed_geo:
                    # RULE 1: One guess per user
                    if msg.author.id in guesses:
                        try: await msg.add_reaction("🚫") # Already guessed
                        except: pass
                        continue

                    # RULE 2: Unique country
                    # Check if this country_code is already guessed
                    guessed_code = guessed_geo.get('code')
                    already_guessed = False
                    for g in guesses.values():
                        # We stored lat/lon, maybe we didn't store code. 
                        # Ideally we check name match or lat/lon match.
                        if g['name'] == guessed_geo['names_ar'][0]:
                            already_guessed = True
                            break
                    if already_guessed:
                         try: await msg.add_reaction("🔁") # Duplicate country
                         except: pass
                         continue

                    dist = haversine(target_geo['lat'], target_geo['lon'], guessed_geo['lat'], guessed_geo['lon'])
                    
                    # Add guess
                    guesses[msg.author.id] = {
                        "name": guessed_geo['names_ar'][0],
                        "dist": dist,
                        "author": msg.author,
                        "lat": guessed_geo['lat'],
                        "lon": guessed_geo['lon']
                    }
                    # React to confirm specific guess processing
                    try: await msg.add_reaction("📏") 
                    except: pass

        # 4. End Game
        flag_url = f"https://flagcdn.com/w640/{target_data.get('code', 'xx').lower()}.png"
        
        # Generate Map Image
        map_gen = MapGenerator()
        final_guesses = list(guesses.values())
        
        result_file = None
        if final_guesses:
            try:
                 image_buf = await map_gen.generate_result(target_geo, final_guesses)
                 result_file = discord.File(image_buf, filename="result.png")
            except Exception as e:
                 print(f"Map Gen Error: {e}")

        if winner:
            # Win
            prize = 500
            async with aiosqlite.connect(self.bot.db_path) as db:
                await db.execute("UPDATE users SET coins = coins + ? WHERE id = ?", (prize, winner.id))
                await db.commit()
            
            win_embed = discord.Embed(title="✅ إجابة صحيحة!", description=f"الدولة هي: **{target_name_ar}**\n👑 الفائز: {winner.mention}", color=discord.Color.green())
            if result_file:
                 win_embed.set_image(url="attachment://result.png")
                 await ctx.send(embed=win_embed, file=result_file)
            else:
                 win_embed.set_thumbnail(url=flag_url)
                 await ctx.send(embed=win_embed)
        else:
            # Lose / Proximity
            desc = f"انتهى الوقت! الدولة هي: **{target_name_ar}**\n\n"
            
            if guesses:
                sorted_guesses = sorted(guesses.values(), key=lambda x: x['dist'])
                closest = sorted_guesses[0]
                desc += f"🥈 **الأقرب:** {closest['author'].mention} ({int(closest['dist'])} كم)\n"
                
                desc += "\n**ترتيب التوقعات (الأقرب):**\n"
                for i, g in enumerate(sorted_guesses[:5], 1):
                    desc += f"`#{i}` **{g['author'].name}**: {g['name']} ({int(g['dist'])} كم)\n"
            else:
                desc += "لم يقم أحد بالتخمين!"

            fail_embed = discord.Embed(title="⏰ انتهت الجولة", description=desc, color=discord.Color.red())
            if result_file:
                 fail_embed.set_image(url="attachment://result.png")
                 await ctx.send(embed=fail_embed, file=result_file)
            else:
                 fail_embed.set_thumbnail(url=flag_url)
                 await ctx.send(embed=fail_embed)

    @commands.command(name="شعار", aliases=["logo", "brand"])
    @commands.cooldown(1, 5, commands.BucketType.user)
    async def guess_logo(self, ctx):
        """لعبة تخمين الشعار"""
        brand = random.choice(BRANDS_DATA)
        search_term = brand.get("search_term", brand["names"][0] + " logo")
        
        status_msg = await ctx.send("🔍 **جاري البحث عن شعار...**")
        
        # Dynamic Fetch
        try:
            image_url = await search_logo(search_term)
            if not image_url:
                return await status_msg.edit(content="❌ لم أتمكن من العثور على شعار مناسب حالياً، حاول مرة أخرى!")
                
            embed = discord.Embed(title="🧠 خمن اسم الشعار!", description="اكتب اسم الشركة أو العلامة التجارية في الشات.", color=discord.Color.random())
            embed.set_image(url=image_url)
            embed.set_footer(text="لديك 30 ثانية للإجابة!")
            
            await status_msg.delete()
            await ctx.send(embed=embed)
            
            def check(m):
                if m.channel == ctx.channel and not m.author.bot:
                    cleaned_content = m.content.lower().strip()
                    return any(name in cleaned_content for name in brand['names'])
                return False
                
            try:
                msg = await self.bot.wait_for('message', timeout=30.0, check=check)
                
                # Winner logic
                prize = 300
                async with aiosqlite.connect(self.bot.db_path) as db:
                    await db.execute("UPDATE users SET coins = coins + ? WHERE id = ?", (prize, msg.author.id))
                    await db.commit()
                    
                await ctx.send(f"✅ **أحسنت يا {msg.author.mention}!** الإجابة الصحيحة هي: **{brand['names'][0]}**\n💰 ربحت `{prize}` عملة.")
                
            except asyncio.TimeoutError:
                await ctx.send(f"⏰ **انتهى الوقت!** الإجابة الصحيحة كانت: **{brand['names'][0]}**")
                
        except Exception as e:
            print(f"Logo Game Error: {e}")
            await status_msg.edit(content="⚠️ حدث خطأ أثناء جلب الشعار.")

async def setup(bot):
    await bot.add_cog(Games(bot))
