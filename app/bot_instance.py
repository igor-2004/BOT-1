import telebot

from .config import BOT_TOKEN

# Создаём экземпляр бота

bot = telebot.TeleBot(BOT_TOKEN, parse_mode=None)