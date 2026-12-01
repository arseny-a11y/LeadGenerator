
class AddChatError(Exception):
    """Базовая ошибка при добавлении чата."""

class InvalidChatFormatError(AddChatError):
    pass

class ChatAlreadyExistsError(AddChatError):
    pass

class ChatNotFoundError(AddChatError):
    pass

class ChatFloodWaitError(AddChatError):
    def __init__(self, retry_after: int) -> None:
        self.retry_after = retry_after
        super().__init__(f"FloodWait: {retry_after}s")