"""Reorder the same six source ships only for a positively read BB-only slot."""
from copy import deepcopy
from pathlib import Path

import cv2
import numpy as np

from module.exception import RequestHumanTakeover


ASSET_ROOT = Path(__file__).resolve().parents[2] / 'assets/cn/event_fleet'
CARD_X = (62, 248, 435)


def _matches(image, area, filename):
    if image is None or image.shape != (720, 1280, 3):
        return False
    template = cv2.imread(str(ASSET_ROOT / filename), cv2.IMREAD_GRAYSCALE)
    if template is None or float(template.std()) < 8:
        raise RequestHumanTakeover('Event C ship-type template unavailable')
    x1, y1, x2, y2 = area
    tile = cv2.cvtColor(image[y1:y2, x1:x2], cv2.COLOR_RGB2GRAY)
    if min(tile.shape) == 0 or tile.shape[0] < template.shape[0] or tile.shape[1] < template.shape[1] \
            or float(tile.std()) < 8:
        return False
    return float(cv2.matchTemplate(tile, template, cv2.TM_CCOEFF_NORMED).max()) >= .90


def source_battleship_indices(image):
    """Read the native type badge, without inferring identities from portraits."""
    return tuple(i for i, x in enumerate(CARD_X)
                 if _matches(image, (x + 2, 154, x + 39, 180), 'SOURCE_BATTLESHIP_BADGE.png'))


def verified_source_battleships(reader, cards):
    observations = []
    for _ in range(4):
        reader.device.screenshot()
        observed = reader._read_cards()
        if observed is None:
            continue
        if observed != cards:
            raise RequestHumanTakeover('Event source roster changed while reading ship types')
        observations.append(source_battleship_indices(reader.device.image))
        if len(observations) == 2:
            break
    if len(observations) != 2 or observations[0] != observations[1]:
        raise RequestHumanTakeover('Event source battleship badges are unstable')
    return observations[0]


def second_fleet_requires_battleship(main):
    observations = []
    for _ in range(2):
        main.device.screenshot()
        if not main._at_preparation():
            raise RequestHumanTakeover('Event C ship-type requirement left preparation')
        observations.append(_matches(main.device.image, (407, 355, 462, 383),
                                     'C_SECOND_FLEET_BATTLESHIP.png'))
    if observations[0] != observations[1]:
        raise RequestHumanTakeover('Event C ship-type requirement is unstable')
    return observations[0]


def first_fleet_requires_heavy_cruiser(main):
    """Read the first fleet's slot-four CA requirement on two fresh C frames."""
    observations = []
    for _ in range(2):
        main.device.screenshot()
        image = main.device.image
        if image is None or image.shape != (720, 1280, 3) or not main._at_preparation():
            raise RequestHumanTakeover('Event C heavy-cruiser requirement left preparation')
        observations.append(_matches(image, (808, 243, 880, 271),
                                     'C_FIRST_FLEET_HEAVY_CRUISER.png'))
    if observations[0] != observations[1]:
        raise RequestHumanTakeover('Event C heavy-cruiser requirement is unstable')
    return observations[0]


def c_source_for_battleship_slot(source):
    """Preserve every ship/level/side; move one observed BB to the first main slot."""
    if len(source) != 6 or len({ship['name'] for ship in source}) != 6 \
            or [ship.get('side') for ship in source] != ['main'] * 3 + ['vanguard'] * 3:
        raise RequestHumanTakeover('Event C source roster has invalid sides or identities')
    candidates = [i for i, ship in enumerate(source[:3])
                  if ship.get('_event_ship_type') == 'battleship']
    if not candidates:
        raise RequestHumanTakeover('Event C requires an observed battleship in the normal source')
    selected = candidates[0]
    ordered = deepcopy(source)
    ordered.insert(0, ordered.pop(selected))
    return ordered
