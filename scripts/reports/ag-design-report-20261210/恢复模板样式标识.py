"""恢复导出时遗漏的内置样式标识；仅修改交付文件的 styles.xml。"""
from pathlib import Path
from tempfile import NamedTemporaryFile
from zipfile import ZipFile
import os
import sys
from lxml import etree as ET

S = '{http://schemas.openxmlformats.org/spreadsheetml/2006/main}'
PROJECT = Path(__file__).resolve().parents[3]


def restore(output: Path, template: Path):
    assert output.resolve().is_relative_to(PROJECT)
    with ZipFile(template) as source:
        original = ET.fromstring(source.read('xl/styles.xml'))
    styles = {(s.get('name'), s.get('xfId')): s.get('builtinId')
              for s in original.findall(f'{S}cellStyles/{S}cellStyle')}
    with ZipFile(output) as archive:
        document = ET.fromstring(archive.read('xl/styles.xml'))
        for style in document.findall(f'{S}cellStyles/{S}cellStyle'):
            builtin = styles.get((style.get('name'), style.get('xfId')))
            if builtin is not None:
                style.set('builtinId', builtin)
        normal = document.findall(f'{S}cellStyles/{S}cellStyle[@builtinId="0"]')
        assert len(normal) == 1
        with NamedTemporaryFile(dir=output.parent, suffix='.xlsx', delete=False) as temp:
            temporary = Path(temp.name)
        try:
            with ZipFile(temporary, 'w') as repaired:
                for member in archive.infolist():
                    data = (ET.tostring(document, encoding='UTF-8', xml_declaration=True)
                            if member.filename == 'xl/styles.xml' else archive.read(member))
                    repaired.writestr(member, data)
            os.replace(temporary, output)
        finally:
            temporary.unlink(missing_ok=True)


if __name__ == '__main__':
    restore(Path(sys.argv[1]), Path(sys.argv[2]))
