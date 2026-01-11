import discord
from discord.ext import commands
import random

class Kat(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        
        # Huge list of Kat questions
        self.kat_questions = [
            "أجمل شعور مر عليك؟",
            "متى أخر مرة بكيت فيها؟",
            "أكثر شخص تثق فيه؟",
            "شيء مستحيل تنساه؟",
            "كلمة توصف فيها نفسك؟",
            "أكثر شيء يرفع ضغطك؟",
            "آخر رسالة وصلتك من مين؟",
            "أكبر مخاوفك؟",
            "صفة تحبها في نفسك؟",
            "صفة تكرها في نفسك؟",
            "لو رجع بك الزمن، وش بتغير؟",
            "أطول مدة زعلت فيها؟",
            "شخص غير حياتك للأفضل؟",
            "أكثر مكان تحب تروح له؟",
            "أكلتك المفضلة؟",
            "من هو قدوتك في الحياة؟",
            "حلم تبي تحققه؟",
            "كم عمرك؟",
            "تاريخ ميلادك؟",
            "أفضل صديق عندك؟",
            "أول سيارة تبي تشتريها؟",
            "وش خطتك للمستقبل؟",
            "اسم تبي تسمي فيه ولدك/بنتك؟",
            "أكثر مادة كنت تحبها بالمدرسة؟",
            "تحب الصيف ولا الشتاء؟",
            "شيء تبدع فيه؟",
            "آخر كتاب قريته؟",
            "آخر فيلم شفته؟",
            "تحب السفر؟",
            "أكثر مدينة تحبها؟",
            "أكثر شيء يسعدك؟",
            "من هو الشخص اللي دايم تفكر فيه؟",
            "تفضل القهوة ولا الشاهي؟",
            "عندك موهبة مخفية؟",
            "أكثر كلمة تقولها؟",
            "وش لونك المفضل؟",
            "كلمة لشخص ببالك؟",
            "آخر طبخة طبختها؟",
            "تحب المغامرات؟",
            "أكثر موقف مضحك صار لك؟",
            "تآمن بالحب من أول نظرة؟",
            "وش هي هوايتك؟",
            "أفضل ذكرى عندك؟",
            "متفائل ولا متشائم؟"
        ]
        
        # List of Tweets
        self.tweets = [
            "الحياة قصيرة، استمتع بكل لحظة.",
            "النجاح يبدأ بخطوة.",
            "كن أنت التغيير الذي تريد أن تراه في العالم.",
            "الصبر مفتاح الفرج.",
            "ابتسم، فالحياة جميلة.",
            "ليس كل ما يلمع ذهباً.",
            "الوقت كالسيف إن لم تقطعه قطعك.",
            "العقل السليم في الجسم السليم.",
            "كن خير صديق لنفسك.",
            "البدايات دائماً جميلة.",
            "لا تستسلم أبداً.",
            "كل يوم هو فرصة جديدة.",
            "الأحلام تتحقق إذا آمنا بها.",
            "القوة في الوحدة.",
            "التواضع يرفع صاحبه.",
            "كن شاكراً لما تملك.",
            "السعادة قرار وليس قدر.",
            "التغيير يبدأ منك.",
            "لا تقارن نفسك بالآخرين."
        ]
        
        # Would You Rather
        self.wyr_questions = [
            ("تعيش للأبد", "تموت الحين"),
            ("تطير", "تختفي"),
            ("تكون غني وحزين", "تكون فقير وسعيد"),
            ("تاكل صرصور", "تاكل برص"),
            ("تصيف بالقطب الشمالي", "تشتي بالصحراء"),
            ("تفقد حاسة الشم", "تفقد حاسة التذوق"),
            ("تسافر للمستقبل", "ترجع للماضي"),
            ("تعيش بدون انترنت", "تعيش بدون مكيف"),
            ("تملك كل لغات العالم", "تكلم الحيوانات"),
            ("تصير مشهور", "تصير غني بالخفاء"),
            ("تنسى اسمك", "تنسى وجوه أهلك"),
            ("تكون بطل خارق", "تكون أذكى شخص بالعالم"),
            ("تسمع أفكار الناس", "تشوف مستقبل الناس"),
            ("تاكل أكل حار طول حياتك", "تاكل أكل بارد طول حياتك"),
            ("تعيش ببيت فوق شجرة", "تعيش بكهف تحت الأرض")
        ]
        
        # Truth questions
        self.truth_questions = [
            "من هو الشخص الذي تعتبره بطل في حياتك؟",
            "ما هو أصعب قرار اتخذته في حياتك؟",
            "هل سبق لك وأن خذلت شخصاً وثق بك؟",
            "ما هو الشيء الذي تندم عليه أكثر من أي شيء آخر؟",
            "ما هي فكرتك عن السعادة الحقيقية؟",
            "ما هو الشيء الذي لا يعرفه أحد عنك؟",
            "هل أنت راضٍ عن حياتك الحالية؟",
            "ما هو أكبر تحدٍ واجهته في حياتك؟",
            "لو كان بإمكانك تغيير شيء واحد في العالم، ماذا سيكون؟",
            "ما هو الشيء الذي يجعلك تشعر بالفخر بنفسك؟",
            "من هو الشخص الذي تعلمت منه أغلى درس في حياتك؟",
            "ما هو الشيء الذي يجعلك تشعر بالخوف؟",
            "ما هي أغلى ذكرى تمتلكها؟",
            "لو كان لديك يوم واحد لتعيشه، ماذا ستفعل؟",
            "ما هو الشيء الذي يلهمك للنجاح؟"
        ]

    @commands.command(name="كت", aliases=["kat", "cut"])
    async def kat(self, ctx):
        """إرسال سؤال كت عشوائي"""
        question = random.choice(self.kat_questions)
        embed = discord.Embed(
            title="❓ سؤال كت",
            description=f"**{question}**",
            color=discord.Color.random()
        )
        embed.set_footer(text=f"بواسطة: {ctx.author}", icon_url=ctx.author.display_avatar.url)
        await ctx.send(embed=embed)

    @commands.command(name="تويت", aliases=["tweet", "tw"])
    async def tweet(self, ctx):
        """إرسال تويت عشوائي"""
        text = random.choice(self.tweets)
        embed = discord.Embed(
            title="🐦 تويت",
            description=f"**{text}**",
            color=discord.Color.from_rgb(29, 161, 242) # Twitter Blue
        )
        embed.set_footer(text=f"بواسطة: {ctx.author}", icon_url=ctx.author.display_avatar.url)
        await ctx.send(embed=embed)

    @commands.command(name="لو_خيروك", aliases=["wyr", "low"])
    async def wyr(self, ctx):
        """لعبة لو خيروك"""
        choice1, choice2 = random.choice(self.wyr_questions)
        embed = discord.Embed(
            title="🤔 لو خيروك",
            color=discord.Color.orange()
        )
        embed.add_field(name="الخيار الأول 1️⃣", value=choice1, inline=True)
        embed.add_field(name="الخيار الثاني 2️⃣", value=choice2, inline=True)
        embed.set_footer(text="اختر بحكمة!")
        await ctx.send(embed=embed)

    @commands.command(name="صراحة", aliases=["truth", "saraha"])
    async def truth(self, ctx):
        """سؤال صراحة"""
        question = random.choice(self.truth_questions)
        embed = discord.Embed(
            title="💎 صراحة",
            description=f"**{question}**",
            color=discord.Color.purple()
        )
        embed.set_footer(text=f"لـ: {ctx.author}", icon_url=ctx.author.display_avatar.url)
        await ctx.send(embed=embed)

async def setup(bot):
    await bot.add_cog(Kat(bot))
