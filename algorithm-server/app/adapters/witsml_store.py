"""WITSML 1.4.1.1 Store SOAP operations (Energistics WMLS.WSDL)."""
from app.shared.runtime_configuration import get as runtime_value
from urllib.parse import urlparse
from urllib.request import Request, urlopen
import xml.etree.ElementTree as ET

SOAP = 'http://schemas.xmlsoap.org/soap/envelope/'
WMLS = 'http://www.witsml.org/message/120'


def call(payload, operation, xml):
    uri = urlparse(str(payload.get('endpoint') or ''))
    if uri.scheme not in {'http', 'https'} or not uri.hostname or uri.username or uri.password:
        raise ValueError('WITSML Store地址应为不含凭据的HTTP(S)地址')
    envelope = ET.Element(ET.QName(SOAP, 'Envelope'))
    body = ET.SubElement(envelope, ET.QName(SOAP, 'Body'))
    method = ET.SubElement(body, ET.QName(WMLS, operation), {ET.QName(SOAP, 'encodingStyle'): 'http://schemas.xmlsoap.org/soap/encoding/'})
    values = {'WMLtypeIn': 'trajectory', 'QueryIn' if operation == 'WMLS_GetFromStore' else 'XMLin': xml,
              'OptionsIn': 'returnElements=all' if operation == 'WMLS_GetFromStore' else '', 'CapabilitiesIn': ''}
    envelope.set('xmlns:xsd', 'http://www.w3.org/2001/XMLSchema')
    for key, value in values.items():
        ET.SubElement(method, key, {ET.QName('http://www.w3.org/2001/XMLSchema-instance','type'): 'xsd:string'}).text = value
    headers = {'Content-Type': 'text/xml; charset=utf-8', 'SOAPAction': '"http://www.witsml.org/action/120/Store.' + operation + '"'}
    if payload.get('credential'):headers['Authorization'] = str(payload['credential'])
    timeout = min(5, max(1, float((payload.get('config') or {}).get('timeoutSeconds', 5))))
    with urlopen(Request(payload['endpoint'], data=ET.tostring(envelope, encoding='utf-8', xml_declaration=True), headers=headers), timeout=timeout) as response:
        raw = response.read((runtime_value('connector.maxObjectMiB')*1024*1024) + 1)
    if len(raw) > (runtime_value('connector.maxObjectMiB')*1024*1024) or b'<!DOCTYPE' in raw.upper() or b'<!ENTITY' in raw.upper():
        raise ValueError('Store响应不安全或超过8MiB')
    root = ET.fromstring(raw)
    fields = {node.tag.split('}')[-1]: node.text or '' for node in root.iter()}
    if 'Fault' in fields:raise ValueError('WITSML Store返回SOAP错误')
    result = int(fields.get('Result', '0'))
    if result != 1:
        # Result=2 explicitly means a partial response. Never advance a cursor
        # over a truncated growing object or report a partial write as success.
        raise ValueError('WITSML Store未完整完成操作，返回码' + str(result))
    return fields.get('XMLout', '')


def read_store(payload):
    config = payload.get('config') or {}
    if not all(config.get(k) for k in ('wellUid', 'wellboreUid', 'trajectoryUid')):
        raise ValueError('Store连接需要井、井眼和轨迹的唯一标识')
    namespace = 'http://www.witsml.org/schemas/1series'
    query = ET.Element('trajectorys', xmlns=namespace, version='1.4.1.1')
    ET.SubElement(query, 'trajectory', uidWell=str(config['wellUid']), uidWellbore=str(config['wellboreUid']), uid=str(config['trajectoryUid']))
    return call(payload, 'WMLS_GetFromStore', ET.tostring(query, encoding='unicode')).encode('utf-8')


def write_store(payload, raw):
    from .standard_exchange import validate_xml
    validate_xml(raw)
    call(payload, 'WMLS_AddToStore', raw.decode('utf-8'))
