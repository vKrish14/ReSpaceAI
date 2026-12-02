from __future__ import annotations

import base64
from io import BytesIO
from pathlib import Path

import streamlit as st
from PIL import Image


_EDITOR = st.components.v1.declare_component(
    'respace_floor_corner_editor',
    path=str(Path(__file__).resolve().parent / 'components' / 'floor_corner_editor'),
)


def edit_floor_corners(image_path: str | Path, *, default_points=None, photo_key: str):
    path = Path(image_path)
    with Image.open(path) as source:
        image = source.convert('RGB')
        image.thumbnail((1440, 1440), Image.Resampling.LANCZOS)
        buffer = BytesIO()
        image.save(buffer, format='JPEG', quality=88, optimize=True)
    encoded = base64.b64encode(buffer.getvalue()).decode('ascii')
    return _EDITOR(
        image=f'data:image/jpeg;base64,{encoded}',
        default={'points': default_points or []},
        photoKey=photo_key,
        key='floor-corner-editor-' + photo_key,
        default_value={'points': default_points or []},
    ) or {'points': default_points or []}
