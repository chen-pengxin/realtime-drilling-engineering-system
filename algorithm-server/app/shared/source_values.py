"""Explicit source quantities shared by document and business-field readers."""
import math
import re


def angle_degrees(value):
    """Read signed decimal/DMS angles; a west marker and minus sign agree."""
    text=str(value).strip().replace('−','-').replace('－','-').replace('＋','+').replace('＇',"'").replace('′',"'").replace('″','"').replace('º','°')
    direction=re.search(r'西|\bW(?:EST)?\b',text,re.I)
    text=re.sub(r'[（(]?(?:(?:东|西)偏?|\b(?:WEST|EAST|W|E)\b)[）)]?','',text,flags=re.I).strip(' ：:')
    match=re.fullmatch(r'([+-]?\d+(?:\.\d+)?)(?:\s*°\s*(\d+(?:\.\d+)?)?\s*\'?(?:\s*(\d+(?:\.\d+)?)\s*"?)?|\s*(?:deg|度))?',text,re.I)
    if not match:raise ValueError('角度格式无效：'+str(value))
    degrees=float(match[1]);minutes=float(match[2] or 0);seconds=float(match[3] or 0)
    if minutes>=60 or seconds>=60:raise ValueError('角分或角秒超出范围')
    sign=-1 if match[1].startswith('-') or direction else 1
    result=sign*(abs(degrees)+minutes/60+seconds/3600)
    if not math.isfinite(result):raise ValueError('角度不是有限值')
    return result
