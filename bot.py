import logging
import os
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application, CommandHandler, CallbackQueryHandler,
    MessageHandler, filters, ContextTypes, ConversationHandler
)
from config import *
from database import Database

# Logging
logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO
)
logger = logging.getLogger(__name__)

# States
WAITING_RECEIPT = 1

db = Database()

# ─────────────────────────────────────────
# /start
# ─────────────────────────────────────────
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    db.add_user(user.id, user.username or "", user.first_name or "")

    text = (
        f"🔐 *به PrimeLink خوش اومدی، {user.first_name}!*\n\n"
        "⚡ سرویس VPN پریمیوم با سرعت بالا و پایداری عالی\n\n"
        "از منوی زیر یه گزینه انتخاب کن 👇"
    )
    keyboard = [
        [InlineKeyboardButton("🛒 خرید VPN", callback_data="buy")],
        [InlineKeyboardButton("👤 حساب من", callback_data="account"),
         InlineKeyboardButton("📞 پشتیبانی", callback_data="support")],
    ]
    await update.message.reply_text(
        text,
        parse_mode="Markdown",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )

# ─────────────────────────────────────────
# منوی خرید
# ─────────────────────────────────────────
async def buy_menu(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    text = (
        "🛒 *خرید سرویس VPN*\n\n"
        "پلن مورد نظرت رو انتخاب کن:\n\n"
        "━━━━━━━━━━━━━━━\n"
    )
    for key, plan in PLANS.items():
        text += f"*{plan['name']}* — {plan['price']:,} تومان\n"
    text += "━━━━━━━━━━━━━━━"

    keyboard = [[InlineKeyboardButton(
        f"{p['name']} — {p['price']:,} تومان", callback_data=f"plan_{k}"
    )] for k, p in PLANS.items()]
    keyboard.append([InlineKeyboardButton("🔙 بازگشت", callback_data="back_start")])

    await query.edit_message_text(
        text, parse_mode="Markdown",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )

# ─────────────────────────────────────────
# انتخاب پلن → نمایش شماره کارت
# ─────────────────────────────────────────
async def select_plan(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    plan_key = query.data.replace("plan_", "")
    plan = PLANS.get(plan_key)
    if not plan:
        return

    context.user_data["selected_plan"] = plan_key

    text = (
        f"💳 *پرداخت — {plan['name']}*\n\n"
        f"مبلغ: *{plan['price']:,} تومان*\n\n"
        "━━━━━━━━━━━━━━━\n"
        f"شماره کارت:\n`{CARD_NUMBER}`\n"
        f"به نام: *{CARD_OWNER}*\n"
        "━━━━━━━━━━━━━━━\n\n"
        "✅ بعد از واریز، *تصویر رسید* رو اینجا بفرست."
    )
    keyboard = [[InlineKeyboardButton("❌ انصراف", callback_data="buy")]]
    await query.edit_message_text(
        text, parse_mode="Markdown",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )
    return WAITING_RECEIPT

# ─────────────────────────────────────────
# دریافت رسید
# ─────────────────────────────────────────
async def receive_receipt(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    plan_key = context.user_data.get("selected_plan", "unknown")
    plan = PLANS.get(plan_key, {"name": "نامشخص", "price": 0})

    order_id = db.create_order(user.id, plan_key, plan["price"])

    # ارسال به ادمین
    admin_text = (
        f"🔔 *سفارش جدید — #{order_id}*\n\n"
        f"👤 کاربر: [{user.first_name}](tg://user?id={user.id})\n"
        f"🆔 آیدی: `{user.id}`\n"
        f"📦 پلن: *{plan['name']}*\n"
        f"💰 مبلغ: *{plan['price']:,} تومان*\n\n"
        "━━━━━━━━━━━━━━━\n"
        "برای تأیید یا رد:"
    )
    admin_keyboard = InlineKeyboardMarkup([
        [
            InlineKeyboardButton("✅ تأیید", callback_data=f"approve_{order_id}_{user.id}"),
            InlineKeyboardButton("❌ رد", callback_data=f"reject_{order_id}_{user.id}")
        ]
    ])

    try:
        if update.message.photo:
            await context.bot.send_photo(
                ADMIN_ID, update.message.photo[-1].file_id,
                caption=admin_text, parse_mode="Markdown",
                reply_markup=admin_keyboard
            )
        elif update.message.document:
            await context.bot.send_document(
                ADMIN_ID, update.message.document.file_id,
                caption=admin_text, parse_mode="Markdown",
                reply_markup=admin_keyboard
            )
        else:
            await context.bot.send_message(
                ADMIN_ID,
                admin_text + f"\n\n📝 پیام کاربر: {update.message.text}",
                parse_mode="Markdown",
                reply_markup=admin_keyboard
            )
    except Exception as e:
        logger.error(f"Error sending to admin: {e}")

    await update.message.reply_text(
        "✅ *رسید دریافت شد!*\n\n"
        f"شماره سفارش: `#{order_id}`\n\n"
        "⏳ در حال بررسی توسط تیم ما هستی.\n"
        "معمولاً ظرف *چند دقیقه* کانفیگت ارسال میشه 🚀",
        parse_mode="Markdown"
    )
    return ConversationHandler.END

# ─────────────────────────────────────────
# ادمین: تأیید سفارش
# ─────────────────────────────────────────
async def approve_order(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    if query.from_user.id != ADMIN_ID:
        await query.answer("❌ دسترسی ندارید.", show_alert=True)
        return
    await query.answer()

    parts = query.data.split("_")
    order_id, user_id = int(parts[1]), int(parts[2])
    db.update_order_status(order_id, "approved")

    await query.edit_message_reply_markup(reply_markup=None)
    await query.message.reply_text(
        f"✅ سفارش #{order_id} تأیید شد.\n\n"
        "📤 حالا کانفیگ VPN رو برای کاربر بفرست.\n"
        f"آیدی کاربر: `{user_id}`",
        parse_mode="Markdown"
    )

    await context.bot.send_message(
        user_id,
        "🎉 *پرداخت تأیید شد!*\n\n"
        f"شماره سفارش: `#{order_id}`\n\n"
        "⏳ کانفیگ VPN رو الان برات آماده می‌کنیم و ارسال می‌کنیم...\n\n"
        "🔐 *PrimeLink — Premium VPN Service*",
        parse_mode="Markdown"
    )

# ─────────────────────────────────────────
# ادمین: رد سفارش
# ─────────────────────────────────────────
async def reject_order(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    if query.from_user.id != ADMIN_ID:
        await query.answer("❌ دسترسی ندارید.", show_alert=True)
        return
    await query.answer()

    parts = query.data.split("_")
    order_id, user_id = int(parts[1]), int(parts[2])
    db.update_order_status(order_id, "rejected")

    await query.edit_message_reply_markup(reply_markup=None)
    await query.message.reply_text(f"❌ سفارش #{order_id} رد شد.")

    await context.bot.send_message(
        user_id,
        "❌ *پرداخت تأیید نشد.*\n\n"
        f"شماره سفارش: `#{order_id}`\n\n"
        "لطفاً مجدداً رسید ارسال کن یا با پشتیبانی تماس بگیر.\n\n"
        f"📞 پشتیبانی: {SUPPORT_USERNAME}",
        parse_mode="Markdown"
    )

# ─────────────────────────────────────────
# حساب من
# ─────────────────────────────────────────
async def account(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    user = query.from_user
    orders = db.get_user_orders(user.id)

    text = f"👤 *حساب کاربری*\n\nنام: {user.first_name}\n🆔 آیدی: `{user.id}`\n\n"
    if orders:
        text += "📋 *سفارشات اخیر:*\n"
        for o in orders[-5:]:
            status_emoji = {"pending": "⏳", "approved": "✅", "rejected": "❌"}.get(o[3], "❓")
            text += f"{status_emoji} #{o[0]} — {o[2]} — {o[4]}\n"
    else:
        text += "هنوز سفارشی ثبت نکردی."

    keyboard = [[InlineKeyboardButton("🔙 بازگشت", callback_data="back_start")]]
    await query.edit_message_text(text, parse_mode="Markdown",
                                   reply_markup=InlineKeyboardMarkup(keyboard))

# ─────────────────────────────────────────
# پشتیبانی
# ─────────────────────────────────────────
async def support(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    text = (
        "📞 *پشتیبانی PrimeLink*\n\n"
        f"برای ارتباط با تیم پشتیبانی:\n👉 {SUPPORT_USERNAME}\n\n"
        "⏰ ساعات پاسخگویی: همه روزه ۹ تا ۲۴"
    )
    keyboard = [[InlineKeyboardButton("🔙 بازگشت", callback_data="back_start")]]
    await query.edit_message_text(text, parse_mode="Markdown",
                                   reply_markup=InlineKeyboardMarkup(keyboard))

# ─────────────────────────────────────────
# بازگشت به منوی اصلی
# ─────────────────────────────────────────
async def back_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    user = query.from_user
    text = (
        f"🔐 *PrimeLink — Premium VPN Service*\n\n"
        "⚡ سرعت بالا | 🔒 امنیت کامل | 🌍 سرورهای متعدد\n\n"
        "از منوی زیر یه گزینه انتخاب کن 👇"
    )
    keyboard = [
        [InlineKeyboardButton("🛒 خرید VPN", callback_data="buy")],
        [InlineKeyboardButton("👤 حساب من", callback_data="account"),
         InlineKeyboardButton("📞 پشتیبانی", callback_data="support")],
    ]
    await query.edit_message_text(text, parse_mode="Markdown",
                                   reply_markup=InlineKeyboardMarkup(keyboard))

# ─────────────────────────────────────────
# پنل آمار ادمین
# ─────────────────────────────────────────
async def admin_stats(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != ADMIN_ID:
        return
    stats = db.get_stats()
    text = (
        "📊 *آمار PrimeLink*\n\n"
        f"👥 کل کاربران: *{stats['users']}*\n"
        f"📦 کل سفارشات: *{stats['orders']}*\n"
        f"✅ تأیید شده: *{stats['approved']}*\n"
        f"⏳ در انتظار: *{stats['pending']}*\n"
        f"❌ رد شده: *{stats['rejected']}*\n"
        f"💰 درآمد تأیید شده: *{stats['revenue']:,} تومان*"
    )
    await update.message.reply_text(text, parse_mode="Markdown")

# ─────────────────────────────────────────
# Main
# ─────────────────────────────────────────
def main():
    app = Application.builder().token(BOT_TOKEN).build()

    conv_handler = ConversationHandler(
        entry_points=[CallbackQueryHandler(select_plan, pattern="^plan_")],
        states={
            WAITING_RECEIPT: [
                MessageHandler(filters.PHOTO | filters.Document.ALL | filters.TEXT & ~filters.COMMAND, receive_receipt)
            ]
        },
        fallbacks=[CallbackQueryHandler(buy_menu, pattern="^buy$")],
    )

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("stats", admin_stats))
    app.add_handler(conv_handler)
    app.add_handler(CallbackQueryHandler(buy_menu, pattern="^buy$"))
    app.add_handler(CallbackQueryHandler(account, pattern="^account$"))
    app.add_handler(CallbackQueryHandler(support, pattern="^support$"))
    app.add_handler(CallbackQueryHandler(back_start, pattern="^back_start$"))
    app.add_handler(CallbackQueryHandler(approve_order, pattern="^approve_"))
    app.add_handler(CallbackQueryHandler(reject_order, pattern="^reject_"))

    logger.info("🚀 PrimeLink Bot started!")
    app.run_polling(drop_pending_updates=True)

if __name__ == "__main__":
    main()
