#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""verify.py —— 讲义与课件的一致性闸门。

用法:
    python3 verify.py             # 第 1–6、8、9 项
    python3 verify.py --render    # 加第 7 项渲染检查（需 libreoffice + poppler-utils）

检查项:
  1 配对    每章 content/chNN.py + 同名 .md + 同名 .pptx，三者齐全
  2 元数据  讲义有一级标题 / Updated / Compiled by / 仓库 URL；META 四个键齐全
  3 资源    课件 image 页引用的图、讲义里的本地相对链接，都真的存在
  4 代码    content/ 与 deck.py 能 ast.parse；courseware/code/ 下每个 .cpp
            在 -Werror 下真编译、真运行，退出码为 0
  5 可重生成  课件能从 content/ 重建；页数与 README 的表格一致，
            且重建产物与已提交的 .pptx 包内文件一致（忽略 ZIP 时间戳）
  6 版面标记  放映稿的非等宽文字里不得印出 `**` 或反引号；条目不得以空白开头
  7 渲染    逐页检查文字未越出版心、未侵入页脚、**没有两段文字压在一起**；
            PDF 已嵌入中文字体（--render）
  8 视频    有旁白讲稿的章：讲稿一页一节、与课件页数相等；时间轴记录的来源摘要
            仍等于当前的课件与讲稿（即视频没过期）；字幕条数与页数一致
  9 代码出处  讲义里每个 ```cpp 块的有效代码行，多数必须能在 code/ 或
            courseware/code/ 里逐行找到 —— 凭空写的代码会红

⚠️ 第 6 项的存在理由：`**强调**` 与 `` `等宽` `` 是给排版引擎看的标记，不是内容。
   漏掉一层解析，它们就原样印在投影幕上；人眼对一个反引号极不敏感，
   所以这件事必须由代码保证 —— cs101 曾经三轮逐页人工复核全部漏过。

只用标准库 + python-pptx。退出码 0 表示全绿。
"""

import argparse
import ast
import json
import re
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / 'content'))

import build_all                                    # noqa: E402
import deck                                         # noqa: E402
import make_video                                   # noqa: E402
from pptx import Presentation                       # noqa: E402
from pptx.oxml.ns import qn                         # noqa: E402

FAILURES = []
NOTES = []
PENDING_VIDEO = []      # 登记了「视频待合成」、本次确实过期的章（D-043）


def fail(item, msg):
    FAILURES.append(f'❌ [{item}] {msg}')


def note(msg):
    NOTES.append(f'· {msg}')


def written_chapters():
    """已经写了内容的章（content/chNN.py 存在的那些）。"""
    return [ch for ch in sorted(build_all.UNITS)
            if (HERE / 'content' / f'{build_all.slug(ch)}.py').exists()]


# ---------------------------------------------------------------- 1 配对
def check_pairing(chapters):
    if not chapters:
        fail('1 配对', 'content/ 下一个 chNN.py 都没有')
        return
    for ch in chapters:
        stem = build_all.UNITS[ch]
        for suffix in ('.md', '.pptx'):
            if not (HERE / (stem + suffix)).is_file():
                fail('1 配对', f'{build_all.label(ch)}缺 {stem}{suffix}')
    note(f'已编写 {len(chapters)} 个单元：' + '、'.join(
        build_all.label(c.lstrip('0')) for c in chapters))


# ---------------------------------------------------------------- 2 元数据
REPO_URL = 'https://github.com/GMyhf/dsa-modernization'
META_KEYS = ('title', 'subtitle', 'footer', 'info')


def check_metadata(chapters, modules):
    for ch in chapters:
        stem = build_all.UNITS[ch]
        md_path = HERE / (stem + '.md')
        if not md_path.is_file():
            continue      # 第 1 项已经报过「缺 .md」；这里再崩一次只会盖住那条消息
        md = md_path.read_text(encoding='utf-8')
        head = md[:900]
        for label, pat in (('一级标题', r'^# .+'),
                           ('Updated 时间戳', r'\*Updated \d{4}-\d{2}-\d{2}'),
                           ('Compiled by', r'\*Compiled by '),
                           ('仓库 URL', re.escape(REPO_URL))):
            if not re.search(pat, head, re.M):
                fail('2 元数据', f'{stem}.md 开头缺{label}')
        meta = modules[ch].META
        missing = [k for k in META_KEYS if not meta.get(k)]
        if missing:
            fail('2 元数据', f'content/{build_all.slug(ch)}.py 的 META 缺 {missing}')
        # 讲义与课件必须指向同一章（期末卷则是同一年的卷子）
        if ch in build_all.EXAMS:
            year = ch[4:]
            if f'{year} 期末卷' not in meta.get('title', ''):
                fail('2 元数据', f"content/{ch}.py 的 META['title'] 里没有「{year} 期末卷」")
            if not md.lstrip().startswith(f'# {year} 期末卷'):
                fail('2 元数据', f'{stem}.md 的一级标题不是「{year} 期末卷 …」')
            continue
        chapter_no = str(int(ch))
        if f'第{chapter_no}章' not in meta.get('title', ''):
            fail('2 元数据', f"content/{build_all.slug(ch)}.py 的 META['title'] 里没有「第{chapter_no}章」")
        if not md.lstrip().startswith(f'# 第{chapter_no}章'):
            fail('2 元数据', f'{stem}.md 的一级标题不是「第{chapter_no}章 …」')


# ---------------------------------------------------------------- 3 资源
LINK = re.compile(r'\[[^\]]*\]\(([^)\s]+)\)')
IMG = re.compile(r'!\[[^\]]*\]\(([^)\s]+)\)')


def check_assets(chapters, modules):
    for ch in chapters:
        stem = build_all.UNITS[ch]
        # 课件 image 页
        for spec in modules[ch].SLIDES:
            if spec[0] == 'image':
                p = HERE / spec[2]
                if not p.is_file():
                    fail('3 资源', f'content/{build_all.slug(ch)}.py 的 image 页「{spec[1]}」'
                                   f'找不到图片：{spec[2]}')
        # 讲义里的本地相对链接
        md_path = HERE / (stem + '.md')
        if not md_path.is_file():
            continue
        md_text = md_path.read_text(encoding='utf-8')
        for m in set(LINK.findall(md_text) + IMG.findall(md_text)):
            if m.startswith(('http://', 'https://', '#', 'mailto:')):
                continue
            target = (md_path.parent / m.split('#', 1)[0]).resolve()
            if not target.exists():
                fail('3 资源', f'{stem}.md 的链接指向不存在的路径：{m}')


# ---------------------------------------------------------------- 4 代码
def check_code(chapters):
    for py in sorted(HERE.glob('*.py')) + sorted((HERE / 'content').glob('*.py')):
        try:
            ast.parse(py.read_text(encoding='utf-8'))
        except SyntaxError as exc:
            fail('4 代码', f'{py.relative_to(HERE)} 语法错误：{exc}')

    sources = sorted((HERE / 'code').rglob('*.cpp')) if (HERE / 'code').is_dir() else []
    if not sources:
        note('courseware/code/ 下没有 .cpp，跳过编译')
        return
    with tempfile.TemporaryDirectory() as tmp:
        for src in sources:
            exe = Path(tmp) / src.stem
            build = subprocess.run(
                ['c++', '-std=c++17', '-Wall', '-Wextra', '-Werror',
                 str(src), '-o', str(exe)],
                capture_output=True, text=True)
            if build.returncode != 0:
                fail('4 代码', f'{src.relative_to(HERE)} 编译失败：\n'
                               + build.stderr.strip()[:1200])
                continue
            run = subprocess.run([str(exe)], capture_output=True, text=True,
                                 timeout=60)
            if run.returncode != 0:
                fail('4 代码', f'{src.relative_to(HERE)} 运行失败，'
                               f'退出码 {run.returncode}：\n'
                               + (run.stderr or run.stdout).strip()[:800])
    note(f'编译并运行 {len(sources)} 个 .cpp（-Werror），全部退出码 0')


# ---------------------------------------------------------------- 5 可重生成
README_ROW = re.compile(r'^\|\s*(\d+|exam\d+)\s*\|\s*`([^`]+)`\s*\|\s*(\d+)\s*\|', re.M)


def package_contents(path):
    """Compare XML and media bytes without ZIP timestamps or compression metadata."""
    with zipfile.ZipFile(path) as package:
        return {name: package.read(name) for name in package.namelist()}


def check_regenerate(chapters, modules):
    readme = HERE / 'README.md'
    declared = {}
    if readme.is_file():
        for num, stem, pages in README_ROW.findall(
                readme.read_text(encoding='utf-8')):
            declared[num.zfill(2)] = (stem, int(pages))
    else:
        fail('5 可重生成', 'README.md 不存在')

    with tempfile.TemporaryDirectory() as tmp:
        for ch in chapters:
            stem = build_all.UNITS[ch]
            rebuilt = Path(tmp) / (stem + '.pptx')
            pages = deck.build(modules[ch].META, modules[ch].SLIDES, str(rebuilt))
            committed = HERE / (stem + '.pptx')
            if not committed.is_file():
                continue
            if package_contents(rebuilt) != package_contents(committed):
                fail('5 可重生成',
                     f'{stem}.pptx 与 content/{build_all.slug(ch)}.py 不一致 —— '
                     f'改了源没重建？跑 `python3 build_all.py {ch}`')
            else:
                note(f'{build_all.label(ch)} {pages} 页，PPTX 包内文件与重建产物一致')
            if ch not in declared:
                fail('5 可重生成', f'README.md 的文件清单里没有{build_all.label(ch)}')
            else:
                dstem, dpages = declared[ch]
                if dstem != stem:
                    fail('5 可重生成',
                         f'README.md {build_all.label(ch)}写的文件名是 {dstem}，实际是 {stem}')
                if dpages != pages:
                    fail('5 可重生成',
                         f'README.md 写{build_all.label(ch)} {dpages} 页，实际生成 {pages} 页')


# ---------------------------------------------------------------- 6 版面标记
LEAK = re.compile(r'\*\*|`')
LEADING_BLANK = re.compile(r'^[\s　]')


def check_markup(chapters, modules):
    for ch in chapters:
        stem = build_all.UNITS[ch]
        path = HERE / (stem + '.pptx')
        if not path.is_file():
            continue
        for pno, slide in enumerate(Presentation(str(path)).slides, start=1):
            for shape in slide.shapes:
                frames = []
                if shape.has_text_frame:
                    frames.append(shape.text_frame)
                elif shape.has_table:
                    frames += [c.text_frame for r in shape.table.rows
                               for c in r.cells]
                for tf in frames:
                    for para in tf.paragraphs:
                        for run in para.runs:
                            if run.font.name == deck.MONO_FONT:
                                continue    # 代码 / 示意图原样输出，不解析标记
                            if LEAK.search(run.text):
                                fail('6 版面标记',
                                     f'{stem}.pptx 第 {pno} 页印出了排版标记：'
                                     f'{run.text!r}')
        # 条目不得以空白（含全角空格）开头 —— 放映时会莫名其妙缩进一格
        for spec in modules[ch].SLIDES:
            items = []
            if spec[0] == 'bullets':
                items = spec[2]
            elif spec[0] == 'two':
                items = list(spec[3]) + list(spec[5])
            for raw in items:
                body = raw[2:] if raw.startswith('- ') else raw
                if LEADING_BLANK.match(body):
                    fail('6 版面标记',
                         f'content/{build_all.slug(ch)}.py 的条目以空白开头：{raw!r}')


# ---------------------------------------------------------------- 9 代码出处
# 讲义里的 ```cpp 块是**摘录**：删了文档注释、用 `// ...` 略去了无关部分，
# 所以不能像 book/ 的 R3 那样要求逐字节相同。但「摘录」和「凭空写」必须分得开 ——
# 否则「讲义里的代码都来自真编译过的实现」就只是一句无人核对的话。
#
# ⚠️ 这一项是被自己的一次过度声明逼出来的：讲义原本写着「每一段 C++ 都摘自代码目录，
#    都在 -Werror 下编译通过并真的跑过」。一量才发现 32 个块里只有 1 个逐字命中，
#    而且有 4 个根本是**原书**代码的引用（编译不过，本就不该标成 cpp）。
#    现在原书引用一律标 ```text（同 book/ 的 R8），```cpp 则由这一项按行核对。
CODE_ORIGIN_RATIO = 0.60      # 有效行的最低命中比例


def _code_only(line):
    """去掉行尾注释与首尾空白 —— 比对的是**代码**，不是讲义自己写的注解。

    讲义给每一行加教学注释正是它存在的理由，要求注释也逐字相同是本末倒置；
    但代码本身必须真的来自 code/。所以这里只剥注释，不放宽代码。
    """
    s = line.split('//', 1)[0].strip()
    return s


def _significant(line):
    s = _code_only(line)
    return s not in ('', '{', '}', '};', '});') and len(s) > 3


def check_code_origin(chapters):
    pool = set()
    for root in (HERE.parent / 'code', HERE / 'code'):
        if not root.is_dir():
            continue
        for f in list(root.rglob('*.hpp')) + list(root.rglob('*.cpp')):
            for line in f.read_text(encoding='utf-8', errors='replace').split('\n'):
                stripped = _code_only(line)
                if stripped:
                    pool.add(stripped)
    if not pool:
        fail('9 代码出处', '找不到 code/ 与 courseware/code/，无法核对出处')
        return

    blocks = worst = 0
    worst_at = ''
    for ch in chapters:
        md_path = HERE / (build_all.UNITS[ch] + '.md')
        if not md_path.is_file():
            continue
        text = md_path.read_text(encoding='utf-8')
        for i, block in enumerate(re.findall(r'```cpp\n(.*?)```', text, re.S), 1):
            lines = [_code_only(l) for l in block.split('\n') if _significant(l)]
            if not lines:
                continue
            blocks += 1
            hit = sum(1 for l in lines if l in pool)
            ratio = hit / len(lines)
            if ratio < CODE_ORIGIN_RATIO:
                fail('9 代码出处',
                     f'{md_path.name} 第 {i} 个 ```cpp 块只有 {hit}/{len(lines)} '
                     f'行能在 code/ 里找到（{ratio:.0%} < {CODE_ORIGIN_RATIO:.0%}）：'
                     f'{lines[0][:48]!r}。引用原书代码请标 ```text')
            if blocks == 1 or ratio < worst:
                worst, worst_at = ratio, f'{md_path.name} 第 {i} 块'
    note(f'代码出处：{blocks} 个 ```cpp 块逐行核对，最低命中率 {worst:.0%}（{worst_at}）')


# ---------------------------------------------------------------- 7 渲染
BODY_BOTTOM_PT = (1.42 + 5.32) * 72          # 版心底 = 485.28pt（540pt 版面）
FOOTER_TEXT_TOP_PT = 496.0                   # 页脚文本实测顶端，比文本框理论值略高
BODY_TOL_PT = 4.0                            # 字形下伸部的容差

CJK_FONT_HINT = ('CJK', 'YaHei', 'SimSun', 'SimHei', 'Song', 'Hei', 'Ming',
                 'Noto Sans SC', 'Source Han')


# 两个字框重叠到什么程度算「压字」。同一行相邻的字会轻微相接，
# 所以按「交集面积 / 较小者面积」判，而不是「是否相交」。
OVERLAP_RATIO = 0.45

# 表情符号等图形字符要排除在外。
#
# ⚠️ 这不是为了让检查通过。`⚠️` 在 PDF 里走的是 NotoColorEmoji（Type 3 字体），
#    pdftotext 报出来的字框比实际字形大出一圈，会把**同一行**紧挨着的
#    项目符号 `·` 整个罩住 —— 判据于是报「两段文字压在一起」，而放映稿上
#    那一页完全正常（第 9 章 9.2.2 就是这么被误报的）。
#    图形字符的字框本来就不可靠，与其调松阈值放过真问题，不如把它们摘出去。
_PICTOGRAPH_RANGES = ((0x2190, 0x2BFF), (0xFE00, 0xFE0F), (0x1F000, 0x1FAFF))


def _is_pictograph(text):
    stripped = [ch for ch in text if not ch.isspace()]
    if not stripped:
        return False
    return all(any(lo <= ord(ch) <= hi for lo, hi in _PICTOGRAPH_RANGES)
               for ch in stripped)


def overlapping_words(words):
    """找出彼此压在一起的字框。words 是 (xMin, yMin, xMax, yMax, 文本) 列表。

    ⚠️ 这条判据是补上来的。第 1 章「六种算法设计方法」那一页，
    表格的图注**压在最后一行的字上** —— 文字全在版心内、也没碰页脚，
    越界检查一声不吭。版面事故不只有「越出去」一种，还有「叠起来」。
    """
    hits = []
    ordered = sorted((w for w in words if not _is_pictograph(w[4])),
                     key=lambda w: w[1])
    for i, a in enumerate(ordered):
        for b in ordered[i + 1:]:
            if b[1] >= a[3]:            # 按 yMin 排过序，后面的都在 a 下方了
                break
            ix = min(a[2], b[2]) - max(a[0], b[0])
            iy = min(a[3], b[3]) - max(a[1], b[1])
            if ix <= 0 or iy <= 0:
                continue
            area_a = (a[2] - a[0]) * (a[3] - a[1])
            area_b = (b[2] - b[0]) * (b[3] - b[1])
            smaller = min(area_a, area_b)
            if smaller > 0 and ix * iy / smaller > OVERLAP_RATIO:
                hits.append((a[4], b[4]))
    return hits


def intrudes_into_footer(y_min_pt, y_max_pt):
    """正文文字是否越出版心底部并侵入页脚区（坐标已换算到 540pt 版面）。

    抽成具名函数，是为了能脱离 LibreOffice 直接回归这条判据 —— 它的阈值来自实测：
    页脚文本自己的 yMin ≈ 497.5，而文本框理论值是 498.2；按理论值取，
    **每一页的页脚都会被误判成溢出**。
    """
    return y_min_pt < FOOTER_TEXT_TOP_PT and y_max_pt > BODY_BOTTOM_PT + BODY_TOL_PT


def check_render(chapters):
    soffice = None
    for cand in ('soffice', 'libreoffice'):
        try:
            subprocess.run([cand, '--version'], capture_output=True, check=True)
            soffice = cand
            break
        except (FileNotFoundError, subprocess.CalledProcessError):
            continue
    if soffice is None:
        fail('7 渲染', '找不到 libreoffice / soffice')
        return
    try:
        subprocess.run(['pdftotext', '-v'], capture_output=True)
    except FileNotFoundError:
        fail('7 渲染', '找不到 pdftotext（poppler-utils）')
        return

    pptxs = [HERE / (build_all.UNITS[ch] + '.pptx') for ch in chapters]
    pptxs = [p for p in pptxs if p.is_file()]
    with tempfile.TemporaryDirectory() as tmp:
        proc = subprocess.run(
            [soffice, '--headless', '--convert-to', 'pdf', '--outdir', tmp]
            + [str(p) for p in pptxs],
            capture_output=True, text=True, timeout=1800)
        pdfs = sorted(Path(tmp).glob('*.pdf'))
        if len(pdfs) != len(pptxs):
            fail('7 渲染', f'转换未全部成功：期望 {len(pptxs)} 份 PDF，'
                           f'实得 {len(pdfs)} 份；soffice 退出码 {proc.returncode}')
            return
        total = 0
        for pdf in pdfs:
            font_result = subprocess.run(['pdffonts', str(pdf)],
                                         capture_output=True, text=True)
            if font_result.returncode != 0:
                fail('7 渲染', f'{pdf.name}: pdffonts 失败：{font_result.stderr.strip()}')
                continue
            fonts = font_result.stdout
            if not any(h in fonts for h in CJK_FONT_HINT):
                fail('7 渲染', f'{pdf.name}: PDF 未嵌入任何已知中文字体，'
                               f'渲染结果可能是方框（本机字体环境限制）')
            extracted = subprocess.run(['pdftotext', '-bbox', str(pdf), '-'],
                                       capture_output=True, text=True)
            if extracted.returncode != 0:
                fail('7 渲染', f'{pdf.name}: pdftotext 失败：{extracted.stderr.strip()}')
                continue
            bbox = extracted.stdout
            pages = re.findall(
                r'<page width="([\d.]+)" height="([\d.]+)">(.*?)</page>',
                bbox, re.S)
            expected_pages = len(Presentation(str(HERE / (pdf.stem + '.pptx'))).slides)
            if not pages or len(pages) != expected_pages:
                fail('7 渲染', f'{pdf.name}: 提取 {len(pages)} 页，课件 {expected_pages} 页')
                continue
            total += len(pages)
            for pno, (pw, ph, body) in enumerate(pages, start=1):
                pw, ph = float(pw), float(ph)
                sy = 540.0 / ph
                words = []
                for x, y, x2, y2, text in re.findall(
                        r'<word xMin="([\d.]+)" yMin="([\d.]+)" '
                        r'xMax="([\d.]+)" yMax="([\d.]+)">([^<]*)', body):
                    x, y, x2, y2 = float(x), float(y), float(x2), float(y2)
                    words.append((x, y, x2, y2, text))
                    if x2 > pw + 0.5 or y2 > ph + 0.5 or x < -0.5 or y < -0.5:
                        fail('7 渲染', f'{pdf.name} 第 {pno} 页：文字越出页面')
                        break
                    if intrudes_into_footer(y * sy, y2 * sy):
                        fail('7 渲染',
                             f'{pdf.name} 第 {pno} 页：正文越出版心底部并侵入页脚区'
                             f'（文字底 {y2 * sy:.1f}pt > 版心底 {BODY_BOTTOM_PT:.1f}pt）')
                        break
                hits = overlapping_words(words)
                if hits:
                    a, b = hits[0]
                    fail('7 渲染',
                         f'{pdf.name} 第 {pno} 页：两段文字压在一起'
                         f'（{a!r} 与 {b!r}，共 {len(hits)} 处）')
        note(f'渲染检查：{len(pdfs)} 份 PDF，共 {total} 页')


# ---------------------------------------------------------------- 8 视频
def check_video(chapters, modules):
    """视频本身不入库（一章约 50MB），所以这里查的是**能不能重建出同一份**：
    讲稿与课件一页一节，时间轴记的来源摘要还对得上。

    D-043：`video/pending.json` 登记了的章，只有「视频旧了」这一类问题降为醒目提示
    （课件 / 讲稿摘要过期、时间轴页数、字幕条数——重新合成即可修好）；
    源或记录缺了、坏了（讲稿、时间轴、字幕缺失，时间轴格式错）照样判红；
    讲稿一页一节照样判红——它是视频的源；登记了却已经同版，判红——登记表不许过期。"""
    pending, registry_problems = make_video.load_pending(HERE / 'video' / 'pending.json')
    for prob in registry_problems:
        fail('8 视频', prob)
    for ch in sorted(set(pending) - set(chapters)):
        fail('8 视频', f'video/pending.json 登记了{build_all.label(ch)}，但这一章还没有课件内容')
    for ch in chapters:
        stem = build_all.UNITS[ch]
        script = HERE / 'content' / f'{build_all.slug(ch)}_narration.md'
        if not script.exists():
            if ch in pending:
                fail('8 视频', f'{build_all.label(ch)}登记了「视频待合成」，却没有旁白讲稿 content/{build_all.slug(ch)}_narration.md')
            else:
                note(f'{build_all.label(ch)}没有旁白讲稿，跳过视频检查')
            continue
        pptx = HERE / (stem + '.pptx')
        pages = len(modules[ch].SLIDES) + 1        # 首页封面由 deck.build 补
        body = make_video.narration_body(script)
        found = make_video.SECTION.findall(body)
        if len(found) != pages:
            fail('8 视频', f'{build_all.label(ch)}讲稿 {len(found)} 节，课件 {pages} 页 —— 一页一节，对不上')
            continue
        numbers = [int(n) for n, _ in found]
        if numbers != list(range(1, pages + 1)):
            fail('8 视频', f'{build_all.label(ch)}讲稿的页号不是从 1 连续到 {pages}')
            continue
        timeline = HERE / 'video' / f'{build_all.slug(ch)}.timeline.json'
        mp4 = HERE / (stem + '.mp4')
        hard, stale, hints = make_video.check_split(ch, pptx, script, mp4, timeline)
        for hint in hints:
            note(hint)
        srt = HERE / 'video' / f'{build_all.slug(ch)}.srt'
        if not srt.exists():
            hard.append(f'{build_all.label(ch)}缺字幕 video/{build_all.slug(ch)}.srt')
        else:
            # 章：每页一条；期末卷：逐句字幕，条数以时间轴登记的为准
            cues = len(re.findall(r'^\d+$', srt.read_text(encoding='utf-8'), re.M))
            want, what = pages, '课件页数'
            if ch in build_all.EXAMS and not hard:
                want, what = json.loads(timeline.read_text(encoding='utf-8')).get('cues'), '时间轴登记的句数'
            if cues != want:
                stale.append(f'{build_all.label(ch)}字幕条数与{what}不一致')
        if ch in build_all.EXAMS and not hard:
            # 讲义里写着「几分几秒讲哪道题」，重新合成后它必须跟着变
            rows = json.loads(timeline.read_text(encoding='utf-8'))['sections']
            if make_video.index_block(rows) not in (HERE / (stem + '.md')).read_text(encoding='utf-8'):
                stale.append(f'{build_all.label(ch)}讲义的视频时间索引与时间轴不一致')
        for prob in hard:                          # 源或记录缺了、坏了：登记了也判红
            fail('8 视频', prob)
        problems = hard + stale
        if ch in pending:
            entry = pending[ch]
            if hard:
                continue
            if not stale:
                fail('8 视频', f'{build_all.label(ch)}视频已与课件、讲稿同版，video/pending.json 里这一章的登记该删掉了')
                continue
            PENDING_VIDEO.append(ch)
            note(f'⚠ {build_all.label(ch)}视频待合成（{entry["date"]} {entry["by"]} 登记：{entry["reason"]}），本次降为提示：')
            for prob in stale:
                note(f'    {prob}')
            continue
        for prob in stale:
            fail('8 视频', prob)
        if not problems:
            tl = json.loads(timeline.read_text(encoding='utf-8'))
            note(f'{build_all.label(ch)}视频 {pages} 页、总时长 {tl["total"]}，'
                 f'与课件和讲稿同版（{tl["voice"]} {tl["rate"]}）')


# ---------------------------------------------------------------- 入口
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--render', action='store_true', help='加做第 7 项渲染检查')
    args = ap.parse_args()

    chapters = written_chapters()
    modules = {}
    import importlib
    for ch in chapters:
        modules[ch] = importlib.import_module(build_all.slug(ch))

    check_pairing(chapters)
    check_metadata(chapters, modules)
    check_assets(chapters, modules)
    check_code(chapters)
    check_regenerate(chapters, modules)
    check_markup(chapters, modules)
    check_video(chapters, modules)
    check_code_origin(chapters)
    if args.render:
        check_render(chapters)

    for line in NOTES:
        print(line)
    if FAILURES:
        print()
        for line in FAILURES:
            print(line)
        print(f'\n{len(FAILURES)} 项不通过。')
        return 1
    if PENDING_VIDEO:
        chs = '、'.join(f'{build_all.label(ch)}' for ch in PENDING_VIDEO)
        print(f'\n全绿（⚠ {chs}视频待合成，见 video/pending.json；合成：python3 make_video.py <章号>）。')
    else:
        print('\n全绿。')
    return 0


if __name__ == '__main__':
    sys.exit(main())
