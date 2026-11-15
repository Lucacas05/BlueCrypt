"""Mensajes animados y aceptación explícita de identidades.

La animación representa una operación ya completada: nunca verifica ni descifra.
Solo recibe texto del evento que Nodo emite después de validar el sobre.
"""

import random

from PySide6.QtCore import QElapsedTimer, QTimer, Qt
from PySide6.QtWidgets import (
    QCheckBox, QDialog, QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout,
)

from ..contactos import huella
from ..errores import ErrorBlueCrypt


def etiqueta(texto="", nombre=None, envolver=False):
    resultado = QLabel(texto)
    resultado.setTextFormat(Qt.TextFormat.PlainText)
    resultado.setWordWrap(envolver)
    if nombre:
        resultado.setObjectName(nombre)
    return resultado


def boton(texto, funcion=None, primario=False):
    resultado = QPushButton(texto)
    resultado.setProperty("primario", primario)
    resultado.setCursor(Qt.CursorShape.PointingHandCursor)
    if funcion:
        resultado.clicked.connect(funcion)
    return resultado


def huella_en_lineas(identidad):
    grupos = huella(identidad).split()
    return " ".join(grupos[:8]) + "\n" + " ".join(grupos[8:])


class Mensaje(QFrame):
    def __init__(self, nombre, texto, cifrado, enviado, animar=True, verificado=True, hora="", historial=False):
        super().__init__()
        if not verificado:
            raise ErrorBlueCrypt("No se puede mostrar un mensaje sin verificar.")
        self.setObjectName("mensaje")
        self.setProperty("enviado", enviado)
        self.texto = texto
        self.cifrado = cifrado
        self.enviado = enviado
        self.historial = historial
        self.confirmado = False
        self.terminado = False
        caja = QVBoxLayout(self)
        caja.setContentsMargins(16, 12, 16, 12)
        caja.setSpacing(8)
        caja.addWidget(etiqueta(f"{'TÚ' if enviado else nombre}  /  {hora}", "seccion"))
        self.cuerpo = etiqueta("", envolver=True)
        self.cuerpo.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        caja.addWidget(self.cuerpo)
        self.estado = etiqueta("", "subtitulo", True)
        caja.addWidget(self.estado)
        self.paquete = etiqueta(cifrado[:256] + ("…" if len(cifrado) > 256 else ""), "subtitulo", True)
        self.paquete.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.paquete.hide()
        self.ver_paquete = boton("[ ver fragmento cifrado ]", self._alternar_paquete)
        self.ver_paquete.setObjectName("discreto")
        caja.addWidget(self.ver_paquete)
        caja.addWidget(self.paquete)
        self.reloj = QElapsedTimer()
        self.temporizador = QTimer(self)
        self.temporizador.setInterval(40)
        self.temporizador.timeout.connect(self._fotograma)
        if animar and cifrado:
            self.reloj.start()
            self._fotograma()
            self.temporizador.start()
        else:
            self.finalizar()

    def _alternar_paquete(self):
        self.paquete.setVisible(not self.paquete.isVisible())

    def _fotograma(self):
        progreso = min(self.reloj.elapsed() / 760, 1)
        if progreso >= 1:
            self.finalizar()
            return
        muestra = self.texto[:500]
        # Aleatoriedad exclusivamente decorativa; no interviene en la criptografía.
        if self.enviado:
            self.estado.setText("Cifrado generado · efecto visual de envío")
            if progreso > 0.65:
                self.cuerpo.setText(self.cifrado[:100] + "…")
                return
            corte = int(len(muestra) * (1 - progreso / 0.65))
        else:
            self.estado.setText("Firma e integridad verificadas · revelando mensaje")
            if progreso < 0.18:
                self.cuerpo.setText(self.cifrado[:100] + "…")
                return
            corte = int(len(muestra) * ((progreso - 0.18) / 0.82))
        ruido = "".join(c if c.isspace() else random.choice("01ABCDEF#$%_+") for c in muestra[corte:])
        self.cuerpo.setText(muestra[:corte] + ruido)

    def finalizar(self):
        self.temporizador.stop()
        self.terminado = True
        self.cuerpo.setText(self.texto)
        self._estado_final()

    def _estado_final(self):
        if self.historial and not (self.enviado and self.confirmado):
            self.estado.setText("Historial local · entrega no registrada" if self.enviado
                                else "Historial · firma e integridad verificadas ✓")
            return
        if self.enviado:
            self.estado.setText("Recepción confirmada ✓" if self.confirmado
                                else "Cifrado y enviado · recepción pendiente")
        else:
            self.estado.setText("Descifrado · firma e integridad verificadas ✓")

    def entregado(self):
        self.confirmado = True
        if self.terminado:
            self._estado_final()


class Verificacion(QDialog):
    def __init__(self, evento, identidad_local, parent=None):
        super().__init__(parent)
        self.setWindowTitle("BlueCrypt · verificar conexión")
        self.setWindowModality(Qt.WindowModality.WindowModal)
        self.setMinimumWidth(600)
        self.token = evento["token"]
        self.conocida = evento["conocida"]
        caja = QVBoxLayout(self)
        caja.setContentsMargins(24, 24, 24, 24)
        caja.setSpacing(16)
        caja.addWidget(etiqueta("> verificar conexión", "titulo"))
        caja.addWidget(etiqueta(f"Solicitud con {evento['identidad']['nombre']}", envolver=True))
        caja.addWidget(etiqueta("HUELLA DEL CONTACTO", "seccion"))
        codigo = etiqueta(huella_en_lineas(evento["identidad"]), envolver=True)
        codigo.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        caja.addWidget(codigo)
        caja.addWidget(etiqueta("TU HUELLA · para que el otro usuario la compare", "seccion"))
        caja.addWidget(etiqueta(huella_en_lineas(identidad_local)))
        if self.conocida:
            caja.addWidget(etiqueta("Las claves coinciden con el contacto que ya verificaste.", "estado", True))
        else:
            caja.addWidget(etiqueta(
                "Comparad las huellas completas en persona o por otro canal fiable. "
                "El nombre de la red no demuestra quién está detrás.", "aviso", True))
        self.comparada = QCheckBox("He comparado las huellas y coinciden")
        self.comparada.setVisible(not self.conocida)
        caja.addWidget(self.comparada)
        caja.addWidget(etiqueta("Ambos debéis aceptar. La solicitud caduca a los dos minutos.", "subtitulo", True))
        botones = QHBoxLayout()
        botones.addWidget(boton("[ rechazar ]", self.reject))
        self.aceptar = boton("[ aceptar conexión ]", self.accept, True)
        self.aceptar.setEnabled(self.conocida)
        self.comparada.toggled.connect(self.aceptar.setEnabled)
        botones.addWidget(self.aceptar)
        caja.addLayout(botones)

    def accept(self):
        # También protege la aceptación por teclado o por código, no solo el botón.
        if self.conocida or self.comparada.isChecked():
            super().accept()
