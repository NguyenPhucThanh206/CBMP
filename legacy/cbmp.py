import sys, os, time, itertools, math, subprocess, shutil, tempfile


# ----------------------------------------------------------------------------
# 1. Sinh đồ thị (các họ chuẩn trong paper)
# ----------------------------------------------------------------------------
def g_path(n):
    return n, [(i, i + 1) for i in range(n - 1)]

def g_cycle(n):
    return n, [(i, (i + 1) % n) for i in range(n)]

def g_mesh2d(a, b):
    idx = lambda i, j: i * b + j
    E = []
    for i in range(a):
        for j in range(b):
            if i + 1 < a: E.append((idx(i, j), idx(i + 1, j)))
            if j + 1 < b: E.append((idx(i, j), idx(i, j + 1)))
    return a * b, E

def g_mesh3d(a):
    idx = lambda i, j, k: (i * a + j) * a + k
    E = []
    for i in range(a):
        for j in range(a):
            for k in range(a):
                if i + 1 < a: E.append((idx(i, j, k), idx(i + 1, j, k)))
                if j + 1 < a: E.append((idx(i, j, k), idx(i, j + 1, k)))
                if k + 1 < a: E.append((idx(i, j, k), idx(i, j, k + 1)))
    return a ** 3, E

def g_tree(k, r):
    """cây k-phân đầy đủ r tầng (gốc ở tầng 0): n = (k^(r+1)-1)/(k-1).
    treeKxR trong paper: tree2x4 -> 31 đỉnh, tree3x3 -> 40 đỉnh."""
    n = (k ** (r + 1) - 1) // (k - 1)
    return n, [((v - 1) // k, v) for v in range(1, n)]

def g_caterpillar(k):
    """Giả định (suy từ |V| = k(k+3)/2 trong Table A.1): xương sống k đỉnh,
    đỉnh xương sống thứ i (i=1..k) có i lá. caterpillar3 -> 9 đỉnh."""
    E, spine = [], list(range(k))
    for i in range(k - 1): E.append((i, i + 1))
    nxt = k
    for i in range(k):
        for _ in range(i + 1):
            E.append((i, nxt)); nxt += 1
    return nxt, E

def g_hypercube(d):
    n = 1 << d
    return n, [(v, v ^ (1 << b)) for v in range(n) for b in range(d) if v < v ^ (1 << b)]

def g_mtx(path):
    """Đọc Matrix Market (.mtx) -> đồ thị vô hướng, bỏ khuyên & cạnh trùng."""
    E, n, header = set(), 0, True
    with open(path) as f:
        for line in f:
            if line.startswith('%') or not line.strip(): continue
            t = line.split()
            if header:
                n = max(int(t[0]), int(t[1])); header = False; continue
            u, v = int(t[0]) - 1, int(t[1]) - 1
            if u != v: E.add((min(u, v), max(u, v)))
    return n, sorted(E)


# (tên, hàm tạo, Cb* tối ưu theo Table A.1 / A.2 của paper)
# Chọn các instance nhỏ (n <= ~60) vì pairwise có O(n^3) mệnh đề.
TESTS = [
    ("path20", lambda: g_path(20), 1), ("path25", lambda: g_path(25), 1),
    ("path30", lambda: g_path(30), 1), ("path35", lambda: g_path(35), 1),
    ("path40", lambda: g_path(40), 1),
    ("cycle20", lambda: g_cycle(20), 1), ("cycle25", lambda: g_cycle(25), 1),
    ("cycle30", lambda: g_cycle(30), 1), ("cycle35", lambda: g_cycle(35), 1),
    ("cycle40", lambda: g_cycle(40), 1),
    ("mesh2D5x4", lambda: g_mesh2d(5, 4), 4), ("mesh2D5x5", lambda: g_mesh2d(5, 5), 5),
    ("mesh2D5x6", lambda: g_mesh2d(5, 6), 5), ("mesh2D5x7", lambda: g_mesh2d(5, 7), 5),
    ("mesh2D5x8", lambda: g_mesh2d(5, 8), 5),
    ("tree2x4", lambda: g_tree(2, 4), 4), ("tree3x3", lambda: g_tree(3, 3), 7),
    ("caterpillar3", lambda: g_caterpillar(3), 3), ("caterpillar4", lambda: g_caterpillar(4), 3),
    ("caterpillar5", lambda: g_caterpillar(5), 4), ("caterpillar6", lambda: g_caterpillar(6), 5),
    ("caterpillar7", lambda: g_caterpillar(7), 6),
    ("hb/jgl009", None, 4), ("hb/rgg010", None, 5), ("hb/jgl011", None, 5),
    ("hb/can_24", None, 5), ("hb/pores_1", None, 7),
    ("hb/bcspwr01", None, 4),
]
TEST_DICT = {t[0]: t for t in TESTS}


def find_mtx(name, folder="matrix"):
    """Tìm trực tiếp file .mtx trong thư mục được chỉ định (mặc định là 'matrix')."""
    # Lấy tên gốc của file (ví dụ "hb/jgl009" -> "jgl009.mtx")
    base_name = name.split("/")[-1]
    if not base_name.endswith(".mtx"):
        base_name += ".mtx"
    
    path = os.path.join(folder, base_name)
    if os.path.isfile(path):
        return path
    return None

def load_graph(name):
    # Nếu là các đồ thị sinh bằng hàm (mesh, cycle, tree...)
    if name in TEST_DICT and TEST_DICT[name][1]:
        return TEST_DICT[name][1]()
    
    # Nếu là ma trận từ file .mtx
    p = find_mtx(name)
    if p:
        print(f"   (đọc file {p})")
        return g_mtx(p)
        
    raise SystemExit(f"Không tìm thấy ma trận '{name}' trong thư mục 'matrix'")


# ----------------------------------------------------------------------------
# 2. Encoder SAT
# ----------------------------------------------------------------------------
def cyc(a, b, n):
    d = abs(a - b)
    return min(d, n - d)

def encode(n, edges, k, edge_mode="window", symmetry=True):
    """Trả về (số biến, danh sách mệnh đề)."""
    var = lambda v, p: v * n + p + 1
    cl = []
    for v in range(n):                                   # C1
        cl.append([var(v, p) for p in range(n)])
    for v in range(n):                                   # C2 pairwise
        for p, q in itertools.combinations(range(n), 2):
            cl.append([-var(v, p), -var(v, q)])
    for p in range(n):                                   # C3 pairwise
        for u, v in itertools.combinations(range(n), 2):
            cl.append([-var(u, p), -var(v, p)])
    for (u, v) in edges:                                 # C4
        if edge_mode == "binary":
            for p in range(n):
                for q in range(n):
                    if cyc(p, q, n) > k:
                        cl.append([-var(u, p), -var(v, q)])
        else:
            for p in range(n):
                cl.append([-var(u, p)] + [var(v, q) for q in range(n) if cyc(p, q, n) <= k])
    if symmetry:                                         # C5
        cl.append([var(0, 0)])
    return n * n, cl

def decode(model, n):
    """model: tập literal dương đúng -> phi[v] = vị trí."""
    phi = [None] * n
    for v in range(n):
        for p in range(n):
            if (v * n + p + 1) in model:
                phi[v] = p
    return phi

def cyclic_bandwidth(n, edges, phi):
    return max((cyc(phi[u], phi[v], n) for u, v in edges), default=0)

def write_dimacs(nv, cl, path):
    with open(path, "w") as f:
        f.write(f"p cnf {nv} {len(cl)}\n")
        for c in cl:
            f.write(" ".join(map(str, c)) + " 0\n")


# ----------------------------------------------------------------------------
# 3. Gọi SAT solver  (ưu tiên pysat -> solver ngoài -> DPLL mini cho test tí hon)
# ----------------------------------------------------------------------------
def sat_solve(nv, cl, time_limit=None):
    """Trả về (True, set(literal dương)) / (False, None) / (None, None) nếu timeout."""
    try:
        from pysat.solvers import Cadical153
        with Cadical153(bootstrap_with=cl) as s:
            if s.solve():
                return True, {l for l in s.get_model() if l > 0}
            return False, None
    except ImportError:
        pass
    for exe in ("kissat", "cadical", "minisat", "glucose"):
        if shutil.which(exe):
            return _run_external(exe, nv, cl, time_limit)
    return _mini_dpll(nv, cl, time_limit)

def _run_external(exe, nv, cl, tl):
    with tempfile.TemporaryDirectory() as d:
        fi, fo = os.path.join(d, "in.cnf"), os.path.join(d, "out.txt")
        write_dimacs(nv, cl, fi)
        cmd = [exe, fi] if exe in ("kissat", "cadical") else [exe, fi, fo]
        try:
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=tl)
        except subprocess.TimeoutExpired:
            return None, None
        txt = r.stdout if exe in ("kissat", "cadical") else (open(fo).read() if os.path.exists(fo) else r.stdout)
        if "UNSAT" in txt: return False, None
        lits = set()
        for line in txt.splitlines():
            if line.startswith("v ") or (exe in ("minisat", "glucose") and not line.startswith("SAT")):
                lits |= {int(x) for x in line.replace("v ", "").split() if x not in ("0",) and int(x) > 0}
        return (True, lits) if ("SAT" in txt) else (None, None)

def _mini_dpll(nv, cl, tl):
    """DPLL + unit propagation tối giản (chỉ để kiểm thử instance rất nhỏ)."""
    sys.setrecursionlimit(10000)
    t0 = time.time()
    class TO(Exception): pass
    def simplify(clauses, lit):
        out = []
        for c in clauses:
            if lit in c: continue
            if -lit in c:
                c = [x for x in c if x != -lit]
                if not c: return None
            out.append(c)
        return out
    def rec(clauses, assign):
        if tl and time.time() - t0 > tl: raise TO
        while True:
            unit = next((c[0] for c in clauses if len(c) == 1), None)
            if unit is None: break
            assign.add(unit); clauses = simplify(clauses, unit)
            if clauses is None: return None
        if not clauses: return assign
        cnt = {}
        for c in clauses:
            if len(c) == min(len(x) for x in clauses[:50]):
                for l in c: cnt[abs(l)] = cnt.get(abs(l), 0) + 1
        v = max(cnt, key=cnt.get)
        for lit in (v, -v):
            nc = simplify(clauses, lit)
            if nc is not None:
                r = rec(nc, assign | {lit})
                if r is not None: return r
        return None
    try:
        r = rec([list(c) for c in cl], set())
    except TO:
        return None, None
    return (True, {l for l in r if l > 0}) if r is not None else (False, None)


# ----------------------------------------------------------------------------
# 4. Tìm cyclic bandwidth nhỏ nhất
# ----------------------------------------------------------------------------
def solve_cbp(n, edges, edge_mode="window", time_limit=None, verbose=True):
    deg = [0] * n
    for u, v in edges: deg[u] += 1; deg[v] += 1
    lb = max(1, math.ceil(max(deg) / 2))       # LB = ceil(Delta/2)   [Lin 1997]
    ub = n // 2                                # UB = floor(n/2)
    for k in range(lb, ub + 1):                # tăng dần: SAT đầu tiên là tối ưu
        nv, cl = encode(n, edges, k, edge_mode)
        t = time.time()
        sat, model = sat_solve(nv, cl, time_limit)
        if verbose:
            print(f"   k={k:<4} vars={nv:<7} clauses={len(cl):<9} -> "
                  f"{'SAT' if sat else 'UNSAT' if sat is False else 'TIMEOUT'} ({time.time()-t:.2f}s)")
        if sat:
            phi = decode(model, n)
            assert sorted(phi) == list(range(n)), "nhãn không phải hoán vị!"
            assert cyclic_bandwidth(n, edges, phi) <= k
            return k, phi
        if sat is None:
            return None, None
    return ub, None

def solve_cbp_incremental(n, edges, verbose=True):
    """Sử dụng Incremental SAT: Khởi tạo solver 1 lần, lặp k giảm dần và thêm mệnh đề cấm."""
    try:
        from pysat.solvers import Cadical153
    except ImportError:
        print("Cần cài thư viện python-sat để chạy chế độ Incremental.")
        return None, None

    var = lambda v, p: v * n + p + 1
    
    # Tính LB, UB
    deg = [0] * n
    for u, v in edges: deg[u] += 1; deg[v] += 1
    lb = max(1, math.ceil(max(deg) / 2))
    ub = n // 2

    with Cadical153() as solver:
        # 1. Thêm các mệnh đề cơ sở (chỉ gọi 1 lần)
        for v in range(n):                                      # C1
            solver.add_clause([var(v, p) for p in range(n)])
        for v in range(n):                                      # C2
            for p, q in itertools.combinations(range(n), 2):
                solver.add_clause([-var(v, p), -var(v, q)])
        for p in range(n):                                      # C3
            for u, v in itertools.combinations(range(n), 2):
                solver.add_clause([-var(u, p), -var(v, p)])
        solver.add_clause([var(0, 0)])                          # C5
        
        # 2. Thiết lập cấm khoảng cách vượt quá UB ban đầu
        for u, v in edges:
            for p in range(n):
                for q in range(n):
                    if cyc(p, q, n) > ub:
                        solver.add_clause([-var(u, p), -var(v, q)])

        best_k = None
        best_phi = None
        
        # 3. Lặp k giảm dần (Top-Down)
        for k in range(ub, lb - 1, -1):
            # Cấm thêm khoảng cách k+1 của bước trước đó
            if k < ub:
                for u, v in edges:
                    for p in range(n):
                        for q in range(n):
                            if cyc(p, q, n) == k + 1:
                                solver.add_clause([-var(u, p), -var(v, q)])
            
            t = time.time()
            sat = solver.solve()
            
            if verbose:
                print(f"   k={k:<4} -> {'SAT' if sat else 'UNSAT'} ({time.time()-t:.2f}s)")
            
            if sat:
                best_k = k
                best_phi = decode(set(solver.get_model()), n)
            else:
                # Ngay khi UNSAT, k tối ưu chính là best_k (của vòng lặp SAT trước đó)
                break
                
        return best_k, best_phi

def main():
    a = sys.argv[1:] or ["list"]
    if a[0] == "list":
        for name, fn, opt in TESTS:
            info = ""
            if fn: n, E = fn(); info = f"n={n:<4} m={len(E):<4}"
            print(f"{name:<14} {info:<18} Cb* = {opt}")
    elif a[0] == "solve":
        n, E = load_graph(a[1])
        print(f"{a[1]}: n={n}, m={len(E)}")
        k, phi = solve_cbp(n, E)
        print("Cyclic bandwidth =", k); print("phi =", phi)
    elif a[0] == "cnf":
        n, E = load_graph(a[1]); k = int(a[2])
        nv, cl = encode(n, E, k); write_dimacs(nv, cl, a[3])
        print(f"Đã ghi {a[3]}: {nv} biến, {len(cl)} mệnh đề")
    elif a[0] == "bench":
        tl = float(a[1]) if len(a) > 1 else 60
        mode = a[2] if len(a) > 2 else "iterative"  # "iterative" hoặc "incremental"
        
        print(f"{'instance':<14}{'n':>5}{'m':>6}{'Cb*':>5}{'SAT':>5}{'time':>9}  ok? ({mode})")
        for name, fn, opt in TESTS:
            try: n, E = load_graph(name)
            except SystemExit: print(f"{name:<14} (thiếu file, bỏ qua)"); continue
            
            t = time.time()
            if mode == "incremental":
                k, _ = solve_cbp_incremental(n, E, verbose=False)
            else:
                k, _ = solve_cbp(n, E, time_limit=tl, verbose=False)
                
            print(f"{name:<14}{n:>5}{len(E):>6}{opt:>5}{str(k):>5}{time.time()-t:>8.1f}s  {'OK' if k == opt else '??'}")

if __name__ == "__main__":
    main()