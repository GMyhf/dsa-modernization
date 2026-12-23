// 2021 期末卷 三：用归并数冒泡排序的交换次数。五个空填好之后，与真做一遍冒泡逐组对拍。
#include <cstddef>
#include <cstdio>
#include <random>
#include <utility>
#include <vector>

const int N = 64;
int temp[N];

int count_swap_left_right(int* array, int left, int right) {
    int mid = (left + right) / 2;
    int result = 0;
    for (int i = left; i <= mid; i++) temp[i] = array[i];
    for (int j = 1; j <= right - mid; j++) temp[right - j + 1] = array[j + mid];  // 右半倒着放
    int index1 = left, index2 = right, k = left;
    for (; k <= right; k++) {
        if (temp[index1] <= temp[index2]) {      // (1) 必须带等号
            array[k] = temp[index1++];
        } else {
            array[k] = temp[index2--];           // (2)
            result += mid - index1 + 1;          // (3) 左半剩下的都比它大
        }
    }
    return result;
}

int count_min_swap(int* array, int left, int right) {
    if (left == right || array == NULL) return 0;
    int mid = (left + right) / 2;
    int l_result = count_min_swap(array, left, mid);
    int r_result = count_min_swap(array, mid + 1, right);
    int lr_result = count_swap_left_right(array, left, right);   // (4)
    return l_result + r_result + lr_result;                      // (5)
}

int bubble_swaps(std::vector<int> a) {
    int swaps = 0;
    for (std::size_t end = a.size(); end > 1; end--)
        for (std::size_t i = 0; i + 1 < end; i++)
            if (a[i] > a[i + 1]) { std::swap(a[i], a[i + 1]); swaps++; }
    return swaps;
}

int main() {
    std::mt19937 rng(2021);
    for (int round = 0; round < 50000; round++) {
        std::vector<int> a(1 + rng() % 12);
        for (int& x : a) x = static_cast<int>(rng() % 8);        // 值域小，重复元素多
        int want = bubble_swaps(a);
        int got = count_min_swap(a.data(), 0, static_cast<int>(a.size()) - 1);
        if (got != want || bubble_swaps(a) != 0) {
            std::printf("第 %d 组不一致：%d / %d\n", round, got, want);
            return 1;
        }
    }
    return 0;
}
