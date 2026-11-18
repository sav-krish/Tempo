#!/usr/bin/env python3
"""A small QR code maker (byte mode, error correction M, versions 1-6), standard library only.
  python3 docs/deck/qr.py https://nova-x-orchestra.onrender.com > docs/deck/qr.svg
Follows ISO/IEC 18004: Reed-Solomon over GF(256), function patterns, zigzag placement, masking, BCH format bits."""
import sys

# version: (total codewords, EC codewords per block, number of blocks) for level M
M = {1: (26, 10, 1), 2: (44, 16, 1), 3: (70, 26, 1), 4: (100, 18, 2), 5: (134, 24, 2), 6: (172, 16, 4)}
ALIGN = {1: [], 2: [6, 18], 3: [6, 22], 4: [6, 26], 5: [6, 30], 6: [6, 34]}


def gf_mul(x, y):
    z = 0
    for i in reversed(range(8)):
        z = (z << 1) ^ ((z >> 7) * 0x11D)
        z ^= ((y >> i) & 1) * x
    return z


def rs_divisor(degree):
    r = [0] * (degree - 1) + [1]; root = 1
    for _ in range(degree):
        for j in range(len(r)):
            r[j] = gf_mul(r[j], root)
            if j + 1 < len(r): r[j] ^= r[j + 1]
        root = gf_mul(root, 2)
    return r


def rs_remainder(data, div):
    r = [0] * len(div)
    for b in data:
        f = b ^ r.pop(0); r.append(0)
        for i, c in enumerate(div): r[i] ^= gf_mul(c, f)
    return r


def encode(text):
    data = text.encode("utf-8")
    for ver in sorted(M):
        total, ecn, nb = M[ver]; datacap = total - ecn * nb
        if 4 + 8 + 8 * len(data) <= datacap * 8: break
    else: raise ValueError("too long")
    bits = [0, 1, 0, 0] + [(len(data) >> i) & 1 for i in reversed(range(8))]
    for b in data: bits += [(b >> i) & 1 for i in reversed(range(8))]
    bits += [0] * min(4, datacap * 8 - len(bits)); bits += [0] * (-len(bits) % 8)
    cw = [int("".join(map(str, bits[i:i + 8])), 2) for i in range(0, len(bits), 8)]
    pad = 0xEC
    while len(cw) < datacap: cw.append(pad); pad ^= 0xEC ^ 0x11
    # split into blocks (all equal length for these versions at level M), add EC, interleave
    bl = datacap // nb; blocks = [cw[i * bl:(i + 1) * bl] for i in range(nb)]; div = rs_divisor(ecn)
    ecs = [rs_remainder(b, div) for b in blocks]
    final = [b[i] for i in range(bl) for b in blocks] + [e[i] for i in range(ecn) for e in ecs]
    return ver, final


def matrix(text):
    ver, cw = encode(text); n = ver * 4 + 17
    mod = [[False] * n for _ in range(n)]; fn = [[False] * n for _ in range(n)]
    def put(x, y, d): mod[y][x] = d; fn[y][x] = True
    for i in range(n): put(6, i, i % 2 == 0); put(i, 6, i % 2 == 0)
    for cx, cy in ((3, 3), (n - 4, 3), (3, n - 4)):
        for dy in range(-4, 5):
            for dx in range(-4, 5):
                x, y = cx + dx, cy + dy
                if 0 <= x < n and 0 <= y < n: put(x, y, max(abs(dx), abs(dy)) not in (2, 4))
    pos = ALIGN[ver]
    for a in pos:
        for b in pos:
            if (a, b) in ((6, 6), (6, pos[-1]), (pos[-1], 6)): continue
            for dy in range(-2, 3):
                for dx in range(-2, 3): put(a + dx, b + dy, max(abs(dx), abs(dy)) != 1)
    def fmt(mask):
        d = (0 << 3) | mask; r = d                                    # level M = 00
        for _ in range(10): r = (r << 1) ^ ((r >> 9) * 0x537)
        bits = ((d << 10) | r) ^ 0x5412; g = lambda i: (bits >> i) & 1 == 1
        for i in range(6): put(8, i, g(i))
        put(8, 7, g(6)); put(8, 8, g(7)); put(7, 8, g(8))
        for i in range(9, 15): put(14 - i, 8, g(i))
        for i in range(8): put(n - 1 - i, 8, g(i))
        for i in range(8, 15): put(8, n - 15 + i, g(i))
        put(8, n - 8, True)                                           # the dark module
    fmt(0)
    i, right = 0, n - 1
    while right >= 1:
        if right == 6: right = 5
        for vert in range(n):
            for j in range(2):
                x = right - j; up = ((right + 1) & 2) == 0; y = n - 1 - vert if up else vert
                if not fn[y][x] and i < len(cw) * 8:
                    mod[y][x] = (cw[i >> 3] >> (7 - (i & 7))) & 1 == 1; i += 1
        right -= 2
    masks = [lambda x, y: (x + y) % 2 == 0, lambda x, y: y % 2 == 0, lambda x, y: x % 3 == 0, lambda x, y: (x + y) % 3 == 0,
             lambda x, y: (x // 3 + y // 2) % 2 == 0, lambda x, y: x * y % 2 + x * y % 3 == 0,
             lambda x, y: (x * y % 2 + x * y % 3) % 2 == 0, lambda x, y: ((x + y) % 2 + x * y % 3) % 2 == 0]
    def apply(k):
        for y in range(n):
            for x in range(n):
                if not fn[y][x] and masks[k](x, y): mod[y][x] = not mod[y][x]
    def penalty():
        p = 0
        for line in [row for row in mod] + [[mod[y][x] for y in range(n)] for x in range(n)]:
            run = 1
            for a, b in zip(line, line[1:]):
                if a == b: run += 1
                else:
                    if run >= 5: p += run - 2
                    run = 1
            if run >= 5: p += run - 2
        for y in range(n - 1):
            for x in range(n - 1):
                if mod[y][x] == mod[y][x + 1] == mod[y + 1][x] == mod[y + 1][x + 1]: p += 3
        dark = sum(map(sum, mod)); p += abs(dark * 20 - n * n * 10) // (n * n) * 10
        return p
    best = None
    for k in range(8):
        apply(k); fmt(k); sc = penalty()
        if best is None or sc < best[0]: best = (sc, k)
        apply(k)
    apply(best[1]); fmt(best[1])
    return mod


def svg(text, dark="#26330f", light="#ffffff", border=4):
    m = matrix(text); n = len(m); s = n + 2 * border
    path = "".join(f"M{x + border},{y + border}h1v1h-1z" for y in range(n) for x in range(n) if m[y][x])
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {s} {s}" shape-rendering="crispEdges">'
            f'<rect width="{s}" height="{s}" fill="{light}"/><path d="{path}" fill="{dark}"/></svg>')


if __name__ == "__main__":
    print(svg(sys.argv[1] if len(sys.argv) > 1 else "https://nova-x-orchestra.onrender.com"))
