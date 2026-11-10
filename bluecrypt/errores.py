"""Errores que la terminal puede mostrar sin revelar secretos."""


class ErrorBlueCrypt(ValueError):
    """Entrada incorrecta, credenciales inválidas o datos no verificables."""
