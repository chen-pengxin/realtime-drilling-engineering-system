"""Explicit, redacted startup settings; no environment dump or credential values."""
import os
from pathlib import Path
from urllib.parse import urlsplit


def settings():
    base = Path(__file__).resolve().parents[2]
    rows = []
    def add(key, label, default='', secret=False, address=False):
        value = os.getenv(key, str(default))
        if secret:
            value = '已配置' if value else '未配置'
        elif address and value:
            try:
                url = urlsplit(value)
                value = f'{url.scheme}://{url.hostname or ""}' + (f':{url.port}' if url.port else '') + url.path
            except ValueError:
                value = '已配置（地址格式待核对）'
        rows.append(dict(key=key, label=label, value=value or '未配置', effect='重启计算服务生效'))
    for key,label,default in [
        ('DRILLING_SERVICE_ROLE','计算服务职责','all'),
        ('TRAIN_TEMPLATE_ROOT','训练模板目录',base/'train_templates'),
        ('TRAIN_DATA_ROOT','训练数据目录',base/'data'),
        ('MODEL_ROOT','模型文件目录',base/'models'),
        ('TRAINING_STATE_FILE','训练任务状态文件',''),
        ('PREDICTION_STATE_FILE','预测任务状态文件',''),
        ('DRILLING_ATTITUDE_STATE_ROOT','姿态模型版本目录',Path.home()/'.ruoyi/prediction-models/attitude-v1'),
        ('DRILLING_ATTITUDE_DATA_ROOT','姿态模型内置数据目录',base/'app/tasks/prediction/attitude_v1/package/data'),
        ('DRILLING_ATTITUDE_CACHE_ROOT','姿态模型计算缓存目录','系统临时目录/drilling-attitude-cache'),
        ('DRILLING_CONNECTOR_INBOX','连接器消息暂存文件','data/connector_inbox.sqlite3'),
        ('DRILLING_FILE_SOURCE_ROOT','连接器文件授权根目录',os.getenv('TRAIN_DATA_ROOT','')),
        ('DRILLING_SQLITE_ROOT','连接器SQLite授权根目录',os.getenv('TRAIN_DATA_ROOT','')),
        ('DRILLING_SCAN_CACHE','防碰扫描缓存文件','data/native_scan_cache.sqlite3'),
        ('DRILLING_LEGACY_WORD_READER','旧版Word解析程序',base/'tools/legacy-office-reader/target/legacy-office-reader.jar'),
        ('DRILLING_REPORT_FONT','报告字体','系统平台默认字体'),
        ('TRAINING_QUEUE_STREAM','训练队列Stream','drilling:training:queue'),
        ('TRAINING_QUEUE_GROUP','训练队列消费者组','training-workers'),
        ('TRAINING_QUEUE_CONSUMER','训练队列消费者名称','启动时生成唯一名称'),
        ('MINIO_BUCKET','模型对象存储桶','drilling-models'),
    ]: add(key,label,default)
    for key,label in [('DRILLING_COLLISION_URL','再规划调用的防碰服务地址'),('REDIS_URL','训练队列Redis地址'),('MINIO_ENDPOINT','模型对象存储地址'),('TASK_CALLBACK_URL','训练事件回调地址')]:
        add(key,label,address=True)
    for key,label in [('DRILLING_SERVICE_TOKEN','计算服务访问令牌'),('DRILLING_CONNECTOR_TOKEN','连接器访问令牌'),('DRILLING_CONNECTOR_CREDENTIAL_KEY','连接器凭据加密密钥'),('TASK_CALLBACK_TOKEN','训练回调令牌'),('MINIO_ACCESS_KEY','对象存储访问密钥'),('MINIO_SECRET_KEY','对象存储私有密钥')]:
        add(key,label,secret=True)
    return rows
