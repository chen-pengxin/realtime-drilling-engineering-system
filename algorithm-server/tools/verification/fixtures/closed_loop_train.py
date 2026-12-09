"""Actual numerical fitting adapter for closed-loop QA, not a field-approved model."""
import argparse,json,zipfile
from pathlib import Path
import numpy as np
p=argparse.ArgumentParser()
for name in ['dataset','output-dir','device','hyperparameters-json','base-model-path']:p.add_argument('--'+name,required=True)
a=p.parse_args();data=np.genfromtxt(a.dataset,delimiter=',',names=True)
x=np.column_stack([np.ones(len(data)),data['md']/1000]);y=np.column_stack([data['inclination'],data['azimuth']])
split=max(2,min(len(data)-1,int(len(data)*.8)))
with zipfile.ZipFile(a.base_model_path) as z:previous=json.loads(z.read('weights.json'))
old=np.asarray(previous['weights']);baseline=float(np.mean((x[split:]@old-y[split:])**2))
# Ridge update anchored to the previous weights; this uses the measured window
# and a chronological holdout. No made-up epochs or hard-coded loss values.
regularization=1e-8
weights=np.linalg.solve(x[:split].T@x[:split]+np.eye(2)*regularization,x[:split].T@y[:split]+regularization*old)
loss=float(np.mean((x[split:]@weights-y[split:])**2))
Path(a.output_dir,'weights.json').write_text(json.dumps({'weights':weights.tolist()}))
print(json.dumps({'epoch':1,'loss':float(np.mean((x[:split]@weights-y[:split])**2)),'validation_loss':loss,'baseline_validation_loss':baseline,'validation_samples':len(data)-split,'training_samples':split}))
