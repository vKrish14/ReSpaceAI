"""Run and record a real local room-photo design generation against a saved project."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from application.backend.image_generator import transform_room_photo
from application.database import store


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--project', help='Existing project UUID; defaults to the first saved project.')
    parser.add_argument('--image', help='Use this local room photograph instead of the project primary photo.')
    parser.add_argument('--seed', type=int, default=73)
    parser.add_argument('--variants', type=int, choices=(1, 2), default=1)
    parser.add_argument('--steps', type=int, choices=(16, 20, 24), default=20)
    args = parser.parse_args()

    store.init_db()
    projects = store.projects()
    project_id = args.project or (projects[0]['id'] if projects else None)
    if not project_id:
        parser.error('No saved project exists. Create a room project and add a photo first.')
    project = store.get_project(project_id)
    if not project:
        parser.error(f'Unknown project: {project_id}')
    image_path = args.image or project.get('image_path')
    if not image_path or not Path(image_path).is_file():
        parser.error('The selected project has no readable primary room photograph.')

    try:
        palette = json.loads(project.get('palette_json') or '[]')
    except (TypeError, ValueError):
        palette = []
    outputs = transform_room_photo(
        image_path, project_id,
        style=project.get('style') or 'Scandinavian', palette=palette,
        room_type=project.get('room_type') or 'Living room',
        instruction=project.get('instruction') or 'Warm Scandinavian room with light natural oak flooring, cream walls, a comfortable beige sofa, a wooden coffee table, warm ambient lighting and minimal decoration. Preserve the existing windows and room structure.',
        objective=project.get('objective') or '', furniture=project.get('furniture') or [],
        seed=args.seed, variants=args.variants, steps=args.steps,
    )
    print(json.dumps({'project_id': project_id, 'source': str(Path(image_path).resolve()), 'outputs': outputs}, indent=2))


if __name__ == '__main__':
    main()
