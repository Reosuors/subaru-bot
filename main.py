# -*- coding: utf-8 -*-
"""
بوت سوبارو v3.0 — بوت تيليجرام كامل (Bot API) وليس يوزربوت
- قائمة أزرار للمطوّر تختلف عن المستخدم العادي
- زر خاص للمطوّر لتغيير اسم البوت
- أوامر تعمل بدون أي بادئة (فحص، الاوامر، يوت ...) كما تعمل بـ /
- حماية قروبات متطورة + دعم المشرفين المجهولين (التحدث باسم القروب)
- أقسام محتوى: أذكار، قرآن، شعر، اقتباسات، افتارات، قيفات، ثريد، كتب،
  جداريات، هيدرات، اطربني، أغاني، قصص، أفلام، ميمز، ايدت
"""
import asyncio
import html
import io
import json
import os
import random
import re
import subprocess
import threading
import time
from datetime import datetime, timedelta, timezone

import requests
from telegram import (
    ChatPermissions,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Update,
)
from telegram.ext import (
    Application,
    ApplicationHandlerStop,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

import config as cfg
from config import (
    POINTS_FILE,
    SCHEDULES_FILE,
    STATS_FILE,
    USERS_FILE,
    get_bot_name,
    is_owner,
    load_json,
    save_json,
    set_bot_name,
)
import content
import image_gen
import protection as prot

START_TIME = time.time()

# حالات انتظار إدخال (user_id -> نوع الإدخال)
AWAITING = {}
# لعبة تخمين الرقم (chat_id, user_id) -> الرقم الهدف
GUESS_GAMES = {}

LOCK_NAMES = {
    "links": "الروابط",
    "forwards": "إعادة التوجيه",
    "stickers": "الملصقات",
    "photos": "الصور",
    "videos": "الفيديو",
    "media": "كل الوسائط",
    "flood": "مكافحة الفيضان",
    "welcome": "رسالة الترحيب",
}

# ---------- أدوات مساعدة ----------

def get_points(user_id):
    return load_json(POINTS_FILE, {}).get(str(user_id), 0)


def add_points(user_id, amount):
    data = load_json(POINTS_FILE, {})
    data[str(user_id)] = data.get(str(user_id), 0) + amount
    save_json(POINTS_FILE, data)
    return data[str(user_id)]


def register_user(user):
    if not user or user.is_bot:
        return
    users = load_json(USERS_FILE, {})
    users[str(user.id)] = {
        "name": user.first_name or "",
        "username": user.username or "",
    }
    save_json(USERS_FILE, users)


def bump_stat(key):
    stats = load_json(STATS_FILE, {})
    stats[key] = stats.get(key, 0) + 1
    save_json(STATS_FILE, stats)


def display_name(user):
    if not user:
        return "مستخدم"
    name = user.first_name or ""
    if user.username:
        name += f" (@{user.username})"
    return name or "مستخدم"


def is_anonymous_admin(update):
    """True إذا كانت الرسالة من مشرف مجهول يتحدث باسم القروب نفسه."""
    msg = update.effective_message
    chat = update.effective_chat
    return bool(msg and msg.sender_chat and chat
                and msg.sender_chat.id == chat.id)


async def is_admin(update, context):
    """مشرف؟ يشمل المالك، والمشرف العادي، والمشرف المجهول (باسم القروب)."""
    chat = update.effective_chat
    user = update.effective_user
    if user and is_owner(user.id):
        return True
    if is_anonymous_admin(update):
        return True
    if user and chat and chat.type in ("group", "supergroup"):
        try:
            member = await context.bot.get_chat_member(chat.id, user.id)
            return member.status in ("administrator", "creator")
        except Exception:
            return False
    return False


def main_menu(owner=False):
    name = get_bot_name()
    rows = [
        [InlineKeyboardButton("🤲 اذكار", callback_data="m:adhkar"),
         InlineKeyboardButton("📖 قران", callback_data="m:quran")],
        [InlineKeyboardButton("🖋️ شعر", callback_data="m:poetry"),
         InlineKeyboardButton("💬 اقتباسات", callback_data="m:quotes")],
        [InlineKeyboardButton("🖼️ قسم الافتارات", callback_data="m:avatars"),
         InlineKeyboardButton("🎬 قسم القيفات", callback_data="m:qif")],
        [InlineKeyboardButton("🧵 ثريد", callback_data="m:thread"),
         InlineKeyboardButton("📚 كتب", callback_data="m:books")],
        [InlineKeyboardButton("🌆 جداريات", callback_data="m:walls"),
         InlineKeyboardButton("🎨 هيدرات", callback_data="m:headers")],
        [InlineKeyboardButton("🎤 اطربني", callback_data="m:tarab"),
         InlineKeyboardButton("🎵 اغاني", callback_data="m:songs")],
        [InlineKeyboardButton("📖 قصص", callback_data="m:stories"),
         InlineKeyboardButton("🎬 افلام", callback_data="m:films")],
        [InlineKeyboardButton("😂 ميمز", callback_data="m:memes"),
         InlineKeyboardButton("✂️ ايدت", callback_data="m:edits")],
        [InlineKeyboardButton("✨ مميزات اخرى", callback_data="more")],
    ]
    if owner:
        rows.append([InlineKeyboardButton("✏️ تغيير اسم البوت", callback_data="o:rename"),
                     InlineKeyboardButton("📊 الإحصائيات", callback_data="o:stats")])
        rows.append([InlineKeyboardButton("📢 إذاعة رسالة", callback_data="o:bc"),
                     InlineKeyboardButton("🛡️ إعدادات الحماية", callback_data="o:prot")])
    return InlineKeyboardMarkup(rows)


def more_menu():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("🏆 نقاطي", callback_data="more:points"),
         InlineKeyboardButton("🎲 نرد", callback_data="more:dice")],
        [InlineKeyboardButton("🔢 تخمين رقم", callback_data="more:guess"),
         InlineKeyboardButton("✨ زخرفة", callback_data="more:decorate")],
        [InlineKeyboardButton("🎵 يوت", callback_data="more:yt"),
         InlineKeyboardButton("🌤️ طقس", callback_data="more:weather")],
        [InlineKeyboardButton("🔗 اختصار رابط", callback_data="more:shorten"),
         InlineKeyboardButton("🌐 ترجمة", callback_data="more:translate")],
        [InlineKeyboardButton("🤖 فحص البوت", callback_data="more:check"),
         InlineKeyboardButton("📜 الأوامر", callback_data="more:cmds")],
        [InlineKeyboardButton("🔙 رجوع للقائمة الرئيسية", callback_data="back")],
    ])


def section_keyboard(section):
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("🔄 غيرها", callback_data=f"m:{section}"),
         InlineKeyboardButton("🔙 القائمة", callback_data="back")],
    ])


def uptime_str():
    seconds = int(time.time() - START_TIME)
    h, rem = divmod(seconds, 3600)
    m, s = divmod(rem, 60)
    return f"{h} س {m} د"


# ---------- /start والقوائم ----------

async def cmd_start(update, context):
    user = update.effective_user
    chat = update.effective_chat
    register_user(user)
    bump_stat("starts")
    owner = bool(user and is_owner(user.id))
    name = get_bot_name()
    if chat.type == "private":
        text = (f"أهلاً بك في بوت {name} ✦\n\n"
                "بوت محتوى وحماية: أذكار، قرآن، شعر، قصص، أغاني، ميمز، وألعاب — "
                "وحماية كاملة للقروبات.\n\n"
                "اكتب أي أمر بدون / — مثلاً: فحص، الاوامر، اذكار، يوت اسم الأغنية\n"
                "أو اختر من الأزرار بالأسفل 👇")
        if owner:
            text += "\n\n👑 أنت المطوّر: أزرارك الخاصة ظاهرة بالأسفل (تغيير الاسم، الإحصائيات، الإذاعة، الحماية)."
        await update.effective_message.reply_text(text, reply_markup=main_menu(owner))
    else:
        admin = await is_admin(update, context)
        text = (f"أهلاً بكم في قروب {chat.title} 👋\n"
                f"أنا بوت {name} ✦ — اكتبوا: الاوامر لعرض الأوامر، أو اختاروا من الأزرار 👇")
        if admin:
            text += "\n🛡️ الحماية مفعّلة — المشرفون (حتى المجهولون باسم القروب) يتحكمون بها."
        await update.effective_message.reply_text(text, reply_markup=main_menu(False))


async def show_commands(update, context):
    name = get_bot_name()
    text = (f"📜 أوامر بوت {name}\n"
            "كل الأوامر تعمل بدون أي بادئة — اكتب الكلمة كما هي:\n\n"
            "🎵 يوت + اسم الأغنية — تحميل أغنية\n"
            "🎤 اطربني — أغنية عشوائية\n"
            "🤲 اذكار • 📖 قران • 🖋️ شعر • 💬 اقتباسات\n"
            "🖼️ افتارات • 🎬 قيفات • 🧵 ثريد • 📚 كتب\n"
            "🌆 جداريات • 🎨 هيدرات • 📖 قصص • 🎬 افلام\n"
            "😂 ميمز • ✂️ ايدت • ✨ زخرفة + كلمة\n"
            "🌤️ طقس + مدينة • 🌐 ترجمة + نص • 🔗 اختصار + رابط\n"
            "🏆 نقاطي • 🎲 نرد • 🔢 خمن • 🤖 فحص\n\n"
            "🛡️ أوامر المشرفين (في القروب):\n"
            "قفل روابط / فتح روابط — قفل صور، فيديو، ملصقات، تحويل، وسائط\n"
            "منع كلمة + الكلمة — الكلمات (لعرض الممنوع)\n"
            "ترحيب + الرسالة — رسالة الترحيب\n"
            "طرد / كتم / تحذير / تثبيت — بالرد على رسالة\n"
            "قول + الرسالة — البوت ينشرها بدون اسمك (مجهول)\n"
            "الحماية — عرض حالة الحماية\n\n"
            "👑 أوامر المطوّر: تغيير اسم البوت من زر خاص، إذاعة، إحصائيات، جدولة.")
    msg = update.effective_message
    if update.callback_query:
        await update.callback_query.edit_message_text(text, reply_markup=section_keyboard("cmds"))
    else:
        await msg.reply_text(text, reply_markup=main_menu(
            bool(update.effective_user and is_owner(update.effective_user.id))))


async def cmd_check(update, context):
    name = get_bot_name()
    users = load_json(USERS_FILE, {})
    stats = load_json(STATS_FILE, {})
    caption = (f"✦ بوت {name} v{cfg.VERSION}\n"
               f"🟢 شغال منذ: {uptime_str()}\n"
               f"👥 المستخدمون: {len(users)}\n"
               f"💬 الرسائل: {stats.get('messages', 0)}\n"
               f"🚀 الأوامر: بدون بادئة + بـ /")
    msg = update.effective_message
    photo = os.path.join(cfg.BASE_DIR, "assets", "subaru.jpg")
    try:
        if os.path.exists(photo):
            await msg.reply_photo(photo=open(photo, "rb"), caption=caption)
        else:
            await msg.reply_text(caption)
    except Exception:
        await msg.reply_text(caption)


# ---------- الأقسام ----------

async def send_section(update, context, section):
    """يرسل قسماً من أقسام المحتوى."""
    query = update.callback_query
    chat = update.effective_chat
    user = update.effective_user
    name = user.first_name if user else "صديقي"

    async def reply_text(text, **kw):
        if query:
            try:
                await query.edit_message_text(text, **kw)
                return
            except Exception:
                pass
        await context.bot.send_message(chat.id, text, **kw)

    if section == "adhkar":
        pool = content.ADHKAR_MORNING + content.ADHKAR_EVENING
        await reply_text(f"🤲 أذكار\n\n{random.choice(pool)}",
                         reply_markup=section_keyboard("adhkar"))
    elif section == "quran":
        if random.random() < 0.6:
            title, text = random.choice(content.QURAN_SURAHS)
            await reply_text(f"📖 {title}\n\n{text}", reply_markup=section_keyboard("quran"))
        else:
            title, text = random.choice(content.QURAN_VERSES)
            await reply_text(f"📖 {title}\n\n{text}", reply_markup=section_keyboard("quran"))
    elif section == "poetry":
        poet, text = random.choice(content.POETRY)
        await reply_text(f"🖋️ شعر — {poet}\n\n{text}", reply_markup=section_keyboard("poetry"))
    elif section == "quotes":
        await reply_text(f"💬 اقتباس\n\n{random.choice(content.QUOTES)}",
                         reply_markup=section_keyboard("quotes"))
    elif section == "avatars":
        buf = image_gen.make_avatar(name)
        if query:
            await query.message.reply_photo(photo=buf, caption=f"🖼️ افتار {name} ✦",
                                            reply_markup=section_keyboard("avatars"))
        else:
            await context.bot.send_photo(chat.id, photo=buf, caption=f"🖼️ افتار {name} ✦",
                                         reply_markup=section_keyboard("avatars"))
    elif section == "qif":
        buf = image_gen.make_edit_gif(random.choice(content.EDIT_TEXTS))
        if query:
            await query.message.reply_animation(animation=buf, caption="🎬 قيف ✦",
                                                reply_markup=section_keyboard("qif"))
        else:
            await context.bot.send_animation(chat.id, animation=buf, caption="🎬 قيف ✦",
                                             reply_markup=section_keyboard("qif"))
    elif section == "thread":
        title, text = random.choice(content.THREADS)
        await reply_text(f"🧵 {title}\n\n{text}", reply_markup=section_keyboard("thread"))
    elif section == "books":
        title, author, desc = random.choice(content.BOOKS)
        await reply_text(f"📚 {title}\n✍️ {author}\n{desc}", reply_markup=section_keyboard("books"))
    elif section == "walls":
        buf = image_gen.make_wallpaper(random.choice(content.QUOTES))
        if query:
            await query.message.reply_photo(photo=buf, caption="🌆 جدارية ✦",
                                            reply_markup=section_keyboard("walls"))
        else:
            await context.bot.send_photo(chat.id, photo=buf, caption="🌆 جدارية ✦",
                                         reply_markup=section_keyboard("walls"))
    elif section == "headers":
        buf = image_gen.make_header(random.choice(content.QUOTES))
        if query:
            await query.message.reply_photo(photo=buf, caption="🎨 هيدر ✦",
                                            reply_markup=section_keyboard("headers"))
        else:
            await context.bot.send_photo(chat.id, photo=buf, caption="🎨 هيدر ✦",
                                         reply_markup=section_keyboard("headers"))
    elif section == "tarab":
        await download_song(update, context, random.choice(content.SONGS))
    elif section == "songs":
        song = random.choice(content.SONGS)
        kb = InlineKeyboardMarkup([
            [InlineKeyboardButton("▶️ شغّلها (يوت)", callback_data="play:song"),
             InlineKeyboardButton("🔄 غيرها", callback_data="m:songs")],
            [InlineKeyboardButton("🔙 القائمة", callback_data="back")],
        ])
        await reply_text(f"🎵 {song}\n\nاضغط شغّلها لتحميلها.", reply_markup=kb)
    elif section == "stories":
        title, text = random.choice(content.STORIES)
        await reply_text(f"📖 قصة: {title}\n\n{text}", reply_markup=section_keyboard("stories"))
    elif section == "films":
        title, genre, desc = random.choice(content.FILMS)
        await reply_text(f"🎬 {title}\n🎭 {genre}\n{desc}", reply_markup=section_keyboard("films"))
    elif section == "memes":
        top, bottom = random.choice(content.MEMES)
        buf = image_gen.make_meme(top, bottom)
        if query:
            await query.message.reply_photo(photo=buf, caption="😂 ميمز ✦",
                                            reply_markup=section_keyboard("memes"))
        else:
            await context.bot.send_photo(chat.id, photo=buf, caption="😂 ميمز ✦",
                                         reply_markup=section_keyboard("memes"))
    elif section == "edits":
        buf = image_gen.make_edit_gif(random.choice(content.EDIT_TEXTS))
        if query:
            await query.message.reply_animation(animation=buf, caption="✂️ ايدت ✦",
                                                reply_markup=section_keyboard("edits"))
        else:
            await context.bot.send_animation(chat.id, animation=buf, caption="✂️ ايدت ✦",
                                             reply_markup=section_keyboard("edits"))


# ---------- معالج الأزرار ----------

async def on_callback(update, context):
    query = update.callback_query
    await query.answer()
    user = update.effective_user
    data = query.data or ""
    owner = bool(user and is_owner(user.id))

    if data == "back":
        await query.edit_message_text(
            f"أهلاً بك في بوت {get_bot_name()} ✦\nاختر من الأزرار بالأسفل 👇",
            reply_markup=main_menu(owner))
        return
    if data == "more":
        await query.edit_message_text("✨ مميزات اخرى — اختر 👇", reply_markup=more_menu())
        return
    if data.startswith("m:"):
        await send_section(update, context, data[2:])
        return
    if data == "play:song":
        await download_song(update, context, random.choice(content.SONGS))
        return
    if data == "more:points":
        await query.edit_message_text(
            f"🏆 نقاطك: {get_points(user.id)} نقطة\n"
            "العب نرد وخمن الرقم لزيادة نقاطك!",
            reply_markup=more_menu())
        return
    if data == "more:dice":
        await dice_game(update, context)
        return
    if data == "more:guess":
        await start_guess(update, context)
        return
    if data == "more:decorate":
        await query.edit_message_text(
            "✨ اكتب: زخرفة + الكلمة\nمثال: زخرفة سوبارو",
            reply_markup=more_menu())
        return
    if data == "more:yt":
        await query.edit_message_text(
            "🎵 اكتب: يوت + اسم الأغنية أو الرابط\nمثال: يوت أم كلثوم ألف ليلة وليلة",
            reply_markup=more_menu())
        return
    if data == "more:weather":
        await query.edit_message_text(
            "🌤️ اكتب: طقس + اسم المدينة\nمثال: طقس لندن",
            reply_markup=more_menu())
        return
    if data == "more:shorten":
        await query.edit_message_text(
            "🔗 اكتب: اختصار + الرابط\nمثال: اختصار https://example.com",
            reply_markup=more_menu())
        return
    if data == "more:translate":
        await query.edit_message_text(
            "🌐 اكتب: ترجمة + النص\nمثال: ترجمة hello world",
            reply_markup=more_menu())
        return
    if data == "more:check":
        await cmd_check(update, context)
        return
    if data == "more:cmds":
        await show_commands(update, context)
        return

    # أزرار المطوّر
    if data == "o:rename":
        if not owner:
            await query.answer("هذا الزر للمطوّر فقط 👑", show_alert=True)
            return
        AWAITING[user.id] = "name"
        await query.edit_message_text(
            f"✏️ تغيير اسم البوت\n\nالاسم الحالي: {get_bot_name()}\n"
            "أرسل الاسم الجديد الآن (أو اكتب إلغاء).")
        return
    if data == "o:stats":
        if not owner:
            await query.answer("هذا الزر للمطوّر فقط 👑", show_alert=True)
            return
        users = load_json(USERS_FILE, {})
        stats = load_json(STATS_FILE, {})
        await query.edit_message_text(
            f"📊 إحصائيات بوت {get_bot_name()}\n\n"
            f"👥 المستخدمون: {len(users)}\n"
            f"▶️ مرات البدء: {stats.get('starts', 0)}\n"
            f"💬 الرسائل: {stats.get('messages', 0)}\n"
            f"🎵 الأغاني المحملة: {stats.get('songs', 0)}\n"
            f"⏱️ شغال منذ: {uptime_str()}\n"
            f"📌 الإصدار: v{cfg.VERSION}",
            reply_markup=main_menu(True))
        return
    if data == "o:bc":
        if not owner:
            await query.answer("هذا الزر للمطوّر فقط 👑", show_alert=True)
            return
        AWAITING[user.id] = "broadcast"
        await query.edit_message_text(
            "📢 إذاعة رسالة\n\nأرسل نص الرسالة التي تريد إرسالها لكل مستخدمي البوت (أو اكتب إلغاء).")
        return
    if data == "o:prot":
        if not owner:
            await query.answer("هذا الزر للمطوّر فقط 👑", show_alert=True)
            return
        await query.edit_message_text(
            "🛡️ إعدادات الحماية\n\n"
            "أضف البوت لقروبك واجعله مشرفاً، ثم استخدم في القروب:\n"
            "قفل روابط / فتح روابط — قفل صور، فيديو، ملصقات، تحويل، وسائط\n"
            "منع كلمة + الكلمة — ترحيب + الرسالة — الحماية لعرض الحالة\n\n"
            "المشرف المجهول (يتحدث باسم القروب) تُقبل أوامره ويُستثنى من الحماية.",
            reply_markup=main_menu(True))
        return


# ---------- الألعاب والنقاط ----------

async def dice_game(update, context):
    msg = update.effective_message
    dice_msg = await msg.reply_dice()
    value = dice_msg.dice.value if dice_msg.dice else 0
    user = update.effective_user
    if value == 6:
        total = add_points(user.id, 20)
        await msg.reply_text(f"🎉 6! +20 نقطة — مجموعك: {total}")
    else:
        await msg.reply_text(f"🎲 طلع {value} — جرّب تاني، 6 تعطيك 20 نقطة!")


async def start_guess(update, context):
    chat = update.effective_chat
    user = update.effective_user
    GUESS_GAMES[(chat.id, user.id)] = random.randint(1, 20)
    msg = update.effective_message
    if update.callback_query:
        await update.callback_query.edit_message_text(
            "🔢 خمّن رقماً من 1 إلى 20\nأرسل رقمك في رسالة — الفوز يعطيك 50 نقطة!")
    else:
        await msg.reply_text("🔢 خمّن رقماً من 1 إلى 20\nأرسل رقمك في رسالة — الفوز يعطيك 50 نقطة!")


async def handle_guess_text(update, context, number):
    chat = update.effective_chat
    user = update.effective_user
    key = (chat.id, user.id)
    target = GUESS_GAMES.get(key)
    if target is None:
        return False
    msg = update.effective_message
    if number == target:
        total = add_points(user.id, 50)
        del GUESS_GAMES[key]
        await msg.reply_text(f"🎉 صح! الرقم كان {target} — +50 نقطة، مجموعك: {total}")
    elif number < target:
        await msg.reply_text("⬆️ أكبر من هيك!")
    else:
        await msg.reply_text("⬇️ أصغر من هيك!")
    return True


async def steal_points(update, context):
    msg = update.effective_message
    user = update.effective_user
    reply = msg.reply_to_message
    if not reply or not reply.from_user or reply.from_user.id == user.id:
        await msg.reply_text("😈 اكتب: سرقة بالرد على رسالة حدا تاني!")
        return
    victim = reply.from_user
    if random.random() < 0.30:
        add_points(user.id, -30)
        await msg.reply_text(f"🚨 انكشفت! غرامة 30 نقطة — سرقت من {display_name(victim)} وانمسكت!")
    else:
        amount = random.randint(10, 30)
        add_points(user.id, amount)
        add_points(victim.id, -amount)
        await msg.reply_text(f"😈 سرقت {amount} نقطة من {display_name(victim)} وما حدا انتبه!")


# ---------- أدوات ----------

def decorate_text(text):
    styles = {
        "مزخرف 1": "꧁" + text + "꧂",
        "مزخرف 2": "★ " + text + " ★",
        "مزخرف 3": "♛ " + text + " ♛",
        "عريض": "".join(chr(0x1D400 + ord(c) - 65) if "A" <= c <= "Z"
                         else chr(0x1D41A + ord(c) - 97) if "a" <= c <= "z" else c
                         for c in text),
        "مائل": "".join(chr(0x1D608 + ord(c) - 65) if "A" <= c <= "Z"
                        else chr(0x1D622 + ord(c) - 97) if "a" <= c <= "z" else c
                        for c in text),
    }
    out = []
    for name, styled in styles.items():
        out.append(f"{name}: {styled}")
    return "\n".join(out)


async def download_song(update, context, query):
    msg = update.effective_message
    chat = update.effective_chat
    status = await msg.reply_text(f"🎵 جارٍ تحميل: {query} ...")
    tmp = f"/tmp/subaru_song_{chat.id}_{int(time.time())}"
    try:
        subprocess.run(
            ["yt-dlp", "-x", "--audio-format", "mp3", "--audio-quality", "192K",
             "--max-filesize", "45M", "--no-playlist",
             "-o", tmp + ".%(ext)s", f"ytsearch1:{query}"],
            capture_output=True, timeout=120, check=False)
        mp3 = tmp + ".mp3"
        if not os.path.exists(mp3):
            await status.edit_text("❌ ما لقيت الأغنية أو التحميل فشل — جرّب اسم تاني.")
            return
        bump_stat("songs")
        await context.bot.send_audio(chat.id, audio=open(mp3, "rb"),
                                     title=query, performer="بوت سوبارو")
        await status.delete()
    except subprocess.TimeoutExpired:
        await status.edit_text("⏱️ التحميل أخذ وقت طويل — جرّب أغنية أقصر.")
    except Exception as e:
        await status.edit_text(f"❌ خطأ أثناء التحميل: {e}")
    finally:
        for ext in (".mp3", ".webm", ".m4a"):
            try:
                os.remove(tmp + ext)
            except OSError:
                pass


async def translate_text(update, context, text):
    msg = update.effective_message
    is_arabic = bool(re.search(r"[\u0600-\u06FF]", text))
    target = "en" if is_arabic else "ar"
    source = "ar" if is_arabic else "en"
    try:
        r = requests.get("https://api.mymemory.translated.net/get",
                         params={"q": text, "langpair": f"{source}|{target}"}, timeout=15)
        data = r.json()
        translated = data.get("responseData", {}).get("translatedText", "")
        if translated:
            await msg.reply_text(f"🌐 الترجمة:\n{translated}")
        else:
            await msg.reply_text("❌ ما قدرت أترجم هالنص.")
    except Exception:
        await msg.reply_text("❌ خدمة الترجمة غير متاحة حالياً.")


async def weather_info(update, context, city):
    msg = update.effective_message
    try:
        r = requests.get(f"https://wttr.in/{city}?format=j1", timeout=15)
        data = r.json()
        cur = data["current_condition"][0]
        area = data["nearest_area"][0]
        place = area["areaName"][0]["value"]
        await msg.reply_text(
            f"🌤️ طقس {place}\n"
            f"🌡️ الحرارة: {cur['temp_C']}°م (تشعر بـ {cur['FeelsLikeC']}°م)\n"
            f"☁️ الحالة: {cur['weatherDesc'][0]['value']}\n"
            f"💧 الرطوبة: {cur['humidity']}%\n"
            f"💨 الرياح: {cur['windspeedKmph']} كم/س")
    except Exception:
        await msg.reply_text("❌ ما لقيت هالمدينة — جرّب اسم مدينة تاني.")


async def shorten_url(update, context, url):
    msg = update.effective_message
    try:
        r = requests.get("https://is.gd/create.php",
                         params={"format": "simple", "url": url}, timeout=15)
        short = r.text.strip()
        if short.startswith("http"):
            await msg.reply_text(f"🔗 الرابط المختصر:\n{short}")
        else:
            await msg.reply_text("❌ الرابط غير صالح.")
    except Exception:
        await msg.reply_text("❌ خدمة الاختصار غير متاحة حالياً.")


async def qr_code(update, context, text):
    import qrcode
    msg = update.effective_message
    qr = qrcode.make(text)
    buf = io.BytesIO()
    qr.save(buf, format="PNG")
    buf.seek(0)
    await msg.reply_photo(photo=buf, caption="📷 رمز QR")


# ---------- الأوامر بدون بادئة (نص عادي) ----------

SECTION_WORDS = {
    "اذكار": "adhkar", "قران": "quran", "شعر": "poetry",
    "اقتباسات": "quotes", "افتارات": "avatars", "قيفات": "qif",
    "ثريد": "thread", "كتب": "books", "جداريات": "walls",
    "هيدرات": "headers", "اطربني": "tarab", "اغاني": "songs",
    "قصص": "stories", "افلام": "films", "ميمز": "memes", "ايدت": "edits",
}

LOCK_WORDS = {
    "روابط": "links", "تحويل": "forwards", "ملصقات": "stickers",
    "صور": "photos", "فيديو": "videos", "وسائط": "media",
    "فيضان": "flood", "ترحيب": "welcome",
}


def normalize_text(text):
    """يزيل / أو . من بداية الأمر إن وُجدت."""
    text = (text or "").strip()
    while text.startswith(("/", ".")):
        text = text[1:].strip()
    return text


async def text_router(update, context):
    """كل الأوامر تعمل بدون بادئة: كلمة عادية في رسالة."""
    msg = update.effective_message
    user = update.effective_user
    chat = update.effective_chat
    if not msg or not msg.text:
        return
    if user and user.is_bot:
        return
    text = normalize_text(msg.text)
    if not text:
        return
    bump_stat("messages")

    # لعبة التخمين: رد برقم
    if text.isdigit():
        if await handle_guess_text(update, context, int(text)):
            raise ApplicationHandlerStop
        return

    word = text.split()[0]
    rest = text[len(word):].strip()

    # أقسام المحتوى
    if text in SECTION_WORDS:
        await send_section(update, context, SECTION_WORDS[text])
        raise ApplicationHandlerStop
    if text in ("الاوامر", "الأوامر", "اوامر"):
        await show_commands(update, context)
        raise ApplicationHandlerStop
    if text in ("مميزات اخرى", "مميزات", "مميزات أخرى"):
        await msg.reply_text("✨ مميزات اخرى — اختر 👇", reply_markup=more_menu())
        raise ApplicationHandlerStop
    if text in ("القائمة", "الرئيسية", "رجوع", "البداية"):
        await msg.reply_text(f"أهلاً بك في بوت {get_bot_name()} ✦",
                             reply_markup=main_menu(bool(user and is_owner(user.id))))
        raise ApplicationHandlerStop
    if text == "فحص":
        await cmd_check(update, context)
        raise ApplicationHandlerStop
    if text == "نقاطي":
        await msg.reply_text(f"🏆 نقاطك: {get_points(user.id)} نقطة")
        raise ApplicationHandlerStop
    if text == "نرد":
        await dice_game(update, context)
        raise ApplicationHandlerStop
    if text in ("خمن", "لعبة رقم", "لعبة_رقم"):
        await start_guess(update, context)
        raise ApplicationHandlerStop
    if text == "سرقة":
        await steal_points(update, context)
        raise ApplicationHandlerStop

    # أوامر بنص إضافي
    if word == "يوت" and rest:
        await download_song(update, context, rest)
        raise ApplicationHandlerStop
    if word == "يوت":
        await msg.reply_text("🎵 اكتب: يوت + اسم الأغنية أو الرابط")
        raise ApplicationHandlerStop
    if word == "زخرفة" and rest:
        await msg.reply_text(f"✨ زخرفة «{rest}»:\n\n{decorate_text(rest)}")
        raise ApplicationHandlerStop
    if word == "طقس" and rest:
        await weather_info(update, context, rest)
        raise ApplicationHandlerStop
    if word == "ترجمة" and rest:
        await translate_text(update, context, rest)
        raise ApplicationHandlerStop
    if word == "اختصار" and rest:
        await shorten_url(update, context, rest)
        raise ApplicationHandlerStop
    if word == "افتار" and rest:
        buf = image_gen.make_avatar(rest)
        await msg.reply_photo(photo=buf, caption=f"🖼️ افتار {rest} ✦")
        raise ApplicationHandlerStop
    if word == "qr" and rest:
        await qr_code(update, context, rest)
        raise ApplicationHandlerStop

    # أوامر المشرفين (تعمل للمشرف العادي والمجهول باسم القروب)
    if word in ("قفل", "فتح"):
        if not await is_admin(update, context):
            await msg.reply_text("⛔ هذا الأمر للمشرفين فقط.")
            raise ApplicationHandlerStop
        if chat.type == "private":
            await msg.reply_text("🛡️ أوامر القفل تعمل داخل القروبات فقط.")
            raise ApplicationHandlerStop
        kind = LOCK_WORDS.get(rest)
        if rest == "الكل":
            for k in LOCK_NAMES:
                prot.set_lock(chat.id, k, word == "قفل")
            await msg.reply_text("🛡️ تم قفل كل شيء ✅" if word == "قفل" else "🔓 تم فتح كل شيء ✅")
        elif kind:
            prot.set_lock(chat.id, kind, word == "قفل")
            state = "مقفول 🔒" if word == "قفل" else "مفتوح 🔓"
            await msg.reply_text(f"🛡️ {LOCK_NAMES[kind]}: {state}")
        else:
            await msg.reply_text("استخدم: قفل روابط / صور / فيديو / ملصقات / تحويل / وسائط / الكل")
        raise ApplicationHandlerStop
    if word == "منع" and rest.startswith("كلمة "):
        if not await is_admin(update, context):
            raise ApplicationHandlerStop
        w = rest[5:].strip()
        if prot.add_banned_word(chat.id, w):
            await msg.reply_text(f"🚫 تم منع الكلمة: {w}")
        else:
            await msg.reply_text("الكلمة ممنوعة أصلاً أو غير صالحة.")
        raise ApplicationHandlerStop
    if word == "السماح" and rest.startswith("كلمة "):
        if not await is_admin(update, context):
            raise ApplicationHandlerStop
        w = rest[5:].strip()
        if prot.remove_banned_word(chat.id, w):
            await msg.reply_text(f"✅ تم السماح بالكلمة: {w}")
        else:
            await msg.reply_text("الكلمة غير موجودة في القائمة.")
        raise ApplicationHandlerStop
    if text == "الكلمات":
        if not await is_admin(update, context):
            raise ApplicationHandlerStop
        words = prot.get_settings(chat.id)["banned_words"]
        await msg.reply_text("🚫 الكلمات الممنوعة:\n" + ("\n".join(f"- {w}" for w in words) if words else "لا يوجد."))
        raise ApplicationHandlerStop
    if word == "ترحيب" and rest:
        if not await is_admin(update, context):
            raise ApplicationHandlerStop
        s = prot.get_settings(chat.id)
        s["welcome_text"] = rest
        prot.save_settings(chat.id, s)
        await msg.reply_text("👋 تم حفظ رسالة الترحيب.")
        raise ApplicationHandlerStop
    if text == "الحماية":
        if not await is_admin(update, context):
            raise ApplicationHandlerStop
        s = prot.get_settings(chat.id)
        lines = [f"{LOCK_NAMES[k]}: {'🔒 مقفول' if v else '🔓 مفتوح'}" for k, v in s["locks"].items()]
        await msg.reply_text("🛡️ حالة الحماية:\n\n" + "\n".join(lines) +
                             f"\n\n🚫 كلمات ممنوعة: {len(s['banned_words'])}")
        raise ApplicationHandlerStop
    if word == "قول" and rest:
        if not await is_admin(update, context):
            await msg.reply_text("⛔ هذا الأمر للمشرفين فقط.")
            raise ApplicationHandlerStop
        try:
            await msg.delete()
        except Exception:
            pass
        await context.bot.send_message(chat.id, rest)
        raise ApplicationHandlerStop
    if text in ("طرد", "كتم", "تحذير", "تثبيت") and msg.reply_to_message:
        await admin_action(update, context, text)
        raise ApplicationHandlerStop

    # رسالة غير معروفة في الخاص: أظهر القائمة
    if chat.type == "private":
        await msg.reply_text(f"أهلاً بك في بوت {get_bot_name()} ✦\nاختر من الأزرار 👇",
                             reply_markup=main_menu(bool(user and is_owner(user.id))))


# ---------- إجراءات المشرفين ----------

async def admin_action(update, context, action):
    msg = update.effective_message
    chat = update.effective_chat
    if not await is_admin(update, context):
        await msg.reply_text("⛔ هذا الأمر للمشرفين فقط.")
        return
    reply = msg.reply_to_message
    target = reply.from_user if reply else None
    if not target or target.is_bot:
        await msg.reply_text("❌ استخدم الأمر بالرد على رسالة الشخص.")
        return
    try:
        if action == "طرد":
            await context.bot.ban_chat_member(chat.id, target.id)
            await context.bot.unban_chat_member(chat.id, target.id)
            await msg.reply_text(f"👢 تم طرد {display_name(target)}")
        elif action == "كتم":
            until = datetime.now(timezone.utc) + timedelta(hours=1)
            await context.bot.restrict_chat_member(
                chat.id, target.id,
                permissions=ChatPermissions(can_send_messages=False),
                until_date=until)
            await msg.reply_text(f"🔇 تم كتم {display_name(target)} لمدة ساعة")
        elif action == "تحذير":
            count = prot.add_warn(chat.id, target.id)
            max_w = prot.get_settings(chat.id)["max_warns"]
            if count >= max_w:
                await context.bot.ban_chat_member(chat.id, target.id)
                prot.clear_warns(chat.id, target.id)
                await msg.reply_text(f"🚫 {display_name(target)} وصل {max_w} تحذيرات — تم حظره")
            else:
                await msg.reply_text(f"⚠️ تحذير {count}/{max_w} لـ {display_name(target)}")
        elif action == "تثبيت":
            await context.bot.pin_chat_message(chat.id, reply.message_id)
            await msg.reply_text("📌 تم تثبيت الرسالة")
    except Exception as e:
        await msg.reply_text(f"❌ ما قدرت أنفذ الأمر (تأكد أن البوت مشرف): {e}")


# ---------- إدخالات بانتظار رد (تغيير الاسم / الإذاعة) ----------

async def capture_input(update, context):
    """يلتقط الردود الخاصة بالمطوّر: اسم جديد للبوت أو نص إذاعة."""
    user = update.effective_user
    msg = update.effective_message
    if not user or user.id not in AWAITING:
        return
    kind = AWAITING.pop(user.id)
    text = (msg.text or "").strip()
    if text == "إلغاء":
        await msg.reply_text("تم الإلغاء.", reply_markup=main_menu(True))
        raise ApplicationHandlerStop
    if kind == "name":
        if len(text) > 50:
            text = text[:50]
        set_bot_name(text)
        await msg.reply_text(f"✅ صار اسم البوت: {text}\n\nهذا الاسم يظهر داخل قوائم ورسائل البوت. "
                             "لتغيير الاسم الظاهر في ملف البوت على تيليجرام استخدم @BotFather ← /setname.",
                             reply_markup=main_menu(True))
    elif kind == "broadcast":
        users = load_json(USERS_FILE, {})
        sent = 0
        for uid in list(users):
            try:
                await context.bot.send_message(int(uid), f"📢 من بوت {get_bot_name()}:\n\n{text}")
                sent += 1
            except Exception:
                pass
        await msg.reply_text(f"📢 تمت الإذاعة إلى {sent} مستخدم.", reply_markup=main_menu(True))
    raise ApplicationHandlerStop


# ---------- الحماية (تعمل قبل كل المعالجات) ----------

async def delete_notice_later(context):
    try:
        await context.bot.delete_message(context.job.data["chat_id"],
                                         context.job.data["message_id"])
    except Exception:
        pass


async def protect_message(update, context):
    """يفحص كل رسالة قروب: أقفال، كلمات ممنوعة، فيضان. المشرف المجهول مستثنى."""
    msg = update.effective_message
    chat = update.effective_chat
    user = update.effective_user
    if not msg or not chat:
        return
    if user and user.id == context.bot.id:
        return
    # مشرف مجهول يتحدث باسم القروب أو منشور قناة مرتبطة: مسموح
    if msg.sender_chat:
        return
    if user and is_owner(user.id):
        return
    if user and await is_admin(update, context):
        return

    settings = prot.get_settings(chat.id)
    reason = prot.check_message(chat.id, settings, msg)
    if reason:
        try:
            await msg.delete()
        except Exception:
            pass
        try:
            notice = await context.bot.send_message(
                chat.id, f"🚫 تم حذف رسالة: {reason}")
            context.job_queue.run_once(delete_notice_later, 5,
                                       data={"chat_id": chat.id, "message_id": notice.message_id})
        except Exception:
            pass
        raise ApplicationHandlerStop

    if settings["locks"].get("flood") and prot.check_flood(chat.id, user.id if user else 0):
        prot.reset_flood(chat.id, user.id if user else 0)
        try:
            await msg.delete()
        except Exception:
            pass
        try:
            until = datetime.now(timezone.utc) + timedelta(minutes=5)
            await context.bot.restrict_chat_member(
                chat.id, user.id, permissions=ChatPermissions(can_send_messages=False),
                until_date=until)
            notice = await context.bot.send_message(
                chat.id, f"🔇 {display_name(user)} أرسل رسائل كثيرة بسرعة — كتم 5 دقائق.")
            context.job_queue.run_once(delete_notice_later, 8,
                                       data={"chat_id": chat.id, "message_id": notice.message_id})
        except Exception:
            pass
        raise ApplicationHandlerStop
    bump_stat("messages")


async def welcome_new(update, context):
    chat = update.effective_chat
    settings = prot.get_settings(chat.id)
    if not settings["locks"].get("welcome"):
        return
    for member in update.effective_message.new_chat_members:
        if member.is_bot:
            continue
        text = settings.get("welcome_text") or (
            "👋 أهلاً {name} في قروب {group}!\n"
            "اكتب: الاوامر لعرض أوامر بوت سوبارو ✦")
        text = text.replace("{name}", display_name(member)).replace("{group}", chat.title or "")
        await context.bot.send_message(chat.id, text)


# ---------- أوامر / الإنجليزية ----------

async def slash_yt(update, context):
    q = " ".join(context.args)
    if not q:
        await update.effective_message.reply_text("استخدم: /yt + اسم الأغنية")
        return
    await download_song(update, context, q)


async def slash_points(update, context):
    await update.effective_message.reply_text(
        f"🏆 نقاطك: {get_points(update.effective_user.id)} نقطة")


async def slash_broadcast(update, context):
    if not is_owner(update.effective_user.id):
        return
    text = " ".join(context.args)
    if not text:
        await update.effective_message.reply_text("استخدم: /broadcast + الرسالة")
        return
    users = load_json(USERS_FILE, {})
    sent = 0
    for uid in list(users):
        try:
            await context.bot.send_message(int(uid), f"📢 من بوت {get_bot_name()}:\n\n{text}")
            sent += 1
        except Exception:
            pass
    await update.effective_message.reply_text(f"📢 تمت الإذاعة إلى {sent} مستخدم.")


async def slash_stats(update, context):
    if not is_owner(update.effective_user.id):
        return
    users = load_json(USERS_FILE, {})
    stats = load_json(STATS_FILE, {})
    await update.effective_message.reply_text(
        f"📊 إحصائيات بوت {get_bot_name()}\n\n"
        f"👥 المستخدمون: {len(users)}\n"
        f"▶️ مرات البدء: {stats.get('starts', 0)}\n"
        f"💬 الرسائل: {stats.get('messages', 0)}\n"
        f"🎵 الأغاني: {stats.get('songs', 0)}\n"
        f"⏱️ شغال منذ: {uptime_str()}")


# ---------- النشر المجدول ----------

async def send_scheduled(context):
    data = context.job.data
    try:
        await context.bot.send_message(data["chat_id"], data["text"])
    except Exception:
        pass


def restore_schedules(app):
    for sch in load_json(SCHEDULES_FILE, []):
        app.job_queue.run_repeating(
            send_scheduled, interval=sch["minutes"] * 60, first=sch["minutes"] * 60,
            name=f"sch_{sch['id']}",
            data={"chat_id": sch["chat_id"], "text": sch["text"]})


async def cmd_schedule(update, context):
    msg = update.effective_message
    chat = update.effective_chat
    if not await is_admin(update, context):
        await msg.reply_text("⛔ النشر المجدول للمشرفين فقط.")
        return
    if len(context.args) < 2 or not context.args[0].isdigit():
        await msg.reply_text("استخدم: /schedule + الدقائق + الرسالة\nمثال: /schedule 60 صباح الخير")
        return
    minutes = int(context.args[0])
    if minutes < 5:
        await msg.reply_text("⏱️ أقل مدة 5 دقائق.")
        return
    text = " ".join(context.args[1:])
    sch_id = int(time.time())
    schedules = load_json(SCHEDULES_FILE, [])
    schedules.append({"id": sch_id, "chat_id": chat.id, "minutes": minutes,
                      "text": text, "created_by": update.effective_user.id})
    save_json(SCHEDULES_FILE, schedules)
    context.job_queue.run_repeating(
        send_scheduled, interval=minutes * 60, first=minutes * 60,
        name=f"sch_{sch_id}", data={"chat_id": chat.id, "text": text})
    await msg.reply_text(f"📅 تمت الجدولة كل {minutes} دقيقة (معرّف: {sch_id})")


async def cmd_schedules(update, context):
    msg = update.effective_message
    if not await is_admin(update, context):
        return
    schedules = [s for s in load_json(SCHEDULES_FILE, [])
                 if s["chat_id"] == update.effective_chat.id]
    if not schedules:
        await msg.reply_text("📅 لا توجد نشرات مجدولة في هذا القروب.")
        return
    lines = [f"• {s['id']} — كل {s['minutes']} دقيقة: {s['text'][:40]}" for s in schedules]
    await msg.reply_text("📅 النشرات المجدولة:\n\n" + "\n".join(lines) +
                         "\n\nللإيقاف: /unschedule + المعرّف")


async def cmd_unschedule(update, context):
    msg = update.effective_message
    if not await is_admin(update, context):
        return
    if not context.args:
        await msg.reply_text("استخدم: /unschedule + المعرّف")
        return
    schedules = load_json(SCHEDULES_FILE, [])
    if context.args[0] == "all":
        for sch in schedules:
            for job in context.job_queue.get_jobs_by_name(f"sch_{sch['id']}"):
                job.schedule_removal()
        save_json(SCHEDULES_FILE, [])
        await msg.reply_text("🛑 تم إيقاف كل النشرات.")
        return
    try:
        sch_id = int(context.args[0])
    except ValueError:
        return
    schedules = [s for s in schedules if s["id"] != sch_id]
    save_json(SCHEDULES_FILE, schedules)
    for job in context.job_queue.get_jobs_by_name(f"sch_{sch_id}"):
        job.schedule_removal()
    await msg.reply_text(f"🛑 تم إيقاف النشرة {sch_id}.")


# ---------- خادم الصحة (لـ Render) ----------

def run_health():
    from flask import Flask
    app = Flask("subaru-bot")

    @app.route("/")
    def ok():
        return "OK - Subaru Bot is running", 200

    port = int(os.environ.get("PORT", "10000"))
    app.run(host="0.0.0.0", port=port)


async def error_handler(update, context):
    print(f"⚠️ خطأ: {context.error}")


def main():
    if not cfg.BOT_TOKEN:
        print("❌ BOT_TOKEN غير مضبوط — ضع التوكن في .env أو متغيرات البيئة.")
        return
    threading.Thread(target=run_health, daemon=True).start()
    app = Application.builder().token(cfg.BOT_TOKEN).build()

    # المجموعة 0: تعمل أولاً (التقاط إدخالات المطوّر + الحماية)
    app.add_handler(MessageHandler(
        filters.ChatType.PRIVATE & filters.TEXT & ~filters.COMMAND, capture_input), group=0)
    app.add_handler(MessageHandler(
        filters.ChatType.GROUPS & ~filters.StatusUpdate.ALL, protect_message), group=0)

    # المجموعة 1: الأوامر والأزرار والراوتر النصي
    app.add_handler(CommandHandler("start", cmd_start))
    app.add_handler(CommandHandler("help", show_commands))
    app.add_handler(CommandHandler("check", cmd_check))
    app.add_handler(CommandHandler("yt", slash_yt))
    app.add_handler(CommandHandler("tarab", lambda u, c: send_section(u, c, "tarab")))
    app.add_handler(CommandHandler("dice", dice_game))
    app.add_handler(CommandHandler("points", slash_points))
    app.add_handler(CommandHandler("guess", start_guess))
    app.add_handler(CommandHandler("broadcast", slash_broadcast))
    app.add_handler(CommandHandler("stats", slash_stats))
    app.add_handler(CommandHandler("schedule", cmd_schedule))
    app.add_handler(CommandHandler("schedules", cmd_schedules))
    app.add_handler(CommandHandler("unschedule", cmd_unschedule))
    app.add_handler(CallbackQueryHandler(on_callback))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, text_router))

    # الترحيب بالأعضاء الجدد
    app.add_handler(MessageHandler(filters.StatusUpdate.NEW_CHAT_MEMBERS, welcome_new))

    app.add_error_handler(error_handler)
    restore_schedules(app)
    print(f"✦ بوت {get_bot_name()} v{cfg.VERSION} يعمل الآن...")
    app.run_polling()


if __name__ == "__main__":
    main()


