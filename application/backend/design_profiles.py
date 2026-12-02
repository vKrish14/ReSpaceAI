"""Concrete, prompt-ready design profiles shared by visual generation."""
from __future__ import annotations

DESIGN_PROFILES = {
    'Minimalist': {
        'prompt_essentials': 'warm-white walls, pale oak floor, simple low furniture, soft warm light, sparse decor',
        'palette': 'warm white, soft greige, pale natural oak, restrained black accents',
        'walls': 'quiet warm-white walls with clean uninterrupted surfaces',
        'flooring': 'pale matte oak boards with subtle natural grain',
        'furniture': 'low-profile furniture with simple silhouettes, hidden storage and generous negative space',
        'lighting': 'soft indirect daylight with a few understated warm lamps',
        'decor': 'very sparse decor, one or two carefully placed objects, no clutter',
    },
    'Scandinavian': {
        'prompt_essentials': 'light oak, beige linen, warm light, simple decor',
        'palette': 'warm white, oatmeal, pale oak, muted sage and soft charcoal accents',
        'walls': 'soft warm-white walls with a calm matte finish',
        'flooring': 'light natural oak planks with a matte finish',
        'furniture': 'comfortable functional furniture in pale oak and textured natural fabrics',
        'lighting': 'bright natural daylight layered with warm ambient lamps',
        'decor': 'simple greenery, soft wool texture and a few restrained handmade details',
    },
    'Modern': {
        'prompt_essentials': 'warm-neutral walls, oak or walnut floor, sculptural furniture, charcoal accents, layered warm light',
        'palette': 'chalk white, warm stone, walnut and crisp charcoal',
        'walls': 'smooth warm-neutral walls with deliberate clean architectural lines',
        'flooring': 'medium natural oak or walnut with broad understated grain',
        'furniture': 'sculptural contemporary forms with balanced contrast and slim metal details',
        'lighting': 'clean layered lighting with a warm architectural glow',
        'decor': 'edited art and a few purposeful objects with no visual clutter',
    },
    'Contemporary': {
        'prompt_essentials': 'soft-cream walls, natural oak floor, rounded upholstered seating, warm layered light, curated decor',
        'palette': 'soft cream, sand, warm grey, medium oak and muted black details',
        'walls': 'soft cream walls with subtle tactile finish',
        'flooring': 'natural mid-tone oak with a refined matte surface',
        'furniture': 'comfortable, tailored furniture with rounded forms and mixed natural materials',
        'lighting': 'balanced daylight and warm layered ambient lighting',
        'decor': 'curated artwork, a textured rug and a few restrained accessories',
    },
    'Industrial': {
        'prompt_essentials': 'plaster walls, smoked-oak floor, dark-steel furniture, leather, reclaimed wood, warm pendants',
        'palette': 'warm concrete, charcoal, smoked oak, blackened steel and cognac leather',
        'walls': 'mineral plaster or restrained exposed-brick accents while retaining the room structure',
        'flooring': 'smoked oak or refined concrete with realistic texture',
        'furniture': 'substantial furniture combining dark steel, worn leather and reclaimed wood',
        'lighting': 'warm low-glare task and pendant lighting with a subtle industrial character',
        'decor': 'sparse graphic art and a few practical objects; avoid factory-set dressing',
    },
    'Luxury': {
        'prompt_essentials': 'ivory walls, premium oak floor, tailored seating, walnut, brass accents, warm layered lighting',
        'palette': 'warm ivory, soft taupe, deep walnut, brushed brass and muted stone',
        'walls': 'refined warm ivory walls with subtle panel or plaster detailing',
        'flooring': 'wide-plank premium oak with a rich satin-matte finish',
        'furniture': 'generous upholstered seating, elegant joinery and refined brass or stone details',
        'lighting': 'soft layered lighting with warm decorative fixtures and controlled highlights',
        'decor': 'carefully composed high-quality art, textiles and accessories without excess',
    },
    'Traditional': {
        'prompt_essentials': 'cream walls, warm oak floor, classic walnut furniture, rich upholstery, shaded warm lamps',
        'palette': 'warm cream, muted olive, aged walnut, antique brass and soft burgundy accents',
        'walls': 'warm cream walls with restrained classic moulding',
        'flooring': 'traditional warm oak boards with a low-sheen finish',
        'furniture': 'well-proportioned classic silhouettes, rich wood and tactile upholstery',
        'lighting': 'warm ambient light from classic shaded lamps and understated ceiling fixtures',
        'decor': 'balanced framed art, layered textiles and a few timeless objects',
    },
}

TRANSFORMATION_PROMPTS = {
    'Declutter': 'Remove loose clutter; retain main furniture.',
    'Reorganize': 'Reorganize seating around a clear focal point.',
    'Furniture Upgrade': 'Upgrade furniture and textiles to coordinated pieces.',
    'Complete Room Transformation': 'Redesign furniture and room finishes.',
}


def build_room_design_prompt(*, room_type: str, style: str, palette: list[str] | None = None,
                             instruction: str = '', objective: str = '', furniture: list[dict] | None = None,
                             variant: int = 0, tokenizer=None, max_tokens: int = 75) -> str:
    """Translate design choices into explicit constraints within the model's CLIP token window."""
    name = style if style in DESIGN_PROFILES else 'Contemporary'
    profile = DESIGN_PROFILES[name]
    chosen_palette = ', '.join(str(item).strip() for item in (palette or []) if str(item).strip()) or profile['palette']
    direction = instruction.strip()
    saved_mode = ''
    if direction.startswith('Transformation goal: '):
        first_line, _, remainder = direction.partition('\n')
        saved_mode = first_line.split(':', 1)[1].strip()
        direction = remainder.strip()
    mode = objective if objective in TRANSFORMATION_PROMPTS else saved_mode
    intent_line = TRANSFORMATION_PROMPTS.get(mode, '')
    core = f"Photorealistic {room_type.lower()} redesign from this photo. Keep viewpoint, shape, windows and doors."
    style_line = f"{name} style; palette: {chosen_palette}."
    material_line = profile['prompt_essentials']
    alternatives = [
        'Choose a more intimate seating arrangement and layered textiles.',
        'Choose a brighter arrangement with a distinct focal piece.',
    ]
    variant_line = alternatives[(variant - 1) % len(alternatives)] if variant else ''
    extras = ' '.join(part for part in (intent_line, variant_line) if part)

    if tokenizer is None:
        return ' '.join(part for part in (core, style_line, material_line, direction, extras) if part)

    def token_ids(text: str) -> list[int]:
        return tokenizer.encode(text, add_special_tokens=False)

    fixed = ' '.join(part for part in (core, style_line, material_line, extras) if part)
    room_budget = max(0, max_tokens - len(token_ids(fixed)) - 2)  # BOS/EOS
    direction_ids = token_ids(direction) if direction else []
    if direction_ids and room_budget:
        direction = tokenizer.decode(direction_ids[:room_budget], skip_special_tokens=True).strip()
    else:
        direction = ''
    prompt = ' '.join(part for part in (core, style_line, material_line, extras, direction) if part)
    # Keep the architectural and style constraints intact if an unusually long
    # palette consumes the budget; the tokenizer call below is a hard assertion.
    while len(tokenizer.encode(prompt, add_special_tokens=True)) > 77 and direction:
        direction_ids = token_ids(direction)
        direction = tokenizer.decode(direction_ids[:-1], skip_special_tokens=True).strip()
        prompt = ' '.join(part for part in (core, style_line, material_line, extras, direction) if part)
    if len(tokenizer.encode(prompt, add_special_tokens=True)) > 77:
        # Last-resort short form still retains user direction when possible.
        prompt = ' '.join(part for part in (f"Photorealistic {room_type.lower()} redesign; preserve windows and viewpoint.",
                                            f"{name}; {chosen_palette}.", material_line, direction) if part)
    while len(tokenizer.encode(prompt, add_special_tokens=True)) > 77 and direction:
        direction_ids = token_ids(direction)
        direction = tokenizer.decode(direction_ids[:-1], skip_special_tokens=True).strip()
        prompt = ' '.join(part for part in (f"Photorealistic {room_type.lower()} redesign; preserve windows and viewpoint.",
                                            f"{name}; {chosen_palette}.", material_line, direction) if part)
    return prompt
