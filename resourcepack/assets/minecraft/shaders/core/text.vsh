#version 330
#extension GL_ARB_separate_shader_objects : require

// Vanilla 26.3 text.vsh plus the Dungeon Quest top-left HUD.
//
// The HUD is a boss bar title (src/ui/hud.tc). Each of its pieces is
// followed by a negative space as wide as the piece, so the title is 0 wide
// and every piece starts at the title's own spot: x = floor(guiWidth / 2),
// y = 3 (the first boss bar). Pieces are coloured #FD<seg><pal>FB and their
// shadows #FC<seg><pal>FB. Here each piece is moved from that spot to its
// place in the corner (and scaled: the head is drawn 3x), and its colour is
// swapped for palette entry <pal> (the shadow gets a quarter of it).

#if !defined(IS_GUI) && !defined(IS_SEE_THROUGH)
#include <minecraft:fog.glsl>
#include <minecraft:sample_lightmap.glsl>
#endif

#include <minecraft:dynamictransforms.glsl>
#include <minecraft:projection.glsl>

layout(location = 0) in vec3 Position;
layout(location = 1) in vec4 Color;
layout(location = 2) in vec2 UV0;
#if !defined(IS_GUI) && !defined(IS_SEE_THROUGH)
layout(location = 3) in ivec2 UV2;
#endif

#if !defined(IS_GUI) && !defined(IS_SEE_THROUGH)
uniform sampler2D Sampler2;
layout(location = 0) out float sphericalVertexDistance;
layout(location = 1) out float cylindricalVertexDistance;
#endif

layout(location = 2) out vec4 vertexColor;
layout(location = 3) out vec2 texCoord0;

#ifdef IS_GUI
const vec2 HUD_CORNER = vec2(3.0, 3.0);

// Piece `seg`: xy = where its top-left goes (from the HUD corner), z = scale,
// w = how far its top sits above the title line (the head glyph starts 1 px up).
vec4 hudPiece(int seg) {
    if (seg == 0) return vec4(0.0, 0.0, 1.0, 0.0);    // plate
    if (seg == 1) return vec4(5.0, 5.0, 3.0, 1.0);    // head, 8 px -> 24 px
    if (seg == 2) return vec4(34.0, 5.0, 1.0, 0.0);   // level
    if (seg == 3) return vec4(34.0, 14.0, 1.0, 0.0);  // health
    return vec4(34.0, 23.0, 1.0, 0.0);                // xp
}

vec3 hudPalette(int pal) {
    if (pal == 1) return vec3(1.0, 0.82, 0.32);   // level number: gold
    if (pal == 2) return vec3(1.0, 0.40, 0.36);   // health: red
    if (pal == 3) return vec3(0.50, 0.95, 0.38);  // xp: green
    if (pal == 4) return vec3(0.78, 0.72, 0.62);  // " / ": faded ink
    if (pal == 5) return vec3(0.98, 0.94, 0.84);  // "Level": cream
    return vec3(1.0);                             // plate, head, icons: as drawn
}
#endif

void main() {
    vec3 pos = Position;
    vec4 color = Color;

#ifdef IS_GUI
    ivec3 c = ivec3(round(Color.rgb * 255.0));
    if ((c.r == 253 || c.r == 252) && c.b == 251) {
        int seg = c.g >> 4;
        int pal = c.g & 15;
        // the boss bar centres the title on the integer GUI width
        float guiWidth = ceil(2.0 / ProjMat[0][0] - 0.001);
        vec2 title = vec2(floor(guiWidth * 0.5), 3.0);
        vec4 piece = hudPiece(seg);
        vec2 local = pos.xy - title + vec2(0.0, piece.w);
        pos.xy = HUD_CORNER + piece.xy + local * piece.z;
        color.rgb = hudPalette(pal) * (c.r == 252 ? 0.25 : 1.0);
    }
#endif

    gl_Position = ProjMat * ModelViewMat * vec4(pos, 1.0);

#if !defined(IS_GUI) && !defined(IS_SEE_THROUGH)
    sphericalVertexDistance = fog_spherical_distance(pos);
    cylindricalVertexDistance = fog_cylindrical_distance(pos);
    vertexColor = color * sample_lightmap(Sampler2, UV2);
#else
    vertexColor = color;
#endif
    texCoord0 = UV0;
}
