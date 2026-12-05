from models import FlagDefinition


FLAG_DEFINITIONS = [
    FlagDefinition(
        "DFFlagTextureQualityOverrideEnabled",
        "bool",
        "Aktiviert die manuelle Texturqualität.",
        "Stabilität",
        warning="Hohe Texturqualität kann auf GPUs mit wenig VRAM Abstürze auslösen.",
    ),
    FlagDefinition(
        "DFIntTextureQualityOverride",
        "int",
        "Texturqualität: 0 niedrig bis 3 maximal.",
        "Stabilität",
        minimum=0,
        maximum=3,
        warning="3 kann bei 4 GB VRAM oder weniger zu Out-of-Memory-Abstürzen führen.",
    ),
    FlagDefinition(
        "DFIntCSGLevelOfDetailSwitchingDistance",
        "int",
        "Hauptdistanz für die Detailstufen von CSG-Modellen.",
        "Rendering",
        minimum=0,
        maximum=1000,
    ),
    FlagDefinition(
        "DFIntCSGLevelOfDetailSwitchingDistanceL12",
        "int",
        "Detaildistanz zwischen Qualitätsstufe 1 und 2.",
        "Rendering",
        minimum=0,
        maximum=1000,
    ),
    FlagDefinition(
        "DFIntCSGLevelOfDetailSwitchingDistanceL23",
        "int",
        "Detaildistanz zwischen Qualitätsstufe 2 und 3.",
        "Rendering",
        minimum=0,
        maximum=1000,
    ),
    FlagDefinition(
        "DFIntCSGLevelOfDetailSwitchingDistanceL34",
        "int",
        "Detaildistanz zwischen Qualitätsstufe 3 und 4.",
        "Rendering",
        minimum=0,
        maximum=1000,
    ),
    FlagDefinition(
        "FIntDebugForceMSAASamples",
        "int",
        "Erzwingt Multisample-Antialiasing.",
        "Rendering",
        choices=[1, 2, 4],
        warning="Mehr Samples benötigen zusätzliche GPU-Leistung.",
    ),
    FlagDefinition(
        "DFIntDebugFRMQualityLevelOverride",
        "int",
        "Überschreibt die interne Grafikqualitätsstufe.",
        "Rendering",
        minimum=0,
        maximum=21,
    ),
    FlagDefinition(
        "FIntFRMMaxGrassDistance",
        "int",
        "Maximale Sichtweite für Gras; 0 deaktiviert Gras.",
        "Rendering",
        minimum=0,
        maximum=1000,
    ),
    FlagDefinition(
        "FIntFRMMinGrassDistance",
        "int",
        "Entfernung, ab der Gras gerendert wird.",
        "Rendering",
        minimum=0,
        maximum=1000,
    ),
    FlagDefinition(
        "DFFlagDebugPauseVoxelizer",
        "bool",
        "Deaktiviert Voxel-Beleuchtung.",
        "Rendering",
    ),
    FlagDefinition(
        "FFlagDebugSkyGray",
        "bool",
        "Ersetzt den Himmel durch eine graue Darstellung.",
        "Darstellung",
    ),
    FlagDefinition(
        "FFlagDebugGraphicsPreferVulkan",
        "bool",
        "Bevorzugt Vulkan als Grafik-API.",
        "Darstellung",
        warning="Nicht gleichzeitig mit OpenGL aktivieren.",
    ),
    FlagDefinition(
        "FFlagDebugGraphicsPreferOpenGL",
        "bool",
        "Bevorzugt OpenGL als Grafik-API.",
        "Darstellung",
        warning="Nicht gleichzeitig mit Vulkan aktivieren.",
    ),
    FlagDefinition(
        "FIntGrassMovementReducedMotionFactor",
        "bool",
        "Reduziert Grasbewegungen.",
        "Darstellung",
    ),
]

FLAG_BY_NAME = {definition.name: definition for definition in FLAG_DEFINITIONS}

SETTING_DEFINITIONS = {
    "allow_gamepad_permission": (
        "Gamepad-Berechtigung",
        "Erlaubt Sober die Nutzung von Controllern.",
    ),
    "close_on_leave": (
        "Beim Verlassen schließen",
        "Schließt Sober, wenn ein Spiel verlassen wird.",
    ),
    "discord_rpc_enabled": (
        "Discord Rich Presence",
        "Teilt das aktuell gespielte Erlebnis mit Discord.",
    ),
    "discord_rpc_show_join_button": (
        "Discord-Beitreten-Schaltfläche",
        "Erlaubt anderen, über Discord direkt beizutreten.",
    ),
    "enable_gamemode": (
        "GameMode aktivieren",
        "Aktiviert die Linux-GameMode-Optimierung.",
    ),
    "enable_hidpi": (
        "HiDPI-Skalierung",
        "Skaliert das Fenster passend zu hochauflösenden Displays.",
    ),
    "enable_mobile_home_screen": (
        "Mobile-Startbildschirm",
        "Verwendet die mobile Roblox-Oberfläche.",
    ),
    "server_location_indicator_enabled": (
        "Serverstandort anzeigen",
        "Zeigt nach dem Beitritt den Serverstandort an.",
    ),
    "use_console_experience": (
        "Konsolen-Oberfläche",
        "Verwendet die Konsolen-Oberfläche von Roblox.",
    ),
    "use_libsecret": (
        "libsecret verwenden",
        "Speichert das Sitzungscookie über den Secret Service.",
    ),
    "use_opengl": ("OpenGL verwenden", "Nutzt OpenGL statt Vulkan als Grafik-API."),
}
