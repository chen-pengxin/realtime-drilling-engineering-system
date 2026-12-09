"""公共路径与小工具。数据目录和输出目录可用环境变量 DATA_DIR / OUT_DIR 覆盖。"""
import os, hashlib, json, subprocess, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.environ.get('DRILLING_ATTITUDE_DATA_ROOT', os.path.join(ROOT, 'data'))
OUT = os.environ.get('DRILLING_ATTITUDE_CACHE_ROOT', os.path.join(__import__('tempfile').gettempdir(), 'drilling-attitude-cache'))
os.makedirs(OUT, exist_ok=True)


def p_data(*a):
    return os.path.join(DATA, *a)


def p_out(*a):
    d = os.path.join(OUT, *a[:-1]) if len(a) > 1 else OUT
    os.makedirs(d, exist_ok=True)
    return os.path.join(OUT, *a)


def sha256_file(path, n=1 << 20):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        while True:
            b = f.read(n)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def code_version():
    """源码哈希：src 下所有 .py 的内容哈希，用于模型注册表追溯。"""
    h = hashlib.sha256()
    for dp, _, fs in sorted(os.walk(os.path.join(ROOT, 'src'))):
        for f in sorted(fs):
            if f.endswith('.py'):
                h.update(open(os.path.join(dp, f), 'rb').read())
    return h.hexdigest()[:16]


def pick_device(arg='auto'):
    import torch
    if arg == 'auto':
        return 'cuda' if torch.cuda.is_available() else 'cpu'
    return arg
