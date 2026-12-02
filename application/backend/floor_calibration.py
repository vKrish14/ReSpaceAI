"""Conservative, local floor-plane proposal from the saved semantic floor mask."""
from __future__ import annotations

import hashlib
import itertools
import json
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from application.config import ROOT
from application.backend.image_compositor import validate_floor_plane


def photo_fingerprint(path: str | Path) -> tuple[str, dict]:
    source = Path(path).resolve()
    stamp = source.stat()
    digest = hashlib.sha256()
    with source.open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(block)
    return digest.hexdigest(), {
        'source_path': str(source), 'source_size': stamp.st_size,
        'source_mtime_ns': stamp.st_mtime_ns,
    }


def _largest_component(mask: np.ndarray) -> np.ndarray:
    from scipy import ndimage
    labels, count = ndimage.label(mask, structure=np.ones((3, 3), dtype=np.uint8))
    if count == 0:
        return np.zeros_like(mask, dtype=bool)
    sizes = np.bincount(labels.ravel())
    sizes[0] = 0
    return labels == int(sizes.argmax())


def _ordered_quad(points: np.ndarray) -> np.ndarray:
    """Order a convex quad as image-far NW,NE then image-near SE,SW."""
    center = points.mean(axis=0)
    cyclic = points[np.argsort(np.arctan2(points[:, 1] - center[1], points[:, 0] - center[0]))]
    edges = [(cyclic[i], cyclic[(i + 1) % 4]) for i in range(4)]
    pairs = [((edges[i][0], edges[i][1]), (edges[(i + 2) % 4][0], edges[(i + 2) % 4][1])) for i in range(2)]
    far_near = max(pairs, key=lambda pair: abs(float(np.mean([p[1] for p in pair[1]]) - np.mean([p[1] for p in pair[0]]))))
    (a, b), (c, d) = far_near
    if np.mean([a[1], b[1]]) > np.mean([c[1], d[1]]):
        (a, b), (c, d) = (c, d), (a, b)
    north = sorted((a, b), key=lambda p: p[0])
    south = sorted((c, d), key=lambda p: p[0])
    # A room can be viewed from a rotated direction. Use the left/right image
    # order consistently; direction labels remain a visualization convention.
    return np.asarray([south[0], south[1], north[1], north[0]], dtype=float)


def _simplify_hull(hull: np.ndarray) -> np.ndarray:
    if len(hull) < 4:
        return np.asarray([])
    points = [np.asarray(p, dtype=float) for p in hull]
    while len(points) > 4:
        losses = []
        for index in range(len(points)):
            a, b, c = points[index - 1], points[index], points[(index + 1) % len(points)]
            u, v = b - a, c - a
            losses.append(abs(float(u[0] * v[1] - u[1] * v[0])))
        points.pop(int(np.argmin(losses)))
    return np.asarray(points)


def _estimate_quad(mask: np.ndarray) -> tuple[np.ndarray | None, dict]:
    from scipy import ndimage
    h, w = mask.shape
    raw_coverage = float(mask.mean())
    if raw_coverage < .025:
        return None, {'reason': 'SegFormer marked too little of this photograph as floor to estimate its plane reliably.'}
    # Closing bridges narrow classification gaps; filling holes helps account
    # for furniture/texture occlusion without adding guessed external corners.
    structure = np.ones((9, 9), dtype=bool)
    merged = ndimage.binary_closing(mask, structure=structure)
    component = _largest_component(merged)
    component = ndimage.binary_fill_holes(component)
    coverage = float(component.mean())
    if coverage < .025:
        return None, {'reason': 'The dominant connected floor region is too small.'}
    ys, xs = np.nonzero(component)
    if len(xs) < 100:
        return None, {'reason': 'The detected floor region does not provide enough boundary pixels.'}
    from scipy.spatial import ConvexHull, QhullError
    coords = np.column_stack((xs, ys))
    try:
        hull = coords[ConvexHull(coords).vertices]
    except QhullError:
        return None, {'reason': 'The detected floor boundary is not a stable two-dimensional region.'}
    reduced = _simplify_hull(hull)
    if len(reduced) != 4 or len(np.unique(np.round(reduced, 2), axis=0)) != 4:
        return None, {'reason': 'The floor mask does not support four distinct boundary corners.'}
    quad = _ordered_quad(reduced)

    # Reject a quadrilateral that bridges a large unsegmented gap. A small
    # dilation tolerates pixel noise and occluded floor edges.
    dilated = ndimage.binary_dilation(component, structure=np.ones((7, 7), dtype=bool))
    edge_support = []
    for start, end in zip(quad, np.roll(quad, -1, axis=0)):
        samples = np.linspace(start, end, 80)
        xi = np.clip(np.rint(samples[:, 0]).astype(int), 0, w - 1)
        yi = np.clip(np.rint(samples[:, 1]).astype(int), 0, h - 1)
        edge_support.append(float(dilated[yi, xi].mean()))
    xy = quad
    twice_area = abs(float(np.dot(xy[:, 0], np.roll(xy[:, 1], -1)) - np.dot(xy[:, 1], np.roll(xy[:, 0], -1))))
    corners_at_frame = [
        bool(x <= .01*w or x >= .99*w or y <= .01*h or y >= .99*h)
        for x, y in quad
    ]
    details = {
        'floor_pixel_coverage': round(raw_coverage, 4),
        'dominant_region_coverage': round(coverage, 4),
        'boundary_support': [round(value, 3) for value in edge_support],
        'corners_at_image_frame': corners_at_frame,
        'polygon_area_fraction': round(twice_area / (2*w*h), 4),
    }
    if twice_area < .03 * w * h:
        return None, {**details, 'reason': 'The estimated floor polygon is too small relative to the photograph.'}
    if min(edge_support) < .72:
        return None, {**details, 'reason': 'One or more proposed boundaries are not supported by the segmented floor region.'}
    # Image clipping can hide the actual room corners. A frame-touching point
    # is not silently treated as a measured room corner.
    if sum(corners_at_frame) >= 2:
        return None, {**details, 'reason': 'The visible floor is cropped by the photograph; the missing room corners cannot be inferred from this image.'}
    if min(edge_support) < .84 or max(corners_at_frame) or w < 640 or h < 480:
        confidence = 'Review recommended'
        reasons = ['The floor region is plausible but the estimated boundaries need visual inspection.']
    else:
        confidence = 'High confidence'
        reasons = ['All four proposed edges are supported by the local semantic floor region.', 'The polygon is convex, sufficiently large, and not clipped by the image frame.']
    return quad, {**details, 'confidence': confidence, 'reasons': reasons}


def _make_homography(corners: dict, length: float, width: float, image_size: tuple[int, int]) -> tuple[list[list[float]] | None, str | None]:
    src = np.asarray([[0, 0], [length, 0], [length, width], [0, width]], dtype=np.float64)
    dst = np.asarray([corners[key] for key in ('south_west', 'south_east', 'north_east', 'north_west')], dtype=np.float64)
    matrix = []
    values = []
    for (x, y), (u, v) in zip(src, dst):
        matrix.extend(([x, y, 1, 0, 0, 0, -u*x, -u*y], [0, 0, 0, x, y, 1, -v*x, -v*y]))
        values.extend((u, v))
    try:
        h = np.append(np.linalg.solve(np.asarray(matrix), np.asarray(values)), 1.).reshape(3, 3)
        if not np.isfinite(h).all() or abs(float(np.linalg.det(h))) < 1e-12 or np.linalg.cond(h) > 1e12:
            return None, 'The perspective transform is numerically unstable.'
        inverse = np.linalg.inv(h)
        projected = (h @ np.column_stack((src, np.ones(4))).T).T
        projected = projected[:, :2] / projected[:, 2:3]
        if not np.isfinite(inverse).all() or float(np.max(np.linalg.norm(projected - dst, axis=1))) > 1e-4:
            return None, 'The perspective transform failed its corner reprojection check.'
        midpoint = h @ np.asarray([length/2, width/2, 1.])
        midpoint = midpoint[:2] / midpoint[2]
        if not np.isfinite(midpoint).all() or not (0 <= midpoint[0] < image_size[0] and 0 <= midpoint[1] < image_size[1]):
            return None, 'The room-center projection falls outside the photograph.'
        grid = np.asarray([[x, y, 1.] for y in (width*.25, width*.5, width*.75)
                           for x in (length*.25, length*.5, length*.75)], dtype=float)
        mapped = (h @ grid.T).T
        if np.any(np.abs(mapped[:, 2]) < 1e-9):
            return None, 'The perspective transform is unstable between the room corners.'
        mapped = mapped[:, :2] / mapped[:, 2:3]
        if not np.isfinite(mapped).all() or np.any(mapped[:, 0] < -1) or np.any(mapped[:, 0] > image_size[0]) or np.any(mapped[:, 1] < -1) or np.any(mapped[:, 1] > image_size[1]):
            return None, 'One or more intermediate room points fall outside the calibrated image plane.'
        return h.tolist(), None
    except (np.linalg.LinAlgError, FloatingPointError, ZeroDivisionError):
        return None, 'The perspective transform could not be solved reliably.'


def _overlay(photo_path: Path, mask: np.ndarray | None, corners: dict | None, path: Path) -> None:
    with Image.open(photo_path) as im:
        base = im.convert('RGBA')
    if mask is not None:
        m = Image.fromarray((mask.astype(np.uint8) * 255), 'L')
        tint = Image.new('RGBA', base.size, (112, 181, 125, 0))
        tint.putalpha(m.filter(ImageFilter.GaussianBlur(1)).point(lambda x: int(x * .36)))
        base = Image.alpha_composite(base, tint)
    draw = ImageDraw.Draw(base)
    if corners:
        order = ('south_west', 'south_east', 'north_east', 'north_west')
        polygon = [tuple(map(float, corners[key])) for key in order]
        draw.line(polygon + [polygon[0]], fill=(253, 189, 80, 255), width=max(3, base.width // 240))
        r = max(6, base.width // 100)
        for name, (x, y) in zip(order, polygon):
            draw.ellipse((x-r, y-r, x+r, y+r), fill=(24, 49, 38, 255), outline=(255, 255, 255, 255), width=3)
            draw.text((x+r+3, y-r-3), name.replace('_', ' ').upper(), fill=(24,49,38,255), stroke_width=2, stroke_fill=(255,255,255,230))
    path.parent.mkdir(parents=True, exist_ok=True)
    base.convert('RGB').save(path, quality=94)


def render_saved_calibration(project_id: str, photo_path: str | Path, calibration: dict) -> str:
    source = Path(photo_path).resolve()
    digest, stamp = photo_fingerprint(source)
    with Image.open(source) as im:
        image_size = im.size
    mask = None
    result_path = ROOT / 'assets' / 'masks' / project_id / 'segmentation_result.json'
    try:
        result = json.loads(result_path.read_text(encoding='utf-8'))
        if (result.get('source_path') == str(source) and result.get('source_size') == stamp['source_size']
                and result.get('source_mtime_ns') == stamp['source_mtime_ns']
                and result.get('source_sha256') == digest):
            floor_path = (result.get('masks') or {}).get('floor')
            if floor_path and Path(floor_path).is_file():
                with Image.open(floor_path) as floor:
                    mask = np.asarray(floor.convert('L').resize(image_size, Image.Resampling.NEAREST)) >= 128
    except (OSError, ValueError, TypeError):
        pass
    destination = ROOT / 'assets' / 'masks' / project_id / f'floor_calibration_{digest[:12]}.jpg'
    _overlay(source, mask, calibration.get('corners'), destination)
    return str(destination)


def analyze_floor_plane(project_id: str, photo_path: str | Path, room_length: float, room_width: float) -> dict:
    """Run/reuse actual SegFormer floor labels and build a conservative proposal."""
    source = Path(photo_path).resolve()
    digest, stamp = photo_fingerprint(source)
    with Image.open(source) as im:
        image_size = im.size
    cache_dir = ROOT / 'assets' / 'masks' / project_id
    cache_dir.mkdir(parents=True, exist_ok=True)
    cache_path = cache_dir / 'floor_calibration.json'
    cache = None
    if cache_path.is_file():
        try:
            saved = json.loads(cache_path.read_text(encoding='utf-8'))
            if (saved.get('analysis_version') == 2 and saved.get('source_sha256') == digest
                    and saved.get('image_size') == list(image_size) and saved.get('room_dimensions_m') == [room_length, room_width]):
                cache = saved
        except (OSError, ValueError):
            cache = None
    if cache:
        calibration = cache.get('calibration')
        if cache.get('status') == 'High confidence' and calibration and calibration.get('source_sha256') == digest:
            from application.database import store
            project = store.get_project(project_id)
            if project and validate_floor_plane(calibration, image_size, source, (room_length, room_width)):
                room_data = json.loads(project.get('room_json') or '{}')
                room_data['floor_plane'] = calibration
                store.update_project(project_id, room_json=json.dumps(room_data))
        return cache

    result_path = cache_dir / 'segmentation_result.json'
    segmentation = None
    if result_path.is_file():
        try:
            candidate = json.loads(result_path.read_text(encoding='utf-8'))
            if (candidate.get('source_path') == str(source) and candidate.get('source_size') == stamp['source_size']
                    and candidate.get('source_mtime_ns') == stamp['source_mtime_ns'] and candidate.get('source_sha256') == digest):
                segmentation = candidate
        except (OSError, ValueError):
            pass
    if segmentation is None:
        from application.backend.room_analyzer import analyze
        segmentation = analyze(source, project_id)

    floor_path = (segmentation.get('masks') or {}).get('floor')
    labels = {str(k): str(v).strip().lower() for k, v in (segmentation.get('labels') or {}).items()}
    if not any(value == 'floor' for value in labels.values()) or not floor_path or not Path(floor_path).is_file():
        outcome = {'analysis_version': 2, 'status': 'Calibration unavailable', 'reason': 'SegFormer did not produce a usable floor-class mask for this photograph.', 'source_sha256': digest, **stamp}
        _overlay(source, None, None, cache_dir / 'floor_calibration_overlay.jpg')
        outcome['overlay_path'] = str(cache_dir / 'floor_calibration_overlay.jpg')
        cache_path.write_text(json.dumps(outcome, indent=2), encoding='utf-8')
        return outcome

    with Image.open(floor_path) as mask_image:
        raw_mask = np.asarray(mask_image.convert('L').resize(image_size, Image.Resampling.NEAREST)) >= 128
    depth_stats = _depth_evidence(cache_dir, source, stamp, raw_mask, segmentation, project_id)
    try:
        quad, evidence = _estimate_quad(raw_mask)
    except ImportError as exc:
        outcome = {'analysis_version': 2, 'status': 'Calibration unavailable', 'reason': f'Floor boundary processing dependency is unavailable: {exc}', 'source_sha256': digest, **stamp}
        _overlay(source, raw_mask, None, cache_dir / 'floor_calibration_overlay.jpg')
        outcome['overlay_path'] = str(cache_dir / 'floor_calibration_overlay.jpg')
        cache_path.write_text(json.dumps(outcome, indent=2), encoding='utf-8')
        return outcome

    corners = None
    matrix = None
    status = evidence.get('confidence', 'Calibration unavailable')
    reason = evidence.get('reason')
    if status == 'High confidence' and (not depth_stats.get('available') or depth_stats.get('floor_wall_separation', 0) < .06):
        status = 'Review recommended'
        reason = ('Relative-depth evidence was not available for this exact photograph.' if not depth_stats.get('available')
                  else 'Relative-depth contrast between floor and wall regions is weak; inspect the proposed corners.')
        evidence['reasons'] = [reason]
    elif status == 'High confidence':
        evidence['reasons'].append('The available relative-depth map shows supporting separation from the wall class; values remain relative, not metric.')
    validation = None
    if quad is not None:
        corners = {key: [round(float(point[0]), 2), round(float(point[1]), 2)] for key, point in zip(('south_west', 'south_east', 'north_east', 'north_west'), quad)}
        proposal = {'image_size': list(image_size), 'corners': corners}
        validation = validate_floor_plane(proposal, image_size)
        if validation:
            status, reason = 'Calibration unavailable', validation
            corners = None
        else:
            matrix, matrix_error = _make_homography(corners, room_length, room_width, image_size)
            if matrix_error:
                status, reason, corners = 'Calibration unavailable', matrix_error, None
            elif status == 'High confidence':
                saved_plane = {
                    **proposal, **stamp, 'source_sha256': digest,
                    'project_id': project_id,
                    'room_dimensions_m': [room_length, room_width],
                    'homography_room_to_image': matrix,
                    'method': 'SegFormer B0 semantic floor region + conservative convex hull',
                    'confidence': status, 'confidence_reasons': evidence.get('reasons', []),
                    'user_adjusted': False,
                    'validated_at': datetime.now(timezone.utc).isoformat(timespec='seconds'),
                }
                validation = validate_floor_plane(saved_plane, image_size, source, (room_length, room_width))
                if validation:
                    status, reason = 'Calibration unavailable', validation
                else:
                    from application.database import store
                    project = store.get_project(project_id)
                    room_data = json.loads(project.get('room_json') or '{}') if project else {}
                    room_data['floor_plane'] = saved_plane
                    store.update_project(project_id, room_json=json.dumps(room_data))
    overlay_path = cache_dir / f'floor_calibration_{digest[:12]}.jpg'
    _overlay(source, raw_mask, corners, overlay_path)
    outcome = {
        'analysis_version': 2,
        'status': status, 'reason': reason, 'evidence': evidence,
        'corners': corners, 'homography_room_to_image': matrix if corners else None,
        'source_sha256': digest, 'image_size': list(image_size),
        'room_dimensions_m': [room_length, room_width], **stamp,
        'segmentation_device': segmentation.get('device'),
        'segmentation_coverage_percent': (segmentation.get('class_coverage_percent') or {}).get('floor'),
        'relative_depth_used': depth_stats.get('available', False),
        'relative_depth_evidence': depth_stats,
        'validation': validation,
        'overlay_path': str(overlay_path),
    }
    if status == 'High confidence' and corners and matrix:
        outcome['calibration'] = saved_plane
    cache_path.write_text(json.dumps(outcome, indent=2), encoding='utf-8')
    return outcome


def _depth_available(cache_dir: Path, source: Path, stamp: dict) -> bool:
    path = cache_dir / 'relative_depth.json'
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
        if (data.get('source_path') == str(source) and data.get('source_size') == stamp['source_size']
                and data.get('source_mtime_ns') == stamp['source_mtime_ns'] and data.get('source_sha256') == photo_fingerprint(source)[0]):
            return bool(Path(data.get('path', '')).is_file())
    except (OSError, ValueError, TypeError):
        pass
    return False


def _depth_evidence(cache_dir: Path, source: Path, stamp: dict, floor_mask: np.ndarray, segmentation: dict, project_id: str) -> dict:
    """Use relative depth only as a supporting floor/wall separation cue."""
    metadata = cache_dir / 'relative_depth.json'
    current = False
    digest = photo_fingerprint(source)[0]
    try:
        record = json.loads(metadata.read_text(encoding='utf-8'))
        current = (record.get('source_path') == str(source)
                   and record.get('source_size') == stamp['source_size']
                   and record.get('source_mtime_ns') == stamp['source_mtime_ns']
                   and record.get('source_sha256') == digest
                   and Path(record.get('path', '')).is_file())
    except (OSError, ValueError, TypeError):
        record = {}
    if not current:
        try:
            from application.backend.depth_estimator import estimate
            estimate(source, project_id)
            record = json.loads(metadata.read_text(encoding='utf-8'))
            current = (record.get('source_path') == str(source)
                       and record.get('source_size') == stamp['source_size']
                       and record.get('source_mtime_ns') == stamp['source_mtime_ns']
                       and record.get('source_sha256') == digest
                       and Path(record.get('path', '')).is_file())
        except Exception as exc:
            return {'available': False, 'reason': f'Relative-depth model did not produce a usable current map: {type(exc).__name__}'}
    if not current:
        return {'available': False, 'reason': 'No current relative-depth map exists.'}
    try:
        with Image.open(record['path']) as image:
            depth = np.asarray(image.convert('L').resize((floor_mask.shape[1], floor_mask.shape[0]), Image.Resampling.BILINEAR), dtype=float) / 255.
        floor = floor_mask
        wall_path = (segmentation.get('masks') or {}).get('wall')
        if wall_path and Path(wall_path).is_file():
            with Image.open(wall_path) as image:
                wall = np.asarray(image.convert('L').resize((floor.shape[1], floor.shape[0]), Image.Resampling.NEAREST)) >= 128
        else:
            wall = np.zeros_like(floor)
        if floor.sum() < 100 or wall.sum() < 100:
            return {'available': True, 'reason': 'Depth map exists, but the floor/wall class masks are too small for comparison.'}
        separation = abs(float(np.median(depth[floor])) - float(np.median(depth[wall])))
        return {'available': True, 'floor_wall_separation': round(separation, 4), 'interpretation': 'relative contrast only; not metric depth'}
    except (OSError, KeyError, ValueError) as exc:
        return {'available': False, 'reason': f'Relative-depth map could not be read: {type(exc).__name__}'}


def save_user_adjusted_calibration(project_id: str, photo_path: str | Path, room_length: float, room_width: float, corners: dict) -> tuple[dict | None, str | None]:
    source = Path(photo_path).resolve()
    digest, stamp = photo_fingerprint(source)
    with Image.open(source) as im:
        image_size = im.size
    plane = {'image_size': list(image_size), 'corners': corners}
    error = validate_floor_plane(plane, image_size)
    if error:
        return None, error
    matrix, error = _make_homography(corners, room_length, room_width, image_size)
    if error:
        return None, error
    plane.update({
        **stamp, 'source_sha256': digest, 'project_id': project_id,
        'room_dimensions_m': [room_length, room_width],
        'homography_room_to_image': matrix,
        'method': 'User-adjusted image editor over SegFormer floor analysis',
        'confidence': 'User adjusted · geometry validated', 'user_adjusted': True,
        'validated_at': datetime.now(timezone.utc).isoformat(timespec='seconds'),
    })
    from application.database import store
    project = store.get_project(project_id)
    if not project:
        return None, 'The active project could not be loaded.'
    room_data = json.loads(project.get('room_json') or '{}')
    room_data['floor_plane'] = plane
    store.update_project(project_id, room_json=json.dumps(room_data))
    render_saved_calibration(project_id, source, plane)
    return plane, None
