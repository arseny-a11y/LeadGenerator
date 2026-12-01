from telethon import TelegramClient, events
from telethon import utils
from config.config import KEYWORDS, STOP_WORDS
from leadsearching.filters import is_lead_message
from database.save_leads import save_leads
from aiogram import Bot
from html import escape
from telethon.errors import (
    ChatIdInvalidError,
    ChannelPrivateError,
    FloodWaitError,
    UsernameInvalidError,
    UsernameNotOccupiedError,
)
from leadsearching.exceptions import (
    AddChatError,
    InvalidChatFormatError,
    ChatAlreadyExistsError,
    ChatNotFoundError,
    ChatFloodWaitError
)


#изменять ссылки на каналы, останавливать, запускать мониторинг 
class ParserManager:
    def __init__(self, client: TelegramClient):
        self.client = client
        self.chats: list[str | int] | None = []
        self.is_running: bool = False

    def start_monitor(self) -> bool:
        if self.is_running:
            return False #"Мониторинг уже активно фильтрует сообщения в чатах 🟡"
        
        self.is_running = True
        return True #"Мониторинг чатов успешно запущен 🟢"
    
    def stop_monitor(self) -> bool:
        if not self.is_running:
            return False #"Мониторинг не был запущен 🔴"

        self.is_running = False
        return True #"Мониторинг успешно остановлен 🔴"
    
    async def add_chat(self, chat: str) -> bool:
        clean_chat = str(chat.lower().strip())

        if clean_chat.startswith("@"):
            chat_normalized = clean_chat[1:]
            if not chat_normalized:
                raise InvalidChatFormatError() #"Пожалуйста, введите полный @username канала 🔴"

        elif clean_chat.startswith("-"):
            try:
                chat_normalized = int(clean_chat)
            except ValueError:
                raise InvalidChatFormatError() #"Пожалуйста, введите числовой ID канала 🔴"
        else:
            raise InvalidChatFormatError() #"Пожалуйста, введите @username канала, вместе с '@' или отправьте ID канала (-100..)"

        try:
            entity = await self.client.get_entity(chat_normalized)
        except (
            UsernameNotOccupiedError,
            UsernameInvalidError,
            ChannelPrivateError,
            ChatIdInvalidError,
            ValueError,
        ) as exc:
            raise ChatNotFoundError() from exc #"Введенный канал невалиден, попробуйте снова 🔴"
        except FloodWaitError as exc:
            raise ChatFloodWaitError(exc.seconds) from exc #f"Кол-во запросов превышено, подождите: {exc.seconds} сек."

        channel_id = utils.get_peer_id(entity)
        if channel_id in self.chats:
            raise ChatAlreadyExistsError()

        self.chats.append(channel_id)
        return True

    def clear_chats(self):
        if not self.chats:
            return False

        if self.is_running:
            self.stop_monitor()

        self.chats.clear()
        return True

class GroupParser:
    def __init__(self, manager: ParserManager, client: TelegramClient, bot: Bot, chat_id: int) -> None:
        self.manager = manager
        self.client = client
        self.bot = bot
        self.chat_id = chat_id

    async def _send_leads(
            self,
            lead_chat_title: str,
            lead_chat_id: str,
            message_id: int,
            sender_id: int,
            sender_username: str,
            text: str,
            matched_keyword: str
        ) -> None:

        safe_title = escape(lead_chat_title)
        safe_text = escape(text)
        safe_username = sender_username if sender_username else "без username"
        safe_keyword = escape(matched_keyword)

        message_text = (
            "🔥 <b>Новый лид!</b>\n\n"
            f"💬 <b>Чат:</b> {safe_title}\n"
            f"👤 <b>Отправитель:</b> {safe_username} (<code>{sender_id}</code>)\n"
            f"🔑 <b>Ключ:</b> <code>{safe_keyword}</code>\n"
            f"📝 <b>Текст:</b>\n<blockquote>{safe_text}</blockquote>"
        )

        await self.bot.send_message(
            chat_id=self.chat_id,
            text=message_text,
            parse_mode="HTML",
            disable_web_page_preview=True
        )
    def register(self) -> None:

        @self.client.on(events.NewMessage())
        async def handle_new_message(event: events.NewMessage.Event) -> None:
            # Проверяем, включён ли мониторинг вообще
            if not self.manager.is_running:
                return

            # Проверяем, входит ли чат сообщения в актуальный self.chats
            if event.chat_id not in self.manager.chats:
                return
            
            text = event.raw_text
            if not text:
                return

            status, matched_keyword = is_lead_message(text, KEYWORDS, STOP_WORDS)
            if not status:
                return

            sender = await event.get_sender()
            chat = await event.get_chat()

            #безопасно достаем username пользователя и название чата от куда поступило сообщение
            chat_id = event.chat_id
            chat_title = (getattr(chat, "title", None) or getattr(chat, "username", None) or str(event.chat_id))
            message_id = event.message.id
            sender_id = event.sender_id or getattr(sender, "id", None)
            username = getattr(sender, "username", None)
            sender_username = f"@{username}" if username else None

            lead = await save_leads(
                chat_id=chat_id,
                chat_title=chat_title,
                message_id=message_id,
                sender_id=sender_id,
                sender_username=sender_username,
                message_text=text,
                matched_keyword=matched_keyword
            )

            if lead is None:
                return


            await self._send_leads(
                lead_chat_title=chat_title,
                lead_chat_id=chat_id,
                message_id=message_id,
                sender_id=sender_id,
                sender_username=sender_username,
                text=text,
                matched_keyword=matched_keyword,
            )

