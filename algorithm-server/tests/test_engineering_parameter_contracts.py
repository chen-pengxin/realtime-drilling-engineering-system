"""Cross-language contracts: UI configuration -> Java gateway -> Python input."""
import ast
import json
from pathlib import Path
import re
import subprocess

from app.schemas import ErrorModelInput, ThresholdInput, PlanningInput

ROOT = Path(__file__).resolve().parents[2]
JAVA = ROOT / 'ruoyi-java/ruoyi-admin/src/main/java/com/ruoyi/web/controller/drilling'


def _frontend_payloads():
    source = (ROOT / 'ruoyi-vue3/src/views/drilling/composables/useDrillingContext.js').read_text()
    functions = '\n'.join(re.search(r'function '+name+r'\([^\n]*\) \{.*?\n\}', source, re.S).group()
                          for name in ('errorModelPayload', 'thresholdsPayload'))
    model = dict(mode='ISCWSA', modelVersion='iscwsa_rev0', k=1.2, sfMethod='major_axis_sum',
                 sfCalculationMethod='center_vector', sfFormulaModel='sfe',
                 distanceMethod='normal_plane', radiusMethod='major_axis', referenceDiameterM=.2,
                 neighborDiameterM=.3, settings={'type': 'iscwsa_rev0'}, radiiMarginM=.4,
                 sigmaPaM=.5, curveToleranceM=.02)
    thresholds = dict(redSf=1., orangeSf=1.5, yellowSf=2.5, redDistance=5., errorNetRatioOrange=.5,
                      errorNetRatioYellow=1.)
    script = ('const configForm={algorithmDefaults:'+json.dumps({'errorModel': model, 'thresholds': thresholds})+'};'
              'const effectiveSeparationMethod=model=>model.sfMethod;'+functions+
              ';console.log(JSON.stringify({error_model:errorModelPayload(),thresholds:thresholdsPayload()}));')
    result = subprocess.run(['node', '--input-type=module', '-e', script], cwd=ROOT,
                            capture_output=True, text=True, check=True)
    return model, thresholds, json.loads(result.stdout)


def test_all_error_model_fields_have_one_matching_frontend_java_python_mapping():
    model, _, payloads = _frontend_payloads()
    java = (JAVA / 'NativeEngineSupport.java').read_text().split('public static Map<String, Object> modelPayload', 1)[1]
    pairs = re.findall(r'\{"([^"]+)", "([^"]+)"\}', java)
    java_payload = {target: model[source] for source, target in pairs}
    assert len(pairs) == len(set(target for _, target in pairs))
    assert java_payload == payloads['error_model']
    assert set(java_payload) == set(ErrorModelInput.model_fields)
    assert ErrorModelInput(**java_payload).distance_method == 'normal_plane'


def test_manual_and_automatic_thresholds_match_frontend_and_python():
    _, thresholds, payloads = _frontend_payloads()
    auto = (JAVA / 'AutomationInputs.java').read_text()
    pairs = [(source, target) for source, target in re.findall(r'\{"([^"]+)","([^"]+)"\}', auto)
             if target in ThresholdInput.model_fields]
    assert {target: thresholds[source] for source, target in pairs} == payloads['thresholds']
    gateway = (JAVA / 'AlgorithmGatewayController.java').read_text()
    manual = re.findall(r'result.put\("([^"]+)", value\(source, "([^"]+)"', gateway)
    assert {target: thresholds[source] for target, source in manual if target in ThresholdInput.model_fields} == payloads['thresholds']
    assert set(payloads['thresholds']) == set(ThresholdInput.model_fields)
    ThresholdInput(**payloads['thresholds'])


def test_scene_and_gateway_planning_parameter_names_agree():
    scenarios = ast.parse((ROOT / 'algorithm-server/app/tasks/replanning/scenarios.py').read_text())
    mapping = next(ast.literal_eval(node) for node in ast.walk(scenarios)
                   if isinstance(node, ast.Dict) and any(isinstance(key, ast.Constant) and key.value == 'maxDoglegDegPer30m' for key in node.keys))
    assert set(mapping.values()) <= set(PlanningInput.model_fields)
    auto = (JAVA / 'AutomationInputs.java').read_text()
    gateway = (JAVA / 'AlgorithmGatewayController.java').read_text()
    for source, target in re.findall(r'\{"([^"]+)","([^"]+)"\}', auto):
        if source in mapping:
            assert mapping[source] == target
    for target, source in re.findall(r'\{"([^"]+)","([^"]+)"\}', gateway):
        if source in mapping:
            assert mapping[source] == target


def test_no_python_request_model_silently_redeclares_a_parameter():
    tree = ast.parse((ROOT / 'algorithm-server/app/schemas.py').read_text())
    for node in tree.body:
        if isinstance(node, ast.ClassDef):
            names = [item.target.id for item in node.body if isinstance(item, ast.AnnAssign)
                     and isinstance(item.target, ast.Name)]
            assert len(names) == len(set(names)), node.name
