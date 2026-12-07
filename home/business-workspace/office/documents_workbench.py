"""Manual local workbook and presentation editing for operator-owned typed data."""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from workbook_xlsx import create_xlsx, edit_row
from presentation_pptx import create_pptx, edit_slide

# No input path, arbitrary file import, provider connection or executable document format.
# A generated document may be saved by explicit operator choice to one new file.
ROOT = Path(__file__).resolve().parent
SHEET = {"sheets": [{"name": "Budget", "rows": [
    [{"type": "text", "value": "Revenue"}, {"type": "number", "value": 100, "format": "USD"}]
]}]}
SLIDE = {"background": "FFFFFF", "shapes": [
    {"kind": "text", "x": 40, "y": 45, "w": 850, "h": 100,
     "text": "Business review", "size": 28, "color": "143C43"}
]}
PRESENTATION = {"slides": [SLIDE]}

def workbook(data):
    return data, create_xlsx(data), "xlsx"

def workbook_edit(data):
    if set(data) != {"spec", "sheet_name", "row_number", "cells"}:
        raise ValueError("Expected spec, sheet_name, row_number and cells")
    updated = edit_row(data["spec"], data["sheet_name"], data["row_number"], data["cells"])
    return updated, create_xlsx(updated), "xlsx"

def presentation(data):
    return data, create_pptx(data), "pptx"

def presentation_edit(data):
    if set(data) != {"spec", "index", "slide"}:
        raise ValueError("Expected spec, zero-based slide index and slide")
    updated, artifact = edit_slide(data["spec"], data["index"], data["slide"])
    return updated, artifact, "pptx"

MENU = (
    ("F219", "Create editable workbook", "Создать редактируемую таблицу", workbook, SHEET),
    ("F219", "Replace workbook row", "Изменить строку таблицы", workbook_edit, {
        "spec": SHEET, "sheet_name": "Budget", "row_number": 1,
        "cells": [{"type": "text", "value": "Updated revenue"}, {"type": "number", "value": 120, "format": "USD"}],
    }),
    ("F224", "Create editable presentation", "Создать редактируемую презентацию", presentation, PRESENTATION),
    ("F224", "Replace presentation slide", "Изменить слайд презентации", presentation_edit, {
        "spec": PRESENTATION, "index": 0, "slide": SLIDE,
    }),
)

def display(value):
    print(json.dumps(value, ensure_ascii=True, indent=2))

def save_artifact(artifact, extension, basename):
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,80}", basename):
        raise ValueError("Use a filename stem with letters, digits, underscores or hyphens")
    directory = ROOT / "exports"
    # The only filesystem write is a new document within this local directory.
    if directory.is_symlink():
        raise ValueError("The export directory must not be a symbolic link")
    directory.mkdir(exist_ok=True)
    if directory.resolve().parent != ROOT or not directory.is_dir():
        raise ValueError("Invalid local export directory")
    path = directory / (basename + "." + extension)
    with path.open("xb") as stream:
        stream.write(artifact.data)
    return path

def main():
    ru = "--ru" in sys.argv
    def tr(en, russian):
        return russian if ru else en
    if "--help" in sys.argv:
        print("python3 -B home/business-workspace/office/documents_workbench.py [--ru]")
        return
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        print(tr("Open this workspace in an interactive local terminal.",
                 "Откройте рабочее пространство в локальном интерактивном терминале."))
        return
    print(tr("LUCH Document Workspace · typed local XLSX/PPTX", "LUCH · локальные XLSX/PPTX"))
    while True:
        try:
            for index, (fid, en, russian, _, _) in enumerate(MENU, 1):
                print(f"{index}. {tr(en, russian)} · {fid}")
            choice = input(tr("Operation number or q: ", "Номер операции, q — выход: ")).strip().lower()
            if choice == "q":
                return
            if choice not in tuple(str(i) for i in range(1, len(MENU) + 1)):
                continue
            _, _, _, handler, sample = MENU[int(choice) - 1]
            print(tr("Example input (replace with your own data).", "Пример входных данных (замените своими)."))
            display(sample)
            raw = input(tr("Paste one JSON object or b: ", "Вставьте один объект JSON, b — назад: ")).strip()
            if raw.lower() == "q":
                return
            if raw.lower() == "b":
                continue
            try:
                value = json.loads(raw)
                if not isinstance(value, dict):
                    raise ValueError("Expected a JSON object")
                updated, artifact, extension = handler(value)
                display({"ok": True, "format": extension, "bytes": len(artifact.data),
                         "sha256": artifact.sha256, "editable_source": updated})
                name = input(tr("Optional new filename stem, blank to discard: ",
                                "Имя нового файла (без расширения), пусто — не сохранять: ")).strip()
                if name:
                    path = save_artifact(artifact, extension, name)
                    display({"saved": str(path), "sha256": artifact.sha256})
            except (TypeError, ValueError, ArithmeticError, KeyError, OSError) as error:
                display({"ok": False, "error": str(error)})
        except (EOFError, KeyboardInterrupt):
            return

if __name__ == "__main__":
    main()
