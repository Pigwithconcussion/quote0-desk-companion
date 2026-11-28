import argparse
import io
import json
import os
import sys
import time
from datetime import timedelta
from pathlib import Path
from PIL import Image, ImageDraw
from .core import ROOT, SCENES, load_config, now, parse_time, daily_frame, demo_frame
from .render import render
from .api import Client, ApiError
from .store import connect, enqueue
from .engine import tick


def emit(value):
    print(json.dumps(value, ensure_ascii=False), flush=True)


def save_preview(png, target):
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(png)
    emit({'preview': str(target)})


def worker(cfg, demo=False, interval=60):
    if interval < 60:
        raise ValueError('快速轮播间隔至少60秒')
    lockpath = ROOT / 'runtime' / 'worker.lock'
    lockpath.parent.mkdir(exist_ok=True)
    with lockpath.open('a+b') as lock:
        lock.write(b'0') if lock.tell() == 0 else None
        lock.flush()
        lock.seek(0)
        try:
            if os.name == 'nt':
                import msvcrt
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise ValueError('已有后台进程运行') from None
        db = connect()
        started = time.monotonic()
        status_path = ROOT / 'runtime' / 'worker_status.json'
        status = {'pid': os.getpid(), 'worker': 'running', 'mode': 'demo' if demo else 'schedule',
                  'interval_seconds': interval if demo else None, 'started': now().isoformat()}
        status_path.write_text(json.dumps(status), encoding='utf-8')
        emit(status)
        try:
            while True:
                try:
                    cfg = load_config()
                    frame = demo_frame(int((time.monotonic() - started) // interval)) if demo else None
                    result = tick(db, cfg, now(), Client(cfg), fallback_frame=frame)
                    if result['result'] != 'unchanged':
                        emit({'at': now().isoformat(), **result})
                except (ValueError, ApiError, OSError) as exc:
                    emit({'error': str(exc)})
                # Wake on the next demo boundary without adding API latency to every interval.
                remaining = interval - ((time.monotonic() - started) % interval)
                time.sleep(min(15, remaining) if demo else 15)
        finally:
            db.close()
            status['worker'] = 'stopped'
            status_path.write_text(json.dumps(status), encoding='utf-8')


def main():
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8')
    parser = argparse.ArgumentParser(description='小八办公桌陪伴控制器；默认预览，--live 才写入设备/队列')
    commands = parser.add_subparsers(dest='command', required=True)
    preview = commands.add_parser('preview')
    preview.add_argument('--at', help='北京时间 ISO 日期时间')
    preview.add_argument('--scene', choices=SCENES)
    preview.add_argument('--text')
    preview.add_argument('--signature', default='')
    commands.add_parser('gallery')
    doctor = commands.add_parser('doctor')
    doctor.add_argument('--live', action='store_true', help='只读检查真实设备')
    send = commands.add_parser('send')
    send.add_argument('text')
    send.add_argument('--at')
    send.add_argument('--until')
    send.add_argument('--minutes', type=int, default=30)
    send.add_argument('--scene', choices=['13_letter', '14_miss_you'], default='13_letter')
    send.add_argument('--signature')
    send.add_argument('--live', action='store_true')
    cancel = commands.add_parser('cancel')
    cancel.add_argument('id', type=int)
    cancel.add_argument('--live', action='store_true')
    commands.add_parser('messages')
    for name in ('tick', 'run'):
        cmd = commands.add_parser(name)
        cmd.add_argument('--live', action='store_true')
        if name == 'run':
            cmd.add_argument('--demo', action='store_true', help='按序快速轮播12个日常场景，忽略作息限制')
            cmd.add_argument('--interval', type=int, default=60, help='快速轮播间隔秒数，至少60秒')
    args = parser.parse_args()
    cfg = load_config()
    if args.command == 'preview':
        frame = daily_frame(parse_time(args.at) if args.at else now(), cfg)
        scene = args.scene or frame[0]
        text = args.text if args.text is not None else frame[1]
        save_preview(render(scene, text, args.signature, cfg), ROOT / 'output' / 'preview.png')
    elif args.command == 'gallery':
        copies = json.loads((ROOT / 'copy.json').read_text(encoding='utf-8'))
        sheet = Image.new('RGB', (608, 7 * 184), '#eeeeee')
        draw = ImageDraw.Draw(sheet)
        for i, scene in enumerate(SCENES):
            text = copies.get(scene, ['晚上一起吃饭呀，\n我来接你。'])[0]
            png = render(scene, text, '来自你' if i >= 12 else '', cfg)
            target = ROOT / 'output' / (scene + '.png')
            target.parent.mkdir(exist_ok=True)
            target.write_bytes(png)
            x, y = 4 + i % 2 * 304, i // 2 * 184
            sheet.paste(Image.open(io.BytesIO(png)), (x, y))
            draw.text((x, y + 156), scene, fill='black')
        sheet.save(ROOT / 'output' / 'gallery.png')
        emit({'gallery': str(ROOT / 'output' / 'gallery.png'), 'count': 14})
    elif args.command == 'doctor':
        for scene in SCENES:
            render(scene, '素材检查', '', cfg)
        emit({'assets': 14, 'render': 'ok'})
        if args.live:
            client = Client(cfg)
            status, tasks = client.inspect()
            # Summarize schema and status only; never dump response URLs or identifiers.
            emit({'device_status': status.get('status', {}).get('current'),
                  'battery': status.get('status', {}).get('battery'),
                  'last_refresh': status.get('renderInfo', {}).get('last'),
                  'tasks_container': type(tasks).__name__,
                  'task_fields': list(tasks.keys()) if isinstance(tasks, dict) else [],
                  'tasks_count': len(tasks) if isinstance(tasks, list) else None})
            entries = tasks if isinstance(tasks, list) else tasks.get('tasks', tasks.get('data', []))
            if isinstance(entries, list):
                emit({'task_types': [t.get('type') for t in entries if isinstance(t, dict)],
                      'image_api_slots': sum(t.get('type') == 'IMAGE_API' for t in entries if isinstance(t, dict))})
                if len(entries) > 1:
                    emit({'notice': '设备还有其他轮播内容；专属陪伴模式请在 Dot. App 仅保留目标图片 API 循环项，并避免固定内容抢占。'})
    elif args.command == 'send':
        current = now()
        start = parse_time(args.at) if args.at else current
        end = parse_time(args.until) if args.until else start + timedelta(minutes=args.minutes)
        if end <= start or end <= current or (args.at and start < current):
            raise ValueError('预约时间不能在过去，结束时间须晚于开始时间')
        signature = cfg['signature'] if args.signature is None else args.signature
        png = render(args.scene, args.text, signature, cfg)
        save_preview(png, ROOT / 'output' / 'message_preview.png')
        if args.live:
            client = Client(cfg)  # validate credentials before modifying queue
            with connect() as db:
                message_id = enqueue(db, args.text, args.scene, signature, start, end)
                emit({'message_id': message_id, 'starts': start.isoformat(), 'ends': end.isoformat(),
                      'note': '预约发送与到期恢复需要 run --live 持续运行'})
                if start <= now():
                    emit(tick(db, cfg, now(), client))
        else:
            emit({'result': 'preview_only', 'queued': False})
    elif args.command == 'cancel':
        if not args.live:
            emit({'result': 'preview_only', 'would_cancel': args.id})
        else:
            client = Client(cfg)
            with connect() as db:
                cursor = db.execute("UPDATE messages SET state='cancelled' WHERE id=? AND state IN ('pending','active')", (args.id,))
                db.commit()
                if cursor.rowcount == 0:
                    raise ValueError('找不到可撤下的留言')
                emit(tick(db, cfg, now(), client))
    elif args.command == 'messages':
        with connect() as db:
            emit([dict(row) for row in db.execute('SELECT * FROM messages ORDER BY id DESC LIMIT 30')])
    elif args.command == 'tick':
        if args.live:
            with connect() as db:
                emit(tick(db, cfg, now(), Client(cfg)))
        else:
            save_preview(render(*daily_frame(now(), cfg), cfg), ROOT / 'output' / 'preview.png')
    elif args.command == 'run':
        if not args.live:
            raise ValueError('后台会持续更新设备，请用 run --live 启动')
        worker(cfg, demo=args.demo, interval=args.interval)


if __name__ == '__main__':
    try:
        main()
    except KeyboardInterrupt:
        print('已停止后台。')
    except (ValueError, ApiError, OSError) as exc:
        emit({'error': str(exc)})
        sys.exit(1)
