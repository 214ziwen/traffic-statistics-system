"""几何计算工具：方向判定、线段相交、多边形区域、像素-米标定。"""
from __future__ import annotations

import math

Point = tuple[float, float]


def signed_area(a: Point, b: Point, p: Point) -> float:
    """叉积 (b-a)×(p-a)，其符号表示点 p 位于有向直线 a→b 的哪一侧。"""
    return (b[0] - a[0]) * (p[1] - a[1]) - (b[1] - a[1]) * (p[0] - a[0])


def side_of_line(a: Point, b: Point, p: Point, eps: float = 1e-6) -> int:
    """返回 +1 / -1 / 0，0 表示点落在直线上（容差 eps）。"""
    v = signed_area(a, b, p)
    if v > eps:
        return 1
    if v < -eps:
        return -1
    return 0


def segments_intersect(p1: Point, p2: Point, p3: Point, p4: Point) -> bool:
    """严格相交判定：两条线段各自的两个端点分居对方所在直线两侧。"""
    d1 = signed_area(p3, p4, p1)
    d2 = signed_area(p3, p4, p2)
    d3 = signed_area(p1, p2, p3)
    d4 = signed_area(p1, p2, p4)
    return ((d1 > 0) != (d2 > 0)) and ((d3 > 0) != (d4 > 0))


def point_in_polygon(p: Point, poly: list[Point]) -> bool:
    """射线法判断点是否落在多边形内部。"""
    x, y = p
    inside = False
    n = len(poly)
    for i in range(n):
        x1, y1 = poly[i]
        x2, y2 = poly[(i + 1) % n]
        if (y1 > y) != (y2 > y):
            xin = x1 + (y - y1) * (x2 - x1) / (y2 - y1)
            if x < xin:
                inside = not inside
    return inside


def polygon_area(poly: list[Point]) -> float:
    """鞋带公式计算多边形面积（像素²）。"""
    s = 0.0
    n = len(poly)
    for i in range(n):
        x1, y1 = poly[i]
        x2, y2 = poly[(i + 1) % n]
        s += x1 * y2 - x2 * y1
    return abs(s) / 2.0


def distance(p1: Point, p2: Point) -> float:
    return math.hypot(p2[0] - p1[0], p2[1] - p1[1])


def meters_per_pixel(ref_a: Point, ref_b: Point, real_length_m: float) -> float:
    """由一段已知真实长度的参照线反算比例尺（米/像素）。"""
    px = distance(ref_a, ref_b)
    if px < 1e-6:
        raise ValueError("标定参照线长度过短，无法计算比例尺")
    return real_length_m / px
