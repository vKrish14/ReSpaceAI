"""Vision-only Transformers imports, isolated from unrelated optional audio packages."""
from __future__ import annotations

import importlib
import logging

log = logging.getLogger('respace.models')


def import_vision_components():
    """Import the vision model classes even if an installed optional audio extra is broken.

    Recent Transformers releases import shared processing utilities for vision models.
    Those utilities inspect optional audio packages too. If librosa is present but cannot
    import (for example, because its optional lazy_loader dependency is missing), that
    unrelated audio failure can prevent image processors from loading. ReSpaceAI performs
    no audio inference, so mark that broken optional backend unavailable for this process.
    """
    import transformers
    import transformers.utils as transformer_utils
    import transformers.utils.import_utils as import_utils

    if transformer_utils.is_librosa_available():
        try:
            importlib.import_module('librosa')
        except Exception as exc:
            transformer_utils.is_librosa_available = lambda: False
            import_utils.is_librosa_available = lambda: False
            log.warning('Disabled broken optional librosa backend for vision inference: %s', exc)

    from transformers import (
        AutoImageProcessor,
        AutoModelForDepthEstimation,
        SegformerForSemanticSegmentation,
        SegformerImageProcessor,
    )
    return transformers, AutoImageProcessor, AutoModelForDepthEstimation, SegformerImageProcessor, SegformerForSemanticSegmentation


def image_processor_backend_kwargs(transformers_module):
    """Keep checkpoint processor configuration authoritative across Transformers versions.

    Transformers 5 image processors expose a read-only ``backend`` property for some
    implementations (including SegFormer). Passing ``backend='pil'`` through
    ``from_pretrained`` attempts to assign that property and fails during construction.
    The selected processor chooses its supported backend by default; callers should not
    override it based only on the Transformers major version.
    """
    return {}
