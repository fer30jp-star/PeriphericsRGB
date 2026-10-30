"""
OmniRGB - Keyboard Layout Definitions
Provides geometry and key mappings for Full (104-key with Numpad) and Compact (60% Redragon) keyboards.
"""

from dataclasses import dataclass
from typing import List, Dict, Optional
from omnirgb.core.enums import KeyboardZone

@dataclass
class KeyDef:
    id: str                 # Unique ID, e.g. "KEY_W", "KEY_NUM_0"
    label: str             # Visual label, e.g. "W", "0", "Esc"
    width: float = 1.0     # Width in U (1.0 = standard square key)
    zone: KeyboardZone = KeyboardZone.ALPHANUMERIC
    matrix_index: int = 0  # Index in the 104-key LED matrix
    is_spacer: bool = False # Empty space separator

# ==============================================================================
# FULL 104-KEY LAYOUT (Con Teclado Numérico y Clúster de Navegación)
# ==============================================================================
FULL_104_LAYOUT: List[List[KeyDef]] = [
    # Row 0: Function row + Nav Top + Numpad indicator
    [
        KeyDef("KEY_ESC", "Esc", 1.0, KeyboardZone.FUNCTION_ROW, 0),
        KeyDef("SPACER_F0", "", 1.0, KeyboardZone.FUNCTION_ROW, 0, is_spacer=True),
        KeyDef("KEY_F1", "F1", 1.0, KeyboardZone.FUNCTION_ROW, 1),
        KeyDef("KEY_F2", "F2", 1.0, KeyboardZone.FUNCTION_ROW, 2),
        KeyDef("KEY_F3", "F3", 1.0, KeyboardZone.FUNCTION_ROW, 3),
        KeyDef("KEY_F4", "F4", 1.0, KeyboardZone.FUNCTION_ROW, 4),
        KeyDef("SPACER_F1", "", 0.5, KeyboardZone.FUNCTION_ROW, 0, is_spacer=True),
        KeyDef("KEY_F5", "F5", 1.0, KeyboardZone.FUNCTION_ROW, 5),
        KeyDef("KEY_F6", "F6", 1.0, KeyboardZone.FUNCTION_ROW, 6),
        KeyDef("KEY_F7", "F7", 1.0, KeyboardZone.FUNCTION_ROW, 7),
        KeyDef("KEY_F8", "F8", 1.0, KeyboardZone.FUNCTION_ROW, 8),
        KeyDef("SPACER_F2", "", 0.5, KeyboardZone.FUNCTION_ROW, 0, is_spacer=True),
        KeyDef("KEY_F9", "F9", 1.0, KeyboardZone.FUNCTION_ROW, 9),
        KeyDef("KEY_F10", "F10", 1.0, KeyboardZone.FUNCTION_ROW, 10),
        KeyDef("KEY_F11", "F11", 1.0, KeyboardZone.FUNCTION_ROW, 11),
        KeyDef("KEY_F12", "F12", 1.0, KeyboardZone.FUNCTION_ROW, 12),
        KeyDef("SPACER_F3", "", 0.5, KeyboardZone.FUNCTION_ROW, 0, is_spacer=True),
        KeyDef("KEY_PRTSC", "PrtSc", 1.0, KeyboardZone.FUNCTION_ROW, 13),
        KeyDef("KEY_SCRLK", "ScrLk", 1.0, KeyboardZone.FUNCTION_ROW, 14),
        KeyDef("KEY_PAUSE", "Pausa", 1.0, KeyboardZone.FUNCTION_ROW, 15),
    ],
    # Row 1: Numbers + Insert/Home/PgUp + NumLock / * -
    [
        KeyDef("KEY_GRAVE", "`", 1.0, KeyboardZone.ALPHANUMERIC, 16),
        KeyDef("KEY_1", "1", 1.0, KeyboardZone.ALPHANUMERIC, 17),
        KeyDef("KEY_2", "2", 1.0, KeyboardZone.ALPHANUMERIC, 18),
        KeyDef("KEY_3", "3", 1.0, KeyboardZone.ALPHANUMERIC, 19),
        KeyDef("KEY_4", "4", 1.0, KeyboardZone.ALPHANUMERIC, 20),
        KeyDef("KEY_5", "5", 1.0, KeyboardZone.ALPHANUMERIC, 21),
        KeyDef("KEY_6", "6", 1.0, KeyboardZone.ALPHANUMERIC, 22),
        KeyDef("KEY_7", "7", 1.0, KeyboardZone.ALPHANUMERIC, 23),
        KeyDef("KEY_8", "8", 1.0, KeyboardZone.ALPHANUMERIC, 24),
        KeyDef("KEY_9", "9", 1.0, KeyboardZone.ALPHANUMERIC, 25),
        KeyDef("KEY_0", "0", 1.0, KeyboardZone.ALPHANUMERIC, 26),
        KeyDef("KEY_MINUS", "-", 1.0, KeyboardZone.ALPHANUMERIC, 27),
        KeyDef("KEY_EQUAL", "=", 1.0, KeyboardZone.ALPHANUMERIC, 28),
        KeyDef("KEY_BACKSPACE", "Backspace", 2.0, KeyboardZone.MODIFIERS, 29),
        KeyDef("SPACER_N1", "", 0.25, KeyboardZone.ALPHANUMERIC, 0, is_spacer=True),
        KeyDef("KEY_INS", "Ins", 1.0, KeyboardZone.FUNCTION_ROW, 30),
        KeyDef("KEY_HOME", "Inicio", 1.0, KeyboardZone.FUNCTION_ROW, 31),
        KeyDef("KEY_PGUP", "RePág", 1.0, KeyboardZone.FUNCTION_ROW, 32),
        KeyDef("SPACER_N2", "", 0.25, KeyboardZone.ALPHANUMERIC, 0, is_spacer=True),
        KeyDef("KEY_NUM_LOCK", "Num", 1.0, KeyboardZone.NUMPAD, 33),
        KeyDef("KEY_NUM_SLASH", "/", 1.0, KeyboardZone.NUMPAD, 34),
        KeyDef("KEY_NUM_STAR", "*", 1.0, KeyboardZone.NUMPAD, 35),
        KeyDef("KEY_NUM_MINUS", "-", 1.0, KeyboardZone.NUMPAD, 36),
    ],
    # Row 2: QWERTY + Delete/End/PgDn + Numpad 7 8 9 +
    [
        KeyDef("KEY_TAB", "Tab", 1.5, KeyboardZone.MODIFIERS, 37),
        KeyDef("KEY_Q", "Q", 1.0, KeyboardZone.ALPHANUMERIC, 38),
        KeyDef("KEY_W", "W", 1.0, KeyboardZone.WASD, 39),
        KeyDef("KEY_E", "E", 1.0, KeyboardZone.ALPHANUMERIC, 40),
        KeyDef("KEY_R", "R", 1.0, KeyboardZone.ALPHANUMERIC, 41),
        KeyDef("KEY_T", "T", 1.0, KeyboardZone.ALPHANUMERIC, 42),
        KeyDef("KEY_Y", "Y", 1.0, KeyboardZone.ALPHANUMERIC, 43),
        KeyDef("KEY_U", "U", 1.0, KeyboardZone.ALPHANUMERIC, 44),
        KeyDef("KEY_I", "I", 1.0, KeyboardZone.ALPHANUMERIC, 45),
        KeyDef("KEY_O", "O", 1.0, KeyboardZone.ALPHANUMERIC, 46),
        KeyDef("KEY_P", "P", 1.0, KeyboardZone.ALPHANUMERIC, 47),
        KeyDef("KEY_LBRACKET", "[", 1.0, KeyboardZone.ALPHANUMERIC, 48),
        KeyDef("KEY_RBRACKET", "]", 1.0, KeyboardZone.ALPHANUMERIC, 49),
        KeyDef("KEY_BACKSLASH", "\\", 1.5, KeyboardZone.ALPHANUMERIC, 50),
        KeyDef("SPACER_N3", "", 0.25, KeyboardZone.ALPHANUMERIC, 0, is_spacer=True),
        KeyDef("KEY_DEL", "Supr", 1.0, KeyboardZone.FUNCTION_ROW, 51),
        KeyDef("KEY_END", "Fin", 1.0, KeyboardZone.FUNCTION_ROW, 52),
        KeyDef("KEY_PGDN", "AvPág", 1.0, KeyboardZone.FUNCTION_ROW, 53),
        KeyDef("SPACER_N4", "", 0.25, KeyboardZone.ALPHANUMERIC, 0, is_spacer=True),
        KeyDef("KEY_NUM_7", "7", 1.0, KeyboardZone.NUMPAD, 54),
        KeyDef("KEY_NUM_8", "8", 1.0, KeyboardZone.NUMPAD, 55),
        KeyDef("KEY_NUM_9", "9", 1.0, KeyboardZone.NUMPAD, 56),
        KeyDef("KEY_NUM_PLUS", "+", 1.0, KeyboardZone.NUMPAD, 57),
    ],
    # Row 3: ASDF + Numpad 4 5 6
    [
        KeyDef("KEY_CAPS", "BloqMayús", 1.75, KeyboardZone.MODIFIERS, 58),
        KeyDef("KEY_A", "A", 1.0, KeyboardZone.WASD, 59),
        KeyDef("KEY_S", "S", 1.0, KeyboardZone.WASD, 60),
        KeyDef("KEY_D", "D", 1.0, KeyboardZone.WASD, 61),
        KeyDef("KEY_F", "F", 1.0, KeyboardZone.ALPHANUMERIC, 62),
        KeyDef("KEY_G", "G", 1.0, KeyboardZone.ALPHANUMERIC, 63),
        KeyDef("KEY_H", "H", 1.0, KeyboardZone.ALPHANUMERIC, 64),
        KeyDef("KEY_J", "J", 1.0, KeyboardZone.ALPHANUMERIC, 65),
        KeyDef("KEY_K", "K", 1.0, KeyboardZone.ALPHANUMERIC, 66),
        KeyDef("KEY_L", "L", 1.0, KeyboardZone.ALPHANUMERIC, 67),
        KeyDef("KEY_SEMICOLON", ";", 1.0, KeyboardZone.ALPHANUMERIC, 68),
        KeyDef("KEY_QUOTE", "'", 1.0, KeyboardZone.ALPHANUMERIC, 69),
        KeyDef("KEY_ENTER", "Enter", 2.25, KeyboardZone.MODIFIERS, 70),
        KeyDef("SPACER_N5", "", 3.5, KeyboardZone.ALPHANUMERIC, 0, is_spacer=True),
        KeyDef("KEY_NUM_4", "4", 1.0, KeyboardZone.NUMPAD, 71),
        KeyDef("KEY_NUM_5", "5", 1.0, KeyboardZone.NUMPAD, 72),
        KeyDef("KEY_NUM_6", "6", 1.0, KeyboardZone.NUMPAD, 73),
        KeyDef("SPACER_NUM_P", "", 1.0, KeyboardZone.NUMPAD, 0, is_spacer=True),
    ],
    # Row 4: ZXCV + Arrows Up + Numpad 1 2 3 Enter
    [
        KeyDef("KEY_LSHIFT", "Shift", 2.25, KeyboardZone.MODIFIERS, 74),
        KeyDef("KEY_Z", "Z", 1.0, KeyboardZone.ALPHANUMERIC, 75),
        KeyDef("KEY_X", "X", 1.0, KeyboardZone.ALPHANUMERIC, 76),
        KeyDef("KEY_C", "C", 1.0, KeyboardZone.ALPHANUMERIC, 77),
        KeyDef("KEY_V", "V", 1.0, KeyboardZone.ALPHANUMERIC, 78),
        KeyDef("KEY_B", "B", 1.0, KeyboardZone.ALPHANUMERIC, 79),
        KeyDef("KEY_N", "N", 1.0, KeyboardZone.ALPHANUMERIC, 80),
        KeyDef("KEY_M", "M", 1.0, KeyboardZone.ALPHANUMERIC, 81),
        KeyDef("KEY_COMMA", ",", 1.0, KeyboardZone.ALPHANUMERIC, 82),
        KeyDef("KEY_DOT", ".", 1.0, KeyboardZone.ALPHANUMERIC, 83),
        KeyDef("KEY_SLASH", "/", 1.0, KeyboardZone.ALPHANUMERIC, 84),
        KeyDef("KEY_RSHIFT", "Shift", 2.75, KeyboardZone.MODIFIERS, 85),
        KeyDef("SPACER_N6", "", 1.25, KeyboardZone.ALPHANUMERIC, 0, is_spacer=True),
        KeyDef("KEY_UP", "↑", 1.0, KeyboardZone.ARROWS, 86),
        KeyDef("SPACER_N7", "", 1.25, KeyboardZone.ALPHANUMERIC, 0, is_spacer=True),
        KeyDef("KEY_NUM_1", "1", 1.0, KeyboardZone.NUMPAD, 87),
        KeyDef("KEY_NUM_2", "2", 1.0, KeyboardZone.NUMPAD, 88),
        KeyDef("KEY_NUM_3", "3", 1.0, KeyboardZone.NUMPAD, 89),
        KeyDef("KEY_NUM_ENTER", "Intro", 1.0, KeyboardZone.NUMPAD, 90),
    ],
    # Row 5: Modifiers + Space + Arrows Left/Down/Right + Numpad 0 .
    [
        KeyDef("KEY_LCTRL", "Ctrl", 1.25, KeyboardZone.MODIFIERS, 91),
        KeyDef("KEY_LWIN", "Win", 1.25, KeyboardZone.MODIFIERS, 92),
        KeyDef("KEY_LALT", "Alt", 1.25, KeyboardZone.MODIFIERS, 93),
        KeyDef("KEY_SPACE", "Espacio", 6.25, KeyboardZone.SPACE_CLUSTER, 94),
        KeyDef("KEY_RALT", "Alt Gr", 1.25, KeyboardZone.MODIFIERS, 95),
        KeyDef("KEY_RWIN", "Win", 1.25, KeyboardZone.MODIFIERS, 96),
        KeyDef("KEY_MENU", "Menu", 1.25, KeyboardZone.MODIFIERS, 97),
        KeyDef("KEY_RCTRL", "Ctrl", 1.25, KeyboardZone.MODIFIERS, 98),
        KeyDef("SPACER_N8", "", 0.25, KeyboardZone.ALPHANUMERIC, 0, is_spacer=True),
        KeyDef("KEY_LEFT", "←", 1.0, KeyboardZone.ARROWS, 99),
        KeyDef("KEY_DOWN", "↓", 1.0, KeyboardZone.ARROWS, 100),
        KeyDef("KEY_RIGHT", "→", 1.0, KeyboardZone.ARROWS, 101),
        KeyDef("SPACER_N9", "", 0.25, KeyboardZone.ALPHANUMERIC, 0, is_spacer=True),
        KeyDef("KEY_NUM_0", "0", 2.0, KeyboardZone.NUMPAD, 102),
        KeyDef("KEY_NUM_DOT", ".", 1.0, KeyboardZone.NUMPAD, 103),
    ]
]

# ==============================================================================
# COMPACT 60% LAYOUT (Redragon Style - "la mitad", 61 keys)
# ==============================================================================
COMPACT_60_LAYOUT: List[List[KeyDef]] = [
    # Row 0 (Esc + Numbers)
    [
        KeyDef("KEY_ESC", "Esc", 1.0, KeyboardZone.FUNCTION_ROW, 0),
        KeyDef("KEY_1", "1", 1.0, KeyboardZone.ALPHANUMERIC, 17),
        KeyDef("KEY_2", "2", 1.0, KeyboardZone.ALPHANUMERIC, 18),
        KeyDef("KEY_3", "3", 1.0, KeyboardZone.ALPHANUMERIC, 19),
        KeyDef("KEY_4", "4", 1.0, KeyboardZone.ALPHANUMERIC, 20),
        KeyDef("KEY_5", "5", 1.0, KeyboardZone.ALPHANUMERIC, 21),
        KeyDef("KEY_6", "6", 1.0, KeyboardZone.ALPHANUMERIC, 22),
        KeyDef("KEY_7", "7", 1.0, KeyboardZone.ALPHANUMERIC, 23),
        KeyDef("KEY_8", "8", 1.0, KeyboardZone.ALPHANUMERIC, 24),
        KeyDef("KEY_9", "9", 1.0, KeyboardZone.ALPHANUMERIC, 25),
        KeyDef("KEY_0", "0", 1.0, KeyboardZone.ALPHANUMERIC, 26),
        KeyDef("KEY_MINUS", "-", 1.0, KeyboardZone.ALPHANUMERIC, 27),
        KeyDef("KEY_EQUAL", "=", 1.0, KeyboardZone.ALPHANUMERIC, 28),
        KeyDef("KEY_BACKSPACE", "Backspace", 2.0, KeyboardZone.MODIFIERS, 29),
    ],
    # Row 1 (Tab + QWERTY)
    [
        KeyDef("KEY_TAB", "Tab", 1.5, KeyboardZone.MODIFIERS, 37),
        KeyDef("KEY_Q", "Q", 1.0, KeyboardZone.ALPHANUMERIC, 38),
        KeyDef("KEY_W", "W", 1.0, KeyboardZone.WASD, 39),
        KeyDef("KEY_E", "E", 1.0, KeyboardZone.ALPHANUMERIC, 40),
        KeyDef("KEY_R", "R", 1.0, KeyboardZone.ALPHANUMERIC, 41),
        KeyDef("KEY_T", "T", 1.0, KeyboardZone.ALPHANUMERIC, 42),
        KeyDef("KEY_Y", "Y", 1.0, KeyboardZone.ALPHANUMERIC, 43),
        KeyDef("KEY_U", "U", 1.0, KeyboardZone.ALPHANUMERIC, 44),
        KeyDef("KEY_I", "I", 1.0, KeyboardZone.ALPHANUMERIC, 45),
        KeyDef("KEY_O", "O", 1.0, KeyboardZone.ALPHANUMERIC, 46),
        KeyDef("KEY_P", "P", 1.0, KeyboardZone.ALPHANUMERIC, 47),
        KeyDef("KEY_LBRACKET", "[", 1.0, KeyboardZone.ALPHANUMERIC, 48),
        KeyDef("KEY_RBRACKET", "]", 1.0, KeyboardZone.ALPHANUMERIC, 49),
        KeyDef("KEY_BACKSLASH", "\\", 1.5, KeyboardZone.ALPHANUMERIC, 50),
    ],
    # Row 2 (Caps + ASDF)
    [
        KeyDef("KEY_CAPS", "BloqMayús", 1.75, KeyboardZone.MODIFIERS, 58),
        KeyDef("KEY_A", "A", 1.0, KeyboardZone.WASD, 59),
        KeyDef("KEY_S", "S", 1.0, KeyboardZone.WASD, 60),
        KeyDef("KEY_D", "D", 1.0, KeyboardZone.WASD, 61),
        KeyDef("KEY_F", "F", 1.0, KeyboardZone.ALPHANUMERIC, 62),
        KeyDef("KEY_G", "G", 1.0, KeyboardZone.ALPHANUMERIC, 63),
        KeyDef("KEY_H", "H", 1.0, KeyboardZone.ALPHANUMERIC, 64),
        KeyDef("KEY_J", "J", 1.0, KeyboardZone.ALPHANUMERIC, 65),
        KeyDef("KEY_K", "K", 1.0, KeyboardZone.ALPHANUMERIC, 66),
        KeyDef("KEY_L", "L", 1.0, KeyboardZone.ALPHANUMERIC, 67),
        KeyDef("KEY_SEMICOLON", ";", 1.0, KeyboardZone.ALPHANUMERIC, 68),
        KeyDef("KEY_QUOTE", "'", 1.0, KeyboardZone.ALPHANUMERIC, 69),
        KeyDef("KEY_ENTER", "Enter", 2.25, KeyboardZone.MODIFIERS, 70),
    ],
    # Row 3 (LShift + ZXCV + RShift)
    [
        KeyDef("KEY_LSHIFT", "Shift", 2.25, KeyboardZone.MODIFIERS, 74),
        KeyDef("KEY_Z", "Z", 1.0, KeyboardZone.ALPHANUMERIC, 75),
        KeyDef("KEY_X", "X", 1.0, KeyboardZone.ALPHANUMERIC, 76),
        KeyDef("KEY_C", "C", 1.0, KeyboardZone.ALPHANUMERIC, 77),
        KeyDef("KEY_V", "V", 1.0, KeyboardZone.ALPHANUMERIC, 78),
        KeyDef("KEY_B", "B", 1.0, KeyboardZone.ALPHANUMERIC, 79),
        KeyDef("KEY_N", "N", 1.0, KeyboardZone.ALPHANUMERIC, 80),
        KeyDef("KEY_M", "M", 1.0, KeyboardZone.ALPHANUMERIC, 81),
        KeyDef("KEY_COMMA", ",", 1.0, KeyboardZone.ALPHANUMERIC, 82),
        KeyDef("KEY_DOT", ".", 1.0, KeyboardZone.ALPHANUMERIC, 83),
        KeyDef("KEY_SLASH", "/", 1.0, KeyboardZone.ALPHANUMERIC, 84),
        KeyDef("KEY_RSHIFT", "Shift", 2.75, KeyboardZone.MODIFIERS, 85),
    ],
    # Row 4 (Bottom row)
    [
        KeyDef("KEY_LCTRL", "Ctrl", 1.25, KeyboardZone.MODIFIERS, 91),
        KeyDef("KEY_LWIN", "Win", 1.25, KeyboardZone.MODIFIERS, 92),
        KeyDef("KEY_LALT", "Alt", 1.25, KeyboardZone.MODIFIERS, 93),
        KeyDef("KEY_SPACE", "Espacio", 6.25, KeyboardZone.SPACE_CLUSTER, 94),
        KeyDef("KEY_RALT", "Alt Gr", 1.25, KeyboardZone.MODIFIERS, 95),
        KeyDef("KEY_RWIN", "Win", 1.25, KeyboardZone.MODIFIERS, 96),
        KeyDef("KEY_MENU", "Menu", 1.25, KeyboardZone.MODIFIERS, 97),
        KeyDef("KEY_RCTRL", "Ctrl", 1.25, KeyboardZone.MODIFIERS, 98),
    ]
]

def get_all_keys_in_layout(layout: List[List[KeyDef]]) -> List[KeyDef]:
    """Return all non-spacer keys in layout."""
    keys = []
    for row in layout:
        for k in row:
            if not k.is_spacer:
                keys.append(k)
    return keys

def get_layout_key_ids(layout: List[List[KeyDef]]) -> List[str]:
    """Return list of key IDs for the layout."""
    return [k.id for k in get_all_keys_in_layout(layout)]
