import os
import asyncio
import base64
import logging
from aiohttp import web
import requests
from aiogram import Bot, Dispatcher, types, F
from aiogram.enums import ChatAction
from aiogram.filters import CommandStart
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton

logging.basicConfig(level=logging.INFO)

TG_TOKEN = os.getenv("TG_TOKEN")
CF_API_TOKEN = os.getenv("CF_API_TOKEN")
CF_ACCOUNT_ID = os.getenv("CF_ACCOUNT_ID")
PORT = int(os.getenv("PORT", 8080))
BOT_LANG = os.getenv("BOT_LANG", "ru")

PROMPTS = {
    "ru": {
        "summary": (
            "Ты — полезный ассистент. Отвечай ТОЛЬКО на русском языке. "
            "Сделай краткую выжимку (summary) следующего текста. "
            "Выдели главные мысли тезисами. Будь очень лаконичен."
        ),
        "reply_ideas": (
            "Прочитай текст и предложи 3 варианта коротких ответов ТОЛЬКО на русском языке: "
            "1. Вежливый, 2. Дружеский, 3. Короткое согласие или Отказ."
        ),
    },
    "en": {
        "summary": (
            "You are a helpful assistant. Respond ONLY in English. "
            "Create a concise summary of the following text. "
            "Highlight main points as bullet points. Be very brief."
        ),
        "reply_ideas": (
            "Read the text and suggest 3 short reply options ONLY in English: "
            "1. Polite, 2. Friendly, 3. Short agreement or Decline."
        ),
    },
}

bot = Bot(token=TG_TOKEN)
dp = Dispatcher()

@dp.message(CommandStart())
async def handle_start(message: types.Message):
    await message.reply(
        "👋 Привет! Я — бот-расшифровщик голосовых сообщений.\n\n"
        "🎤 Отправь мне голосовое или аудиофайл, и я переведу речь в текст.\n\n"
        "После расшифровки ты сможешь:\n"
        "📝 Получить краткое саммари\n"
        "💡 Получить идеи для ответа"
    )


async def transcribe_audio(audio_bytes):
    url = f"https://api.cloudflare.com/client/v4/accounts/{CF_ACCOUNT_ID}/ai/run/@cf/openai/whisper-large-v3-turbo"
    headers = {
        "Authorization": f"Bearer {CF_API_TOKEN}",
        "Content-Type": "application/json"
    }
    payload = {
        "audio": base64.b64encode(audio_bytes).decode("utf-8")
    }
    try:
        response = requests.post(url, headers=headers, json=payload, timeout=60)
        if response.status_code == 200:
            return response.json().get("result", {}).get("text", "⚠️ Не удалось распознать речь.")
        logging.error(f"Whisper API error {response.status_code}: {response.text}")
        return f"❌ Ошибка Cloudflare Whisper (Код: {response.status_code})\n{response.text[:200]}"
    except Exception as e:
        return f"❌ Ошибка сети при транскрипции: {str(e)}"

async def ask_cloudflare_llm(system_prompt, user_text):
    url = f"https://api.cloudflare.com/client/v4/accounts/{CF_ACCOUNT_ID}/ai/run/@cf/meta/llama-3-8b-instruct"
    headers = {"Authorization": f"Bearer {CF_API_TOKEN}"}
    payload = {
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_text}
        ]
    }
    try:
        response = requests.post(url, headers=headers, json=payload, timeout=30)
        if response.status_code == 200:
            return response.json().get("result", {}).get("response", "⚠️ Ошибка генерации.")
        return f"❌ Ошибка Cloudflare LLM (Код: {response.status_code})"
    except Exception as e:
        return f"❌ Ошибка сети при обращении к ИИ: {str(e)}"

@dp.message(F.voice | F.audio)
async def handle_voice(message: types.Message):
    voice = message.voice or message.audio
    if voice.duration > 300:
        await message.reply("❌ Аудио слишком длинное. Лимит — 5 минут.")
        return

    await message.bot.send_chat_action(chat_id=message.chat.id, action=ChatAction.TYPING)

    file_info = await bot.get_file(voice.file_id)
    file_url = f"https://api.telegram.org/file/bot{TG_TOKEN}/{file_info.file_path}"
    audio_data = requests.get(file_url).content

    text_result = await transcribe_audio(audio_data)
    if text_result.startswith("❌"):
        await message.reply(text_result)
        return

    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="📝 Сделать Саммари", callback_data="summary"),
            InlineKeyboardButton(text="💡 Идеи ответов", callback_data="reply_ideas")
        ]
    ])
    await message.reply(f"📝 **Расшифровка:**\n\n{text_result}", parse_mode="Markdown", reply_markup=keyboard)

@dp.callback_query(F.data.in_(['summary', 'reply_ideas']))
async def process_callback(callback_query: types.CallbackQuery):
    await callback_query.answer()
    if not callback_query.message.text: return
    original_text = callback_query.message.text.replace("📝 Расшифровка:\n\n", "")
    await callback_query.message.bot.send_chat_action(chat_id=callback_query.message.chat.id, action=ChatAction.TYPING)

    if callback_query.data == "summary":
        system_prompt = PROMPTS[BOT_LANG]["summary"]
        result = await ask_cloudflare_llm(system_prompt, original_text)
        await callback_query.message.reply(f"📝 **Краткое содержание:**\n\n{result}")
    elif callback_query.data == "reply_ideas":
        system_prompt = PROMPTS[BOT_LANG]["reply_ideas"]
        result = await ask_cloudflare_llm(system_prompt, original_text)
        await callback_query.message.reply(f"💡 **Варианты ответов:**\n\n{result}")

async def handle_ping(request):
    return web.Response(text="Бот онлайн!", status=200)

async def start_web_server():
    app = web.Application()
    app.router.add_get("/", handle_ping)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "0.0.0.0", PORT)
    await site.start()

async def main():
    await start_web_server()
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())