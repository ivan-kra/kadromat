"""Writes build/version_info.txt: the version details PyInstaller embeds in the exe."""
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(ROOT, "src"))

from kadromat import __version__  # noqa: E402

nums = [int(x) for x in __version__.split(".")] + [0]
vers = tuple((nums + [0, 0, 0, 0])[:4])

TEMPLATE = f"""VSVersionInfo(
  ffi=FixedFileInfo(filevers={vers}, prodvers={vers}, mask=0x3f, flags=0x0, OS=0x40004,
                    fileType=0x1, subtype=0x0, date=(0, 0)),
  kids=[
    StringFileInfo([StringTable('040204B0', [
      StringStruct('CompanyName', 'Иван Крачанов'),
      StringStruct('FileDescription', 'Кадромат – пакетно разделяне на сканирани изображения'),
      StringStruct('FileVersion', '{__version__}'),
      StringStruct('InternalName', 'Kadromat'),
      StringStruct('LegalCopyright', 'Copyright © 2026 Иван Крачанов. Лиценз MIT.'),
      StringStruct('OriginalFilename', 'Кадромат.exe'),
      StringStruct('ProductName', 'Кадромат'),
      StringStruct('ProductVersion', '{__version__}'),
    ])]),
    VarFileInfo([VarStruct('Translation', [1026, 1200])]),
  ],
)
"""

out = os.path.join(ROOT, "build", "version_info.txt")
os.makedirs(os.path.dirname(out), exist_ok=True)
with open(out, "w", encoding="utf-8") as fh:
    fh.write(TEMPLATE)
