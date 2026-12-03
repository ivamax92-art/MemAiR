class ServiceError(Exception):
    """Ошибка бизнес-логики: превращается в HTTP-ответ с кодом status."""

    def __init__(self, message: str, status: int = 400, field: str | None = None):
        super().__init__(message)
        self.message = message
        self.status = status
        self.field = field

    def to_dict(self):
        if self.field:
            return {"error": self.message, "errors": {self.field: self.message}}
        return {"error": self.message}
