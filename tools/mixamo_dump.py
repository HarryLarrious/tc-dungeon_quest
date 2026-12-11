"""Dump Mixamo FBX bone motion to JSON (run inside Blender; see
 tools/mixamo_to_rig.py):

  blender -b --python tools/mixamo_dump.py -- <fbx dir> <json dir>
"""
import bpy, json, sys, os, glob
src, out = sys.argv[sys.argv.index("--") + 1:][:2]
BONES = ["Hips", "Spine", "Spine2", "Neck", "Head", "RightArm", "RightForeArm", "RightHand",
         "LeftArm", "LeftForeArm", "LeftHand", "RightUpLeg", "RightLeg", "RightFoot",
         "LeftUpLeg", "LeftLeg", "LeftFoot", "RightHandMiddle1", "LeftHandMiddle1", "RightHandThumb1"]
os.makedirs(out, exist_ok=True)
for path in sorted(glob.glob(os.path.join(src, "*.fbx"))):
    name = os.path.splitext(os.path.basename(path))[0]
    if name == "X Bot":
        continue
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.fbx(filepath=path, automatic_bone_orientation=False)
    arm = next(o for o in bpy.data.objects if o.type == "ARMATURE")
    act = arm.animation_data.action
    f0, f1 = map(int, act.frame_range)
    pre = next(b.name for b in arm.pose.bones if b.name.endswith("Hips")).replace("Hips", "")
    scene = bpy.context.scene
    frames = []
    for f in range(f0, f1 + 1):
        scene.frame_set(f)
        fr = {}
        for b in BONES:
            pb = arm.pose.bones.get(pre + b)
            if pb is None:
                continue
            m = arm.matrix_world @ pb.matrix
            fr[b] = {"head": list(m.translation), "tail": list(arm.matrix_world @ pb.tail),
                     "x": list(m.col[0].xyz), "y": list(m.col[1].xyz), "z": list(m.col[2].xyz)}
        frames.append(fr)
    fps = scene.render.fps / scene.render.fps_base
    json.dump({"name": name, "fps": fps, "frames": frames}, open(os.path.join(out, name + ".json"), "w"))
    print(name, f1 - f0 + 1, "frames", fps, "fps")
