"""Globale Konstanten. Keine Pyxel-Abhängigkeit, damit die Logik headless testbar bleibt."""

WIDTH = 480
HEIGHT = 360
FPS = 30
TITLE = "OrbitStrike"

# Pyxel-Standardpalette
BLACK, NAVY, PURPLE, GREEN, BROWN, DARK_BLUE, LIGHT_BLUE, WHITE = range(8)
RED, ORANGE, YELLOW, LIME, CYAN, GRAY, PINK, PEACH = range(8, 16)

# Spieler
PLAYER_SIZE = 16
PLAYER_MAX_HP = 10
PLAYER_FOLLOW = 0.18          # Anteil der Distanz zur Maus pro Frame
PLAYER_KEY_SPEED = 4.5        # Pixel pro Frame bei Tastatur/Gamepad
PLAYER_INVULN_FRAMES = 30     # Unverwundbarkeit nach Treffer
PLAYER_START_ROCKETS = 5
PLAYER_START_BOMBS = 1

# Waffe
MAX_HEAT = 30.0
HEAT_PER_SHOT = 1.0
HEAT_COOLDOWN = 0.35

# Combo
COMBO_TIMEOUT = 90            # Frames ohne Abschuss bis die Combo verfällt
