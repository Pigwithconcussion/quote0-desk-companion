import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TZ = timezone(timedelta(hours=8), 'Asia/Shanghai')
SCENES = ['01_morning', '02_work', '03_idle', '04_water', '05_stretch',
          '06_look_far', '07_lunch', '08_nap', '09_afternoon', '10_cheer',
          '11_off_work', '12_goodbye', '13_letter', '14_miss_you']


def now():
    return datetime.now(TZ)


def parse_time(value):
    dt = datetime.fromisoformat(value)
    return dt.replace(tzinfo=TZ) if dt.tzinfo is None else dt.astimezone(TZ)


def minute(value):
    h, m = map(int, value.split(':'))
    if not (0 <= h < 24 and 0 <= m < 60):
        raise ValueError('时间必须为有效的 HH:MM')
    return h * 60 + m


def load_config(path=ROOT / 'config.json'):
    cfg = json.loads(Path(path).read_text(encoding='utf-8-sig'))
    boundaries = [minute(cfg[k]) for k in ('morning_start', 'lunch_start',
                  'afternoon_start', 'leaving_start', 'work_end')]
    if boundaries != sorted(set(boundaries)):
        raise ValueError('作息时间必须严格递增')
    if cfg['rotation_minutes'] < 1 or not 1 <= cfg['reminder_minutes'] <= 30:
        raise ValueError('轮播/提醒间隔无效')
    for t, scene in cfg['reminders'].items():
        minute(t)
        if scene not in SCENES:
            raise ValueError('提醒场景不存在')
    for day, enabled in cfg['date_overrides'].items():
        datetime.strptime(day, '%Y-%m-%d')
        if not isinstance(enabled, bool):
            raise ValueError('日期覆盖必须为 true 或 false')
    return cfg


def scene_at(dt, cfg):
    dt = dt.astimezone(TZ)
    active = cfg['date_overrides'].get(dt.date().isoformat(), dt.weekday() in cfg['workdays'])
    m = dt.hour * 60 + dt.minute
    start, lunch, afternoon, leaving, end = [minute(cfg[k]) for k in
        ('morning_start', 'lunch_start', 'afternoon_start', 'leaving_start', 'work_end')]
    if not active or m < start or m >= end:
        return '12_goodbye'
    if m >= leaving:
        return '11_off_work'
    if lunch <= m < afternoon:
        return '07_lunch' if m < lunch + 30 else '08_nap'
    for t, scene in cfg['reminders'].items():
        if minute(t) <= m < minute(t) + cfg['reminder_minutes']:
            return scene
    base = start if m < lunch else afternoon
    if m < base + 15:
        return '01_morning' if m < lunch else '09_afternoon'
    return ['02_work', '03_idle', '10_cheer'][((m - base) // cfg['rotation_minutes']) % 3]


def daily_frame(dt, cfg):
    scene = scene_at(dt, cfg)
    copies = json.loads((ROOT / 'copy.json').read_text(encoding='utf-8'))
    key = 'friday' if scene == '11_off_work' and dt.astimezone(TZ).weekday() == 4 else scene
    # Stable through a scene: avoid extra refreshes at unrelated minute boundaries.
    text = copies[key][dt.astimezone(TZ).date().toordinal() % len(copies[key])]
    return scene, text, ''


def demo_frame(index):
    """Cycle through everyday scenes; personal message artwork stays opt-in."""
    scenes = SCENES[:12]
    scene = scenes[index % len(scenes)]
    copies = json.loads((ROOT / 'copy.json').read_text(encoding='utf-8'))
    variants = copies[scene]
    return scene, variants[(index // len(scenes)) % len(variants)], ''
