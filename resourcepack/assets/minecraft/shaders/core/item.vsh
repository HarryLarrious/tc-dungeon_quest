#version 330
#extension GL_ARB_separate_shader_objects : require

// Vanilla 26.3 item.vsh, plus the untouched vertex colour (the item's tint)
// handed to item.fsh as rawColor, so the Dungeon Quest stat items can read the
// number stored in their colour. vertexColor already has the GUI lighting in it.
//
// Also the player rig's sword (dq:sword_held), an item display riding with
// the rig: like the rig's body parts (entity.vsh) it is pushed 1024 * 7
// blocks down so it can be found, and moved back up here. Its camera-relative
// position goes to item.fsh, which hides your own sword in first person.

#include <minecraft:light.glsl>
#include <minecraft:fog.glsl>
#include <minecraft:dynamictransforms.glsl>
#include <minecraft:projection.glsl>
#include <minecraft:sample_lightmap.glsl>

layout(location = 0) in vec3 Position;
layout(location = 1) in vec4 Color;
layout(location = 2) in vec2 UV0;
layout(location = 3) in ivec2 UV1;
layout(location = 4) in ivec2 UV2;
#ifdef GLINT_SPECIAL
layout(location = 5) in vec2 UV3;
#endif
layout(location = 6) in vec3 Normal;

#ifndef OIT_ALPHA_ONLY
uniform sampler2D Sampler1;
uniform sampler2D Sampler2;

layout(location = 0) out float sphericalVertexDistance;
layout(location = 1) out float cylindricalVertexDistance;
#endif
layout(location = 2) out vec4 vertexColor;
#ifndef OIT_ALPHA_ONLY
layout(location = 3) out vec4 lightMapColor;
layout(location = 4) out vec4 overlayColor;
#endif

layout(location = 5) out vec2 texCoord0;
#ifdef GLINT
layout(location = 6) out vec2 texCoordGlint;
#endif
layout(location = 7) flat out vec4 rawColor;
// camera-relative position; w = 1 for a rig part, else 0 (item.fsh)
layout(location = 8) out vec4 rigView;

void main() {
    vec3 pos = Position;
    float rigPart = 0.0;
    // perspective projection only (not GUI), and far below the camera
    if (ProjMat[2][3] != 0.0 && Position.y < -512.0) {
        rigPart = floor((512.0 - Position.y) / 1024.0);
        pos.y += 1024.0 * rigPart;
    }
    rigView = vec4(pos, rigPart > 0.0 ? 1.0 : 0.0);
    gl_Position = ProjMat * ModelViewMat * vec4(pos, 1.0);

    #ifndef OIT_ALPHA_ONLY
    sphericalVertexDistance = fog_spherical_distance(pos);
    cylindricalVertexDistance = fog_cylindrical_distance(pos);
    #endif
    vertexColor = minecraft_mix_light(Light0_Direction, Light1_Direction, Normal, Color);
    rawColor = Color;
    #ifndef OIT_ALPHA_ONLY
    lightMapColor = sample_lightmap(Sampler2, UV2);
    overlayColor = texelFetch(Sampler1, UV1, 0);
    #endif

    texCoord0 = UV0;
    #ifdef GLINT
    #ifdef GLINT_SPECIAL
    texCoordGlint = (TextureMat * vec4(UV3, 0.0, 1.0)).xy;
    #else
    texCoordGlint = (TextureMat * vec4(UV0, 0.0, 1.0)).xy;
    #endif
    #endif
}
