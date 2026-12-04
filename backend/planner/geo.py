"""Small geometry helpers. Points are (lat, lon) tuples in degrees; distances are miles."""

from math import asin, cos, radians, sin, sqrt

Point = tuple[float, float]
EARTH_RADIUS_MI = 3958.8


def distance(a: Point, b: Point) -> float:
    lat1, lat2 = radians(a[0]), radians(b[0])
    h = sin((lat2 - lat1) / 2) ** 2 + cos(lat1) * cos(lat2) * sin(radians(b[1] - a[1]) / 2) ** 2
    return 2 * EARTH_RADIUS_MI * asin(sqrt(h))


def decode_polyline6(encoded: str) -> list[Point]:
    points, index, lat, lon = [], 0, 0, 0
    while index < len(encoded):
        deltas = []
        for _ in range(2):
            shift = result = 0
            while True:
                byte = ord(encoded[index]) - 63
                index += 1
                result |= (byte & 0x1F) << shift
                shift += 5
                if byte < 0x20:
                    break
            deltas.append(~(result >> 1) if result & 1 else result >> 1)
        lat += deltas[0]
        lon += deltas[1]
        points.append((lat / 1e6, lon / 1e6))
    return points


def simplify(points: list[Point], tolerance: float = 0.0003) -> list[Point]:
    """Douglas-Peucker. The default tolerance is roughly 30 m."""
    if len(points) < 3:
        return points
    keep = {0, len(points) - 1}
    stack = [(0, len(points) - 1)]
    while stack:
        first, last = stack.pop()
        (ay, ax), (by, bx) = points[first], points[last]
        dx, dy = bx - ax, by - ay
        length_sq = dx * dx + dy * dy
        worst, worst_index = tolerance * tolerance, None
        for i in range(first + 1, last):
            py, px = points[i][0] - ay, points[i][1] - ax
            t = max(0, min(1, (px * dx + py * dy) / length_sq)) if length_sq else 0
            off = (px - t * dx) ** 2 + (py - t * dy) ** 2
            if off > worst:
                worst, worst_index = off, i
        if worst_index is not None:
            keep.add(worst_index)
            stack += [(first, worst_index), (worst_index, last)]
    return [points[i] for i in sorted(keep)]
