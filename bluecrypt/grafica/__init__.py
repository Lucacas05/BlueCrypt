"""Interfaz opcional de escritorio. La terminal no requiere instalar Qt."""


def iniciar(argumentos):
    import sys
    from pathlib import Path
    from PySide6.QtGui import QFont, QIcon
    from PySide6.QtWidgets import QApplication
    from .estilo import ESTILO
    from .ventana import Ventana

    app = QApplication.instance() or QApplication([sys.argv[0]])
    app.setApplicationName("BlueCrypt")
    app.setWindowIcon(QIcon(str(Path(__file__).resolve().parents[2] / "assets" / "icon.svg")))
    fuente = QFont()
    fuente.setFamilies(["Menlo", "Consolas", "DejaVu Sans Mono"])
    fuente.setPointSize(12)
    app.setFont(fuente)
    app.setStyle("Fusion")
    app.setStyleSheet(ESTILO)
    ventana = Ventana(argumentos)
    ventana.show()
    return app.exec()
