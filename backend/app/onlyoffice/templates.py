"""Plantillas .docx con marcadores ${nombre}. Port de components/Plantillas.php.

Usa docxtpl (basado en Jinja) para reemplazar los marcadores. Como las plantillas
originales usan sintaxis ${...} (de PHPWord), convertimos esa sintaxis al estilo
Jinja {{ ... }} antes de renderizar.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Final

from docx import Document
from docxtpl import DocxTemplate

TEMPLATES_DIR: Final[Path] = Path(__file__).parent.parent / "templates"

TIPOS: Final[dict[str, dict[str, str]]] = {
    "nota": {
        "nombre": "Nota",
        "descripcion": "Comunicación formal breve dirigida a una persona u oficina.",
    },
    "informe": {
        "nombre": "Informe",
        "descripcion": "Exposición de antecedentes, análisis y conclusiones.",
    },
    "solicitud": {
        "nombre": "Solicitud",
        "descripcion": "Pedido formal con sus fundamentos y el petitorio.",
    },
}

MARCADORES: Final[tuple[str, ...]] = (
    "organismo",
    "referencia",
    "fecha",
    "destinatario",
    "asunto",
    "autor",
    "cargo",
)


def tipo_valido(tipo: str) -> bool:
    return tipo in TIPOS


def nombre(tipo: str) -> str:
    return TIPOS.get(tipo, {}).get("nombre", tipo)


def ruta(tipo: str) -> Path:
    return TEMPLATES_DIR / f"{tipo}.docx"


def completar(tipo: str, datos: dict[str, str], destino: Path) -> None:
    """Rellena la plantilla del tipo con los datos y guarda en destino.

    Las plantillas originales vienen con marcadores ${nombre} (sintaxis de PHPWord).
    Las convertimos a {{ nombre }} en una copia temporal para que docxtpl las entienda.
    """
    destino.parent.mkdir(parents=True, exist_ok=True)

    src = ruta(tipo)
    if not src.is_file():
        raise FileNotFoundError(f"Plantilla no encontrada: {src}")

    # Convertir ${x} -> {{ x }} en el XML del .docx (archivo por archivo del zip).
    import shutil
    import zipfile

    temp_dir = destino.parent / f".tpl_{destino.stem}"
    temp_docx = destino.parent / f".tpl_{destino.stem}.docx"
    if temp_dir.exists():
        shutil.rmtree(temp_dir)
    temp_dir.mkdir()

    try:
        with zipfile.ZipFile(src, "r") as z:
            z.extractall(temp_dir)

        for xml_file in temp_dir.rglob("*.xml"):
            txt = xml_file.read_text(encoding="utf-8")
            # Reemplaza ${marcador} por {{ marcador }} para cada marcador conocido
            for m in MARCADORES:
                txt = txt.replace(f"${{{m}}}", f"{{{{ {m} }}}}")
            xml_file.write_text(txt, encoding="utf-8")

        with zipfile.ZipFile(temp_docx, "w", zipfile.ZIP_DEFLATED) as z:
            for f in temp_dir.rglob("*"):
                if f.is_file():
                    z.write(f, f.relative_to(temp_dir))

        tpl = DocxTemplate(str(temp_docx))
        # Asegurar que todos los marcadores esperados existan (vacío si falta)
        contexto = {m: datos.get(m, "") for m in MARCADORES}
        tpl.render(contexto)
        tpl.save(str(destino))
    finally:
        if temp_dir.exists():
            shutil.rmtree(temp_dir)
        if temp_docx.exists():
            temp_docx.unlink()
