import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import xml.etree.ElementTree as ET

from app.adapters.connector_pull import read_connector
from app.adapters.connector_push import write_connector
from app.adapters.standard_exchange import export_data, import_data, validate_xml
from app.shared.trajectory.min_curvature import compute_minimum_curvature


def test_store_soap_read_and_write_follow_published_wsdl():
    rows=compute_minimum_curvature([(0,0,0),(100,3,5)])
    raw,_,_=export_data(rows,'witsml141',metadata={'well_uid':'well','wellbore_uid':'bore','trajectory_uid':'track'})
    actions=[]
    class Store(BaseHTTPRequestHandler):
        def log_message(self,*args):pass
        def do_POST(self):
            root=ET.fromstring(self.rfile.read(int(self.headers['Content-Length'])))
            method=root.find('{http://schemas.xmlsoap.org/soap/envelope/}Body')[0]
            operation=method.tag.split('}')[-1]
            assert method.tag.startswith('{http://www.witsml.org/message/120}')
            assert self.headers['SOAPAction']=='"http://www.witsml.org/action/120/Store.'+operation+'"'
            values={node.tag:node.text for node in method}
            assert values['WMLtypeIn']=='trajectory'
            if operation=='WMLS_GetFromStore':
                assert ET.fromstring(values['QueryIn'])[0].get('uid')=='track'
                output=raw.decode()
            else:
                assert validate_xml(values['XMLin'].encode())['valid']
                output=''
            actions.append(operation)
            envelope=ET.Element('{http://schemas.xmlsoap.org/soap/envelope/}Envelope')
            body=ET.SubElement(envelope,'{http://schemas.xmlsoap.org/soap/envelope/}Body')
            answer=ET.SubElement(body,operation+'Response')
            ET.SubElement(answer,'Result').text='1'
            ET.SubElement(answer,'XMLout').text=output
            response=ET.tostring(envelope)
            self.send_response(200);self.end_headers();self.wfile.write(response)
    server=ThreadingHTTPServer(('127.0.0.1',0),Store)
    worker=threading.Thread(target=server.serve_forever);worker.start()
    payload={'type':'WITSML_1_4_1','endpoint':f'http://127.0.0.1:{server.server_port}/Store','config':{
        'witsmlProtocol':'SOAP','wellUid':'well','wellboreUid':'bore','trajectoryUid':'track'}}
    try:
        assert len(read_connector(payload)['records'])==2
        assert write_connector(dict(payload,stations=[s.to_dict() for s in rows]))['delivery']=='REMOTE_ACCEPTED'
        assert actions==['WMLS_GetFromStore','WMLS_AddToStore']
    finally:server.shutdown();worker.join(2);server.server_close()


def test_witsml_offsets_and_absolute_location_are_distinct():
    rows=compute_minimum_curvature([(0,0,0),(100,3,5)],(6478566.687,435046.488,0))
    for kind in ('witsml141','witsml20'):
        raw,suffix,_=export_data(rows,kind,metadata={'wellhead_north':6478566.687,'wellhead_east':435046.488,'crs':'EPSG:23031'})
        root=ET.fromstring(raw)
        offsets=[float(node.text) for node in root.iter() if node.tag.split('}')[-1].lower()=='dispns']
        assert offsets[0]==0 and abs(offsets[-1])<10
        restored=import_data(raw,suffix)
        assert abs(restored[-1].north-rows[-1].north)<1e-6
        assert abs(restored[-1].east-rows[-1].east)<1e-6
