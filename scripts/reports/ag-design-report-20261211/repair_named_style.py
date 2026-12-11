"""补回导出时丢失的本地化常规样式标识，保留所有单元格内容及格式。"""
from pathlib import Path
from zipfile import ZipFile
import sys
from lxml import etree as ET


def main():
    path=Path(sys.argv[1]);part='xl/styles.xml'
    ns={'s':'http://schemas.openxmlformats.org/spreadsheetml/2006/main'}
    with ZipFile(path) as source:
        root=ET.fromstring(source.read(part))
        styles=root.findall('s:cellStyles/s:cellStyle',ns)
        normal=[s for s in styles if s.get('builtinId')=='0']
        if len(normal)==1:return
        assert not normal,'重复的常规样式'
        normal=[s for s in styles if s.get('name') in ('常规','Normal') and s.get('xfId')=='0']
        assert len(normal)==1,'无法唯一识别原模板的常规样式'
        normal[0].set('builtinId','0')
        temporary=path.with_name(path.name+'.style.tmp')
        with ZipFile(temporary,'w') as output:
            for item in source.infolist():
                output.writestr(item,ET.tostring(root,encoding='utf-8',xml_declaration=True) if item.filename==part else source.read(item.filename))
    temporary.replace(path)


if __name__=='__main__':main()
