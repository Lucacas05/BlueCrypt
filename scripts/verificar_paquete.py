"""Ejecuta el producto empaquetado fuera del repo y sin el entorno de desarrollo."""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile


def main():
    if len(sys.argv) != 2:
        raise SystemExit("Indica la ruta al ejecutable empaquetado.")
    ejecutable = Path(sys.argv[1]).resolve()
    if not ejecutable.is_file():
        raise SystemExit(f"No existe el ejecutable {ejecutable}")
    with tempfile.TemporaryDirectory(prefix="bluecrypt-paquete-") as temporal:
        informe = Path(temporal) / "informe.json"
        entorno = {k: v for k, v in os.environ.items()
                   if k not in ("PYTHONPATH", "PYTHONHOME", "VIRTUAL_ENV")}
        entorno["QT_QPA_PLATFORM"] = "offscreen"
        if sys.platform == "win32":
            sistema = Path(os.environ["SystemRoot"])
            entorno["PATH"] = os.pathsep.join(map(str, (sistema / "System32", sistema)))
        else:
            entorno["PATH"] = "/usr/bin:/bin"
        subprocess.run([str(ejecutable), "--verificar-instalacion", str(informe)],
                       cwd=temporal, env=entorno, check=True, timeout=60)
        resultado = json.loads(informe.read_text(encoding="utf-8"))
        if (resultado.get("resultado") != "correcto" or not resultado.get("empaquetada")
                or resultado.get("chat_tcp") != "correcto"):
            raise SystemExit("El ejecutable no superó la verificación completa.")
        print(json.dumps(resultado, ensure_ascii=False, indent=2))
    print("Paquete verificado: interfaz, cifrado y chat TCP fuera del repositorio.")


if __name__ == "__main__":
    main()
