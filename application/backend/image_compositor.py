"""Perspective-aware planning composite, gated on measured geometry and photo calibration."""
from pathlib import Path
import math
import uuid

import numpy as np
from PIL import Image, ImageEnhance, ImageFilter

from application.config import ROOT


def valid_transparent_cutout(path):
    """A cutout is usable only when it contains meaningful transparency and foreground."""
    if not path or not Path(path).is_file():
        return False
    try:
        with Image.open(path) as source:
            if source.mode not in ('RGBA', 'LA') and 'transparency' not in source.info:
                return False
            alpha = source.convert('RGBA').getchannel('A')
            lo, hi = alpha.getextrema()
            if lo >= 250 or hi < 32:
                return False
            histogram = alpha.histogram()
            total = max(1, alpha.width * alpha.height)
            return sum(histogram[:32]) / total >= .015 and sum(histogram[224:]) / total >= .08
    except Exception:
        return False


def cutout_status(placements):
    return {p.get('id', p.get('name', 'Furniture')): valid_transparent_cutout(p.get('cutout_path')) for p in placements}


def validate_floor_plane(floor_plane, image_size, source_path=None, room_dimensions=None):
    """Check four clockwise image-space room corners and their source image size."""
    if not isinstance(floor_plane, dict) or floor_plane.get('image_size') != list(image_size):
        return 'Calibrate the floor plane for this exact room photograph before creating a visual.'
    if source_path:
        source = Path(source_path)
        try:
            stamp = source.stat()
            if floor_plane.get('source_path') != str(source.resolve()) or floor_plane.get('source_size') != stamp.st_size or floor_plane.get('source_mtime_ns') != stamp.st_mtime_ns:
                return 'The room photograph changed after calibration. Recalibrate the floor plane before creating a visual.'
            if floor_plane.get('source_sha256'):
                import hashlib
                digest = hashlib.sha256()
                with source.open('rb') as stream:
                    for block in iter(lambda: stream.read(1024 * 1024), b''):
                        digest.update(block)
                if digest.hexdigest() != floor_plane['source_sha256']:
                    return 'The room photograph content changed after calibration. Recalibrate the floor plane before creating a visual.'
        except OSError:
            return 'The calibrated room photograph is no longer available. Reopen Room Setup and select a current photo.'
    if room_dimensions:
        saved_dimensions = floor_plane.get('room_dimensions_m')
        if not saved_dimensions or any(abs(float(saved_dimensions[index]) - float(room_dimensions[index])) > .001 for index in (0, 1)):
            return 'Room measurements changed after calibration. Recalibrate the floor plane against the current measured dimensions.'
    points = floor_plane.get('corners')
    if not isinstance(points, dict):
        return 'Floor-plane calibration needs four room-corner image points.'
    names = ('south_west', 'south_east', 'north_east', 'north_west')
    try:
        polygon = np.asarray([[float(points[name][0]), float(points[name][1])] for name in names], dtype=float)
    except (KeyError, TypeError, ValueError, IndexError):
        return 'The floor-plane estimate needs four visually reviewed room-corner points.'
    width, height = image_size
    if not np.isfinite(polygon).all() or np.any(polygon[:, 0] < 0) or np.any(polygon[:, 0] >= width) or np.any(polygon[:, 1] < 0) or np.any(polygon[:, 1] >= height):
        return 'Floor-plane points must fall inside the current room photograph.'
    cross = []
    for index in range(4):
        a, b, c = polygon[index], polygon[(index + 1) % 4], polygon[(index + 2) % 4]
        ab, bc = b - a, c - b
        cross.append(float(ab[0] * bc[1] - ab[1] * bc[0]))
    diagonal = polygon[1] - polygon[0]
    other_diagonal = polygon[3] - polygon[0]
    area_proxy = float(diagonal[0] * other_diagonal[1] - diagonal[1] * other_diagonal[0])
    if not (all(value > 1e-4 for value in cross) or all(value < -1e-4 for value in cross)) or abs(area_proxy) < 100:
        return 'Floor-plane points must form a non-crossing convex quadrilateral in SW, SE, NE, NW order.'
    if floor_plane.get('homography_room_to_image') is not None:
        try:
            h = np.asarray(floor_plane['homography_room_to_image'], dtype=float)
            if h.shape != (3, 3) or not np.isfinite(h).all() or abs(float(np.linalg.det(h))) < 1e-12 or np.linalg.cond(h) > 1e12:
                return 'The saved perspective transform is not numerically stable; recalibrate this photograph.'
            if room_dimensions:
                length, room_width = map(float, room_dimensions)
                source_points = np.asarray([[0, 0, 1], [length, 0, 1], [length, room_width, 1], [0, room_width, 1]], dtype=float)
                projected = (h @ source_points.T).T
                if np.any(np.abs(projected[:, 2]) < 1e-9):
                    return 'The saved perspective transform maps a room corner to infinity.'
                projected = projected[:, :2] / projected[:, 2:3]
                if np.max(np.linalg.norm(projected - polygon, axis=1)) > 1.0:
                    return 'The saved perspective transform does not reproduce its calibrated corners.'
        except (TypeError, ValueError, np.linalg.LinAlgError):
            return 'The saved perspective transform could not be validated.'
    return None


def _room_to_image(floor_plane, room_length, room_width):
    points = floor_plane['corners']
    source = np.asarray([
        [0., 0.], [room_length, 0.], [room_length, room_width], [0., room_width],
    ])
    target = np.asarray([points[name] for name in ('south_west', 'south_east', 'north_east', 'north_west')], dtype=float)
    equations, values = [], []
    for (x, y), (u, v) in zip(source, target):
        equations.extend(([x, y, 1, 0, 0, 0, -u*x, -u*y], [0, 0, 0, x, y, 1, -v*x, -v*y]))
        values.extend((u, v))
    h = np.append(np.linalg.solve(np.asarray(equations), np.asarray(values)), 1.).reshape(3, 3)

    def project(x, y):
        result = h @ np.asarray([float(x), float(y), 1.])
        if abs(result[2]) < 1e-9:
            raise ValueError('Floor-plane calibration produced an invalid perspective projection.')
        return result[:2] / result[2]
    return project


def place_assets(image, placements, room_length=None, room_width=None, floor_plane=None, source_path=None):
    """Place transparent assets using a user-calibrated floor homography.

    Deliberately refuses the old guessed image-plane mapping. A floor-plan to
    photo transform cannot be inferred from relative depth alone.
    """
    image = image.convert('RGBA')
    w, h = image.size
    calibration_error = validate_floor_plane(floor_plane, (w, h), source_path, (room_length, room_width) if room_length and room_width else None)
    if calibration_error:
        raise ValueError(calibration_error)
    missing = [p.get('name', p.get('id', 'Furniture')) for p in placements if not valid_transparent_cutout(p.get('cutout_path'))]
    if missing:
        raise ValueError('A visual cannot be created until these selected furniture photos have verified transparent foreground cutouts: ' + ', '.join(missing) + '.')
    if not placements:
        raise ValueError('Select a non-empty, geometry-validated furniture layout before creating a visual.')
    length, width = float(room_length or 0), float(room_width or 0)
    if length <= 0 or width <= 0:
        raise ValueError('Measured room length and width are required to scale the selected furniture.')
    project = _room_to_image(floor_plane, length, width)
    prepared = []
    for placement in placements:
        with Image.open(placement['cutout_path']) as source:
            asset = source.convert('RGBA')
        alpha = asset.getchannel('A')
        bounds = alpha.point(lambda value: 255 if value > 24 else 0).getbbox()
        if not bounds:
            raise ValueError(f"The foreground for {placement.get('name', 'furniture')} is empty.")
        pad = max(2, int(min(asset.size) * .008))
        bounds = (max(0, bounds[0] - pad), max(0, bounds[1] - pad), min(asset.width, bounds[2] + pad), min(asset.height, bounds[3] + pad))
        asset = asset.crop(bounds)
        x, y = float(placement['x']), float(placement['y'])
        center = project(x, y)
        # Project the actual measured footprint through the same homography used
        # by the floor plan. Uniformly fitting a 2D cutout to the smaller of its
        # width/height limits made long, low items (especially coffee tables)
        # appear dramatically undersized. Derive the image-space footprint from
        # the placement's measured width/depth, then size the upright cutout to
        # that footprint and the measured object height.
        item_width = float(placement.get('width', .5))
        item_depth = float(placement.get('depth', .5))
        item_height = float(placement.get('height', .8))
        rotation = math.radians(float(placement.get('rotation', 0)))
        footprint = []
        for lx, ly in ((-item_width/2, -item_depth/2), (item_width/2, -item_depth/2),
                       (item_width/2, item_depth/2), (-item_width/2, item_depth/2)):
            wx = x + lx * math.cos(rotation) - ly * math.sin(rotation)
            wy = y + lx * math.sin(rotation) + ly * math.cos(rotation)
            footprint.append(project(wx, wy))
        footprint = np.asarray(footprint)
        floor_left, floor_top = footprint.min(axis=0)
        floor_right, floor_bottom = footprint.max(axis=0)
        floor_span = max(1., float(floor_right - floor_left))
        # Relative depth is not metric height. This local floor scale is an
        # explicitly approximate image-plane height model for reference comps.
        dx = min(.1, length - x) if x < length else min(.1, x)
        dy = min(.1, width - y) if y < width else min(.1, y)
        px_per_x = np.linalg.norm(project(x + dx if x < length else x - dx, y) - center) / max(dx, 1e-6)
        px_per_y = np.linalg.norm(project(x, y + dy if y < width else y - dy) - center) / max(dy, 1e-6)
        vertical_span = max(1., math.sqrt(px_per_x * px_per_y) * item_height)
        size = (max(1, round(floor_span)), max(1, round(vertical_span)))
        asset = asset.resize(size, Image.Resampling.LANCZOS)
        left = round((floor_left + floor_right - asset.width) / 2)
        # Align the bottom of the asset to the most camera-near projected edge
        # of its measured footprint, preserving contact with the floor plane.
        top = round(floor_bottom - asset.height)
        if left < 0 or top < 0 or left + asset.width > w or top + asset.height > h:
            raise ValueError(f"The projected {placement.get('name', 'furniture')} cutout falls outside the calibrated photo. Recheck the floor corners or move the furniture farther inside the room.")
        prepared.append((center[1], left, top, asset))

    overlay = Image.new('RGBA', image.size, (0, 0, 0, 0))
    # Paint far objects first using their calibrated image-space floor contacts.
    for baseline, left, top, asset in sorted(prepared, key=lambda row: row[0]):
        shadow_alpha = asset.getchannel('A').point(lambda value: int(value * .16))
        shadow = Image.new('RGBA', asset.size, (34, 30, 25, 0))
        shadow.putalpha(shadow_alpha)
        soft = shadow.filter(ImageFilter.GaussianBlur(max(2, round(w * .003))))
        overlay.alpha_composite(soft, (left + round(w * .004), top + round(h * .006)))
        overlay.alpha_composite(asset, (left, top))
    return Image.alpha_composite(image, overlay).convert('RGB')


def composite(room_path, placements, project_id, seed=1, exposure=1.0, room_length=None, room_width=None, floor_plane=None):
    """Save a calibrated 2D planning composite, never label it photorealistic."""
    with Image.open(room_path) as source:
        image = place_assets(source, placements, room_length, room_width, floor_plane, room_path)
    image = ImageEnhance.Brightness(image).enhance(max(.8, min(1.2, float(exposure))))
    dest = ROOT / 'assets/generated' / project_id
    dest.mkdir(parents=True, exist_ok=True)
    output = dest / f'reference-composite-{seed}-{uuid.uuid4().hex[:8]}.jpg'
    image.save(output, quality=95, subsampling=0)
    return str(output)
