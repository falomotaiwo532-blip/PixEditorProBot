import os
import io
import logging
from PIL import Image, ImageEnhance, ImageOps, ImageFilter
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    CallbackQueryHandler,
    ContextTypes,
    filters,
)

# Enable basic logging
logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO
)
logger = logging.getLogger(__name__)

# Fetch environment variables
TOKEN = os.getenv("BOT_TOKEN")

# Store in-memory photo buffers per user session
USER_IMAGES = {}

# -------------------------------------------------------------
# Keyboards & Navigation
# -------------------------------------------------------------
def get_main_menu():
    """Generates the primary image editing controls keyboard."""
    keyboard = [
        [
            InlineKeyboardButton("🎨 Grayscale", callback_data="filter_bw"),
            InlineKeyboardButton("🔄 Invert Colors", callback_data="filter_invert"),
        ],
        [
            InlineKeyboardButton("☀️ Brightness +", callback_data="enhance_bright"),
            InlineKeyboardButton("🌓 Contrast +", callback_data="enhance_contrast"),
        ],
        [
            InlineKeyboardButton("🔍 Sharpen", callback_data="filter_sharpen"),
            InlineKeyboardButton("🌫️ Gaussian Blur", callback_data="filter_blur"),
        ],
        [
            InlineKeyboardButton("🔲 Auto-Contrast", callback_data="filter_autocontrast"),
            InlineKeyboardButton("🙃 Flip Horizontal", callback_data="transform_flip_h"),
        ],
        [
            InlineKeyboardButton("🔄 Rotate 90°", callback_data="transform_rotate_90"),
            InlineKeyboardButton("ℹ️ Image Info", callback_data="image_info"),
        ]
    ]
    return InlineKeyboardMarkup(keyboard)

# -------------------------------------------------------------
# Command Handlers
# -------------------------------------------------------------
async def start_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handles /start command."""
    welcome_text = (
        "✨ **Welcome to PixEditorBot!** ✨\n\n"
        "I am your lightweight, Photoshop-style assistant on Telegram.\n\n"
        "📸 **How to use me:**\n"
        "1. Send any photo to this chat.\n"
        "2. Use the interactive menu buttons to apply filters and transformations.\n"
        "3. Download your edited masterpiece!\n\n"
        "Send an image to start editing!"
    )
    await update.message.reply_text(welcome_text, parse_mode="Markdown")

async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handles /help command."""
    help_text = (
        "🛠 **PixEditorBot Help Menu**\n\n"
        "• **Grayscale**: Converts image to black and white.\n"
        "• **Invert**: Flips image color tones.\n"
        "• **Brightness/Contrast**: Boosts visual vibrancy.\n"
        "• **Sharpen/Blur**: Adjusts edge clarity and focus.\n"
        "• **Rotate/Flip**: Handles geometry and mirroring.\n"
        "• **Image Info**: Displays resolution and file details.\n\n"
        "Simply send a photo to open the editing toolbar."
    )
    await update.message.reply_text(help_text, parse_mode="Markdown")

# -------------------------------------------------------------
# Photo Processing Handlers
# -------------------------------------------------------------
async def handle_photo(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Receives photos and initializes the editing canvas."""
    chat_id = update.message.chat_id
    
    # Fetch highest quality resolution variant
    photo_file = await update.message.photo[-1].get_file()
    image_bytes = await photo_file.download_as_bytearray()
    
    # Store image buffer in memory
    USER_IMAGES[chat_id] = image_bytes

    await update.message.reply_text(
        "🖼 **Photo Loaded!** Choose an edit below:",
        reply_markup=get_main_menu(),
        parse_mode="Markdown"
    )

async def button_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handles editing button actions."""
    query = update.callback_query
    await query.answer()
    
    chat_id = query.message.chat_id

    if chat_id not in USER_IMAGES:
        await query.edit_message_text("⚠️ Session expired. Please send a new photo.")
        return

    # Load active image from byte buffer
    input_image = Image.open(io.BytesIO(USER_IMAGES[chat_id])).convert("RGB")
    action = query.data

    # Display image statistics option
    if action == "image_info":
        width, height = input_image.size
        mode = input_image.mode
        info_msg = (
            f"📊 **Image Metadata:**\n"
            f"• **Dimensions:** {width} x {height} px\n"
            f"• **Color Mode:** {mode}\n"
            f"• **Aspect Ratio:** {round(width/height, 2)}:1"
        )
        await context.bot.send_message(chat_id=chat_id, text=info_msg, parse_mode="Markdown")
        return

    # Filter & Processing pipeline
    if action == "filter_bw":
        output_image = ImageOps.grayscale(input_image)
    elif action == "filter_invert":
        output_image = ImageOps.invert(input_image)
    elif action == "enhance_bright":
        enhancer = ImageEnhance.Brightness(input_image)
        output_image = enhancer.enhance(1.35)
    elif action == "enhance_contrast":
        enhancer = ImageEnhance.Contrast(input_image)
        output_image = enhancer.enhance(1.4)
    elif action == "filter_sharpen":
        output_image = input_image.filter(ImageFilter.SHARPEN)
    elif action == "filter_blur":
        output_image = input_image.filter(ImageFilter.GaussianBlur(radius=3))
    elif action == "filter_autocontrast":
        output_image = ImageOps.autocontrast(input_image)
    elif action == "transform_flip_h":
        output_image = ImageOps.mirror(input_image)
    elif action == "transform_rotate_90":
        output_image = input_image.rotate(-90, expand=True)
    else:
        output_image = input_image

    # Save output to bytes buffer
    bio = io.BytesIO()
    bio.name = 'pixeditor_output.jpg'
    output_image.save(bio, 'JPEG', quality=95)
    bio.seek(0)

    # Update session memory to allow multi-step chaining
    USER_IMAGES[chat_id] = bio.getvalue()
    bio.seek(0)

    # Send updated photo back with persistent toolbar
    await context.bot.send_photo(
        chat_id=chat_id,
        photo=bio,
        caption="✨ Applied change! Select another edit or upload a new photo:",
        reply_markup=get_main_menu()
    )

# -------------------------------------------------------------
# Main Execution Loop
# -------------------------------------------------------------
def main():
    if not TOKEN:
        logger.error("BOT_TOKEN environment variable missing!")
        return

    app = Application.builder().token(TOKEN).build()

    # Register handlers
    app.add_handler(CommandHandler("start", start_command))
    app.add_handler(CommandHandler("help", help_command))
    app.add_handler(MessageHandler(filters.PHOTO, handle_photo))
    app.add_handler(CallbackQueryHandler(button_callback))

    logger.info("PixEditorBot is active and listening...")
    app.run_polling()

if __name__ == "__main__":
    main()
