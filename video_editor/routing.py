"""Select editing workflows from explicit intent and verified source signals."""

import re

from .plan import THEME

BACKGROUND = re.compile(r'\b(?:remove|replace|change|swap)\b.{0,28}\bbackground\b|\b(?:white office|studio background)\b', re.I)
TECH = re.compile(r'\b(?:tech|phone heating|phone-heating|thermal throttling|processor|microchip)\b', re.I)
OPT_OUT = re.compile(r'\b(?:keep|preserve)\b.{0,20}\bbackground\b|\b(?:no|without)\s+(?:a\s+)?(?:background replacement|studio background)\b', re.I)


def choose_finish(brief, raw, avatar, theme, studio, image_requested):
    """Infer studio only for a presenter-led tech clip with an explicit visual request."""
    presenter = avatar or (raw[0] if len(raw) == 1 else None)
    requested = (bool(BACKGROUND.search(brief)) and not OPT_OUT.search(brief)) or image_requested
    if not studio and requested and presenter and presenter['video'] and presenter['audio']:
        words = ' '.join(w['text'] for w in presenter['analysis']['words'][:300])
        if theme == THEME or (theme is None and TECH.search(brief + ' ' + words)):
            return THEME, True
    return theme, studio


def selected(plan, available_ids=None):
    preflight = plan.get('preflight', {})
    if preflight.get('status') == 'ready':
        routes = [item['skill_id'] for item in preflight['skill_selections']]
        available = set(available_ids or routes)
        routes.extend(skill_id for skill_id in ('plan-editorial-cut', 'verify-media-delivery')
                      if skill_id in available)
        return list(dict.fromkeys(routes))
    routes = ['plan-editorial-cut']
    if plan['captions'] or any(e['track'] == 'V2' for e in plan['timeline']):
        routes.append('design-video-graphics')
    if plan.get('finish') == 'studio':
        routes += ['finish-picture-and-color', 'design-video-sound', 'manage-creative-assets']
    routes.append('verify-media-delivery')
    return routes
