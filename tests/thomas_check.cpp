#include <cstdio>
#include <vector>
using namespace std;

void thomasSolve(vector<double>& a, vector<double>& b, vector<double>& c,
                 vector<double>& d, vector<double>& u) {
    int n = (int)b.size();
    a[0] = 0.0;
    c[n - 1] = 0.0;
    c[0] /= b[0];
    d[0] /= b[0];
    for (int i = 1; i < n; ++i) {
        double denom = b[i] - a[i] * c[i - 1];
        if (i < n - 1) c[i] /= denom;
        d[i] = (d[i] - a[i] * d[i - 1]) / denom;
    }
    u[n - 1] = d[n - 1];
    for (int i = n - 2; i >= 0; --i) u[i] = d[i] - c[i] * u[i + 1];
}

int main() {
    // 一步隐式扩散: N=4, dx=0.25, dt=0.01 -> r=0.16
    // 左零通量, 右 c_R=1, 初始全 1。期望右侧单元略升、左侧略降，单调。
    int N = 4;
    double dx = 0.25, dt = 0.01, r = dt / (dx * dx);
    vector<double> a(N), b(N), c(N), d(N), u(N, 1.0);
    for (int i = 0; i < N; ++i) {
        a[i] = (i > 0) ? -r : 0.0;
        b[i] = 1 + 2 * r;
        c[i] = (i < N - 1) ? -r : 0.0;
        d[i] = 1.0;
    }
    b[N - 1] = 1 + 2 * r;
    d[N - 1] += 2 * r;
    thomasSolve(a, b, c, d, u);
    printf("r=%g\n", r);
    for (int i = 0; i < N; ++i) printf("u[%d]=%.10f\n", i, u[i]);
    // 手算验证：把矩阵乘回去
    vector<double> u2(N);
    for (int i = 0; i < N; ++i) {
        a[i] = (i > 0) ? -r : 0.0;
        b[i] = 1 + 2 * r;
        c[i] = (i < N - 1) ? -r : 0.0;
        d[i] = 1.0;
    }
    b[N - 1] = 1 + 2 * r;
    d[N - 1] += 2 * r;
    for (int i = 0; i < N; ++i) {
        double v = b[i] * u[i];
        if (i > 0) v += a[i] * u[i - 1];
        if (i < N - 1) v += c[i] * u[i + 1];
        printf("row %d residual = %.3e (rhs=%g)\n", i, v - d[i], d[i]);
    }
    return 0;
}
