"""WITS 1.1 Level 1 directional record 7 in LIS79 physical records.

API RP 66 Annex F: the WITS logical record type is 157, the payload is the
fixed-width predefined record, big endian, IEEE 754 float32. LIS physical
record length includes its four-byte header and any sequence trailers.
References: docs/data-connections-and-exchange.md.
"""
from __future__ import annotations
from app.shared.runtime_configuration import get as runtime_value

from datetime import datetime, timezone
import math
import struct

# Record 7, items 01..26. The final five entries are the standard spare floats.
_RECORD7 = struct.Struct('>16shhiiihffhf8s14f')
MISSING = -999.25


def _scale(config):
    unit=config.get('lengthUnit','m')
    if unit not in {'m','ft'}:raise ValueError('WITS Level 1长度单位应为米或英尺')
    if config.get('angleUnit','deg')!='deg':raise ValueError('WITS Level 1标准测斜记录的角度单位必须为度')
    return .3048 if unit=='ft' else 1.


def encode(rows, config):
    scale=_scale(config)
    now=datetime.now(timezone.utc)
    well=str(config.get('wellIdentifier') or 'WELL').encode('ascii','strict')
    if len(well)>16:raise ValueError('WITS井标识最多16个ASCII字符')
    out=bytearray()
    origin_north=config.get('wellhead_north')
    origin_east=config.get('wellhead_east')
    for sequence,row in enumerate(rows,1):
        md,inc,azi=[float(row[key]) for key in ('md','inclination','azimuth')]
        if not all(math.isfinite(x) for x in (md,inc,azi)) or md<0 or not 0<=inc<=180:raise ValueError('WITS测点无效')
        north_offset=row.get('north_offset')
        east_offset=row.get('east_offset')
        if north_offset is None and origin_north is not None and row.get('north') is not None:north_offset=float(row['north'])-float(origin_north)
        if east_offset is None and origin_east is not None and row.get('east') is not None:east_offset=float(row['east'])-float(origin_east)
        def optional(value):return MISSING if value is None else float(value)/scale
        values=[well.ljust(16,b' '),int(config.get('sidetrack',0)),157,sequence,
                int(now.strftime('%y%m%d')),int(now.strftime('%H%M%S')),0,
                md/scale,optional(row.get('tvd')),1,md/scale,b'MWD     ',
                inc,azi%360,azi%360,MISSING,MISSING,
                optional(north_offset),
                optional(east_offset),
                MISSING,MISSING,*([MISSING]*5)]
        logical=bytes([157,0])+_RECORD7.pack(*values)
        # No optional trailer is needed for a valid LIS PR. A real-time serial
        # stream is not a magnetic tape image and has no tape-image wrapper.
        out.extend(struct.pack('>HH',len(logical)+4,0));out.extend(logical)
    return bytes(out)


def decode(content, config):
    scale=_scale(config)
    rows=[];cursor=0;start=0;logical=bytearray();expect_predecessor=False
    while len(content)-cursor>=4:
        length,attributes=struct.unpack_from('>HH',content,cursor)
        if length<6:raise ValueError('LIS物理记录长度无效')
        # LIS bits: predecessor=1, successor=2; rec/file numbers add 2 bytes
        # each. Reject unverified checksummed/encrypted dialects explicitly.
        if attributes & ~0x0603:raise ValueError('当前LIS记录含不支持的校验或加密属性')
        if len(content)-cursor<length:break
        predecessor=bool(attributes&1);successor=bool(attributes&2)
        if predecessor!=expect_predecessor:raise ValueError('LIS分片前后继标志不连续')
        trailer=2*bool(attributes&0x0200)+2*bool(attributes&0x0400)
        end=cursor+length-trailer
        if end<cursor+4:raise ValueError('LIS记录尾部长度无效')
        logical.extend(content[cursor+4:end]);cursor+=length
        if len(logical)>(runtime_value('connector.lisRecordKiB')*1024):raise ValueError(f"LIS逻辑记录超过{runtime_value('connector.lisRecordKiB')}KiB")
        if successor:
            expect_predecessor=True
            continue
        if len(logical)<2:raise ValueError('LIS逻辑记录缺少记录头')
        if logical[0]==157:
            if len(logical)!=2+_RECORD7.size:raise ValueError('WITS测斜记录7长度与标准不一致')
            values=_RECORD7.unpack(logical[2:])
            if values[2]!=157:raise ValueError('WITS测斜记录标识与记录类型不一致')
            md,inc,azi=values[7]*scale,values[12],values[14]
            if any(not math.isfinite(x) or x==MISSING for x in (md,inc,azi)) or md<0 or not 0<=inc<=180:
                raise ValueError('WITS测斜记录缺少有效测深、井斜或校正方位')
            row={'md':md,'inclination':inc,'azimuth':azi%360,
                 'sequence':str(values[3]),'well_identifier':values[0].decode('ascii').strip(),
                 'north_reference':config.get('northReference','TRUE_NORTH')}
            # Record 7 carries optional TVD and local N/E offsets. MISSING is
            # a valid LIS sentinel; omit those fields instead of inventing
            # zero coordinates for an attitude-only source.
            for key,value in (('tvd',values[8]),('north',values[17]),('east',values[18])):
                if math.isfinite(value) and value != MISSING:row[key]=value*scale
            rows.append(row)
        elif not 151<=logical[0]<=175:
            raise ValueError('不是WITS预定义LIS记录')
        logical.clear();expect_predecessor=False;start=cursor
    return rows,content[start:]


def decode_recovering(content, config):
    """Isolate invalid complete LIS records and keep the following frame tail.

    The strict decoder remains available for complete-file validation. Stream
    readers must retain bytes after a bad record, including an incomplete next
    record, so a bad attitude cannot desynchronise subsequent physical records.
    """
    rows=[];cursor=0;start=0
    while len(content)-cursor>=4:
        length,attributes=struct.unpack_from('>HH',content,cursor)
        bad_start=False
        if cursor==start and not attributes&1 and len(content)-cursor>=6:
            kind=content[cursor+4]
            trailer=2*bool(attributes&0x0200)+2*bool(attributes&0x0400)
            bad_start=(not 151<=kind<=175 or kind==157 and not attributes&2) and length!=6+_RECORD7.size+trailer
        if length<6 or attributes & ~0x0603 or bad_start:
            rows.append({'_parse_error':'LIS物理记录头无效','_raw':content[cursor:cursor+32].hex()})
            found=None
            for offset in range(cursor+1,len(content)-5):
                size,flags=struct.unpack_from('>HH',content,offset)
                if size>=6 and not flags & ~0x0602 and content[offset+4:offset+6]==b'\x9d\x00':
                    trailer=2*bool(flags&0x0200)+2*bool(flags&0x0400)
                    if flags&2 or size==6+_RECORD7.size+trailer:
                        found=offset;break
            if found is None:return rows,content[-5:]
            cursor=start=found
            continue
        if len(content)-cursor<length:break
        cursor+=length
        if attributes&2:
            if cursor-start>(runtime_value('connector.lisRecordKiB')*1024):
                rows.append({'_parse_error':f"LIS逻辑记录超过{runtime_value('connector.lisRecordKiB')}KiB",'_raw':content[start:start+32].hex()})
                start=cursor
            continue
        segment=content[start:cursor]
        try:
            parsed,tail=decode(segment,config)
            if tail:raise ValueError('LIS逻辑记录未完成')
            rows.extend(parsed)
        except (ValueError,UnicodeError) as exc:
            rows.append({'_parse_error':str(exc),'_raw':segment[:2048].hex()})
        start=cursor
    return rows,content[start:]
