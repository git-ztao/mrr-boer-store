"""Deterministic text measurement, shape ports, and orthogonal SVG routing."""
import heapq
import math
import re
import unicodedata


class LayoutError(ValueError):
    pass


def character_em(char):
    if char == "\t":
        return 1.2
    if unicodedata.east_asian_width(char) in {"W", "F"}:
        return 1.0
    if char == " ":
        return 0.30
    if char in "iljItf.,:;'|!":
        return 0.30
    if char in "MW@#%":
        return 0.88
    if char.isupper():
        return 0.65
    if char.islower() or char.isdigit():
        return 0.56
    return 0.55


def text_width(value, font_size):
    return sum(character_em(char) for char in value) * font_size


def _split_oversize(token, max_width, font_size):
    pieces, current = [], ""
    for char in token:
        candidate = current + char
        if current and text_width(candidate, font_size) > max_width:
            pieces.append(current)
            current = char
        else:
            current = candidate
    if current:
        pieces.append(current)
    return pieces


def wrap_text(label, max_width, font_size):
    """Wrap at word/CJK boundaries, splitting only tokens wider than the box."""
    if max_width <= 0 or font_size <= 0:
        raise LayoutError("text box width and font size must be positive")
    lines = []
    for paragraph in label.split("\n"):
        if paragraph == "":
            lines.append("")
            continue
        tokens = re.findall(r"[A-Za-z0-9_]+(?:[-./+][A-Za-z0-9_]+)*\s*|[^\S\r\n]+|.", paragraph)
        line = ""
        for token in tokens:
            if not line and token.isspace():
                continue
            if text_width(line + token, font_size) <= max_width:
                line += token
                continue
            if line:
                lines.append(line.rstrip())
                line = ""
            token = token.lstrip()
            if not token:
                continue
            if text_width(token, font_size) <= max_width:
                line = token
                continue
            core = token.rstrip()
            trailing = token[len(core):]
            pieces = _split_oversize(core, max_width, font_size)
            lines.extend(pieces[:-1])
            line = pieces[-1] if pieces else ""
            if trailing and text_width(line + trailing, font_size) <= max_width:
                line += trailing
        if line or not lines:
            lines.append(line.rstrip())
    return lines or [""]


def fit_text(label, width, height, font_size, min_font_size, padding=6,
             line_height=1.2, allow_shrink=True):
    """Return deterministic estimated-fit lines and size; never silently clip."""
    usable_width = width - 2 * padding
    usable_height = height - 2 * padding
    if usable_width <= 0 or usable_height <= 0:
        raise LayoutError("text box is too small for its padding")
    if min_font_size <= 0 or min_font_size > font_size:
        raise LayoutError("min_font_size must be positive and no larger than font_size")
    sizes = []
    size = float(font_size)
    while size + 1e-9 >= min_font_size:
        sizes.append(round(size, 4))
        if not allow_shrink:
            break
        size -= 0.5
    if allow_shrink and (not sizes or abs(sizes[-1] - min_font_size) > 1e-6):
        sizes.append(float(min_font_size))
    for size in sizes:
        lines = wrap_text(label, usable_width, size)
        widest = max(text_width(line, size) for line in lines)
        required_height = len(lines) * size * line_height
        if widest <= usable_width + 1e-6 and required_height <= usable_height + 1e-6:
            return {"lines": lines, "font_size": size, "width": widest,
                    "height": required_height, "shrunk": size < font_size}
    raise LayoutError(
        "label cannot fit at minimum font size %.2f in %.2f x %.2f box" %
        (min_font_size, usable_width, usable_height))


def center(node):
    return node["x"] + node["width"] / 2, node["y"] + node["height"] / 2


def _cross(a, b):
    return a[0] * b[1] - a[1] * b[0]


def _polygon_boundary(vertices, origin, direction):
    best = None
    for index, vertex in enumerate(vertices):
        following = vertices[(index + 1) % len(vertices)]
        edge = (following[0] - vertex[0], following[1] - vertex[1])
        denominator = _cross(direction, edge)
        if abs(denominator) < 1e-12:
            continue
        relative = (vertex[0] - origin[0], vertex[1] - origin[1])
        ray_t = _cross(relative, edge) / denominator
        edge_t = _cross(relative, direction) / denominator
        if ray_t >= 0 and -1e-9 <= edge_t <= 1 + 1e-9:
            if best is None or ray_t < best:
                best = ray_t
    if best is None:
        raise LayoutError("cannot find shape boundary intersection")
    return origin[0] + direction[0] * best, origin[1] + direction[1] * best


def shape_boundary(node, toward, shape="rect"):
    """Intersect a center ray with the actual supported shape, not just its box."""
    cx, cy = center(node)
    dx, dy = toward[0] - cx, toward[1] - cy
    if abs(dx) < 1e-12 and abs(dy) < 1e-12:
        raise LayoutError("boundary direction is undefined at node center")
    x, y, w, h = node["x"], node["y"], node["width"], node["height"]
    rx, ry = w / 2, h / 2
    if shape == "ellipse":
        scale = 1 / math.sqrt((dx / rx) ** 2 + (dy / ry) ** 2)
        return cx + dx * scale, cy + dy * scale
    if shape == "diamond":
        scale = 1 / (abs(dx) / rx + abs(dy) / ry)
        return cx + dx * scale, cy + dy * scale
    if shape == "hexagon":
        vertices = [(x + w * .2, y), (x + w * .8, y), (x + w, y + h / 2),
                    (x + w * .8, y + h), (x + w * .2, y + h), (x, y + h / 2)]
        return _polygon_boundary(vertices, (cx, cy), (dx, dy))
    if shape == "rounded":
        radius = min(10, rx, ry)
        scale = min(rx / abs(dx) if dx else float("inf"), ry / abs(dy) if dy else float("inf"))
        candidate = (cx + dx * scale, cy + dy * scale)
        on_straight = ((abs(candidate[1] - y) < 1e-7 or abs(candidate[1] - (y + h)) < 1e-7)
                       and x + radius - 1e-7 <= candidate[0] <= x + w - radius + 1e-7)
        on_straight = on_straight or ((abs(candidate[0] - x) < 1e-7 or abs(candidate[0] - (x + w)) < 1e-7)
                                      and y + radius - 1e-7 <= candidate[1] <= y + h - radius + 1e-7)
        if on_straight or radius == 0:
            return candidate
        corner = (cx + (1 if dx > 0 else -1) * (rx - radius),
                  cy + (1 if dy > 0 else -1) * (ry - radius))
        ox, oy = cx - corner[0], cy - corner[1]
        a = dx * dx + dy * dy
        b = 2 * (ox * dx + oy * dy)
        c = ox * ox + oy * oy - radius * radius
        discriminant = b * b - 4 * a * c
        if discriminant >= 0:
            roots = [(-b + math.sqrt(discriminant)) / (2 * a), (-b - math.sqrt(discriminant)) / (2 * a)]
            positive = [root for root in roots if root >= 0]
            if positive:
                root = max(positive)
                return cx + dx * root, cy + dy * root
        raise LayoutError("cannot find rounded-shape boundary intersection")
    scale = min(rx / abs(dx) if dx else float("inf"),
                ry / abs(dy) if dy else float("inf"))
    return cx + dx * scale, cy + dy * scale


def port_point(node, port, shape="rect"):
    vectors = {"north": (0, -1), "south": (0, 1), "east": (1, 0), "west": (-1, 0)}
    if port not in vectors:
        raise LayoutError("port must be north, south, east, or west")
    cx, cy = center(node)
    dx, dy = vectors[port]
    return shape_boundary(node, (cx + dx, cy + dy), shape)


def automatic_ports(source, target):
    sx, sy = center(source)
    tx, ty = center(target)
    dx, dy = tx - sx, ty - sy
    if abs(dx) < 1e-12 and abs(dy) < 1e-12:
        raise LayoutError("self-connections require explicit non-degenerate points")
    if abs(dx) >= abs(dy):
        return ("east", "west") if dx > 0 else ("west", "east")
    return ("south", "north") if dy > 0 else ("north", "south")


def on_boundary(node, point, shape="rect", tolerance=0.75):
    cx, cy = center(node)
    if math.dist((cx, cy), point) < 1e-7:
        return False
    expected = shape_boundary(node, point, shape)
    return math.dist(expected, point) <= tolerance


def _clipped_interval(start, end, rect):
    """Return the segment interval strictly inside a rectangle, if any."""
    x0, y0, x1, y1 = rect
    sx, sy = start
    dx, dy = end[0] - sx, end[1] - sy
    lower, upper = 0.0, 1.0
    for p, q in ((-dx, sx - x0), (dx, x1 - sx), (-dy, sy - y0), (dy, y1 - sy)):
        if abs(p) < 1e-12:
            if q < 0:
                return None
            continue
        ratio = q / p
        if p < 0:
            lower = max(lower, ratio)
        else:
            upper = min(upper, ratio)
        if lower > upper:
            return None
    return max(0.0, lower), min(1.0, upper)


def segment_hits_rectangle(start, end, rect):
    interval = _clipped_interval(start, end, rect)
    if interval is None:
        return False
    lower, upper = interval
    if upper - lower < 1e-8:
        return False
    middle = (lower + upper) / 2
    x = start[0] + (end[0] - start[0]) * middle
    y = start[1] + (end[1] - start[1]) * middle
    epsilon = 1e-6
    return rect[0] + epsilon < x < rect[2] - epsilon and rect[1] + epsilon < y < rect[3] - epsilon


def _compress(points):
    unique = []
    for point in points:
        if not unique or math.dist(point, unique[-1]) > 1e-7:
            unique.append(point)
    if len(unique) < 2:
        raise LayoutError("connector needs a non-zero segment")
    result = [unique[0]]
    for index in range(1, len(unique) - 1):
        a, b, c = result[-1], unique[index], unique[index + 1]
        cross = (b[0] - a[0]) * (c[1] - b[1]) - (b[1] - a[1]) * (c[0] - b[0])
        if abs(cross) > 1e-7:
            result.append(b)
    result.append(unique[-1])
    if all(math.dist(result[0], point) < 1e-7 for point in result[1:]):
        raise LayoutError("connector collapses to a point")
    return result


def _route_leg(start, goal, obstacles, width, height):
    xs = {start[0], goal[0]}
    ys = {start[1], goal[1]}
    for x0, y0, x1, y1 in obstacles:
        xs.update((x0, x1))
        ys.update((y0, y1))
    xs = sorted(x for x in xs if -1e-7 <= x <= width + 1e-7)
    ys = sorted(y for y in ys if -1e-7 <= y <= height + 1e-7)
    if start[0] not in xs or start[1] not in ys or goal[0] not in xs or goal[1] not in ys:
        raise LayoutError("routing point is outside canvas")
    start_state = (start[0], start[1], -1)
    queue = [(0.0, 0, 0.0, start[0], start[1], -1)]
    best = {start_state: (0.0, 0, 0.0)}
    previous = {}
    closed = set()
    goal_state = None
    while queue:
        priority, bends, cost, x, y, direction = heapq.heappop(queue)
        state = (x, y, direction)
        if state in closed:
            continue
        closed.add(state)
        if abs(x - goal[0]) < 1e-7 and abs(y - goal[1]) < 1e-7:
            goal_state = state
            break
        candidates = [(nx, y) for nx in xs if abs(nx - x) > 1e-7]
        candidates += [(x, ny) for ny in ys if abs(ny - y) > 1e-7]
        for nx, ny in sorted(candidates):
            if any(segment_hits_rectangle((x, y), (nx, ny), obstacle) for obstacle in obstacles):
                continue
            new_direction = 0 if abs(ny - y) < 1e-7 else 1
            added_bends = 1 if direction not in {-1, new_direction} else 0
            distance = abs(nx - x) + abs(ny - y)
            new_cost = cost + distance
            new_bends = bends + added_bends
            priority_cost = new_cost + 12 * new_bends
            new_state = (nx, ny, new_direction)
            old = best.get(new_state)
            if old is not None and old <= (priority_cost, new_bends, new_cost):
                continue
            best[new_state] = (priority_cost, new_bends, new_cost)
            previous[new_state] = state
            heuristic = abs(goal[0] - nx) + abs(goal[1] - ny)
            heapq.heappush(queue, (priority_cost + heuristic, new_bends, new_cost, nx, ny, new_direction))
    if goal_state is None:
        raise LayoutError("no orthogonal route avoids node obstacles; use explicit points or adjust layout")
    states = [goal_state]
    while states[-1] != start_state:
        states.append(previous[states[-1]])
    states.reverse()
    return [(state[0], state[1]) for state in states]


def orthogonal_route(source, target, source_shape, target_shape, nodes,
                     width, height, source_port="auto", target_port="auto", via=None,
                     clearance=8):
    via = via or []
    if source_port == "auto" and target_port == "auto" and not via:
        preferred = automatic_ports(source, target)
        candidates = [preferred] + [(sp, tp) for sp in ("north", "east", "south", "west")
                                    for tp in ("north", "east", "south", "west") if (sp, tp) != preferred]
        failures = []
        for candidate_source, candidate_target in candidates:
            try:
                return orthogonal_route(source, target, source_shape, target_shape, nodes, width, height,
                                        candidate_source, candidate_target, None, clearance)
            except LayoutError as exc:
                failures.append(str(exc))
        raise LayoutError("no automatic port pair yields an obstacle-free route: " + failures[-1])
    auto_source, auto_target = automatic_ports(source, target)
    if source_port == "auto" and via:
        dx, dy = via[0][0] - center(source)[0], via[0][1] - center(source)[1]
        source_port = ("east" if dx >= 0 else "west") if abs(dx) >= abs(dy) else ("south" if dy >= 0 else "north")
    if target_port == "auto" and via:
        dx, dy = via[-1][0] - center(target)[0], via[-1][1] - center(target)[1]
        target_port = ("east" if dx >= 0 else "west") if abs(dx) >= abs(dy) else ("south" if dy >= 0 else "north")
    source_port = auto_source if source_port == "auto" else source_port
    target_port = auto_target if target_port == "auto" else target_port
    start = port_point(source, source_port, source_shape)
    end = port_point(target, target_port, target_shape)
    directions = {"north": (0, -1), "south": (0, 1), "east": (1, 0), "west": (-1, 0)}
    sdx, sdy = directions[source_port]
    tdx, tdy = directions[target_port]
    outside_start = (start[0] + sdx * (clearance + 2), start[1] + sdy * (clearance + 2))
    outside_end = (end[0] + tdx * (clearance + 2), end[1] + tdy * (clearance + 2))
    for point in [outside_start, outside_end] + via:
        if not (0 <= point[0] <= width and 0 <= point[1] <= height):
            raise LayoutError("port/via routing clearance extends outside canvas; choose another port")
    obstacles = [(node["x"] - clearance, node["y"] - clearance,
                  node["x"] + node["width"] + clearance, node["y"] + node["height"] + clearance)
                 for node in nodes]
    waypoints = [outside_start] + via + [outside_end]
    routed = [start, outside_start]
    for index in range(len(waypoints) - 1):
        leg = _route_leg(waypoints[index], waypoints[index + 1], obstacles, width, height)
        routed.extend(leg[1:])
    routed.append(end)
    return _compress(routed)


def edge_label_position(points, offset=10):
    """Place a label beside the longest segment instead of on the target endpoint."""
    segments = [(math.dist(points[index], points[index + 1]), index)
                for index in range(len(points) - 1)]
    length, index = max(segments, key=lambda item: (item[0], -item[1]))
    if length <= 1e-7:
        raise LayoutError("edge has a zero-length final segment")
    a, b = points[index], points[index + 1]
    dx, dy = b[0] - a[0], b[1] - a[1]
    nx, ny = -dy / length, dx / length
    if ny > 0 or (abs(ny) < 1e-9 and nx > 0):
        nx, ny = -nx, -ny
    return (a[0] + b[0]) / 2 + nx * offset, (a[1] + b[1]) / 2 + ny * offset, length


def rectangle_overlap_count(nodes):
    """Count positive-area node bounding-box overlaps; touching edges are allowed."""
    count = 0
    for first in range(len(nodes)):
        a = nodes[first]
        for second in range(first + 1, len(nodes)):
            b = nodes[second]
            overlap_width = min(a["x"] + a["width"], b["x"] + b["width"]) - max(a["x"], b["x"])
            overlap_height = min(a["y"] + a["height"], b["y"] + b["height"]) - max(a["y"], b["y"])
            if overlap_width > 1e-7 and overlap_height > 1e-7:
                count += 1
    return count


def crossing_count(paths):
    """Count proper segment crossings; shared endpoints and collinear overlap are separate issues."""
    def orientation(a, b, c):
        value = (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
        return 0 if abs(value) < 1e-7 else (1 if value > 0 else -1)
    count = 0
    for first in range(len(paths)):
        for second in range(first + 1, len(paths)):
            for index in range(len(paths[first]) - 1):
                a, b = paths[first][index:index + 2]
                for other in range(len(paths[second]) - 1):
                    c, d = paths[second][other:other + 2]
                    if orientation(a, b, c) * orientation(a, b, d) < 0 and orientation(c, d, a) * orientation(c, d, b) < 0:
                        count += 1
    return count
