class ApiError(Exception):
    """Error de dominio con código estable; la API lo devuelve en el sobre uniforme."""

    def __init__(self, status_code: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message
