"""Read-only worksheet viewport from the archived workbook, not business tables."""
from __future__ import annotations
from datetime import date, datetime, time
from functools import lru_cache
import base64
import io
import math
import re


def _display(value, fmt='General'):
    if value is None:return ''
    if isinstance(value,(date,datetime,time)):return value.isoformat(sep=' ') if isinstance(value,datetime) else value.isoformat()
    if isinstance(value,bool):return 'TRUE' if value else 'FALSE'
    if not isinstance(value,(float,int)):return str(value)
    if not math.isfinite(value):return ''
    section=fmt.split(';')[0]
    match=re.search(r'0\.([0#]+)',section)
    digits=len(match[1]) if match else 0
    if '%' in section:return f'{value*100:.{digits}f}%'
    if re.search(r'[Ee][+-]0',section):return f'{value:.{digits}E}'
    if fmt!='General' and re.search(r'[0#]',section):
        result=format(value,(',' if ',' in section else '')+f'.{digits}f')
        currency=next((s for s in ('¥','￥','$','€','£') if s in section),'')
        return currency+result
    return str(int(value)) if value==int(value) else str(value)


@lru_cache(maxsize=6)
def _book(data:bytes,suffix:str):
    if suffix=='.xls':
        import xlrd
        return xlrd.open_workbook(file_contents=data,formatting_info=True),None
    from openpyxl import load_workbook
    from .document_structure import _safe_zip
    with _safe_zip(data):pass
    return load_workbook(io.BytesIO(data),data_only=False),load_workbook(io.BytesIO(data),data_only=True)


@lru_cache(maxsize=6)
def _metafile_images(data:bytes,sheet_name:str):
    """Read the original drawing relationship that openpyxl drops for EMF/WMF."""
    import posixpath
    import xml.etree.ElementTree as ET
    from .document_structure import _safe_zip
    from .office_conversion import convert_office
    ns={'s':'http://schemas.openxmlformats.org/spreadsheetml/2006/main','r':'http://schemas.openxmlformats.org/officeDocument/2006/relationships','xdr':'http://schemas.openxmlformats.org/drawingml/2006/spreadsheetDrawing','a':'http://schemas.openxmlformats.org/drawingml/2006/main'}
    result=[]
    with _safe_zip(data) as archive:
        names=set(archive.namelist())
        def rels(part):
            path=posixpath.dirname(part)+'/_rels/'+posixpath.basename(part)+'.rels'
            if path not in names:return {}
            return {n.get('Id'):posixpath.normpath(posixpath.join(posixpath.dirname(part),n.get('Target',''))).lstrip('/') if not n.get('Target','').startswith('/') else n.get('Target','').lstrip('/') for n in ET.fromstring(archive.read(path)) if n.get('TargetMode')!='External'}
        workbook=ET.fromstring(archive.read('xl/workbook.xml'));relationships=rels('xl/workbook.xml')
        selected=next((n for n in workbook.findall('.//s:sheet',ns) if n.get('name')==sheet_name),None)
        if selected is None:return []
        sheet=relationships.get(selected.get('{'+ns['r']+'}id'))
        if sheet not in names:return []
        for drawing in rels(sheet).values():
            if drawing not in names or '/drawings/' not in drawing:continue
            images=rels(drawing)
            for anchor in ET.fromstring(archive.read(drawing)):
                origin=anchor.find('xdr:from',ns);end=anchor.find('xdr:to',ns)
                if origin is None:continue
                for blip in anchor.findall('.//a:blip',ns):
                    path=images.get(blip.get('{'+ns['r']+'}embed'),'');suffix=posixpath.splitext(path)[-1].lower()
                    if path not in names or suffix not in ('.emf','.wmf'):continue
                    extent=anchor.find('.//a:xfrm/a:ext',ns)
                    if extent is None:extent=anchor.find('xdr:ext',ns)
                    # Rasterize the vector original at its worksheet size;
                    # the office PNG filter's thumbnail becomes illegible
                    # when expanded back to a multi-column Excel drawing.
                    import fitz
                    pdf=convert_office(archive.read(path),suffix,'pdf')
                    with fitz.open(stream=pdf,filetype='pdf') as vector:
                        page=vector[0]
                        target=max(float(extent.get('cx',0)),float(extent.get('cy',0)))/9525 if extent is not None else 3000
                        scale=min(8,max(2,target/max(page.rect.width,page.rect.height)))
                        scale=min(scale,math.sqrt(48000000/(page.rect.width*page.rect.height)))
                        png=page.get_pixmap(matrix=fitz.Matrix(scale,scale),alpha=False).tobytes('png')
                    # Draw exports an imported metafile on a page. The Excel
                    # anchor already supplies its original object rectangle;
                    # remove only that converter-added white page margin.
                    from PIL import Image,ImageChops
                    image=Image.open(io.BytesIO(png)).convert('RGB')
                    difference=ImageChops.difference(image,Image.new('RGB',image.size,'white'))
                    bounds=difference.point(lambda v:255 if v>12 else 0).getbbox()
                    if bounds:
                        image=image.crop((max(0,bounds[0]-2),max(0,bounds[1]-2),min(image.width,bounds[2]+2),min(image.height,bounds[3]+2)))
                        output=io.BytesIO();image.save(output,'PNG');png=output.getvalue()
                    if extent is not None:w,h=float(extent.get('cx',0))/9525,float(extent.get('cy',0))/9525
                    else:
                        from PIL import Image
                        w,h=Image.open(io.BytesIO(png)).size
                    def value(node,key):return int(node.findtext('xdr:'+key,'0',ns)) if node is not None else 0
                    result.append({'row':value(origin,'row'),'column':value(origin,'col'),'offset_x':value(origin,'colOff')/9525,'offset_y':value(origin,'rowOff')/9525,'last_row':max(value(origin,'row'),value(end,'row')),'last_column':max(value(origin,'col'),value(end,'col')),'width':w,'height':h,'source_member':path,'data':'data:image/png;base64,'+base64.b64encode(png).decode()})
    return result


def workbook_view(data:bytes,name:str,selection:dict|None=None):
    from pathlib import Path
    import time as clock
    started=clock.perf_counter();selection=selection or {};suffix=Path(name).suffix.lower()
    if suffix not in ('.xls','.xlsx','.xlsm'):raise ValueError('电子表格阅读器支持XLS、XLSX、XLSM原件')
    if len(data)>64*1024*1024:raise ValueError('电子表格原件超过64MiB')
    book,cached=_book(data,suffix);legacy=suffix=='.xls'
    names=book.sheet_names() if legacy else book.sheetnames
    sheet_name=selection.get('sheet') or names[0]
    if sheet_name not in names:raise ValueError('原件工作表不存在')
    start=max(0,int(selection.get('row_start',0)));count=min(250,max(1,int(selection.get('row_count',100))))
    cstart=max(0,int(selection.get('column_start',0)));ccount=min(100,max(1,int(selection.get('column_count',50))))
    sheets=[]
    for n in names:
        s=book.sheet_by_name(n) if legacy else book[n]
        sheets.append({'name':n,'hidden':bool(s.visibility) if legacy else s.sheet_state!='visible'})
    sheet=book.sheet_by_name(sheet_name) if legacy else book[sheet_name]
    nr=sheet.nrows if legacy else max((r for (r,c),cell in sheet._cells.items() if cell.value is not None),default=1)
    nc=sheet.ncols if legacy else max((c for (r,c),cell in sheet._cells.items() if cell.value is not None),default=1)
    metafiles=[] if legacy else _metafile_images(data,sheet_name)
    for pic in metafiles:nr=max(nr,pic['last_row']+1);nc=max(nc,pic['last_column']+1)
    if nr>1048576 or nc>16384:raise ValueError('工作表维度无效')
    widths={};heights={};cells=[];merges=[]
    def color(value,fallback='#222222'):
        if value is None:return fallback
        if value.type=='rgb':return '#'+str(value.rgb)[-6:]
        if value.type=='indexed':
            from openpyxl.styles.colors import COLOR_INDEX
            return '#'+COLOR_INDEX[value.indexed][-6:] if 0<=value.indexed<len(COLOR_INDEX) else fallback
        if value.type=='theme':
            import xml.etree.ElementTree as ET
            if not book.loaded_theme:return fallback
            root=ET.fromstring(book.loaded_theme);ns={'a':'http://schemas.openxmlformats.org/drawingml/2006/main'}
            scheme=root.find('.//a:clrScheme',ns);entries=list(scheme) if scheme is not None else []
            if value.theme<len(entries):
                # Spreadsheet theme indices are lt1/dk1/lt2/dk2, while
                # DrawingML's clrScheme serializes dk1/lt1/dk2/lt2.
                index={0:1,1:0,2:3,3:2}.get(value.theme,value.theme)
                raw=list(entries[index])[0];rgb=raw.get('lastClr') or raw.get('val')
                if rgb and re.fullmatch('[0-9a-fA-F]{6}',rgb):
                    tint=float(value.tint or 0);vals=[int(rgb[i:i+2],16) for i in (0,2,4)]
                    return '#'+''.join(f'{round(v*(1+tint) if tint<0 else v+(255-v)*tint):02x}' for v in vals)
        return fallback
    if legacy:
        def xcolor(index,fallback='#222222'):
            v=book.colour_map.get(index);return '#'+''.join(f'{x:02x}' for x in v) if v else fallback
        for c,dim in sheet.colinfo_map.items():widths[c]=0 if dim.hidden else max(20,dim.width/256*7+5)
        for r,dim in sheet.rowinfo_map.items():heights[r]=0 if dim.hidden else max(12,dim.height/20*4/3)
        merges=[dict(row=r0,column=c0,rowspan=r1-r0,colspan=c1-c0) for r0,r1,c0,c1 in sheet.merged_cells]
        for r in range(start,min(nr,start+count)):
            for c in range(cstart,min(nc,cstart+ccount)):
                cell=sheet.cell(r,c);xf=book.xf_list[cell.xf_index];font=book.font_list[xf.font_index]
                value=cell.value
                if cell.ctype==3:
                    import xlrd
                    value=xlrd.xldate_as_datetime(value,book.datemode)
                fmt=book.format_map.get(xf.format_key);fmt=fmt.format_str if fmt else 'General'
                style={'fontFamily':font.name,'fontSize':f'{font.height/20*4/3}px','fontWeight':'bold' if font.bold else 'normal','fontStyle':'italic' if font.italic else 'normal','color':xcolor(font.colour_index),'background':xcolor(xf.background.pattern_colour_index,'#ffffff') if xf.background.fill_pattern else '#ffffff','textAlign':{2:'center',3:'right'}.get(xf.alignment.hor_align,'right' if isinstance(value,(int,float)) else 'left'),'whiteSpace':'pre-wrap' if xf.alignment.text_wrapped else 'pre'}
                if value!='' or xf.background.fill_pattern:cells.append({'row':r,'column':c,'text':_display(value,fmt),'value':str(value),'style':style})
    else:
        from openpyxl.utils import column_index_from_string
        for key,dim in sheet.column_dimensions.items():
            for c in range((dim.min or column_index_from_string(key))-1,dim.max or column_index_from_string(key)):
                widths[c]=0 if dim.hidden else max(20,float(dim.width or 12)*7+5)
        for r,dim in sheet.row_dimensions.items():heights[r-1]=0 if dim.hidden else max(12,float(dim.height or 18)*4/3)
        merges=[dict(row=m.min_row-1,column=m.min_col-1,rowspan=m.max_row-m.min_row+1,colspan=m.max_col-m.min_col+1) for m in sheet.merged_cells.ranges]
        # Include a merge's anchor even if the viewport begins inside it.
        positions={(r,c) for r in range(start,min(nr,start+count)) for c in range(cstart,min(nc,cstart+ccount))}
        positions.update((m['row'],m['column']) for m in merges if m['row']<start+count and m['row']+m['rowspan']>start and m['column']<cstart+ccount and m['column']+m['colspan']>cstart)
        for r,c in positions:
            cell=sheet.cell(r+1,c+1);value=cell.value;formula=value if cell.data_type=='f' else ''
            if formula:value=cached[sheet_name].cell(r+1,c+1).value
            if value is None and not cell.has_style and not formula:continue
            font=cell.font;alignment=cell.alignment
            style={'fontFamily':font.name or 'Arial','fontSize':f'{float(font.sz or 11)*4/3}px','fontWeight':'bold' if font.bold else 'normal','fontStyle':'italic' if font.italic else 'normal','color':color(font.color),'background':color(cell.fill.fgColor,'#ffffff') if cell.fill.patternType else '#ffffff','textAlign':{'centerContinuous':'center'}.get(alignment.horizontal,alignment.horizontal) or ('right' if isinstance(value,(int,float)) else 'left'),'alignItems':{'top':'flex-start','center':'center'}.get(alignment.vertical,'flex-end'),'whiteSpace':'pre-wrap' if alignment.wrap_text else 'pre'}
            for side in ('top','bottom','left','right'):
                border=getattr(cell.border,side)
                if border and border.style:style['border'+side.title()]=f'{2 if border.style in ("medium","thick","double") else 1}px {"dashed" if "dash" in border.style.lower() else "solid"} {color(border.color,"#333333")}'
            cells.append({'row':r,'column':c,'text':_display(value,cell.number_format) if value is not None else str(formula),'value':str(value) if value is not None else '', 'formula':formula,'style':style})
    images=list(metafiles)
    if not legacy:
        for pic in sheet._images:
            anchor=getattr(pic.anchor,'_from',None)
            if anchor:
                if not hasattr(pic,'_preview_bytes'):pic._preview_bytes=pic._data()
                images.append({'row':anchor.row,'column':anchor.col,'width':pic.width,'height':pic.height,'data':'data:image/'+pic.format+';base64,'+base64.b64encode(pic._preview_bytes).decode()})
    return {'sheet':sheet_name,'sheets':sheets,'row_count':max(1,nr),'column_count':max(1,nc),'row_start':start,'column_start':cstart,'column_widths':widths,'row_heights':heights,'merges':merges,'cells':cells,'images':images,'timings':{'workbook_view_ms':(clock.perf_counter()-started)*1000}}
