"""用 PDF 剪切路径和仿射变换投影器件正面，复用原图 XObject。"""

from math import ceil, sqrt


def _projector(quad):
    """将目标面板的单位正方形映射回原图，返回单应映射及分母系数。"""
    (x0, y0), (x1, y1), (x2, y2), (x3, y3) = quad
    ax, ay = x1 - x2, y1 - y2
    bx, by = x3 - x2, y3 - y2
    dx, dy = x0 - x1 + x2 - x3, y0 - y1 + y2 - y3
    det = ax * by - ay * bx
    if not det:
        raise ValueError("器件正面角点共线")
    g = (dx * by - dy * bx) / det
    h = (ax * dy - ay * dx) / det
    low = 1 + min(0, g) + min(0, h)
    if low <= 0:
        raise ValueError("器件正面必须为凸四边形")

    def source(u, v):
        z = 1 + g * u + h * v
        return ((x0 * (1 - u - v) + (1 + g) * x1 * u + (1 + h) * x3 * v) / z,
                (y0 * (1 - u - v) + (1 + g) * y1 * u + (1 + h) * y3 * v) / z)

    # 分片后透视插值误差随分段数平方衰减。优先使用分母变化较小的对角线。
    n = min(6, max(1, ceil(sqrt(max(abs(g), abs(h)) / low / 0.018))))
    return source, n, g * h >= 0


def _paint(c, path, aw, ah, corner, right, down, x, y, w, h):
    """把三个源点映射到目标直角顶点及两邻点。w、h 可为负。"""
    sx, sy = corner
    ux, uy = right[0] - sx, right[1] - sy
    vx, vy = down[0] - sx, down[1] - sy
    det = ux * vy - uy * vx
    a, b = w * vy / det, -h * uy / det
    m, d = -w * vx / det, h * ux / det
    # 源坐标从左上计，PDF 图片从左下计。
    c.transform(a, b, -m, -d, x - a * sx + m * (ah - sy), y - b * sx + d * (ah - sy))
    c.drawImage(path, 0, 0, width=aw, height=ah, mask="auto")


def _panel(c, path, aw, ah, w, h, quad):
    source, n, cross = _projector(quad)
    if n == 1:
        # 接近平行四边形时把闭合误差均摊到四角，整片只绘一次。
        tl, tr, br, bl = quad
        delta = [(tl[i] - tr[i] + br[i] - bl[i]) / 4 for i in (0, 1)]
        origin = [tl[i] - delta[i] for i in (0, 1)]
        right = [tr[i] + delta[i] for i in (0, 1)]
        down = [bl[i] + delta[i] for i in (0, 1)]
        _paint(c, path, aw, ah, origin, right, down, 0, 0, w, h)
        return

    points = [[source(i / n, j / n) for i in range(n + 1)] for j in range(n + 1)]
    tw, th = w / n, h / n
    # 相邻三角片沿边略有重叠，消除阅读器抗锯齿产生的白缝。
    bleed = min(0.6, min(tw, th) * 0.05)
    signs = ((1, 1), (-1, -1)) if cross else ((1, -1), (-1, 1))
    for row in range(n):
        for col in range(n):
            for su, sv in signs:
                i, j = col + (su < 0), row + (sv < 0)
                x, y = i * tw, j * th
                clip = c.beginPath()
                clip.moveTo(x - su * bleed, y - sv * bleed)
                clip.lineTo(x + su * (tw + 2 * bleed), y - sv * bleed)
                clip.lineTo(x - su * bleed, y + sv * (th + 2 * bleed))
                clip.close()
                c.saveState()
                try:
                    c.clipPath(clip, stroke=0)
                    _paint(c, path, aw, ah, points[j][i], points[j][i + su],
                           points[j + sv][i], x, y, su * tw, sv * th)
                finally:
                    c.restoreState()


def paint_front(c, path, aw, ah, width, height, panes):
    """以当前原点为器件中心，从上到下绘制各段正面，保持外层画布状态。"""
    for index, pane in enumerate(panes):
        top, bottom = pane["span"]
        h = height * (bottom - top)
        adjacent = index + 1 < len(panes) and panes[index + 1]["span"][0] == bottom
        c.saveState()
        try:
            c.translate(-width / 2, height * (0.5 - top))
            c.scale(1, -1)
            clip = c.beginPath()
            clip.rect(0, 0, width, h + (min(0.6, height * (1 - bottom)) if adjacent else 0))
            c.clipPath(clip, stroke=0)
            _panel(c, str(path), aw, ah, width, h, pane["quad"])
        finally:
            c.restoreState()
