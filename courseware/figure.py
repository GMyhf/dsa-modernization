# -*- coding: utf-8 -*-
"""'fig' 页的图元与排布：树、图、B 树、数组格子（纯数据，不碰 python-pptx）。

坐标单位是「格」：一个结点的直径约 0.84 格。deck.py 的 _add_fig 负责把整组图元
等比缩放进版心，画成 PowerPoint 原生图形——放大不糊，课前还能手改。

图元：
  ('n', x, y, 文字, 样式)              结点
  ('e', x1, y1, x2, y2, 文字, 样式)    边；端点落在结点上时自动缩短到结点边缘
  ('b', x, y, 宽, 高, 文字, 样式)      方格 / B 树结点（x、y 是中心）
  ('t', x, y, 文字, 样式, 字号)        文字；字号单位也是格
样式是一串标记：
  结点  k 黑圈  r 红方  o 白圈（默认）  g 灰虚圈（要删 / 双黑）；加 ! 橙色粗框（当前这一步的主角）
  边    > 箭头  ! 橙色加粗  - 虚线
  方格  空 白底  0–4 五种底色  ! 橙框  g 灰字
"""


# ---------------------------------------------------------------- 树
def N(key, left=None, right=None, style='o'):
    return (str(key), style, left, right)


def K(key, left=None, right=None, hot=''):
    """黑结点。"""
    return N(key, left, right, 'k' + hot)


def R(key, left=None, right=None, hot=''):
    """红结点。"""
    return N(key, left, right, 'r' + hot)


def H(key, left=None, right=None):
    """白圈、橙框：这一步的主角。"""
    return N(key, left, right, 'o!')


def tree(t, x=0.0, y=0.0, dx=0.95, dy=1.25, marks=None):
    """按中序排横坐标、按深度排纵坐标。marks 给结点旁边加小字，如 {'8': 'BF=2'}。"""
    marks = marks or {}
    pos, prims, counter = {}, [], [0]

    def walk(node, depth, path):
        if node is None:
            return
        walk(node[2], depth + 1, path + 'L')
        pos[path] = (x + counter[0] * dx, y + depth * dy)
        counter[0] += 1
        walk(node[3], depth + 1, path + 'R')

    def draw(node, path):
        if node is None:
            return
        px, py = pos[path]
        for side, child in (('L', node[2]), ('R', node[3])):
            if child is not None:
                cx, cy = pos[path + side]
                prims.append(('e', px, py, cx, cy, '', ''))
                draw(child, path + side)
        prims.append(('n', px, py, node[0], node[1]))
        if node[0] in marks:
            prims.append(('t', px, py - 0.62, marks[node[0]], '!', 0.30))

    walk(t, 0, '')
    draw(t, '')
    return prims


# ---------------------------------------------------------------- 图
def graph(pos, edges, styles=None, directed=True, default='o'):
    """pos = {名: (x, y)}；edges = [(u, v, 权, 样式?), ...]。"""
    styles = styles or {}
    prims = []
    for e in edges:
        u, v, w = e[:3]
        st = (e[3] if len(e) > 3 else '') + ('>' if directed else '')
        prims.append(('e', *pos[u], *pos[v], str(w), st))
    for name, (px, py) in pos.items():
        prims.append(('n', px, py, str(name), styles.get(name, default)))
    return prims


# ---------------------------------------------------------------- 方格与 B 树
def cells(values, x=0.0, y=0.0, styles=None, index=None, w=1.0, h=0.8, head=''):
    """一行格子；index 给起始下标就在上方标下标；head 是左侧的行名。"""
    styles = styles or {}
    prims = []
    for i, v in enumerate(values):
        cx = x + i * w
        prims.append(('b', cx, y, w, h, '' if v is None else str(v), styles.get(i, '')))
        if index is not None:
            prims.append(('t', cx, y - h / 2 - 0.22, str(index + i), 'g', 0.27))
    if head:
        prims.append(('t', x - w / 2 - 0.25 - _w(head, 0.32) / 2, y, head, '', 0.32))
    return prims


def _w(text, size):
    return sum(1.0 if ord(c) > 0x2E80 else 0.56 for c in text) * size


def btree(root, children, x=0.0, y=0.0, dy=1.7, gap=0.45, hot=()):
    """两层 B 树。root 与 children 的每一项都是关键码列表；hot 里的下标（-1 是根）加橙框。"""
    unit = 0.62
    widths = [max(len(c), 1) * unit + 0.3 for c in children]
    total = sum(widths) + gap * (len(widths) - 1)
    prims, left, centers = [], x - total / 2, []
    for w in widths:
        centers.append(left + w / 2)
        left += w + gap
    rw = len(root) * unit + 0.5
    for i, cx in enumerate(centers):
        px = x - rw / 2 + rw * (i + 0.5) / len(centers)
        prims.append(('e', px, y + 0.36, cx, y + dy - 0.36, '', '='))
    prims.append(('b', x, y, rw, 0.72, '  '.join(map(str, root)), '1!' if -1 in hot else '1'))
    for i, (cx, w, c) in enumerate(zip(centers, widths, children)):
        prims.append(('b', cx, y + dy, w, 0.72, '  '.join(map(str, c)), '!' if i in hot else ''))
    return prims


def text(x, y, s, style='', size=0.34):
    return [('t', x, y, s, style, size)]


def arrow(x1, y1, x2, y2, label='', style='!'):
    """两幅图之间的大箭头：端点不缩短。"""
    return [('e', x1, y1, x2, y2, label, style + '>=')]


def shift(prims, dx, dy=0.0):
    out = []
    for p in prims:
        if p[0] == 'e':
            out.append(('e', p[1] + dx, p[2] + dy, p[3] + dx, p[4] + dy, *p[5:]))
        else:
            out.append((p[0], p[1] + dx, p[2] + dy, *p[3:]))
    return out


def bounds(prims):
    xs, ys = [], []
    for p in prims:
        if p[0] == 'e':
            xs += [p[1], p[3]]
            ys += [p[2], p[4]]
            continue
        if p[0] == 'n':
            hw = hh = 0.46
        elif p[0] == 'b':
            hw, hh = p[3] / 2 + 0.04, p[4] / 2 + 0.04
        else:
            hw, hh = _w(p[3], p[5]) / 2 + 0.05, p[5] * 0.75
        xs += [p[1] - hw, p[1] + hw]
        ys += [p[2] - hh, p[2] + hh]
    return min(xs), min(ys), max(xs), max(ys)


def beside(a, b, gap=1.6, label=''):
    """左右并排（before → after），中间画箭头；两幅图顶端对齐。"""
    ax0, ay0, ax1, ay1 = bounds(a)
    bx0, by0, bx1, by1 = bounds(b)
    moved = shift(b, ax1 + gap - bx0, ay0 - by0)
    mid = ay0 + max(ay1 - ay0, by1 - by0) / 2
    out = a + moved + arrow(ax1 + 0.2, mid, ax1 + gap - 0.2, mid)
    if label:
        out += text(ax1 + gap / 2, mid - 0.4, label, '!', 0.3)
    return out
