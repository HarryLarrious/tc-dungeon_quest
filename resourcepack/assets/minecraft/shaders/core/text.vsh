#version 330
#extension GL_ARB_separate_shader_objects : require

// Vanilla 26.3 text.vsh plus the Dungeon Quest top-left HUD.
//
// The HUD is made of boss bar titles (src/ui/hud.tc, layout in
// tools/gui_scroll.py). In boss bar 1 every piece is followed by a negative
// space as wide as the piece, so the title is 0 wide and every piece starts at
// x = floor(guiWidth / 2), y = 3. Boss bar 2 (y = 22) holds only the player's
// name, centred on the screen. Pieces are told apart by colour:
//   #FD<seg><pal>FB  piece `seg`, recoloured to palette entry `pal`
//   #FC<seg><pal>FB  its shadow (a quarter of the palette colour)
//   #FA<bar>0<fill>  bar `bar` (0 health, 1 xp), filled fill/255; text.fsh
//                    paints it
// Each piece is moved to its place in the corner (the head is drawn 3x).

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
// HUD bar: x = fill 0..1, y = bar width (px), z = bar, w = 1 for a bar else 0
layout(location = 4) flat out vec4 hudBar;
// HUD bar: this vertex's x from the bar's left end (px)
layout(location = 5) out float hudBarX;

#ifdef IS_GUI
const vec2 HUD_CORNER = vec2(3.0, 3.0);

// Piece `seg`: xy = where its top-left goes (from the HUD corner), z = scale,
// w = how far its top sits above the title line (the head glyph starts 1 px up).
vec4 hudPiece(int seg) {
    if (seg == 0) return vec4(0.0, 0.0, 1.0, 0.0);    // portrait frame
    if (seg == 1) return vec4(4.0, 4.0, 3.0, 1.0);    // head, 8 px -> 24 px
    if (seg == 2) return vec4(0.0, 22.0, 1.0, 0.0);   // level badge
    if (seg == 3) return vec4(0.0, 24.0, 1.0, 0.0);   // level number
    if (seg == 4) return vec4(34.0, 14.0, 1.0, 0.0);  // health text
    if (seg == 7) return vec4(37.0, 39.0, 1.0, 0.0);  // coins: icon and count
    if (seg == 8) return vec4(34.0, 37.0, 1.0, 0.0);  // coins: paper plate
    return vec4(34.0, 27.0, 1.0, 0.0);                // xp text
}

vec3 hudPalette(int pal) {
    if (pal == 1) return vec3(1.0, 0.84, 0.30);   // gold: name, level
    return vec3(1.0);                             // white; frame, head, badge as drawn
}
#endif

void main() {
    vec3 pos = Position;
    vec4 color = Color;
    hudBar = vec4(0.0);
    hudBarX = 0.0;

#ifdef IS_GUI
    ivec3 c = ivec3(round(Color.rgb * 255.0));
    bool piece = (c.r == 253 || c.r == 252) && c.b == 251;
    bool bar = c.r == 250 && (c.g & 15) == 0 && c.g < 32;
    if (piece || bar) {
        // the boss bar centres its title on the integer GUI width
        float guiWidth = ceil(2.0 / ProjMat[0][0] - 0.001);
        float centre = floor(guiWidth * 0.5);
        if (bar) {
            int id = c.g >> 4;
            vec2 local = pos.xy - vec2(centre, 3.0);
            pos.xy = HUD_CORNER + (id == 0 ? vec2(34.0, 11.0) : vec2(34.0, 25.0)) + local;
            hudBar = vec4(float(c.b) / 255.0, 96.0, float(id), 1.0);   // both bars are 96 wide
            hudBarX = local.x;
            color = vec4(1.0, 1.0, 1.0, Color.a);
        } else {
            int seg = c.g >> 4;
            int pal = c.g & 15;
            if (seg == 6) {
                // the name, alone in boss bar 2: centred, so keep its offset from the centre
                pos.xy = HUD_CORNER + vec2(82.0, 1.0) + pos.xy - vec2(centre, 22.0);
            } else {
                vec4 p = hudPiece(seg);
                vec2 local = pos.xy - vec2(centre, 3.0) + vec2(0.0, p.w);
                pos.xy = HUD_CORNER + p.xy + local * p.z;
            }
            color.rgb = hudPalette(pal) * (c.r == 252 ? 0.25 : 1.0);
        }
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
