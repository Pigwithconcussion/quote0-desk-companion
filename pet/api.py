import base64
import json
import os
import re
import urllib.error
import urllib.request
from urllib.parse import quote
from .core import ROOT


class ApiError(RuntimeError):
    pass


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise ApiError('设备 API 意外重定向，已停止请求')


def credentials(cfg):
    key, device = os.getenv('DOT_API_KEY'), os.getenv('DOT_DEVICE_ID')
    if not key or not device:
        path = ROOT / cfg['credentials']
        if not path.exists():
            raise ValueError('未找到凭据文件或 DOT_API_KEY / DOT_DEVICE_ID')
        content = path.read_text(encoding='utf-8-sig')
        fields = {}
        for line in content.splitlines():
            parts = re.split(r'[:：=]', line, maxsplit=1)
            if len(parts) == 2:
                fields[parts[0].strip().upper()] = parts[1].strip()
        key = key or fields.get('API KEY') or fields.get('DOT_API_KEY')
        device = device or fields.get('设备序列号') or fields.get('DOT_DEVICE_ID')
    if not key or not device or not re.fullmatch(r'[A-Za-z0-9_-]+', device):
        raise ValueError('凭据字段不完整或设备编号格式无效')
    return key, device


class Client:
    def __init__(self, cfg):
        self.key, device = credentials(cfg)
        self.base = 'https://dot.mindreset.tech/api/authV2/open/device/' + quote(device, safe='')
        self.task_key = cfg.get('task_key')

    def request(self, path, payload=None):
        data = None if payload is None else json.dumps(payload).encode('utf-8')
        req = urllib.request.Request(self.base + path, data=data,
            headers={'Authorization': 'Bearer ' + self.key, 'Content-Type': 'application/json'})
        try:
            with urllib.request.build_opener(NoRedirect()).open(req, timeout=20) as response:
                return json.load(response)
        except urllib.error.HTTPError as exc:
            # Never expose URLs, response bodies, credentials, or user content in errors.
            raise ApiError('设备 API HTTP ' + str(exc.code)) from None
        except (urllib.error.URLError, TimeoutError, OSError, ValueError):
            raise ApiError('设备 API 网络或响应异常') from None

    def push(self, png):
        if not self.task_key:
            tasks = self.request('/loop/list')
            slots = [t for t in tasks if isinstance(t, dict) and t.get('type') == 'IMAGE_API'] if isinstance(tasks, list) else []
            if len(slots) != 1 or not slots[0].get('key'):
                raise ApiError('请在 Dot. App 添加一个图片 API 循环内容；多个槽位需配置 task_key')
            self.task_key = slots[0]['key']
        payload = {'taskType': 'loop', 'refreshNow': True, 'border': 0,
                   'ditherType': 'NONE', 'image': base64.b64encode(png).decode('ascii')}
        if self.task_key:
            payload['taskKey'] = self.task_key
        self.request('/image', payload)

    def inspect(self):
        status = self.request('/status')
        tasks = self.request('/loop/list')
        return status, tasks
