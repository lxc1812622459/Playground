"""Obstacle-avoiding orthogonal A* router with lane separation and graceful fallback."""
from __future__ import annotations

from heapq import heappop, heappush


def _segment_hits_box(p: tuple[float, float], q: tuple[float, float], box: tuple[float, float, float, float], pad: float = 0.0) -> bool:
    x, y, w, h = box
    x0, y0, x1, y1 = x - pad, y - pad, x + w + pad, y + h + pad
    if abs(p[0] - q[0]) < 1e-6:
        px = p[0]
        return x0 < px < x1 and max(p[1], q[1]) > y0 and min(p[1], q[1]) < y1
    if abs(p[1] - q[1]) < 1e-6:
        py = p[1]
        return y0 < py < y1 and max(p[0], q[0]) > x0 and min(p[0], q[0]) < x1
    return False


def _segment_overlap_penalty(p: tuple[float, float], q: tuple[float, float], used_segments: list[tuple[tuple[float, float], tuple[float, float]]]) -> float:
    penalty = 0.0
    for a, b in used_segments:
        # Parallel collinear overlap penalty (strongly discourages overlapping pipes)
        if abs(p[0] - q[0]) < 1e-6 and abs(a[0] - b[0]) < 1e-6 and abs(p[0] - a[0]) < 5.0:
            lo = max(min(p[1], q[1]), min(a[1], b[1]))
            hi = min(max(p[1], q[1]), max(a[1], b[1]))
            if hi > lo:
                penalty += 220.0 + (hi - lo) * 2.5
        elif abs(p[1] - q[1]) < 1e-6 and abs(a[1] - b[1]) < 1e-6 and abs(p[1] - a[1]) < 5.0:
            lo = max(min(p[0], q[0]), min(a[0], b[0]))
            hi = min(max(p[0], q[0]), max(a[0], b[0]))
            if hi > lo:
                penalty += 220.0 + (hi - lo) * 2.5
        # Perpendicular crossing mild penalty
        elif abs(p[0] - q[0]) < 1e-6 and abs(a[1] - b[1]) < 1e-6:
            if min(a[0], b[0]) < p[0] < max(a[0], b[0]) and min(p[1], q[1]) < a[1] < max(p[1], q[1]):
                penalty += 45.0
        elif abs(p[1] - q[1]) < 1e-6 and abs(a[0] - b[0]) < 1e-6:
            if min(p[0], q[0]) < a[0] < max(p[0], q[0]) and min(a[1], b[1]) < p[1] < max(a[1], b[1]):
                penalty += 45.0
    return penalty


def simplify_points(points: list[tuple[float, float]]) -> list[tuple[float, float]]:
    simple: list[tuple[float, float]] = []
    for p in points:
        if simple and abs(simple[-1][0] - p[0]) < 1e-6 and abs(simple[-1][1] - p[1]) < 1e-6:
            continue
        if len(simple) >= 2:
            a, b = simple[-2], simple[-1]
            if (
                abs(a[0] - b[0]) < 1e-6
                and abs(b[0] - p[0]) < 1e-6
                and (b[1] - a[1]) * (p[1] - b[1]) >= 0
            ) or (
                abs(a[1] - b[1]) < 1e-6
                and abs(b[1] - p[1]) < 1e-6
                and (b[0] - a[0]) * (p[0] - b[0]) >= 0
            ):
                simple.pop()
        simple.append(p)
    return simple


def route_orthogonal(
    start: tuple[float, float],
    end: tuple[float, float],
    side_a: str,
    side_b: str,
    boxes: list[tuple[float, float, float, float]],
    canvas: tuple[float, float],
    used_segments: list[tuple[tuple[float, float], tuple[float, float]]] | None = None,
    margin_top: float = 56.0,
    margin_bottom: float = 64.0,
    margin_side: float = 16.0,
    stub: float = 18.0,
) -> list[tuple[float, float]]:
    """Return full polyline points [start, ..., end] avoiding boxes and minimizing turns/overlaps."""
    used = used_segments or []
    width, height = canvas
    delta = {"left": (-1, 0), "right": (1, 0), "top": (0, -1), "bottom": (0, 1)}

    def clamp(pt: tuple[float, float]) -> tuple[float, float]:
        return (
            min(max(pt[0], margin_side), width - margin_side),
            min(max(pt[1], margin_top), height - margin_bottom),
        )

    def outside(pt: tuple[float, float], side: str, dist: float) -> tuple[float, float]:
        dx, dy = delta.get(side, (1, 0))
        return clamp((pt[0] + dist * dx, pt[1] + dist * dy))

    first = outside(start, side_a, stub)
    last = outside(end, side_b, stub)

    def clear(p: tuple[float, float], q: tuple[float, float], pad: float = 2.0) -> bool:
        for box in boxes:
            if _segment_hits_box(p, q, box, pad=pad):
                return False
        return True

    # Fast straight or 1-bend / 2-bend direct paths when clear and overlap-free
    mid_x = round((first[0] + last[0]) / 2.0, 2)
    mid_y = round((first[1] + last[1]) / 2.0, 2)
    quick_candidates = [
        [start, first, last, end],
        [start, first, (mid_x, first[1]), (mid_x, last[1]), last, end],
        [start, first, (first[0], mid_y), (last[0], mid_y), last, end],
    ]
    best_quick = None
    best_quick_cost = float("inf")
    for cand in quick_candidates:
        pts = simplify_points(cand)
        ok = True
        cost = 0.0
        for i in range(len(pts) - 1):
            p, q = pts[i], pts[i + 1]
            if abs(p[0] - q[0]) > 1e-6 and abs(p[1] - q[1]) > 1e-6:
                ok = False
                break
            if i > 0 and i < len(pts) - 2 and not clear(p, q, pad=2.0):
                ok = False
                break
            cost += abs(p[0] - q[0]) + abs(p[1] - q[1]) + _segment_overlap_penalty(p, q, used)
        if ok and cost < best_quick_cost:
            best_quick = pts
            best_quick_cost = cost
    if best_quick is not None and best_quick_cost < 1500.0 and _segment_overlap_penalty_total(best_quick, used) == 0:
        return best_quick

    # Build sparse routing grid with multiple lane offsets around boxes
    xs_set = {first[0], last[0], margin_side, width - margin_side, mid_x}
    ys_set = {first[1], last[1], margin_top, height - margin_bottom, mid_y}
    for x, y, w, h in boxes:
        for off in (12.0, 24.0):
            if margin_side <= x - off <= width - margin_side:
                xs_set.add(round(x - off, 2))
            if margin_side <= x + w + off <= width - margin_side:
                xs_set.add(round(x + w + off, 2))
            if margin_top <= y - off <= height - margin_bottom:
                ys_set.add(round(y - off, 2))
            if margin_top <= y + h + off <= height - margin_bottom:
                ys_set.add(round(y + h + off, 2))

    xs = sorted(xs_set)
    ys = sorted(ys_set)
    # Keep grid compact if many boxes exist
    if len(xs) * len(ys) > 16000:
        xs_set = {first[0], last[0], margin_side, width - margin_side}
        ys_set = {first[1], last[1], margin_top, height - margin_bottom}
        for x, y, w, h in boxes:
            for v in (x - 14.0, x + w + 14.0):
                if margin_side <= v <= width - margin_side:
                    xs_set.add(round(v, 2))
            for v in (y - 14.0, y + h + 14.0):
                if margin_top <= v <= height - margin_bottom:
                    ys_set.add(round(v, 2))
        xs = sorted(xs_set)
        ys = sorted(ys_set)

    try:
        origin = (xs.index(first[0]), ys.index(first[1]), 0)
        goal_xy = (last[0], last[1])
    except ValueError:
        return best_quick or simplify_points([start, first, (first[0], last[1]), last, end])

    for pad in (2.0, 0.0):
        queue: list[tuple[float, tuple[int, int, int]]] = [(0.0, origin)]
        costs: dict[tuple[int, int, int], float] = {origin: 0.0}
        prev: dict[tuple[int, int, int], tuple[int, int, int]] = {}
        while queue:
            cost, state = heappop(queue)
            if cost > costs.get(state, float("inf")) + 1e-9:
                continue
            i, j, axis = state
            pt = (xs[i], ys[j])
            if pt == goal_xy:
                rev = [end, pt]
                cur = state
                while cur in prev:
                    cur = prev[cur]
                    rev.append((xs[cur[0]], ys[cur[1]]))
                rev.append(start)
                return simplify_points(list(reversed(rev)))
            for u, v, d in ((i - 1, j, 1), (i + 1, j, 1), (i, j - 1, 2), (i, j + 1, 2)):
                if not (0 <= u < len(xs) and 0 <= v < len(ys)):
                    continue
                q = (xs[u], ys[v])
                if not clear(pt, q, pad=pad):
                    continue
                step = abs(pt[0] - q[0]) + abs(pt[1] - q[1])
                turn = 26.0 if axis and axis != d else 0.0
                ov = _segment_overlap_penalty(pt, q, used)
                val = cost + step + turn + ov
                nxt = (u, v, d)
                if val < costs.get(nxt, float("inf")):
                    costs[nxt] = val
                    prev[nxt] = state
                    heappush(queue, (val, nxt))

    # Graceful fallback: clean 2-bend orthogonal path
    return best_quick or simplify_points([start, first, (mid_x, first[1]), (mid_x, last[1]), last, end])


def _segment_overlap_penalty_total(pts: list[tuple[float, float]], used: list[tuple[tuple[float, float], tuple[float, float]]]) -> float:
    total = 0.0
    for i in range(len(pts) - 1):
        total += _segment_overlap_penalty(pts[i], pts[i + 1], used)
    return total
