// 2019 期末卷 三（链表选择排序，按改正后的大括号）与 四.2（合并两棵伸展树）。
#include <algorithm>
#include <cstddef>
#include <cstdio>
#include <random>
#include <set>
#include <vector>

struct lklist { int data; lklist* next; };

void simpleselectsorlklist(lklist*& head) {
    lklist *p, *q, *s;
    int min, t;
    if (head == 0 || head->next == 0) return;
    for (q = head; q != 0; q = q->next) {
        min = q->data;                       // (1)
        s = q;
        for (p = q->next; p != 0; p = p->next) {
            if (min > p->data) {
                min = p->data;               // (2)
                s = p;
            }
        }                                    // 内层循环到此结束
        if (s != q) {                        // 一趟只交换一次
            t = s->data;                     // (3)
            s->data = q->data;               // (4)
            q->data = t;                     // (5)
        }
    }
}

struct TreeNode { int data; TreeNode *father, *left, *right; };

void Rotate(TreeNode* x) {                   // 把 x 往上转一层
    TreeNode *y = x->father, *z = y->father;
    if (y->left == x) {
        y->left = x->right;
        if (x->right) x->right->father = y;
        x->right = y;
    } else {
        y->right = x->left;
        if (x->left) x->left->father = y;
        x->left = y;
    }
    y->father = x;
    x->father = z;
    if (z) (z->left == y ? z->left : z->right) = x;
}

void Splay(TreeNode* x, TreeNode* f) {
    while (x->father != f) {
        TreeNode *y = x->father, *z = y->father;
        if (z != f) Rotate((z->left == y) == (y->left == x) ? y : x);
        Rotate(x);
    }
}

void Join(TreeNode* S1, TreeNode* S2) {
    if (S1 == NULL) return;          // S1 为空：结果就是 S2，根无法取自 S1
    TreeNode* x = S1;
    while (x->right != NULL)         // 一直向右，找 S1 的最大结点
        x = x->right;
    Splay(x, NULL);                  // x 成为 S1 的根，此时 x->right == NULL
    x->right = S2;                   // S2 整棵挂为右子树
    if (S2 != NULL)
        S2->father = x;              // 别忘了父指针
}                                    // 合并后的树根是 x

TreeNode* Build(const std::vector<int>& keys, std::vector<TreeNode>& pool) {
    TreeNode* root = NULL;
    for (std::size_t i = 0; i < keys.size(); i++) {
        TreeNode *x = &pool[i], *up = NULL;
        *x = {keys[i], NULL, NULL, NULL};
        for (TreeNode* c = root; c; c = keys[i] < c->data ? c->left : c->right) up = c;
        x->father = up;
        if (up) (keys[i] < up->data ? up->left : up->right) = x;
        Splay(x, NULL);
        root = x;
    }
    return root;
}

bool Walk(TreeNode* x, TreeNode* up, std::vector<int>& out) {     // 中序 + 父指针核对
    if (!x) return true;
    if (x->father != up || !Walk(x->left, x, out)) return false;
    out.push_back(x->data);
    return Walk(x->right, x, out);
}

int main() {
    std::mt19937 rng(2019);
    for (int round = 0; round < 5000; round++) {
        std::vector<int> a(1 + rng() % 10);
        for (int& v : a) v = static_cast<int>(rng() % 9);
        std::vector<lklist> list(a.size());
        for (std::size_t i = 0; i < a.size(); i++) list[i] = {a[i], i + 1 < a.size() ? &list[i + 1] : NULL};
        lklist* head = &list[0];
        simpleselectsorlklist(head);
        std::sort(a.begin(), a.end());
        for (std::size_t i = 0; i < a.size(); i++, head = head->next)
            if (head->data != a[i]) { std::puts("链表没有排好序"); return 1; }

        std::set<int> small, large;
        for (unsigned n = 1 + rng() % 8; n; n--) small.insert(static_cast<int>(rng() % 100));
        for (unsigned n = rng() % 8; n; n--) large.insert(100 + static_cast<int>(rng() % 100));
        std::vector<int> k1(small.begin(), small.end()), k2(large.begin(), large.end());
        std::shuffle(k1.begin(), k1.end(), rng);
        std::shuffle(k2.begin(), k2.end(), rng);
        std::vector<TreeNode> p1(k1.size()), p2(k2.size());
        TreeNode *s1 = Build(k1, p1), *s2 = Build(k2, p2);
        Join(s1, s2);
        TreeNode* root = s1;
        while (root->father) root = root->father;
        std::vector<int> want(small.begin(), small.end()), got;
        want.insert(want.end(), large.begin(), large.end());
        if (root->data != *small.rbegin() || !Walk(root, NULL, got) || got != want) {
            std::puts("合并后的伸展树不对");
            return 1;
        }
    }
    return 0;
}
