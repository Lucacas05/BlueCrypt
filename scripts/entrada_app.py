"""Punto de entrada que PyInstaller convierte en BlueCrypt.app."""

from bluecrypt.escritorio import main


if __name__ == "__main__":
    raise SystemExit(main())
