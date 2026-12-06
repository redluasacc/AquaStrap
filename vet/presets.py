from copy import deepcopy


PRESETS = {
    "Low-End / Stabilität": {
        "DFFlagTextureQualityOverrideEnabled": True,
        "DFIntTextureQualityOverride": 1,
        "DFIntCSGLevelOfDetailSwitchingDistance": 100,
        "DFIntCSGLevelOfDetailSwitchingDistanceL12": 75,
        "DFIntCSGLevelOfDetailSwitchingDistanceL23": 100,
        "DFIntCSGLevelOfDetailSwitchingDistanceL34": 150,
        "FIntFRMMaxGrassDistance": 0,
        "FIntGrassMovementReducedMotionFactor": True,
    },
    "Balanced": {
        "DFFlagTextureQualityOverrideEnabled": True,
        "DFIntTextureQualityOverride": 2,
        "DFIntCSGLevelOfDetailSwitchingDistance": 400,
        "DFIntCSGLevelOfDetailSwitchingDistanceL12": 200,
        "DFIntCSGLevelOfDetailSwitchingDistanceL23": 350,
        "DFIntCSGLevelOfDetailSwitchingDistanceL34": 500,
        "FIntDebugForceMSAASamples": 2,
        "FIntFRMMaxGrassDistance": 200,
        "FIntGrassMovementReducedMotionFactor": True,
    },
    "Maximum Graphics": {
        "DFFlagTextureQualityOverrideEnabled": True,
        "DFIntTextureQualityOverride": 3,
        "DFIntCSGLevelOfDetailSwitchingDistance": 1000,
        "DFIntCSGLevelOfDetailSwitchingDistanceL34": 1000,
        "FIntDebugFRMQualityLevelOverride": 21,
        "FIntDebugForceMSAASamples": 4,
    },
}


def preset_values(name: str) -> dict:
    return deepcopy(PRESETS[name])
