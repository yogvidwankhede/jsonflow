"""Paired tests for two arms scored on the same items."""
import math
import random


def mcnemar_exact(lost, gained):
    n = lost + gained
    if n == 0:
        return 1.0
    return min(1.0, 2 * sum(math.comb(n, k) for k in range(min(lost, gained) + 1)) / 2**n)


def holm(p_values):
    """Holm step-down adjusted p-values, in the order given."""
    order = sorted(range(len(p_values)), key=p_values.__getitem__)
    adjusted, running = [0.0] * len(p_values), 0.0
    for rank, i in enumerate(order):
        running = max(running, min(1.0, (len(p_values) - rank) * p_values[i]))
        adjusted[i] = running
    return adjusted


def compare(a, b, resamples=10000, seed=0):
    """Arm b against arm a: difference in rate, 95% paired bootstrap interval, exact McNemar p."""
    d = [int(y) - int(x) for x, y in zip(a, b)]
    r = random.Random(seed)
    means = sorted(sum(r.choices(d, k=len(d))) / len(d) for _ in range(resamples))
    gained, lost = d.count(1), d.count(-1)
    return {"difference": sum(d) / len(d),
            "ci": [means[int(0.025 * resamples)], means[int(0.975 * resamples) - 1]],
            "gained": gained, "lost": lost, "p": mcnemar_exact(lost, gained)}


def permutation_difference(a, b, resamples=10000, seed=0):
    """Two-sided permutation test that two independent groups have the same mean."""
    observed = sum(a) / len(a) - sum(b) / len(b)
    pool, r, extreme = list(a) + list(b), random.Random(seed), 0
    for _ in range(resamples):
        r.shuffle(pool)
        diff = sum(pool[:len(a)]) / len(a) - sum(pool[len(a):]) / len(b)
        extreme += abs(diff) >= abs(observed) - 1e-12
    return {"difference": observed, "p": (extreme + 1) / (resamples + 1)}
