#version 330
#extension GL_ARB_separate_shader_objects : require

// Vanilla 26.3 item.fsh plus the Dungeon Quest stat numbers.
//
// A stat item's model has a "number field" face. Its texture is a 36 x 8
// marker: every texel holds its own position, R = 200 + x, G = 240 + y,
// B = 160 + stat (0 spell power, 1 physical power, 2 stamina, 3 stat points). The face is
// tinted with the item's potion colour, and that colour is the number:
// 0xRRGGBB = R * 65536 + G * 256 + B. Each marker texel is replaced by the
// matching pixel of the number written in the Minecraft font (6 px per digit,
// left-aligned, with the usual text shadow one pixel down-right).

#ifdef GLINT
#include <minecraft:globals.glsl>
#endif
#include <minecraft:fog.glsl>
#include <minecraft:dynamictransforms.glsl>
#include <minecraft:oit.glsl>

uniform sampler2D Sampler0;

#ifdef GLINT
uniform sampler2D GlintSampler;
#endif

#ifndef OIT_ALPHA_ONLY
layout(location = 0) in float sphericalVertexDistance;
layout(location = 1) in float cylindricalVertexDistance;
#endif
layout(location = 2) in vec4 vertexColor;
#ifndef OIT_ALPHA_ONLY
layout(location = 3) in vec4 lightMapColor;
layout(location = 4) in vec4 overlayColor;
#endif
layout(location = 5) in vec2 texCoord0;
#ifdef GLINT
layout(location = 6) in vec2 texCoordGlint;
#endif
layout(location = 7) flat in vec4 rawColor;
layout(location = 8) in vec4 rigView;

#ifndef OIT_ALPHA_ONLY
layout(location = 0) out vec4 fragColor;
#endif

// Digits 0-9 of minecraft:font/ascii, 7 rows each, bit x = column x.
const int GLYPHS[70] = int[70](
    14,17,25,21,19,17,14,  4,6,4,4,4,4,31,  14,17,16,12,2,17,31,  14,17,16,12,16,17,14,
    24,20,18,17,31,16,16,  31,1,15,16,16,17,14,  12,2,1,15,17,17,14,  31,17,16,8,4,4,4,
    14,17,17,14,17,17,14,  14,17,17,30,16,8,6
);

const vec3 STAT_COLORS[4] = vec3[4](
    vec3(0.73, 0.45, 1.0),   // spell power: purple
    vec3(1.0, 0.36, 0.33),   // physical power: red
    vec3(0.40, 0.93, 0.36),  // stamina: green
    vec3(1.0, 0.82, 0.30)    // stat points left: gold
);

bool glyphPixel(int digit, int col, int row) {
    if (col < 0 || col > 4 || row < 0 || row > 6) return false;
    return ((GLYPHS[digit * 7 + row] >> col) & 1) != 0;
}

// Colour of number-field texel `t` (0-255 channels), alpha 0 = empty.
vec4 statDigits(ivec4 t) {
    int x = t.r - 200;
    int y = t.g - 240;
    int stat = t.b - 160;
    ivec3 c = ivec3(round(rawColor.rgb * 255.0));
    int n = c.r * 65536 + c.g * 256 + c.b;

    int count = 1;
    int top = 1;                // 10^(count-1)
    while (count < 8 && n / (top * 10) > 0) {
        top *= 10;
        count++;
    }
    int cell = x / 6;
    if (cell >= count) return vec4(0.0);
    for (int i = 0; i < cell; i++) top /= 10;
    int digit = (n / top) % 10;

    int col = x - cell * 6;
    vec3 tint = STAT_COLORS[stat];
    if (glyphPixel(digit, col, y)) return vec4(tint, 1.0);
    if (glyphPixel(digit, col - 1, y - 1)) return vec4(tint * 0.25, 1.0);
    return vec4(0.0);
}

#ifndef OIT_ALPHA_ONLY
vec4 calculateFinalColor(vec4 color) {
    color.rgb = mix(overlayColor.rgb, color.rgb, overlayColor.a);
    color *= lightMapColor;

    #ifdef GLINT
    vec4 glintColor = GlintAlpha * texture(GlintSampler, texCoordGlint);// Glint color modulator?
    // Matches BlendFuntion.GLINT
    color.rgb += glintColor.rgb * glintColor.rgb;
    #endif

    #ifdef OIT_ACCUMULATE
    color = sampleColorForAccumulation(color);
    vec4 fogColor = vec4(FogColor.rgb * color.a, FogColor.a);
    #else
    vec4 fogColor = FogColor;
    #endif

    return apply_fog(color, sphericalVertexDistance, cylindricalVertexDistance, FogEnvironmentalStart, FogEnvironmentalEnd, FogRenderDistanceStart, FogRenderDistanceEnd, fogColor);
}
#endif

void main() {
    // your own rig's sword in first person (see entity.fsh): the camera is at
    // your eyes, so drop rig parts near its vertical line. The blade reaches
    // further out than the body, so the radius is wider.
    if (rigView.w > 0.5 && length(rigView.xz) < 3.4 && rigView.y > -3.6 && rigView.y < 2.0) {
        discard;
    }
    vec4 color = texture(Sampler0, texCoord0);
    ivec4 t = ivec4(round(color * 255.0));
    bool digits = t.a == 255 && t.r >= 200 && t.r < 236 && t.g >= 240 && t.g < 248 && t.b >= 160 && t.b < 164;
    if (digits) {
        color = statDigits(t);
        if (color.a == 0.0) {
            discard;
        }
        color *= ColorModulator;
    } else {
        #ifdef ALPHA_CUTOUT
        if (color.a < ALPHA_CUTOUT) {
            discard;
        }
        #endif

        color *= vertexColor * ColorModulator;
    }

    #ifdef GLINT
    color.a = max(color.a, GlintAlpha);
    #endif

    #ifdef OIT_ALPHA_ONLY
    executeAlphaOnlyPhase(gl_FragCoord.z, color.a);
    #else
    fragColor = calculateFinalColor(color);
    #endif
}
