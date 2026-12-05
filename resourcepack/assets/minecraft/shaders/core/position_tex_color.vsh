#version 330
#extension GL_ARB_separate_shader_objects : require

// Vanilla 26.3 position_tex_color.vsh plus one Dungeon Quest change: the
// survival inventory's player model is moved off the scroll, to its left.
//
// The game renders that model into its own texture, 49 x 70 GUI pixels times
// the GUI scale, and then draws it with this shader. Nothing else drawn with
// this shader uses a 49:70 texture, so that ratio identifies the model and
// its quad is shifted by MODEL_OFFSET (GUI pixels; keep in step with
// MODEL_DX/DY in tools/gui_scroll.py). The head still follows the mouse
// around the model's old spot, since that is worked out in code.

// Can't moj_import in things used during startup, when resource packs don't exist.
// This is a copy of dynamicimports.glsl and projection.glsl
layout(std140) uniform DynamicTransforms {
    mat4 ModelViewMat;
    mat4 TextureMat;
    vec4 ColorModulator;
    vec3 ModelOffset;
};
layout(std140) uniform Projection {
    mat4 ProjMat;
};

uniform sampler2D Sampler0;

layout(location = 0) in vec3 Position;
layout(location = 1) in vec2 UV0;
layout(location = 2) in vec4 Color;

layout(location = 0) out vec2 texCoord0;
layout(location = 1) out vec4 vertexColor;

const vec2 MODEL_OFFSET = vec2(-80.0, 40.0);

void main() {
    vec3 pos = Position;
    ivec2 size = textureSize(Sampler0, 0);
    if (size.x > 0 && size.x * 70 == size.y * 49) {
        pos.xy += MODEL_OFFSET;
    }

    gl_Position = ProjMat * ModelViewMat * vec4(pos, 1.0);

    texCoord0 = UV0;
    vertexColor = Color;
}
