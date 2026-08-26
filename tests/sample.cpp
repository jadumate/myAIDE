#include <cstdio>
#include <vector>

std::vector<int> doubled(const std::vector<int>& data) {
    std::vector<int> result;
    for (int i = 0; i < data.size(); ++i) {
        result.push_back(data[i] * 2);
    }
    return result;
}

int main() {
    std::vector<int> data = {1, 2, 3, 4, 5};
    for (int v : doubled(data)) {
        printf("%d\n", v);
    }
    return 0;
}
