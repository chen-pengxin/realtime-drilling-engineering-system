"""Load only the packaged model's numerical classes, with namespace migration."""
import pickle
PREFIX='app.tasks.prediction.attitude_v1.package.src.'
class ModelUnpickler(pickle.Unpickler):
 def find_class(self,module,name):
  if module.startswith(('attitude.','mech.')):module=PREFIX+module
  if not (module.startswith((PREFIX,'numpy.','xgboost.')) or module in ('numpy','builtins','collections','copyreg')):
   raise ValueError('模型包含未允许的序列化类型：'+module+'.'+name)
  return super().find_class(module,name)
def load_legacy(path):
 with open(path,'rb') as stream:return ModelUnpickler(stream).load()
