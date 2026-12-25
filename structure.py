"""Small exact suit partitions for normal-hand vs seven-pairs comparisons."""

from functools import lru_cache
from itertools import combinations_with_replacement, product


@lru_cache(maxsize=32768)
def suit_parts(digits):
    """Keep the best ryanmen count for each (mentsu, taatsu, pairs) signature."""
    if not digits:
        return ((0, 0, 0, 0, 0),)
    a = digits[0]
    branches = [((a,), 0, 0, 0, 0, 0)]
    if digits.count(a) >= 2:
        branches.append(((a, a), 0, 0, 1, 0, 0))
        if digits.count(a) >= 3:
            branches.append(((a, a, a), 1, 0, 0, 0, 1))
    if a + 1 in digits:
        branches.append(((a, a + 1), 0, 1, 0, int(1 <= a <= 6), 0))
        if a + 2 in digits:
            branches.append(((a, a + 1, a + 2), 1, 0, 0, 0, 0))
    if a + 2 in digits:
        branches.append(((a, a + 2), 0, 1, 0, 0, 0))
    kept = {}
    for group, m, t, p, r, b in branches:
        rest = list(digits)
        for k in group:
            rest.remove(k)
        for m1, t1, p1, r1, b1 in suit_parts(tuple(rest)):
            # Four copies cannot serve as two different live pairs.
            if (
                p
                and rest.count(a) == 2
                and p1
                and not any(rest.count(u) >= 2 for u in rest if u != a)
            ):
                continue
            key = (m + m1, t + t1, p + p1)
            kept[key] = max(kept.get(key, (-1, -1)), (r + r1, b + b1))
    return tuple((*k, *v) for k, v in kept.items())


@lru_cache(maxsize=8192)
def shapes(digits):
    buckets = {}
    for m, t, p, r, b in suit_parts(digits):
        key = (bool(p), m)
        if key not in buckets or buckets[key] < (t + p, r, p, b):
            buckets[key] = (t + p, r, p, b)
    return tuple((m, t, r, p, b) for (_, m), (t, r, p, b) in buckets.items())


@lru_cache(maxsize=16384)
def shared_outs(digits):
    """Pairs of disjoint taatsu in one suit needing at least one common draw."""
    if len(digits) < 4:
        return ()
    blocks = []
    for a in sorted(set(digits)):
        if a + 1 in digits:
            outs = {u for u in (a - 1, a + 2) if 0 <= u < 9}
            blocks.append(((a, a + 1), outs))
        if a + 2 in digits:
            blocks.append(((a, a + 2), {a + 1}))
    result = []
    for (l, a), (r, b) in combinations_with_replacement(blocks, 2):
        if not a & b:
            continue
        rest = list(digits)
        for k in l + r:
            if k not in rest:
                break
            rest.remove(k)
        else:
            result.append((l, r, tuple(sorted(a & b)), shapes(tuple(rest))))
    return tuple(result)


def normal(groups, honors, opened, reserved=0):
    """Return normal shanten, effective taatsu and sequence quality after a cut."""
    best = None
    m0 = opened + sum(n >= 3 for n in honors)
    p0 = sum(n == 2 for n in honors)
    for l, c, r in product(*groups):
        m = m0 + l[0] + c[0] + r[0]
        if m + reserved > 4:
            continue
        t = p0 + l[1] + c[1] + r[1] + reserved
        sides = l[2] + c[2] + r[2]
        pairs = p0 + l[3] + c[3] + r[3]
        sets = m0 - opened + l[4] + c[4] + r[4]
        used = min(4 - m, t - int(bool(pairs)))
        sh = 8 - 2 * m - used - int(bool(pairs))
        key = (
            -sh,
            min(used, sides),
            m,
            int(bool(pairs)),
            min(t, 5 - m),
            -abs(pairs - 1),
            sets,
        )
        if best is None or key > best[0]:
            best = (key, sh, m, t, sides, pairs, sets)
    return best[1:] if best else (99, 0, 0, 0, 0, 0)


class Structure:
    def __init__(self, counts, opened):
        self.opened = opened
        self.honors = [counts[i] for i in range(27, 34)]
        self.suits = [
            tuple(i for i in range(9) for _ in range(counts[i + 9 * s]))
            for s in range(3)
        ]
        self.options = [shapes(g) for g in self.suits]
        self._cached = {}

    def after(self, k):
        if k not in self._cached:
            opts = self.options.copy()
            honors = self.honors.copy()
            if k is None:
                pass
            elif k >= 27:
                honors[k - 27] -= 1
            else:
                g = list(self.suits[k // 9])
                g.remove(k % 9)
                opts[k // 9] = shapes(tuple(g))
            self._cached[k] = normal(opts, honors, self.opened)
        return self._cached[k]

    def overlap(self, k):
        """Witness a 二度受け in a minimum-shanten split, never mixing incompatible groups."""
        regular = self.after(k)[0]
        if regular < 1 or self.opened > 2:
            return None
        groups = self.options.copy()
        honors = self.honors.copy()
        suits = self.suits.copy()
        if k >= 27:
            honors[k - 27] -= 1
        else:
            g = list(suits[k // 9])
            g.remove(k % 9)
            suits[k // 9] = tuple(g)
            groups[k // 9] = shapes(tuple(g))
        for s, digits in enumerate(suits):
            for l, r, common, rest in shared_outs(digits):
                other = groups.copy()
                other[s] = rest
                if normal(other, honors, self.opened, reserved=2)[0] == regular:
                    return s, l, r, common
        return None
