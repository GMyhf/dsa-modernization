"""期末卷讲解里的数据，从题面重新算一遍（T-098）。

课件里的树、表、数值是手写进 content/exam20XX.py 的；这里用独立的小实现重算并比对，
手滑改错一个数就会变红。只用标准库；python3 -m unittest test_exam_facts。
"""
import itertools
import math
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE / 'content')]

import exam2019 as e19  # noqa: E402
import exam2021 as e21  # noqa: E402


# ---------------------------------------------------------------- 小实现
def shell_pass(a, gap):
    a = list(a)
    for g in range(gap):
        a[g::gap] = sorted(a[g::gap])
    return a


def strip(t):
    """课件里的树 (键, 样式, 左, 右) → (键, 颜色, 左, 右)；AVL 等不分颜色的，颜色是 o。"""
    return None if t is None else (t[0], t[1].rstrip('!'), strip(t[2]), strip(t[3]))


class Node:
    def __init__(self, key, red=True, left=None, right=None):
        self.key, self.red, self.left, self.right = key, red, left, right


def dump(x, colored=True):
    return None if x is None else (
        str(x.key), ('r' if x.red else 'k') if colored else 'o', dump(x.left, colored), dump(x.right, colored))


def load(t):
    return None if t is None else Node(int(t[0]), t[1].startswith('r'), load(t[2]), load(t[3]))


def rotate(x, side):
    """side='L' 左旋，'R' 右旋；返回新的子树根。"""
    lo, hi = ('right', 'left') if side == 'L' else ('left', 'right')
    y = getattr(x, lo)
    setattr(x, lo, getattr(y, hi))
    setattr(y, hi, x)
    return y


def rb_insert(root, key):
    path, x = [], root
    while x:
        path.append(x)
        x = x.left if key < x.key else x.right
    new = Node(key)
    if not path:
        new.red = False
        return new
    setattr(path[-1], 'left' if key < path[-1].key else 'right', new)
    path.append(new)
    while len(path) >= 3 and path[-2].red:
        x, p, g = path[-1], path[-2], path[-3]
        side = 'left' if g.left is p else 'right'
        uncle = g.right if side == 'left' else g.left
        if uncle and uncle.red:
            p.red = uncle.red = False
            g.red = True
            path = path[:-2]
            continue
        if getattr(p, side) is not x:                       # 异侧：先转父
            setattr(g, side, rotate(p, 'L' if side == 'left' else 'R'))
        top = rotate(g, 'R' if side == 'left' else 'L')
        top.red, g.red = False, True
        if len(path) == 3:
            root = top
        else:
            gg = path[-4]
            setattr(gg, 'left' if gg.left is g else 'right', top)
        break
    root.red = False
    return root


def rb_delete(root, key):
    """双黑法：有两个孩子时与右子树最小者换值。"""
    path, x = [], root
    while x.key != key:
        path.append(x)
        x = x.left if key < x.key else x.right
    if x.left and x.right:
        path.append(x)
        y = x.right
        while y.left:
            path.append(y)
            y = y.left
        x.key, x = y.key, y
    child, black = x.left or x.right, not x.red
    if not path:
        root = child
    else:
        setattr(path[-1], 'left' if path[-1].left is x else 'right', child)
    if not black:
        return root
    if child:
        child.red = False
        return root
    on_left = path and path[-1].left is None and path[-1].right is not None
    while path:
        p = path[-1]
        near, far = ('left', 'right') if on_left else ('right', 'left')
        s = getattr(p, far)
        assert not s.red, '这份卷子没有用到「兄弟为红」的情形'
        outer, inner = getattr(s, far), getattr(s, near)
        if (outer and outer.red) or (inner and inner.red):
            if not (outer and outer.red):
                setattr(p, far, rotate(s, 'R' if on_left else 'L'))
            top = rotate(p, 'L' if on_left else 'R')
            top.red, p.red = p.red, False
            getattr(top, far).red = False
            if len(path) == 1:
                root = top
            else:
                gg = path[-2]
                setattr(gg, 'left' if gg.left is p else 'right', top)
            return root
        s.red = True
        if p.red:
            p.red = False
            return root
        path.pop()
        on_left = path and path[-1].left is p
    return root


def black_height(x):
    if x is None:
        return 0
    assert not (x.red and any(c and c.red for c in (x.left, x.right))), '红红相邻'
    a, b = black_height(x.left), black_height(x.right)
    assert a == b, '黑高不等'
    return a + (not x.red)


def height(x):
    return 0 if x is None else 1 + max(height(x.left), height(x.right))


def avl_insert(x, key):
    if x is None:
        return Node(key)
    if key < x.key:
        x.left = avl_insert(x.left, key)
    else:
        x.right = avl_insert(x.right, key)
    d = height(x.left) - height(x.right)
    if d == 2:
        if key > x.left.key:
            x.left = rotate(x.left, 'L')
        return rotate(x, 'R')
    if d == -2:
        if key < x.right.key:
            x.right = rotate(x.right, 'R')
        return rotate(x, 'L')
    return x


def quadratic(home, m):
    yield home
    for i in itertools.count(1):
        yield (home + i * i) % m
        yield (home - i * i) % m


# ---------------------------------------------------------------- 2021
class Exam2021(unittest.TestCase):
    def test_topological_orders(self):
        names = list(e21.DAG_POS)
        n = sum(all(p.index(u) < p.index(v) for u, v, _ in e21.DAG) for p in itertools.permutations(names))
        self.assertEqual(n, 12)

    def test_shell(self):
        self.assertEqual(shell_pass(e21.SHELL_IN, 4), e21.SHELL_OUT)

    def test_index_blocks_and_symmetric_matrix(self):
        first = math.ceil(25000 / 128)
        self.assertEqual((first, math.ceil(first / 128)), (196, 2))
        order = [(i, j) for i in range(64) for j in range(i + 1)]
        self.assertEqual((len(order), order.index((21, 20)), order.index((3, 2))), (2080, 251, 8))

    def test_bfs_intervals(self):
        adj = {}
        for u, v, _ in e21.BFS_EDGES:
            adj.setdefault(u, []).append(v)
        kids, seen, queue = {}, {0}, [0]
        for u in queue:
            for v in sorted(adj.get(u, [])):
                if v not in seen:
                    seen.add(v)
                    queue.append(v)
                    kids.setdefault(u, []).append(v)
        self.assertEqual(queue, [0, 1, 3, 2, 4])
        got, counter = {}, itertools.count(1)

        def post(u):
            lows = [post(v) for v in kids.get(u, [])]
            j = next(counter)
            got[u] = (min(lows + [j]), j)
            return got[u][0]
        post(0)
        self.assertEqual(got, e21.INTERVALS)

    def test_top_k_comparisons(self):
        n = 10000
        heights = sum((n >> h) for h in range(1, 14))        # 所有结点高度之和
        self.assertEqual(sum(n - i for i in range(1, 11)), 99945)
        self.assertEqual(n - 1 + 9 * math.ceil(math.log2(n)), 10125)
        self.assertEqual(heights, 9995)
        self.assertEqual(2 * heights + sum(2 * int(math.log2(n - i)) for i in range(1, 11)), 20250)

    def test_quadratic_hashing(self):
        table, hits = [None] * 10, []
        for k in e21.HASH_KEYS:
            for cnt, a in enumerate(quadratic(5 * k % 7, 10), 1):
                if table[a] is None:
                    table[a] = k
                    hits.append(cnt)
                    break
        self.assertEqual((table, hits), (e21.HASH_TABLE, e21.HASH_HIT))
        miss = []
        for home in range(7):
            seq = []
            for a in quadratic(home, 10):
                seq.append(a)
                if table[a] is None:
                    break
            miss.append(seq)
        self.assertEqual(miss, e21.HASH_MISS)
        self.assertEqual((sum(hits), sum(map(len, miss))), (10, 22))

    def test_red_black_insertions(self):
        root = None
        for key, want in e21.RB.items():
            root = rb_insert(root, key)
            black_height(root)
            self.assertEqual(dump(root), strip(want), f'插入 {key} 之后')

    def test_avl_insertions(self):
        root = load(e21.AVL0)
        for key, want in ((2, e21.AVL2), (11, e21.AVL11)):
            root = avl_insert(root, key)
            self.assertEqual(dump(root, False), strip(want), f'插入 {key} 之后')

    def test_merge_count_needs_the_equal_sign(self):
        def count(a, strict):
            if len(a) < 2:
                return a, 0
            m = (len(a) + 1) // 2
            (l, x), (r, y) = count(a[:m], strict), count(a[m:], strict)
            temp, i, j, out, c = l + r[::-1], 0, len(a) - 1, [], x + y
            for _ in a:
                if temp[i] < temp[j] or (not strict and temp[i] == temp[j]):
                    out.append(temp[i])
                    i += 1
                else:
                    out.append(temp[j])
                    j -= 1
                    c += m - i
            return out, c
        for a in itertools.product(range(4), repeat=5):
            inv = sum(a[i] > a[j] for i in range(5) for j in range(i + 1, 5))
            self.assertEqual(count(list(a), False), (sorted(a), inv))
        self.assertEqual(count([2, 1], True), ([1, 2], 2))


# ---------------------------------------------------------------- 2019
class Exam2019(unittest.TestCase):
    def test_havel_hakimi(self):
        for name, steps in e19.HH.items():
            for a, b in zip(steps, steps[1:]):
                d = a[0]
                self.assertEqual(sorted([x - 1 for x in a[1:d + 1]] + a[d + 1:], reverse=True), b, name)
            last = steps[-1]
            possible = last[0] <= sum(x > 0 for x in last[1:])
            self.assertEqual(possible, name != 'B', name)

    def test_quicksort_pivot(self):
        ok = [k for k, a in e19.QUICK.items()
              if any(all(x <= p for x in a[:i]) and all(x >= p for x in a[i + 1:]) for i, p in enumerate(a))]
        self.assertEqual(ok, ['D'])

    def test_shell(self):
        self.assertEqual(shell_pass(e19.SHELL_IN, 4), e19.SHELL_OUT)

    def test_optimal_bst(self):
        p, q = e19.OBST_P, e19.OBST_Q
        w = [[sum(p[i:j]) + sum(q[i:j + 1]) for j in range(5)] for i in range(5)]
        c, root = [[0] * 5 for _ in range(5)], {}
        for size in range(1, 5):
            for i in range(5 - size):
                j = i + size
                cand = {r: c[i][r - 1] + c[r][j] for r in range(i + 1, j + 1)}
                root[i, j] = min(cand, key=cand.get)
                c[i][j] = w[i][j] + cand[root[i, j]]
        self.assertEqual((c[0][4], w[0][4]), (57, 28))

        def build(i, j):
            return None if i == j else ('ABCD'[root[i, j] - 1], 'o', build(i, root[i, j] - 1), build(root[i, j], j))
        self.assertEqual(build(0, 4), strip(e19.OBST))
        table = next(s for s in e19.SLIDES if s[0] == 'table' and '填表' in s[1])[2]
        for row in table[2:]:
            i, j = int(row[0][1]), int(row[0][3])
            self.assertEqual((int(row[1]), int(row[3]), row[4]), (w[i][j], c[i][j], 'ABCD'[root[i, j] - 1]), row)
            cand = '　'.join(f'{"ABCD"[r - 1]}: {c[i][r - 1] + c[r][j]}' for r in range(i + 1, j + 1))
            self.assertEqual(row[2], cand)

    def test_leaf_spanning_tree(self):
        edges = [(i, j) for i in range(5) for j in range(i + 1, 5)]
        best = {}
        for t in itertools.combinations(edges, 4):
            comp = list(range(5))
            for u, v in t:
                a, b = comp[u], comp[v]
                comp = [a if x == b else x for x in comp]
            if len(set(comp)) == 1:
                w = sum(e19.W[u][v] for u, v in t)
                if sum(0 in e for e in t) == 1:
                    best.setdefault(w, []).append(set(t))
        self.assertEqual(min(best), 10)
        self.assertEqual(len(best[10]), 2)
        self.assertIn(set(e19.LEAF_TREE), best[10])

    def test_at_most_three_edges(self):
        inf = float('inf')
        d = [inf, 0, inf, inf, inf]
        for want in e19.BF:
            d = [min([d[v]] + [d[u] + e19.W[u][v] for u in range(5) if u != v]) for v in range(5)]
            self.assertEqual(d, want)
        paths = [(1, *m, 2) for k in range(3) for m in itertools.permutations([0, 3, 4], k)]
        self.assertEqual(min((sum(e19.W[a][b] for a, b in zip(p, p[1:])), p) for p in paths), (8, (1, 0, 4, 2)))

    def test_heaps(self):
        def is_heap(a):
            return all(a[(i - 1) // 2] >= a[i] for i in range(1, len(a)))
        self.assertTrue(is_heap(e19.HEAP1))
        a = list(e19.HEAP2)
        self.assertFalse(is_heap(a))
        for i in reversed(range(len(a) // 2)):
            while 2 * i + 1 < len(a):
                c = max((k for k in (2 * i + 1, 2 * i + 2) if k < len(a)), key=a.__getitem__)
                if a[i] >= a[c]:
                    break
                a[i], a[c], i = a[c], a[i], c
        self.assertEqual(a, e19.HEAP2_OUT)

    def test_merge_ways(self):
        self.assertEqual(min(k for k in range(2, 99) if k ** 3 >= 100), 5)
        self.assertEqual(min(s for s in range(1, 9) if 12 ** s >= 100), 2)
        self.assertEqual(min(k for k in range(2, 99) if k ** 2 >= 100), 10)

    def test_hashing(self):
        table, cnt, chains = [None] * 11, [], {}
        for k in e19.HASH_KEYS:
            home = a = 3 * k % 11
            while table[a] is not None:
                a = (a + 1) % 11
            table[a] = k
            cnt.append((a - home) % 11 + 1)
            chains.setdefault(home, []).append(k)
        self.assertEqual((table, cnt, chains), (e19.LINEAR, e19.LINEAR_CNT, e19.CHAINS))
        self.assertEqual(sum(i + 1 for c in chains.values() for i in range(len(c))), 11)

    def test_b_tree_steps(self):
        """5 阶：分界码与子树的次序、键数上下限、插入删除前后的键集。"""
        def keys(t):
            root, kids = t
            self.assertEqual(len(kids), len(root) + 1)
            out = kids[0][:]
            for sep, kid in zip(root, kids[1:]):
                out += [sep] + kid
            self.assertEqual(out, sorted(out))
            self.assertTrue(all(len(k) <= 4 for k in kids))
            return set(out)
        k0, k1, k2 = map(keys, (e19.B0, e19.B1, e19.B2))
        self.assertEqual((k1 - k0, k0 - k1, k1 - k2, k2 - k1), ({39}, set(), {15}, set()))
        self.assertTrue(all(len(k) >= 2 for k in e19.B2[1]))

    def test_red_black_deletions(self):
        root = load(e19.RB0)
        self.assertEqual(black_height(root), 2)
        for key, want in ((1, e19.RB1), (5, e19.RB5)):
            root = rb_delete(root, key)
            self.assertEqual(black_height(root), 2)
            self.assertEqual(dump(root), strip(want), f'删除 {key} 之后')

    def test_printed_braces_do_not_sort(self):
        def run(a, inside):
            a = list(a)
            for q in range(len(a)):
                low, s = a[q], q
                for p in range(q + 1, len(a)):
                    if low > a[p]:
                        low, s = a[p], p
                    if inside and s != q:
                        a[s], a[q] = a[q], a[s]
                if not inside and s != q:
                    a[s], a[q] = a[q], a[s]
            return a
        self.assertEqual(run([3, 1, 2], True), [3, 1, 2])
        for a in itertools.permutations(range(5)):
            self.assertEqual(run(a, False), list(range(5)))


if __name__ == '__main__':
    unittest.main()
