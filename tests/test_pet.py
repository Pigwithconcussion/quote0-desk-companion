import base64
import io
import json
import unittest
import urllib.error
from pathlib import Path
from unittest.mock import patch
from PIL import Image
from pet.core import ROOT, load_config, parse_time, scene_at, daily_frame, demo_frame, SCENES
from pet.render import render, font, font_path, glyphs
from pet.store import connect, enqueue, get
from pet.engine import tick
from pet.api import Client, ApiError


class FakeClient:
    def __init__(self):
        self.calls = []
        self.fail = False

    def push(self, png):
        self.calls.append(png)
        if self.fail:
            raise ApiError('设备 API 网络或响应异常')


class PetTests(unittest.TestCase):
    def setUp(self):
        self.cfg = load_config()
        self.db = connect(Path(':memory:'))
        self.client = FakeClient()

    def tearDown(self):
        self.db.close()

    def dt(self, t):
        return parse_time('2026-11-02T' + t)

    def test_schedule_boundaries(self):
        for t, scene in [('08:59', '12_goodbye'), ('09:00', '01_morning'),
            ('09:15', '02_work'), ('10:00', '04_water'), ('10:09', '04_water'),
            ('10:10', '10_cheer'), ('12:00', '07_lunch'), ('12:30', '08_nap'),
            ('13:29', '08_nap'), ('13:30', '09_afternoon'), ('14:30', '04_water'),
            ('15:30', '05_stretch'), ('16:30', '04_water'), ('17:45', '11_off_work'),
            ('18:00', '12_goodbye')]:
            with self.subTest(t=t):
                self.assertEqual(scene_at(self.dt(t), self.cfg), scene)

    def test_weekend_and_overrides(self):
        saturday = parse_time('2026-10-31T10:00')
        self.assertEqual(scene_at(saturday, self.cfg), '12_goodbye')
        self.cfg['date_overrides']['2026-10-31'] = True
        self.assertEqual(scene_at(saturday, self.cfg), '04_water')
        self.cfg['date_overrides']['2026-11-02'] = False
        self.assertEqual(scene_at(self.dt('10:00'), self.cfg), '12_goodbye')

    def test_timezone(self):
        self.assertEqual(scene_at(parse_time('2026-11-02T01:00+00:00'), self.cfg), '01_morning')

    def test_lunch_suppresses_reminders(self):
        self.cfg['reminders']['12:00'] = '04_water'
        self.assertEqual(scene_at(self.dt('12:00'), self.cfg), '07_lunch')

    def test_friday_copy(self):
        self.assertIn('周', daily_frame(parse_time('2026-11-06T17:50'), self.cfg)[1])

    def test_all_assets_and_copies_render(self):
        copies = json.loads((ROOT / 'copy.json').read_text(encoding='utf-8'))
        for scene in SCENES:
            for text in copies.get(scene, ['晚上一起吃饭呀，\n我来接你。']):
                with self.subTest(scene=scene, text=text):
                    png = render(scene, text, '来自你', self.cfg)
                    im = Image.open(io.BytesIO(png))
                    self.assertEqual(im.size, (296, 152))
                    self.assertEqual(im.mode, '1')
                    self.assertLess(len(png), 3 * 1024 * 1024)

    def test_text_rejection(self):
        for text in ['', '字'*25, 'a\nb\nc\nd', 'a\tb']:
            with self.assertRaises(ValueError):
                render('13_letter', text, '', self.cfg)
        with self.assertRaises(ValueError):
            render('13_letter', '你好', '字'*9, self.cfg)

    def test_message_priority_and_expiry(self):
        enqueue(self.db, '晚上一起吃饭', '13_letter', '', self.dt('09:55'), self.dt('10:20'))
        self.assertEqual(tick(self.db, self.cfg, self.dt('10:00'), self.client)['scene'], '13_letter')
        self.assertEqual(tick(self.db, self.cfg, self.dt('10:20'), self.client)['scene'], '10_cheer')
        self.assertEqual(self.db.execute('SELECT state FROM messages').fetchone()[0], 'expired')

    def test_future_and_missed_messages(self):
        enqueue(self.db, '你好', '13_letter', '', self.dt('10:00'), self.dt('10:30'))
        self.assertNotEqual(tick(self.db, self.cfg, self.dt('09:59'), self.client)['scene'], '13_letter')
        self.assertNotEqual(tick(self.db, self.cfg, self.dt('11:00'), self.client)['scene'], '13_letter')

    def test_replacement_does_not_resurrect(self):
        enqueue(self.db, '旧留言', '13_letter', '', self.dt('10:00'), self.dt('11:00'))
        tick(self.db, self.cfg, self.dt('10:00'), self.client)
        enqueue(self.db, '新留言', '14_miss_you', '', self.dt('10:05'), self.dt('10:10'))
        self.assertEqual(tick(self.db, self.cfg, self.dt('10:05'), self.client)['scene'], '14_miss_you')
        self.assertNotEqual(tick(self.db, self.cfg, self.dt('10:10'), self.client)['scene'], '13_letter')

    def test_dedup_survives_new_client(self):
        tick(self.db, self.cfg, self.dt('10:00'), self.client)
        other = FakeClient()
        self.assertEqual(tick(self.db, self.cfg, self.dt('10:01'), other)['result'], 'unchanged')
        self.assertEqual(other.calls, [])

    def test_retry_and_stale_content(self):
        self.client.fail = True
        enqueue(self.db, '稍后见', '13_letter', '', self.dt('10:00'), self.dt('10:01'))
        self.assertEqual(tick(self.db, self.cfg, self.dt('10:00'), self.client)['result'], 'failed')
        self.assertEqual(get(self.db, 'last_hash'), '')
        self.assertEqual(tick(self.db, self.cfg, self.dt('10:00:15'), self.client)['result'], 'retry_wait')
        self.client.fail = False
        result = tick(self.db, self.cfg, self.dt('10:01'), self.client)
        self.assertEqual(result['scene'], '04_water')
        self.assertEqual(result['result'], 'submitted_not_read_receipt')

    def test_api_payload(self):
        with patch('pet.api.credentials', return_value=('test-key', 'TEST123')):
            client = Client(self.cfg)
        client.task_key = 'slot'
        with patch.object(client, 'request') as request:
            client.push(b'png')
            path, body = request.call_args.args
            self.assertEqual(path, '/image')
            self.assertEqual(body['taskType'], 'loop')
            self.assertTrue(body['refreshNow'])
            self.assertEqual(body['taskKey'], 'slot')
            self.assertEqual(base64.b64decode(body['image']), b'png')

    def test_api_error_does_not_leak(self):
        with patch('pet.api.credentials', return_value=('SECRET', 'TEST123')):
            client = Client(self.cfg)
        error = urllib.error.HTTPError('https://secret.invalid', 403, 'SECRET', {}, None)
        client.task_key = 'slot'
        with patch('urllib.request.OpenerDirector.open', side_effect=error):
            with self.assertRaises(ApiError) as caught:
                client.push(b'png')
            self.assertEqual(str(caught.exception), '设备 API HTTP 403')

    def test_api_slot_selection(self):
        with patch('pet.api.credentials', return_value=('test-key', 'TEST123')):
            client = Client(self.cfg)
        with patch.object(client, 'request', side_effect=[[{'type': 'TEXT_API', 'key': 'text'}, {'type': 'IMAGE_API', 'key': 'image'}], {}]) as request:
            client.push(b'png')
            self.assertEqual(request.call_args.args[1]['taskKey'], 'image')
        for slots in ([], [{'type': 'IMAGE_API', 'key': 'a'}, {'type': 'IMAGE_API', 'key': 'b'}]):
            client.task_key = ''
            with patch.object(client, 'request', return_value=slots):
                with self.assertRaises(ApiError):
                    client.push(b'png')

    def test_cancel_restores_scene(self):
        ident = enqueue(self.db, '你好', '13_letter', '', self.dt('10:00'), self.dt('10:30'))
        tick(self.db, self.cfg, self.dt('10:00'), self.client)
        self.db.execute("UPDATE messages SET state='cancelled' WHERE id=?", (ident,))
        self.db.commit()
        self.assertEqual(tick(self.db, self.cfg, self.dt('10:01'), self.client)['scene'], '04_water')

    def test_short_retry_succeeds(self):
        self.client.fail = True
        tick(self.db, self.cfg, self.dt('10:00'), self.client)
        self.client.fail = False
        self.assertEqual(tick(self.db, self.cfg, self.dt('10:00:30'), self.client)['result'], 'submitted_not_read_receipt')
        self.assertEqual(get(self.db, 'attempts'), '0')

    def test_demo_cycles_all_daily_scenes_and_copy(self):
        self.assertEqual([demo_frame(i)[0] for i in range(12)], SCENES[:12])
        self.assertEqual(demo_frame(12)[0], '01_morning')
        self.assertNotEqual(demo_frame(0)[1], demo_frame(12)[1])
        self.assertEqual(demo_frame(24), demo_frame(0))

    def test_demo_runs_weekends_and_preserves_message_priority(self):
        dt = parse_time('2026-10-31T12:00')
        result = tick(self.db, self.cfg, dt, self.client, fallback_frame=demo_frame(0))
        self.assertEqual(result['scene'], '01_morning')
        enqueue(self.db, '收到啦', '13_letter', '', dt, parse_time('2026-10-31T12:01'))
        self.assertEqual(tick(self.db, self.cfg, dt, self.client, fallback_frame=demo_frame(0))['scene'], '13_letter')
        result = tick(self.db, self.cfg, parse_time('2026-10-31T12:01'), self.client, fallback_frame=demo_frame(1))
        self.assertEqual(result['scene'], '02_work')

    def test_japanese_labels_are_covered_and_fit(self):
        labels = json.loads((ROOT / 'japanese.json').read_text(encoding='utf-8'))
        cmap = glyphs(font_path(self.cfg['japanese_font']))
        for scene in SCENES:
            label = labels[scene]
            self.assertTrue({ord(c) for c in label}.issubset(cmap))
            self.assertLessEqual(font(self.cfg, 14, label, key='japanese_font').getlength(label), 152)

    def test_japanese_can_be_disabled(self):
        with_jp = render('01_morning', '早上好', '', self.cfg)
        self.cfg['japanese_enabled'] = False
        without_jp = render('01_morning', '早上好', '', self.cfg)
        self.assertNotEqual(with_jp, without_jp)

    def test_font_falls_back_for_unsupported_characters(self):
        primary = glyphs(font_path(self.cfg['font']))
        fallback = glyphs(font_path(self.cfg['fallback_font']))
        rare = next(c for c in fallback - primary if 0x4E00 <= c <= 0x9FFF)
        self.assertEqual(str(font(self.cfg, 18, chr(rare)).path), font_path(self.cfg['fallback_font']))


if __name__ == '__main__':
    unittest.main()
