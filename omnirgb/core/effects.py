"""
OmniRGB - Software Effects Engine & Group Compositor

Why this module exists
----------------------
The keyboards' firmware runs ONE global effect for the whole board. A key group
("WASD" with its own breathing effect while the rest of the board runs a wave)
cannot be expressed with the native mode packet: sending the group's effect
simply replaces the effect of the whole keyboard.

The way every serious RGB tool solves this (OpenRGB, SignalRGB, ...) is to
render the effects on the PC, key by key, and push the resulting colors to the
keyboard's per-key ("custom") mode. This module does exactly that:

* `render_effect()` computes the colors of one effect for a set of keys at time t.
* `render_frame()` composes the final frame with the priority rule:

      per-key override (key_colors)  >  custom group  >  base group (whole board)

  Each custom group renders its OWN effect, color, speed and brightness, fully
  independent from the base effect.

Everything here is pure Python with no Qt or hardware dependency, so it can be
unit-tested and reused by the GUI preview, the CLI and the hardware streamer.
"""

import math
import zlib
from dataclasses import dataclass, field
from typing import Dict, Iterable, List, Optional, TYPE_CHECKING

from omnirgb.core.enums import ColorMode, KeyboardZone, LightingMode, RGBColor

if TYPE_CHECKING:  # pragma: no cover
    from omnirgb.core.device import KeyboardDevice
    from omnirgb.core.enums import KeyGroup
    from omnirgb.core.layout import KeyDef

BLACK = RGBColor(0, 0, 0)


# ==============================================================================
# Geometry
# ==============================================================================
@dataclass(frozen=True)
class KeyGeom:
    """Physical position of a key, normalized to 0..1 on both axes."""
    id: str
    x: float          # 0.0 = left edge, 1.0 = right edge (key center)
    y: float          # 0.0 = top row, 1.0 = bottom row (key center)
    row: int
    col: int          # Column index inside its row (spacers excluded)
    zone: KeyboardZone = KeyboardZone.ALPHANUMERIC


_GEOM_CACHE: Dict[int, List[KeyGeom]] = {}


def layout_geometry(layout: List[List["KeyDef"]]) -> List[KeyGeom]:
    """Compute (and cache) normalized key centers for a layout definition."""
    cache_key = id(layout)
    if cache_key in _GEOM_CACHE:
        return _GEOM_CACHE[cache_key]

    raw = []
    max_w = 0.0
    n_rows = max(1, len(layout))
    for r, row in enumerate(layout):
        cursor = 0.0
        col = 0
        for kd in row:
            if not kd.is_spacer:
                raw.append((kd, cursor + kd.width / 2.0, r, col))
                col += 1
            cursor += kd.width
        max_w = max(max_w, cursor)

    max_w = max(max_w, 1.0)
    geoms = [
        KeyGeom(
            id=kd.id,
            x=cx / max_w,
            y=(r + 0.5) / n_rows,
            row=r,
            col=col,
            zone=kd.zone,
        )
        for kd, cx, r, col in raw
    ]
    _GEOM_CACHE[cache_key] = geoms
    return geoms


# ==============================================================================
# Color helpers
# ==============================================================================
def _clamp8(v: float) -> int:
    return 0 if v <= 0 else (255 if v >= 255 else int(v))


def hsv(h: float, s: float = 1.0, v: float = 1.0) -> RGBColor:
    """HSV (h wraps around 0..1) -> RGBColor."""
    h = h % 1.0
    i = int(h * 6.0)
    f = h * 6.0 - i
    p = v * (1.0 - s)
    q = v * (1.0 - s * f)
    t = v * (1.0 - s * (1.0 - f))
    r, g, b = [(v, t, p), (q, v, p), (p, v, t), (p, q, v), (t, p, v), (v, p, q)][i % 6]
    return RGBColor(_clamp8(r * 255), _clamp8(g * 255), _clamp8(b * 255))


def scale(c: RGBColor, f: float) -> RGBColor:
    f = max(0.0, f)
    return RGBColor(_clamp8(c.r * f), _clamp8(c.g * f), _clamp8(c.b * f))


def mix(a: RGBColor, b: RGBColor, t: float) -> RGBColor:
    t = max(0.0, min(1.0, t))
    return RGBColor(
        _clamp8(a.r + (b.r - a.r) * t),
        _clamp8(a.g + (b.g - a.g) * t),
        _clamp8(a.b + (b.b - a.b) * t),
    )


def _rand01(*parts) -> float:
    """Deterministic pseudo-random number in [0, 1) from any hashable parts."""
    s = "|".join(str(p) for p in parts).encode()
    return (zlib.crc32(s) & 0xFFFFFFFF) / 4294967296.0


def _frac(v: float) -> float:
    return v - math.floor(v)


# ==============================================================================
# Effect parameters
# ==============================================================================
@dataclass
class EffectParams:
    effect: LightingMode = LightingMode.STATIC
    color: RGBColor = field(default_factory=lambda: RGBColor(0, 255, 200))
    secondary: RGBColor = field(default_factory=lambda: RGBColor(255, 0, 85))
    color_mode: ColorMode = ColorMode.SINGLE
    speed: int = 50           # 0..100
    brightness: int = 100     # 0..100

    @classmethod
    def from_group(cls, grp: "KeyGroup") -> "EffectParams":
        return cls(
            effect=grp.effect,
            color=grp.color,
            secondary=grp.secondary_color,
            color_mode=grp.color_mode,
            speed=grp.speed,
            brightness=grp.brightness,
        )

    @property
    def rate(self) -> float:
        """Animation rate in cycles/second derived from the 0..100 speed slider."""
        return 0.08 + 1.6 * (max(0, min(100, self.speed)) / 100.0)


# Effects that only make sense with a live key-press feed. Without an input
# hook they are rendered as their base color (static) in software.
REACTIVE_EFFECTS = {LightingMode.REACTIVE_RIPPLE, LightingMode.REACTIVE_LINE}

# Effects that are not animated: a single snapshot represents them exactly.
STATIC_EFFECTS = {
    LightingMode.STATIC, LightingMode.OFF, LightingMode.SECTORS,
    LightingMode.CUSTOM_MATRIX,
} | REACTIVE_EFFECTS


# When a keyboard cannot animate, these are shown as the color they animate.
# (Their output at an arbitrary instant may be black or a meaningless fragment.)
SNAPSHOT_AS_COLOR = {
    LightingMode.BREATHING, LightingMode.ACCUMULATE, LightingMode.VISOR,
    LightingMode.TRIAL_LIGHT, LightingMode.BOTH_WAYS, LightingMode.SURMOUNT,
    LightingMode.METEOR, LightingMode.DIGITAL_RAIN, LightingMode.STARLIGHT,
    LightingMode.FLOWERS, LightingMode.CLOUDS, LightingMode.SOUND_REACTIVE,
}


def is_animated(params: EffectParams) -> bool:
    """True if the effect output changes over time."""
    if params.effect == LightingMode.OFF:
        return False
    if params.effect in STATIC_EFFECTS:
        # Static effects still animate if the color mode cycles / re-rolls.
        return params.color_mode in (ColorMode.COLOR_CYCLE, ColorMode.RANDOM_COLORS)
    return True


def _key_base_color(p: EffectParams, k: KeyGeom, t: float) -> RGBColor:
    """Color of a key BEFORE the effect modulation, according to the color mode."""
    cm = p.color_mode
    if cm == ColorMode.MULTICOLOR_SIMULTANEOUS:
        return hsv(k.x * 0.85)
    if cm == ColorMode.COLOR_CYCLE:
        return hsv(t * p.rate * 0.12)
    if cm == ColorMode.RANDOM_COLORS:
        slot = int(t * p.rate * 0.35)
        return hsv(_rand01(k.id, slot))
    if cm == ColorMode.DUAL_PALETTE:
        return mix(p.color, p.secondary, k.x)
    return p.color


def render_effect(
    params: EffectParams,
    keys: Iterable[KeyGeom],
    t: float,
    audio_level: float = 0.0,
    zone_colors: Optional[Dict[KeyboardZone, RGBColor]] = None,
    snapshot: bool = False,
) -> Dict[str, RGBColor]:
    """
    Render one effect for the given keys at time t (seconds).
    `snapshot`: one still frame for keyboards that cannot animate per key.
    """
    p = params
    eff = LightingMode.STATIC if snapshot and params.effect in SNAPSHOT_AS_COLOR else params.effect
    rate = p.rate
    keys = list(keys)
    out: Dict[str, RGBColor] = {}

    if eff == LightingMode.OFF or p.brightness <= 0:
        return {k.id: BLACK for k in keys}

    for k in keys:
        base = _key_base_color(p, k, t)
        c = base

        if eff in (LightingMode.STATIC, LightingMode.CUSTOM_MATRIX) or eff in REACTIVE_EFFECTS:
            c = base

        elif eff == LightingMode.SECTORS:
            c = (zone_colors or {}).get(k.zone, base)

        elif eff == LightingMode.BREATHING:
            c = scale(base, 0.5 - 0.5 * math.cos(2 * math.pi * rate * 0.5 * t))

        elif eff == LightingMode.ACCUMULATE:
            fill = _frac(t * rate * 0.25)
            c = base if k.x <= fill else scale(base, 0.08)

        elif eff == LightingMode.SPECTRUM_CYCLE:
            # Whole group cycles through the spectrum in sync
            c = hsv(t * rate * 0.15)

        elif eff in (LightingMode.COLOR_WAVE, LightingMode.WINDING_PATHS, LightingMode.FAST_FURIOUS):
            speed_mul = 2.2 if eff == LightingMode.FAST_FURIOUS else 1.0
            phase = k.x - t * rate * 0.45 * speed_mul
            if eff == LightingMode.WINDING_PATHS:
                phase += 0.25 * math.sin(2 * math.pi * (k.y + t * rate * 0.1))
            if p.color_mode == ColorMode.SINGLE:
                c = scale(base, 0.15 + 0.85 * (0.5 + 0.5 * math.sin(2 * math.pi * phase)))
            else:
                c = hsv(phase)

        elif eff in (LightingMode.RAINBOW_CIRCLE, LightingMode.HURRICANE):
            dx, dy = k.x - 0.5, (k.y - 0.5) * 0.45
            dist = math.hypot(dx, dy)
            phase = dist * 1.6 - t * rate * 0.35
            if eff == LightingMode.HURRICANE:
                phase += math.atan2(dy, dx) / (2 * math.pi)
            if p.color_mode == ColorMode.SINGLE and eff == LightingMode.HURRICANE:
                c = scale(base, 0.15 + 0.85 * (0.5 + 0.5 * math.sin(2 * math.pi * phase)))
            else:
                c = hsv(phase)

        elif eff in (LightingMode.VISOR, LightingMode.TRIAL_LIGHT):
            pos = 0.5 + 0.5 * math.sin(2 * math.pi * rate * 0.3 * t)
            width = 0.14 if eff == LightingMode.VISOR else 0.07
            c = scale(base, max(0.04, 1.0 - abs(k.x - pos) / width))

        elif eff == LightingMode.BOTH_WAYS:
            pos = _frac(t * rate * 0.3) * 0.5
            d = min(abs(k.x - pos), abs(k.x - (1.0 - pos)))
            c = scale(base, max(0.04, 1.0 - d / 0.1))

        elif eff == LightingMode.SURMOUNT:
            dist = math.hypot(k.x - 0.5, (k.y - 0.5) * 0.45)
            ring = _frac(dist * 2.5 - t * rate * 0.4)
            c = scale(base, max(0.05, 1.0 - ring / 0.35) if ring < 0.35 else 0.05)

        elif eff == LightingMode.METEOR:
            head = _frac(t * rate * 0.35 + _rand01("row", k.row) * 0.6) * 1.4 - 0.2
            d = head - k.x
            c = scale(base, (1.0 - d / 0.3) if 0.0 <= d < 0.3 else 0.03)

        elif eff == LightingMode.DIGITAL_RAIN:
            col_key = round(k.x * 40)
            seed = _rand01("rain", col_key)
            head = _frac(t * rate * 0.4 * (0.6 + 0.8 * seed) + seed) * 1.7 - 0.35
            d = head - k.y
            if 0.0 <= d < 0.12:
                c = mix(base, RGBColor(255, 255, 255), 0.55)   # bright drop head
            elif 0.0 <= d < 0.6:
                c = scale(base, 1.0 - d / 0.6)
            else:
                c = scale(base, 0.02)

        elif eff in (LightingMode.STARLIGHT, LightingMode.FLOWERS):
            seed = _rand01("star", k.id)
            wave = math.sin(2 * math.pi * (t * rate * 0.35 * (0.5 + seed) + seed))
            twinkle = max(0.0, wave) ** 3
            if eff == LightingMode.FLOWERS:
                base = hsv(seed) if p.color_mode != ColorMode.SINGLE else base
                c = scale(base, 0.15 + 0.85 * twinkle)
            else:
                c = scale(base, 0.03 + 0.97 * twinkle)

        elif eff == LightingMode.CLOUDS:
            v = 0.5 + 0.25 * math.sin(2 * math.pi * (k.x * 1.3 - t * rate * 0.12)) \
                + 0.25 * math.sin(2 * math.pi * (k.y * 0.9 + k.x * 0.4 + t * rate * 0.07))
            c = scale(base, 0.15 + 0.85 * v)

        elif eff == LightingMode.SOUND_REACTIVE:
            lvl = max(0.0, min(1.0, float(audio_level)))
            height = 1.0 - k.y                     # 0 = bottom row, 1 = top row
            if lvl > 0.0 and height <= lvl + 1e-9:
                if p.color_mode == ColorMode.SINGLE:
                    c = scale(base, 0.35 + 0.65 * lvl)
                else:
                    c = hsv(0.33 - 0.33 * height)  # green (bottom) -> red (top)
            else:
                c = BLACK

        out[k.id] = scale(c, p.brightness / 100.0) if p.brightness < 100 else c

    return out


# ==============================================================================
# Group compositor
# ==============================================================================
def render_frame(
    device: "KeyboardDevice",
    keys: Iterable[KeyGeom],
    t: float,
    audio_level: Optional[float] = None,
    snapshot: bool = False,
) -> Dict[str, RGBColor]:
    """
    Compose the final color of every key with the priority rule:
        per-key override  >  custom group  >  base group.

    Each custom group is rendered with its own effect/color/speed/brightness.
    Spatial effects use the key's real position on the board, so a wave inside
    the WASD group is coherent with the rest of the keyboard geometry.
    """
    keys = list(keys)
    level = device.audio_level if audio_level is None else audio_level
    zones = getattr(device, "zone_colors", None)

    owner: Dict[str, "KeyGroup"] = {}
    for grp in device.groups.values():
        if grp.is_base:
            continue
        for kid in grp.keys:
            owner.setdefault(kid, grp)

    base_keys: List[KeyGeom] = []
    group_keys: Dict[str, List[KeyGeom]] = {}
    for k in keys:
        grp = owner.get(k.id)
        if grp is None:
            base_keys.append(k)
        else:
            group_keys.setdefault(grp.id, []).append(k)

    frame = render_effect(
        EffectParams.from_group(device.get_base_group()), base_keys, t, level, zones, snapshot
    )
    for gid, gkeys in group_keys.items():
        frame.update(render_effect(
            EffectParams.from_group(device.groups[gid]), gkeys, t, level, zones, snapshot
        ))

    # Explicit per-key overrides always win
    for kid, col in device.key_colors.items():
        if kid in frame:
            frame[kid] = col
    return frame


def frame_is_animated(device: "KeyboardDevice") -> bool:
    """True if any visible layer of the device changes over time."""
    if is_animated(EffectParams.from_group(device.get_base_group())):
        return True
    return any(
        is_animated(EffectParams.from_group(g))
        for g in device.groups.values() if not g.is_base and g.keys
    )


def uses_audio(device: "KeyboardDevice") -> bool:
    return any(
        g.effect == LightingMode.SOUND_REACTIVE
        for g in device.groups.values() if g.is_base or g.keys
    )
