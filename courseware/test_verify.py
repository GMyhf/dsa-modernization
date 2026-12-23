"""Courseware gate regressions; run with python -m unittest discover -s courseware."""
import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import verify
from pptx import Presentation
from pptx.dml.color import RGBColor


class GateRegressionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.stem = verify.build_all.CHAPTERS['01']
        self.pptx = self.root / (self.stem + '.pptx')
        self.meta = dict(title='Test', subtitle='Subtitle', footer='Footer', info='Info')
        self.modules = {'01': SimpleNamespace(META=self.meta, SLIDES=[])}
        verify.deck.build(self.meta, [], str(self.pptx))
        (self.root / 'README.md').write_text(
            f'| 1 | `{self.stem}` | 1 |\n', encoding='utf-8')
        self.patch = patch.object(verify, 'HERE', self.root)
        self.patch.start()
        self.addCleanup(self.patch.stop)
        verify.FAILURES.clear()
        verify.NOTES.clear()

    def test_unchanged_deck_passes(self):
        verify.check_regenerate(['01'], self.modules)
        self.assertEqual(verify.FAILURES, [])

    def test_moved_shape_is_rejected(self):
        prs = Presentation(self.pptx)
        prs.slides[0].shapes[0].left += 914400
        prs.save(self.pptx)
        verify.check_regenerate(['01'], self.modules)
        self.assertTrue(verify.FAILURES, 'Changed layout must require regeneration')

    def test_changed_background_is_rejected(self):
        prs = Presentation(self.pptx)
        fill = prs.slides[0].background.fill
        fill.solid()
        fill.fore_color.rgb = RGBColor(255, 0, 0)
        prs.save(self.pptx)
        verify.check_regenerate(['01'], self.modules)
        self.assertTrue(verify.FAILURES)

    def test_zip_timestamps_do_not_require_regeneration(self):
        contents = verify.package_contents(self.pptx)
        with zipfile.ZipFile(self.pptx, 'w') as package:
            for name, data in contents.items():
                info = zipfile.ZipInfo(name, date_time=(2000, 1, 1, 0, 0, 0))
                package.writestr(info, data)
        verify.check_regenerate(['01'], self.modules)
        self.assertEqual(verify.FAILURES, [])

    def render(self, bbox, returncode=0):
        def run(cmd, **kwargs):
            output = ''
            code = 0
            if '--convert-to' in cmd:
                out = Path(cmd[cmd.index('--outdir') + 1])
                (out / (self.stem + '.pdf')).touch()
            elif cmd[0] == 'pdffonts':
                output = 'name type encoding emb sub uni object ID\n'
                output += 'ABC+NotoSansCJKsc Type 1 Identity-H yes yes yes 1 0\n'
            elif '-bbox' in cmd:
                output, code = bbox, returncode
            return SimpleNamespace(stdout=output, stderr='probe error', returncode=code)
        with patch.object(verify.subprocess, 'run', side_effect=run):
            verify.check_render(['01'])

    def test_text_extraction_failure_is_rejected(self):
        self.render('', returncode=1)
        self.assertTrue(verify.FAILURES, 'Failed extraction must not pass as zero pages')

    def test_empty_extraction_is_rejected(self):
        self.render('')
        self.assertTrue(verify.FAILURES)

    def test_extra_page_is_rejected(self):
        self.render('<page width="960" height="540"></page>' * 2)
        self.assertTrue(verify.FAILURES)

    def test_valid_render_passes(self):
        self.render('<page width="960" height="540">'
                    '<word xMin="20" yMin="20" xMax="40" yMax="40">Test</word>'
                    '</page>')
        self.assertEqual(verify.FAILURES, [])


class VideoPendingTests(unittest.TestCase):
    """D-043：课件可以先改、视频晚点再合成——但登记表本身也要经得起查。"""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.stem = verify.build_all.CHAPTERS['01']
        self.pptx = self.root / (self.stem + '.pptx')
        meta = dict(title='Test', subtitle='Subtitle', footer='Footer', info='Info')
        self.modules = {'01': SimpleNamespace(META=meta, SLIDES=[])}   # 只有封面 1 页
        verify.deck.build(meta, [], str(self.pptx))
        (self.root / 'content').mkdir()
        (self.root / 'video').mkdir()
        self.script = self.root / 'content' / 'ch01_narration.md'
        self.script.write_text('# 讲稿\n\n---\n\n## P1｜封面\n\n各位同学好。\n', encoding='utf-8')
        self.timeline = self.root / 'video' / 'ch01.timeline.json'
        verify.make_video.write_timeline(
            [dict(page=1, title='封面', clip=3.0, chars=6)], self.timeline,
            verify.make_video.pptx_digest(self.pptx), verify.make_video.script_digest(self.script), 3.0)
        (self.root / 'video' / 'ch01.srt').write_text(
            '1\n00:00:00,000 --> 00:00:03,000\n各位同学好。\n', encoding='utf-8')
        self.pending = self.root / 'video' / 'pending.json'
        self.patch = patch.object(verify, 'HERE', self.root)
        self.patch.start()
        self.addCleanup(self.patch.stop)
        verify.FAILURES.clear()
        verify.NOTES.clear()
        verify.PENDING_VIDEO.clear()

    def register(self, **overrides):
        item = dict(chapter='01', reason='先改课件，攒几处再合成', by='Claude', date='2026-10-13')
        item.update(overrides)
        self.pending.write_text(json.dumps({'pending': [item]}, ensure_ascii=False), encoding='utf-8')

    def make_stale(self):
        self.script.write_text('# 讲稿\n\n---\n\n## P1｜封面\n\n各位同学好，改了一句。\n', encoding='utf-8')

    def test_up_to_date_video_passes(self):
        verify.check_video(['01'], self.modules)
        self.assertEqual(verify.FAILURES, [])

    def test_stale_video_fails_without_registration(self):
        self.make_stale()
        verify.check_video(['01'], self.modules)
        self.assertTrue(any('视频过期' in f for f in verify.FAILURES))

    def test_registered_stale_video_is_a_loud_note(self):
        """变异：登记了也照样 fail → 这里会红。"""
        self.make_stale()
        self.register()
        verify.check_video(['01'], self.modules)
        self.assertEqual(verify.FAILURES, [])
        self.assertEqual(verify.PENDING_VIDEO, ['01'])
        self.assertTrue(any(n.startswith('· ⚠ 第01章视频待合成') for n in verify.NOTES))
        self.assertTrue(any('视频过期' in n for n in verify.NOTES), '降级的问题要逐条列出来')

    def test_registered_but_up_to_date_fails(self):
        """登记表不许过期。变异：去掉「已同版就判红」→ 这里会红。"""
        self.register()
        verify.check_video(['01'], self.modules)
        self.assertTrue(any('登记该删掉' in f for f in verify.FAILURES))

    def test_narration_mismatch_still_fails_when_registered(self):
        """讲稿是视频的源，不降级。"""
        self.script.write_text('# 讲稿\n\n## P1｜封面\n\n甲。\n\n## P2｜多出来的一页\n\n乙。\n', encoding='utf-8')
        self.register()
        verify.check_video(['01'], self.modules)
        self.assertTrue(any('一页一节' in f for f in verify.FAILURES))

    def test_registration_without_reason_fails(self):
        self.make_stale()
        self.register(reason='')
        verify.check_video(['01'], self.modules)
        self.assertTrue(any('缺 reason' in f for f in verify.FAILURES))
        self.assertTrue(any('视频过期' in f for f in verify.FAILURES), '缺字段的登记不能生效')

    def test_registration_of_unwritten_chapter_fails(self):
        self.register(chapter='02')
        verify.check_video(['01'], self.modules)
        self.assertTrue(any('第02章' in f for f in verify.FAILURES))

    # Codex 复核 T-085（P1）：登记只降级「视频旧了」，源或记录缺了、坏了照样判红。
    def test_registered_missing_timeline_still_fails(self):
        self.make_stale()
        self.register()
        self.timeline.unlink()
        verify.check_video(['01'], self.modules)
        self.assertTrue(any('时间轴不存在' in f for f in verify.FAILURES))
        self.assertEqual(verify.PENDING_VIDEO, [])

    def test_registered_malformed_timeline_still_fails(self):
        self.make_stale()
        self.register()
        self.timeline.write_text('{not json', encoding='utf-8')
        verify.check_video(['01'], self.modules)
        self.assertTrue(any('不是合法 JSON' in f for f in verify.FAILURES))

    def test_registered_timeline_missing_field_still_fails(self):
        self.make_stale()
        self.register()
        self.timeline.write_text(json.dumps({'sections': []}), encoding='utf-8')
        verify.check_video(['01'], self.modules)
        self.assertTrue(any('时间轴缺字段' in f for f in verify.FAILURES))

    def test_registered_missing_subtitles_still_fails(self):
        self.make_stale()
        self.register()
        (self.root / 'video' / 'ch01.srt').unlink()
        verify.check_video(['01'], self.modules)
        self.assertTrue(any('缺字幕' in f for f in verify.FAILURES))

    def test_registered_missing_narration_still_fails(self):
        self.register()
        self.script.unlink()
        verify.check_video(['01'], self.modules)
        self.assertTrue(any('没有旁白讲稿' in f for f in verify.FAILURES))

    def test_unregistered_missing_narration_is_only_skipped(self):
        """没登记、也没讲稿的章（还没做视频）照旧只提示——行为不变。"""
        self.script.unlink()
        verify.check_video(['01'], self.modules)
        self.assertEqual(verify.FAILURES, [])

    def test_clear_pending_removes_only_that_chapter(self):
        """make_video.py 合成成功后自动删登记。"""
        items = [dict(chapter='01', reason='a', by='Claude', date='2026-10-13'),
                 dict(chapter='02', reason='b', by='Claude', date='2026-10-13')]
        self.pending.write_text(json.dumps({'pending': items}), encoding='utf-8')
        removed = verify.make_video.clear_pending('01', self.pending)
        self.assertEqual(removed['reason'], 'a')
        left = json.loads(self.pending.read_text(encoding='utf-8'))['pending']
        self.assertEqual([it['chapter'] for it in left], ['02'])
        self.assertIsNone(verify.make_video.clear_pending('01', self.pending))


class AudioCacheTests(unittest.TestCase):
    """TTS 中途失败不能留下「看起来命中」的空缓存（2026-10-13 合成第五章时踩到：
    edge-tts 403 留下 0 字节 mp3，下一次直接当缓存命中，卡在 ffprobe 上）。"""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.audio = Path(self.tmp.name) / 'audio'
        self.sections = [dict(page=1, title='封面', text='各位同学好。')]
        self.calls = []

    def fake_run(self, write_bytes):
        def run(cmd, **kw):
            self.calls.append(cmd[0])
            out = Path(cmd[cmd.index('--write-media') + 1])
            out.write_bytes(write_bytes)
        return run

    def synth(self, write_bytes):
        mv = verify.make_video
        with patch.object(mv, 'run', side_effect=self.fake_run(write_bytes)), \
             patch.object(mv, 'duration', return_value=1.0):
            return mv.synth(self.sections, self.audio)

    def test_failed_tts_leaves_no_cache_hit(self):
        """变异：直接写成正式名、不查 0 字节 → 这里会红。"""
        with self.assertRaises(SystemExit):
            self.synth(b'')
        self.assertEqual(list(self.audio.glob('n-*.mp3')), [], '失败的 TTS 不能留下正式缓存文件')

    def test_unreadable_audio_is_not_renamed_into_cache(self):
        """.part 非空、但 duration() 读不出时长（ffprobe 失败时 run 会 sys.exit）：
        不能改名成正式缓存（Codex 复核 T-087 建议补的用例）。变异：先改名、再读时长 → 这里会红。"""
        mv = verify.make_video
        with patch.object(mv, 'run', side_effect=self.fake_run(b'not-an-mp3')), \
             patch.object(mv, 'duration', side_effect=SystemExit('ffprobe failed')):
            with self.assertRaises(SystemExit):
                mv.synth(self.sections, self.audio)
        self.assertEqual(list(self.audio.glob('n-*.mp3')), [], '读不出时长的音频不能进缓存')

    def test_empty_cache_from_old_runs_is_resynthesized(self):
        """变异：缓存命中只看 exists() → 这里会红。"""
        self.audio.mkdir(parents=True)
        mv = verify.make_video
        spoken = mv.norm_for_tts(self.sections[0]['text'])
        key = mv.hashlib.sha256(('%s|%s|%s' % (mv.VOICE, mv.RATE, spoken)).encode('utf-8')).hexdigest()[:16]
        broken = self.audio / f'n-01-{key}.mp3'
        broken.write_bytes(b'')
        self.synth(b'ID3fake-mp3')
        self.assertEqual(self.calls, ['edge-tts'], '0 字节的旧缓存必须重新合成')
        self.assertGreater(broken.stat().st_size, 0)

    def test_good_cache_is_reused(self):
        self.synth(b'ID3fake-mp3')
        self.calls.clear()
        self.synth(b'ID3fake-mp3')
        self.assertEqual(self.calls, [], '非空缓存应直接复用')


class ExamUnitTests(unittest.TestCase):
    """期末卷单元（T-098）：逐句字幕、讲义时间索引、矢量图摘要。"""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def test_long_cue_is_split_without_losing_text_or_time(self):
        sentence = '第一组数据排好以后放回原来的位置，第二组数据也照这样处理，最后把四组合起来，就得到这一趟的结果。'
        srt = self.root / 'a.srt'
        srt.write_text(f'1\n00:00:01,000 --> 00:00:09,000\n{sentence}\n', encoding='utf-8')
        cues = verify.make_video.read_cues(srt)
        self.assertGreater(len(cues), 1)
        self.assertTrue(all(len(c[2]) <= verify.make_video.CUE_MAX for c in cues))
        strip = str.maketrans('', '', '，。')
        self.assertEqual(''.join(c[2] for c in cues).translate(strip), sentence.translate(strip))
        self.assertAlmostEqual(cues[0][0], 1.0)
        self.assertAlmostEqual(cues[-1][1], 9.0)
        for a, b in zip(cues, cues[1:]):
            self.assertAlmostEqual(a[1], b[0])

    def test_overlapping_cues_are_trimmed(self):
        srt = self.root / 'b.srt'
        srt.write_text('1\n00:00:00,100 --> 00:00:01,425\n同学们好。\n\n'
                       '2\n00:00:01,375 --> 00:00:02,000\n这一讲。\n', encoding='utf-8')
        self.assertEqual(verify.make_video.read_cues(srt), [(0.1, 1.375, '同学们好'), (1.375, 2.0, '这一讲')])

    def test_preview_keeps_the_subtitle_track(self):
        """第一次转出来的轻量版没有字幕，讲义却写着有（T-098）。"""
        with patch.object(verify.make_video, 'run') as run:
            verify.make_video.make_preview(self.root / 'a.mp4', self.root / 'b.mp4')
        self.assertIn('0:s?', run.call_args.args[0])

    def test_index_groups_pages_of_one_question(self):
        rows = [dict(page=i, title=t, start=s) for i, (t, s) in enumerate(
            [('封面', '00:00'), ('二.5 规则', '00:30'), ('二.5 插入 9', '01:10'), ('二.6 题面', '02:00'), ('一.4 与一.5', '03:00')], 1)]
        block = verify.make_video.index_block(rows)
        self.assertIn('| 00:30 | 二.5 | 2–3 |', block)
        self.assertIn('| 02:00 | 二.6 | 4 |', block)
        self.assertIn('| 03:00 | 一.4 与一.5 | 5 |', block)
        self.assertNotIn('01:10', block)

    def test_index_rewrite_is_repeatable_and_keeps_the_prose(self):
        mv = verify.make_video
        md = self.root / 'x.md'
        md.write_text(f'前文\n{mv.INDEX_BEGIN}\n{mv.INDEX_END}\n后文\n', encoding='utf-8')
        rows = [dict(page=1, title='封面', start='00:00')]
        mv.write_index(md, rows)
        once = md.read_text(encoding='utf-8')
        mv.write_index(md, rows)
        self.assertEqual(md.read_text(encoding='utf-8'), once)
        self.assertTrue(once.startswith('前文\n') and once.endswith('\n后文\n'))
        md.write_text('没有标记', encoding='utf-8')
        with self.assertRaises(SystemExit):
            mv.write_index(md, rows)

    def test_recolored_figure_node_changes_the_digest(self):
        """红黑树换个颜色，文字和位置都没变；摘要若不变，视频就会停在旧颜色上。"""
        import figure as F
        meta = dict(title='T', subtitle='S', footer='F', info='I')

        def digest(tree):
            out = self.root / 'f.pptx'
            verify.deck.build(meta, [('fig', '图', F.tree(tree), [], '说明', 1.8)], str(out))
            return verify.make_video.pptx_digest(out)
        self.assertEqual(digest(F.K(1, F.R(0))), digest(F.K(1, F.R(0))))
        self.assertNotEqual(digest(F.K(1, F.R(0))), digest(F.K(1, F.K(0))))


if __name__ == '__main__':
    unittest.main()
