import os
import logging
from datetime import datetime
from io import BytesIO
import requests
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, CommandHandler, MessageHandler, CallbackQueryHandler, ContextTypes, filters
import google.generativeai as genai
from PIL import Image, ImageEnhance

# ========== الإعدادات ==========
BOT_TOKEN = os.environ.get("BOT_TOKEN")
GEMINI_KEY = os.environ.get("GEMINI_KEY")
ADMIN_ID = int(os.environ.get("ADMIN_ID"))

# إعداد Gemini
genai.configure(api_key=GEMINI_KEY)
gemini = genai.GenerativeModel('gemini-pro')

# إعداد السجلات
logging.basicConfig(
    format='%(asctime)s - %(levelname)s - %(message)s',
    level=logging.INFO
)
logger = logging.getLogger(__name__)

# تخزين الجلسات (بسيط)
sessions = {}

# ========== وظائف الذكاء الاصطناعي ==========

def ask_ai(message, history):
    """التحدث مع الذكاء الاصطناعي"""
    try:
        # بناء سياق المحادثة
        context = "\n".join([f"{m['role']}: {m['msg']}" for m in history[-4:]])
        
        prompt = f"""أنت مصمم شعارات محترف ومساعد ذكي.

مهمتك:
- اطرح 4 أسئلة فقط لفهم احتياجات العميل
- الأسئلة: نوع النشاط، النمط المفضل، الألوان، نوع الشعار
- كن مختصراً (2-3 أسطر فقط)
- استخدم الإيموجي
- عند جمع كل المعلومات، قل بالضبط: "✅ جاهز للتصميم"

المحادثة السابقة:
{context}

رسالة العميل الجديدة: {message}

ردك الآن:"""
        
        response = gemini.generate_content(prompt)
        text = response.text
        
        # فحص الجاهزية
        ready = "✅ جاهز" in text or "جاهز للتصميم" in text
        
        return {"text": text, "ready": ready}
        
    except Exception as e:
        logger.error(f"خطأ في الذكاء الاصطناعي: {e}")
        return {"text": "عذراً، حدث خطأ. حاول مرة أخرى.", "ready": False}


def get_design_specs(history):
    """استخراج مواصفات التصميم من المحادثة"""
    try:
        # تجميع المحادثة
        conversation = "\n".join([f"{m['role']}: {m['msg']}" for m in history])
        
        prompt = f"""من المحادثة التالية، استخرج مواصفات التصميم:

{conversation}

اكتب الملخص بهذا الشكل:
- النشاط التجاري: ...
- النمط: ...
- الألوان المفضلة: ...
- نوع الشعار: ...

كن دقيقاً ومختصراً."""
        
        response = gemini.generate_content(prompt)
        return response.text
        
    except Exception as e:
        logger.error(f"خطأ في الاستخراج: {e}")
        return "فشل استخراج المواصفات"


def create_image_prompt(specs):
    """إنشاء prompt لتوليد الصورة"""
    try:
        prompt = f"""بناءً على المواصفات التالية:
{specs}

اكتب prompt احترافي بالإنجليزية فقط لتوليد شعار:
- استخدم كلمات: minimalist logo, vector art, flat design, professional
- أضف: clean, simple, centered composition
- لا تذكر نصوص: no text, no letters, no words

اكتب الـ Prompt فقط (بالإنجليزية) بدون أي شرح:"""
        
        response = gemini.generate_content(prompt)
        return response.text.strip()
        
    except Exception as e:
        logger.error(f"خطأ في إنشاء prompt: {e}")
        return "professional minimalist logo design, vector art, clean, simple"


# ========== توليد الصور ==========

def generate_logo(prompt):
    """توليد شعار باستخدام Pollinations.ai (مجاني 100%)"""
    try:
        # تحسين الـ prompt
        enhanced_prompt = f"{prompt}, professional logo design, vector art style, centered composition, solid color background, high quality, award winning, trending on dribbble, masterpiece"
        
        # بناء الرابط
        url = f"https://image.pollinations.ai/prompt/{requests.utils.quote(enhanced_prompt)}"
        
        params = {
            "width": 1024,
            "height": 1024,
            "nologo": "true",
            "enhance": "true"
        }
        
        logger.info(f"توليد صورة: {enhanced_prompt[:80]}...")
        
        # إرسال الطلب
        response = requests.get(url, params=params, timeout=90)
        
        if response.status_code == 200:
            # فتح الصورة
            image = Image.open(BytesIO(response.content))
            
            # تحسين جودة الصورة
            sharpness = ImageEnhance.Sharpness(image)
            image = sharpness.enhance(1.5)
            
            contrast = ImageEnhance.Contrast(image)
            image = contrast.enhance(1.2)
            
            return {"success": True, "image": image, "prompt": enhanced_prompt}
        else:
            return {"success": False, "error": f"خطأ في الخادم: {response.status_code}"}
            
    except Exception as e:
        logger.error(f"خطأ في توليد الصورة: {e}")
        return {"success": False, "error": str(e)}


# ========== معالجات البوت ==========

async def start_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """عند إرسال /start"""
    user = update.effective_user
    user_id = user.id
    
    # إنشاء جلسة جديدة
    sessions[user_id] = {
        "conversation": [],
        "created_at": datetime.now().isoformat()
    }
    
    # رسالة الترحيب
    welcome_text = f"""🎨 أهلاً وسهلاً {user.first_name}!

أنا مساعدك الذكي لتصميم الشعارات الاحترافية 🤖

سأساعدك في إنشاء شعار مميز لنشاطك التجاري من خلال بعض الأسئلة البسيطة.

✨ ماذا ستحصل؟
• شعار احترافي بالذكاء الاصطناعي
• نسخة عالية الجودة
• مراجعة من مصمم محترف

⏱️ المدة: 10-15 دقيقة فقط

هل أنت جاهز للبدء؟"""
    
    keyboard = [
        [InlineKeyboardButton("✅ نعم، لنبدأ الآن!", callback_data="start_design")],
        [InlineKeyboardButton("ℹ️ معلومات أكثر", callback_data="info")]
    ]
    
    await update.message.reply_text(
        welcome_text,
        reply_markup=InlineKeyboardMarkup(keyboard)
    )
    
    # إشعار للمصمم (أنت)
    try:
        await context.bot.send_message(
            chat_id=ADMIN_ID,
            text=f"🔔 عميل جديد!\n\n"
                 f"👤 الاسم: {user.first_name} {user.last_name or ''}\n"
                 f"🆔 Username: @{user.username or 'بدون'}\n"
                 f"🔢 User ID: {user_id}"
        )
    except:
        pass


async def handle_text_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """معالجة الرسائل النصية من المستخدم"""
    user_id = update.effective_user.id
    message_text = update.message.text
    
    # التحقق من وجود جلسة
    if user_id not in sessions:
        await update.message.reply_text("⚠️ الرجاء البدء بإرسال /start أولاً")
        return
    
    session = sessions[user_id]
    
    # حفظ رسالة المستخدم
    session["conversation"].append({
        "role": "مستخدم",
        "msg": message_text
    })
    
    # الحصول على رد من الذكاء الاصطناعي
    ai_response = ask_ai(message_text, session["conversation"])
    
    # إرسال الرد للمستخدم
    await update.message.reply_text(ai_response["text"])
    
    # حفظ رد الذكاء
    session["conversation"].append({
        "role": "مساعد",
        "msg": ai_response["text"]
    })
    
    # إذا اكتملت المعلومات
    if ai_response["ready"]:
        await update.message.reply_text(
            "⏳ ممتاز! جمعت كل المعلومات المطلوبة.\n"
            "الآن سأرسل طلبك للمصمم للمراجعة والموافقة..."
        )
        
        # استخراج المواصفات
        specs = get_design_specs(session["conversation"])
        session["specs"] = specs
        
        # إرسال للمصمم (أنت)
        keyboard = [
            [InlineKeyboardButton("✅ موافق - ابدأ التصميم", callback_data=f"approve_{user_id}")],
            [InlineKeyboardButton("❌ رفض الطلب", callback_data=f"reject_{user_id}")]
        ]
        
        try:
            await context.bot.send_message(
                chat_id=ADMIN_ID,
                text=f"📋 **طلب تصميم جديد**\n\n"
                     f"👤 العميل: {update.effective_user.first_name}\n"
                     f"🆔 User ID: {user_id}\n\n"
                     f"📝 **المواصفات:**\n{specs}\n\n"
                     f"هل تريد المتابعة؟",
                reply_markup=InlineKeyboardMarkup(keyboard),
                parse_mode="Markdown"
            )
        except Exception as e:
            logger.error(f"خطأ في إرسال للمصمم: {e}")


async def handle_button_click(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """معالجة ضغطات الأزرار"""
    query = update.callback_query
    await query.answer()
    
    button_data = query.data
    
    # زر البدء
    if button_data == "start_design":
        user_id = query.from_user.id
        
        if user_id not in sessions:
            sessions[user_id] = {
                "conversation": [],
                "created_at": datetime.now().isoformat()
            }
        
        await query.message.reply_text(
            "رائع! لنبدأ الآن 🚀\n\n"
            "📌 **السؤال الأول:**\n"
            "ما نوع نشاطك التجاري؟\n\n"
            "💡 أمثلة: مطعم، متجر إلكتروني، عيادة، مكتب محاماة، صالون تجميل...",
            parse_mode="Markdown"
        )
    
    # زر المعلومات
    elif button_data == "info":
        await query.message.reply_text(
            "ℹ️ **كيف يعمل النظام؟**\n\n"
            "1️⃣ أطرح عليك 4-5 أسئلة بسيطة\n"
            "2️⃣ أفهم متطلباتك بدقة\n"
            "3️⃣ مصمم محترف يراجع طلبك\n"
            "4️⃣ يتم تصميم شعارك بالذكاء الاصطناعي\n"
            "5️⃣ تستلم شعارك بجودة عالية\n\n"
            "⚡ التقنية: Google Gemini + Stable Diffusion\n"
            "⏱️ المدة الإجمالية: 10-20 دقيقة\n"
            "✅ جودة احترافية 100%",
            parse_mode="Markdown"
        )
    
    # موافقة المصمم على التصميم
    elif button_data.startswith("approve_"):
        user_id = int(button_data.split("_")[1])
        
        if user_id not in sessions:
            await query.message.reply_text("❌ الجلسة منتهية أو غير موجودة")
            return
        
        # إشعار للعميل
        await context.bot.send_message(
            chat_id=user_id,
            text="⚙️ **جارٍ تصميم شعارك الآن...**\n\n"
                 "⏳ هذا قد يستغرق 30-60 ثانية\n"
                 "🎨 نستخدم أحدث تقنيات الذكاء الاصطناعي",
            parse_mode="Markdown"
        )
        
        # تحديث رسالة المصمم
        await query.edit_message_text(
            f"{query.message.text}\n\n⚙️ **جارٍ التوليد...**",
            parse_mode="Markdown"
        )
        
        # الحصول على المواصفات
        specs = sessions[user_id].get("specs", "")
        
        # إنشاء prompt للصورة
        image_prompt = create_image_prompt(specs)
        logger.info(f"Prompt للصورة: {image_prompt}")
        
        # توليد الصورة
        result = generate_logo(image_prompt)
        
        if not result["success"]:
            await query.message.reply_text(f"❌ حدث خطأ: {result['error']}")
            await context.bot.send_message(
                chat_id=user_id,
                text=f"😔 عذراً، حدث خطأ أثناء التصميم:\n{result['error']}\n\nسنحاول مرة أخرى."
            )
            return
        
        # حفظ الصورة
        os.makedirs("outputs", exist_ok=True)
        filename = f"outputs/logo_{user_id}_{int(datetime.now().timestamp())}.png"
        result["image"].save(filename)
        
        # إرسال للمصمم أولاً للمراجعة
        keyboard = [
            [InlineKeyboardButton("✅ موافق - أرسل للعميل", callback_data=f"send_{user_id}")],
            [InlineKeyboardButton("🔄 أعد التوليد", callback_data=f"approve_{user_id}")],
            [InlineKeyboardButton("❌ رفض", callback_data=f"reject_{user_id}")]
        ]
        
        with open(filename, 'rb') as photo_file:
            sent_msg = await context.bot.send_photo(
                chat_id=ADMIN_ID,
                photo=photo_file,
                caption=f"✅ **تم التوليد بنجاح!**\n\n"
                        f"👤 العميل: {user_id}\n"
                        f"🎨 Prompt: {image_prompt[:100]}...\n\n"
                        f"**هل تريد إرساله للعميل؟**",
                reply_markup=InlineKeyboardMarkup(keyboard),
                parse_mode="Markdown"
            )
        
        # حفظ معرّف الصورة
        sessions[user_id]["image_file_id"] = sent_msg.photo[-1].file_id
    
    # رفض الطلب
    elif button_data.startswith("reject_"):
        user_id = int(button_data.split("_")[1])
        
        await context.bot.send_message(
            chat_id=user_id,
            text="😔 عذراً، لا نستطيع تنفيذ هذا الطلب في الوقت الحالي.\n\n"
                 "يمكنك المحاولة مرة أخرى لاحقاً أو التواصل معنا مباشرة."
        )
        
        await query.edit_message_text(
            f"{query.message.text}\n\n❌ **تم رفض الطلب**",
            parse_mode="Markdown"
        )
    
    # إرسال الصورة للعميل
    elif button_data.startswith("send_"):
        user_id = int(button_data.split("_")[1])
        
        if user_id not in sessions or "image_file_id" not in sessions[user_id]:
            await query.message.reply_text("❌ لم أجد الصورة")
            return
        
        # إرسال للعميل
        await context.bot.send_photo(
            chat_id=user_id,
            photo=sessions[user_id]["image_file_id"],
            caption="✅ **شعارك جاهز!**\n\n"
                    "🎨 هذا هو التصميم الأولي.\n"
                    "📝 هل تريد أي تعديلات؟\n\n"
                    "⭐ إذا أعجبك التصميم، يمكننا إرسال:\n"
                    "• نسخة بخلفية شفافة\n"
                    "• ملفات بصيغ مختلفة (PNG, PDF, SVG)\n"
                    "• عروض توضيحية (Mockups)",
            parse_mode="Markdown"
        )
        
        await query.edit_message_text(
            f"{query.message.text}\n\n✅ **تم إرسال التصميم للعميل بنجاح**",
            parse_mode="Markdown"
        )


# ========== نقطة البداية ==========

def main():
    """تشغيل البوت"""
    
    logger.info("🤖 بدء تشغيل البوت...")
    
    # التحقق من المتغيرات
    if not BOT_TOKEN:
        logger.error("❌ BOT_TOKEN غير موجود!")
        return
    
    if not GEMINI_KEY:
        logger.error("❌ GEMINI_KEY غير موجود!")
        return
    
    if not ADMIN_ID:
        logger.error("❌ ADMIN_ID غير موجود!")
        return
    
    # إنشاء التطبيق
    app = Application.builder().token(BOT_TOKEN).build()
    
    # تسجيل المعالجات
    app.add_handler(CommandHandler("start", start_command))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_text_message))
    app.add_handler(CallbackQueryHandler(handle_button_click))
    
    # بدء التشغيل
    logger.info("✅ البوت يعمل الآن - جاهز لاستقبال الطلبات!")
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()