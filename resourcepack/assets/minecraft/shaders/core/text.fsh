#version 330
#extension GL_ARB_separate_shader_objects : require

// Vanilla 26.3 text.fsh plus the Dungeon Quest HUD bars (see text.vsh).
// A bar texture is ink (kept as drawn) and grey (the bar's body). Grey texels
// are painted the bar's colour up to the fill and dark paper past it, scaled
// by the grey: 200 is the colour itself, lighter is a highlight, darker shade.

#if !defined(IS_GUI) && !defined(IS_SEE_THROUGH)
#include <minecraft:fog.glsl>
#endif

#include <minecraft:dynamictransforms.glsl>
#include <minecraft:oit.glsl>

uniform sampler2D Sampler0;

#if !defined(IS_GUI) && !defined(IS_SEE_THROUGH)
layout(location = 0) in float sphericalVertexDistance;
layout(location = 1) in float cylindricalVertexDistance;
#endif

layout(location = 2) in vec4 vertexColor;
layout(location = 3) in vec2 texCoord0;
layout(location = 4) flat in vec4 hudBar;
layout(location = 5) in float hudBarX;

#ifndef OIT_ALPHA_ONLY
layout(location = 0) out vec4 fragColor;
#endif

const vec3 BAR_COLOURS[2] = vec3[2](
    vec3(15.0, 153.0, 22.0) / 255.0,    // health #0F9916
    vec3(148.0, 108.0, 153.0) / 255.0   // xp #946C99
);
const vec3 BAR_EMPTY = vec3(102.0, 75.0, 45.0) / 255.0;   // dark paper #664B2D

vec4 calculateFinalColor(vec4 color) {
    #ifdef OIT_ACCUMULATE
    color = sampleColorForAccumulation(color);
    #endif

    #if !defined(IS_SEE_THROUGH) && !defined(IS_GUI)

    #ifdef OIT_ACCUMULATE
    vec4 fogColor = vec4(FogColor.rgb * color.a, FogColor.a);
    #else
    vec4 fogColor = FogColor;
    #endif

    color = apply_fog(color, sphericalVertexDistance, cylindricalVertexDistance, FogEnvironmentalStart, FogEnvironmentalEnd, FogRenderDistanceStart, FogRenderDistanceEnd, fogColor);
    #endif

    return color;
}

void main() {
    #ifdef IS_GRAYSCALE
    vec4 texColor = texture(Sampler0, texCoord0).rrrr;
    #else
    vec4 texColor = texture(Sampler0, texCoord0);
    #endif

    if (hudBar.w > 0.5 && texColor.a > 0.1) {
        vec3 t = texColor.rgb;
        if (abs(t.r - t.g) < 0.004 && abs(t.g - t.b) < 0.004) {
            bool filled = hudBar.x > 0.999 || hudBarX < 1.0 + hudBar.x * (hudBar.y - 5.0);
            vec3 base = filled ? BAR_COLOURS[int(hudBar.z)] : BAR_EMPTY;
            texColor = vec4(min(base * (t.r * 255.0 / 200.0), vec3(1.0)), 1.0);
        }
    }

    vec4 color = texColor * vertexColor * ColorModulator;

    if (color.a < 0.1) {
        discard;
    }

    #ifdef OIT_ALPHA_ONLY
    executeAlphaOnlyPhase(gl_FragCoord.z, color.a);
    #else
    fragColor = calculateFinalColor(color);
    #endif
}
