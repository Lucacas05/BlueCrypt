"""Consola de fósforo: bordes finos, superficies oscuras y ritmo de ocho píxeles.

La identidad visual se expresa en los encabezados con prefijo, los mensajes que
se revelan, las huellas monoespaciadas y los estados de conexión explícitos.
"""

FONDO = "#080e0b"
PANEL = "#0d1711"
TEXTO = "#bdd9c6"
FOSFORO = "#8bf7a8"
SECUNDARIO = "#83a58e"
BORDE = "#284333"
AMBAR = "#e8c17b"
ERROR = "#ff9c91"

ESTILO = f"""
QWidget {{ background: {FONDO}; color: {TEXTO}; }}
QMainWindow, QDialog {{ background: {FONDO}; }}
QLabel {{ background: transparent; }}
QLabel#marca {{ color: {FOSFORO}; font-size: 25px; font-weight: 700; }}
QLabel#titulo {{ color: {FOSFORO}; font-size: 23px; font-weight: 600; }}
QLabel#subtitulo {{ color: {SECUNDARIO}; }}
QLabel#seccion {{ color: {FOSFORO}; font-size: 11px; font-weight: 600; }}
QLabel#estado {{ color: {FOSFORO}; }}
QLabel#aviso {{ color: {AMBAR}; padding: 8px; background: {PANEL}; border: 1px solid {BORDE}; }}
QLabel#aviso[rechazo="true"] {{ color: {ERROR}; border-color: #75483f; }}
QLabel#error {{ color: {ERROR}; padding: 8px; }}
QFrame#cabecera {{ border-bottom: 1px solid {BORDE}; }}
QFrame#lateral {{ border-right: 1px solid {BORDE}; }}
QFrame#panel, QFrame#mensaje {{ background: {PANEL}; border: 1px solid {BORDE}; border-radius: 4px; }}
QFrame#mensaje[enviado="true"] {{ border-left: 2px solid {FOSFORO}; }}
QFrame#editor {{ border-top: 1px solid {BORDE}; }}
QLineEdit, QPlainTextEdit {{ background: #060b08; color: {TEXTO};
    border: 1px solid {BORDE}; border-radius: 4px; padding: 10px;
    selection-background-color: #235a38; selection-color: {FOSFORO}; }}
QLineEdit:focus, QPlainTextEdit:focus {{ border-color: {FOSFORO}; }}
QLineEdit:disabled, QPlainTextEdit:disabled {{ color: {SECUNDARIO}; border-color: #18291f; }}
QPushButton {{ background: {PANEL}; border: 1px solid {BORDE}; border-radius: 3px;
    padding: 9px 14px; color: {TEXTO}; }}
QPushButton:hover {{ background: #162b1d; border-color: #507c5e; color: {FOSFORO}; }}
QPushButton:pressed {{ background: #203e2a; }}
QPushButton:focus {{ border-color: {FOSFORO}; }}
QPushButton:disabled {{ color: #597462; background: {FONDO}; border-color: #1c3023; }}
QPushButton[primario="true"] {{ color: #08130c; background: {FOSFORO}; border-color: {FOSFORO}; font-weight: 600; }}
QPushButton[primario="true"]:hover {{ background: #b0ffc5; }}
QPushButton[primario="true"]:disabled {{ background: #233f2c; color: #8cae95; border-color: #233f2c; }}
QPushButton#discreto {{ border: none; color: {SECUNDARIO}; padding: 4px 0; text-align: left; }}
QListWidget {{ background: {FONDO}; border: none; outline: none; }}
QListWidget::item {{ border: 1px solid {BORDE}; border-radius: 3px; padding: 14px 10px; margin-bottom: 8px; }}
QListWidget::item:selected {{ color: {FOSFORO}; background: #13271b; border-color: #658e70; }}
QListWidget::item:hover {{ background: {PANEL}; }}
QCheckBox {{ spacing: 9px; color: {SECUNDARIO}; background: transparent; }}
QCheckBox::indicator {{ width: 15px; height: 15px; border: 1px solid #658e70; background: {FONDO}; }}
QCheckBox::indicator:checked {{ background: {FOSFORO}; border: 3px solid #244e31; }}
QCheckBox:focus {{ color: {FOSFORO}; }}
QScrollArea {{ background: {FONDO}; border: none; }}
QScrollBar:vertical {{ width: 8px; background: {FONDO}; margin: 0; }}
QScrollBar::handle:vertical {{ background: #31543c; min-height: 24px; border-radius: 3px; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
QToolTip {{ background: {PANEL}; color: {TEXTO}; border: 1px solid {BORDE}; padding: 6px; }}
"""
