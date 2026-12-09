"""Inference for the QA ridge model; original model archive is consumed."""
import argparse,json,zipfile
from pathlib import Path
p=argparse.ArgumentParser()
for name in ['model-path','input-json','device']:p.add_argument('--'+name,required=True)
a=p.parse_args();inputs=json.loads(Path(a.input_json).read_text())
with zipfile.ZipFile(a.model_path) as z:w=json.loads(z.read('weights.json'))['weights']
md=float(inputs['current_pose']['md'])+float(inputs.get('prediction_step',9))
inc,azi=[w[0][i]+md/1000*w[1][i] for i in range(2)]
print(json.dumps({'predicted_pose':{'md':md,'inclination':float(min(180,max(0,inc))),'azimuth':float(azi%360)}}))
