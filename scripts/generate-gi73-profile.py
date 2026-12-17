"""Generate the CN 7.3 profiles offline from the matching PE and gidumper dump."""
import argparse
import hashlib
import re
import runpy
from pathlib import Path

import capstone

ROOT = Path(__file__).resolve().parents[1]
EXE_SHA = 'B77B586DDC5D69EC7F1F70DB3C44DCF18FE2A59842F7277427215A4C99F7645E'
DUMP_SHA = '2D95597084A7033F2D0E3330C48B1B27E8B5C7A65D664A2D27FB147C4E4FD9E6'

# A signature identifies a managed wrapper. ">" follows its first direct
# call/jump, either by signature or by the name of a preceding wrapper.
# Integer RVAs are native sites reviewed only for the pinned executable.
CORE = {
    'UITextGet': 'Text public virtual string get_text();',
    'UITextSet': 'Text public virtual void set_text(string value);',
    'UITextStore': 0x151a606f,
    'NameA': '>Object public string get_name();',
    'NameB': 0xfc10c0,
    'ChildCount': '>Transform public int get_childCount();',
    'GetChild': '>Transform public UnityEngine.Transform GetChild(int index);',
    'GetParent': '>Transform public UnityEngine.Transform get_parent();',
    'GameObjectTransform': 0xfcef00,
    'ComponentGameObject': '>Component public UnityEngine.GameObject get_gameObject();',
    'GetActive': '>GameObject public bool get_active();',
    'RotationWorldCandidate': 'Transform public UnityEngine.Quaternion get_rotation();',
    'RotationLocalCandidate': 'Transform public UnityEngine.Quaternion get_localRotation();',
    'SetLocalRotation': '>Transform public void set_localRotation(UnityEngine.Quaternion value);',
    'SetLocalRotationNative': 0x1139c80,
    'LocalRotationStore': 0xd93530,
    'TimeScaleGet': '>Time public static float get_timeScale();',
    'TimeScaleSet': '>Time public static void set_timeScale(float value);',
    'TimeScaleSetNative': 0x12661a0,
    'TimeManagerGet': 0x12655b0,
    'ComponentGetByName': '>Component public UnityEngine.Component GetComponent(string type);',
    'ComponentGetByNameNative': 0x103f190,
    'AnimatorClassRegistration': 0x1682ac1,
    'AnimatorClassCacheStore': 0x1682ae0,
    'BehaviourClassRegistration': 0x1781e0e,
    'BehaviourClassCacheStore': 0x1781e36,
    'ClassParentGet': 0x4c09c0,
    'MethodNameGet': 0x4b7d60,
    'MethodNameInitialize': 0x1e0e0,
    'ClassMethodSearch': 0x4b3500,
    'ClassMethodSearchCompare': 0x4b3568,
    'ClassMethodSearchParent': 0x4b35d8,
    'BehaviourEnabledGet': 'Behaviour public bool get_enabled();',
    'BehaviourEnabledGetNative': '>BehaviourEnabledGet',
    'BehaviourEnabledSet': 'Behaviour public void set_enabled(bool value);',
    'BehaviourEnabledSetNative': '>BehaviourEnabledSet',
    'AnimatorUpdateModeGet': 'Animator public UnityEngine.AnimatorUpdateMode get_updateMode();',
    'AnimatorUpdateModeGetNative': '>AnimatorUpdateModeGet',
    'AnimatorIsHumanGet': 'Animator public bool get_isHuman();',
    'AnimatorIsHumanGetNative': '>AnimatorIsHumanGet',
    'AnimatorAvatarGet': 'Animator public UnityEngine.Avatar get_avatar();',
    'AnimatorAvatarGetNative': '>AnimatorAvatarGet',
    'RendererBonesGet': 'SkinnedMeshRenderer public UnityEngine.Transform[] get_bones();',
    'RendererBonesGetNative': '>RendererBonesGet',
    'RendererMeshGet': 'SkinnedMeshRenderer public UnityEngine.Mesh get_sharedMesh();',
    'RendererMeshGetNative': '>RendererMeshGet',
    'MeshBindPosesGet': 'Mesh public UnityEngine.Matrix4x4[] get_bindposes();',
    'MeshBindPosesGetNative': '>MeshBindPosesGet',
    'MeshBindPosesArrayCopy': 0x1296a60,
    'AvatarBoneIndexGet': 'Avatar public int BoneNameToIndex(string str);',
    'AvatarBoneIndexGetNative': '>AvatarBoneIndexGet',
    'AvatarBoneIndexLookup': 0xd93c70,
    'AvatarDefaultPoseStorage': 0xd93cf0,
    'AvatarDefaultPositionWalk': 0xd93d60,
    'LocalPositionGet': 'Transform public UnityEngine.Vector3 get_localPosition();',
    'LocalPositionGetNative': '>LocalPositionGet',
    'LocalPositionRead': 0x113a970,
    'LocalPositionSet': 'Transform public void set_localPosition(UnityEngine.Vector3 value);',
    'LocalPositionSetNative': '>LocalPositionSet',
    'LocalPositionStore': 0x1139f80,
    'LocalScaleGet': 'Transform public UnityEngine.Vector3 get_localScale();',
    'LocalScaleGetNative': '>LocalScaleGet',
    'LocalScaleRead': 0x113aa00,
    'LocalScaleSet': 'Transform public void set_localScale(UnityEngine.Vector3 value);',
    'LocalScaleSetNative': '>LocalScaleSet',
    'WorldPositionGet': 'Transform public UnityEngine.Vector3 get_position();',
    'WorldPositionSet': 'Transform public void set_position(UnityEngine.Vector3 value);',
    'WorldPositionGetNative': '>WorldPositionGet',
    'WorldPositionSetNative': '>WorldPositionSet',
    'WorldPositionRead': 0x113a9b0,
    'WorldPositionStore': 0x1139fe0,
    'WorldRotationSet': 'Transform public void set_rotation(UnityEngine.Quaternion value);',
    'WorldRotationSetNative': '>WorldRotationSet',
    'WorldRotationRead': 0x113a790,
    'WorldRotationStore': 0x1139d00,
    'CameraFovNative': 0x1514310,
    'CameraFovStore': 0x15143b5,
    'CameraFovStoreWrite': 0x15143d3,
}

ACTORS = {
    'EmoManagerTickGet': 'ElementManager public virtual bool get_tickable();',
    'EmoManagerTickSet': 'ElementManager public virtual void set_tickable(bool value);',
    'DiagnosticMeshClone': 'Object private static UnityEngine.Object Internal_CloneSingle(UnityEngine.Object data);',
    'DiagnosticMeshCloneBridge': '>DiagnosticMeshClone',
    'DiagnosticMeshBake': 'SkinnedMeshRenderer public void BakeMesh(UnityEngine.Mesh mesh);',
    'DiagnosticMeshBakeBridge': '>DiagnosticMeshBake',
    'DiagnosticMeshVertices': 'Mesh public UnityEngine.Vector3[] get_vertices();',
    'DiagnosticMeshTriangles': 'Mesh public int[] get_triangles();',
    'DiagnosticMeshReadable': 'Mesh public void set_isReadable(bool value);',
    'DiagnosticMeshReadableBridge': '>DiagnosticMeshReadable',
    'DiagnosticRendererMatrix': 'Renderer private void get_localToWorldMatrix_Injected(UnityEngine.Matrix4x4& ret);',
    'DiagnosticRendererMatrixBridge': '>DiagnosticRendererMatrix',
    'ClothTransformMatrix': 'Transform private void INTERNAL_get_localToWorldMatrix(UnityEngine.Matrix4x4& value);',
    'ClothTransformMatrixBridge': '>ClothTransformMatrix',
    'DynamicBoneResetTransforms': 'DynamicBoneArray private void ResetBoneTransforms();',
    'DynamicBoneResetParticles': 'DynamicBoneArray private void ResetParticlesPosition();',
    'DynamicBoneStep': 'DynamicBoneArray private void UpdateDynamicBones(float frameDeltaTime);',
    'DynamicBoneCachePose': 'DynamicBoneArray private void CacheAnimatorPoseToParticles();',
    'DynamicBoneApply': 'DynamicBoneArray private void ApplyParticlesToTransforms();',
    'DynamicBoneThreadApply': 'DynamicBoneArray public void ApplyParticlesToTransformsByComputeThreadResult(KKPFEICBADK& inResult);',
    'DynamicBoneVerlet': 'DynamicBoneArray private void UpdateParticlesVerlet(float timeStep, float lastTimeStep);',
    'DynamicBoneConstraints': 'DynamicBoneArray private void UpdateParticlesConstraints();',
    'DynamicBoneFlushPose': 'DynamicBoneArray private void FlushAnimToPose();',
    'DynamicBoneOwnerLossyScale': '>Transform public UnityEngine.Vector3 get_lossyScale();',
    'EmoBindingBanApply': 'ClipShapeManager.CurveBinding public void BanBindApply(bool isBan);',
    'EmoBindingApply': 'ClipShapeManager.CurveBinding public void Apply(float value);',
    'EmoUserTickGet': 'EmoMgrUser public virtual bool get_tickable();',
    'EmoUserTickSet': 'EmoMgrUser public virtual void set_tickable(bool value);',
    'MeshBlendShapeCount': 'Mesh public int get_blendShapeCount();',
    'MeshBlendShapeCountBridge': '>MeshBlendShapeCount',
    'MeshBlendShapeName': 'Mesh public string GetBlendShapeName(int shapeIndex);',
    'MeshBlendShapeNameBridge': '>MeshBlendShapeName',
    'RendererBlendShapeGet': 'SkinnedMeshRenderer public float GetBlendShapeWeight(int index);',
    'RendererBlendShapeGetBridge': '>RendererBlendShapeGet',
    'RendererBlendShapeSet': 'SkinnedMeshRenderer public void SetBlendShapeWeight(int index, float value);',
    'RendererBlendShapeSetBridge': '>RendererBlendShapeSet',
    'RendererEnabledGet': 'Renderer public bool get_enabled();',
    'RendererEnabledSet': 'Renderer public void set_enabled(bool value);',
    'RendererEnabledGetBridge': '>RendererEnabledGet',
    'RendererEnabledSetBridge': '>RendererEnabledSet',
    'MaterialShaderGet': '>Material public virtual UnityEngine.Shader get_shader();',
    'MaterialShaderGetNative': 0x11b1970,
    'SharedMaterialsGet': 'Renderer public UnityEngine.Material[] get_sharedMaterials();',
    'SharedMaterialsGetBridge': '>SharedMaterialsGet',
    'SharedMaterialsSet': 'Renderer public void set_sharedMaterials(UnityEngine.Material[] value);',
    'SharedMaterialsSetBridge': '>SharedMaterialsSet',
    'CloneWithParent': 'Object private static UnityEngine.Object Internal_CloneSingleWithParent(UnityEngine.Object data, UnityEngine.Transform parent, bool worldPositionStays);',
    'CloneBridge': '>CloneWithParent',
    'CloneNative': 0x1399950,
    'DestroyImmediate': 'Object public static void DestroyImmediate(UnityEngine.Object obj, bool allowDestroyingAssets);',
    'DestroyBridge': '>DestroyImmediate',
    'DestroyNative': 0x103ef90,
    'SetActive': 'GameObject public void SetActive(bool value);',
    'SetActiveBridge': '>SetActive',
    'SetParent': 'Transform public void SetParent(UnityEngine.Transform parent, bool worldPositionStays);',
    'SetParentBridge': '>SetParent',
    'SetName': '>Object public void set_name(string value);',
    'ComponentVectorRead': 0x153dc60,
    'NativeToManaged': 0x103f810,
    'Unwrap': 0x4ccc10,
    'RendererRootBoneGet': 'SkinnedMeshRenderer public UnityEngine.Transform get_rootBone();',
    'RendererRootBoneBridge': '>RendererRootBoneGet',
    'ClassLookup': 0x1046be0,
    'ClassLookupNative': 0x103cfe0,
    'DomainGet': 0x103b580,
    'ReflectionType': 0x473c90,
    'FindObjectsAll': 'Resources public static UnityEngine.Object[] FindObjectsOfTypeAll(System.Type type);',
    'FindObjectsAllNative': '>FindObjectsAll',
    'ReflectionClassTypeCall': 0x4b7ba0,
    'SdkLoadIndependentObject': 'CommonMiscs public static UnityEngine.GameObject LoadIndependentObject(string path, uint& handler);',
    'SdkLoadIndependentGeneric': 0x103b8190,
    'SdkDismissExternal': 'CommonMiscs public static void DismissExternal(uint resourceHandle, bool async);',
    'SdkTryGetAssetByHandle': 'CommonMiscs public static bool TryGetAssetByHandle(uint resourceHandle, ulong& asset);',
}

BASE = {
    'CameraCurrent': 'Camera public static UnityEngine.Camera get_current();',
    'CameraAll': 'Camera public static UnityEngine.Camera[] get_allCameras();',
    'ComponentTransform': 'Component public UnityEngine.Transform get_transform();',
    'FindGameObject': '>GameObject public static UnityEngine.GameObject Find(string name);',
    'FindString': 0x497fd0,
}

PARTICLE_FIELDS = {
    'Bone': 'private UnityEngine.Transform _boneTransform',
    'Parent': 'public int m_ParentIndex',
    'Damping': 'public float m_Damping',
    'Elasticity': 'public float m_Elasticity',
    'Stiffness': 'public float m_Stiffness',
    'Inert': 'public float m_Inert',
    'EndOffset': 'public UnityEngine.Vector3 m_EndOffset',
    'Offset': 'public UnityEngine.Vector3 m_posOffset',
    'Position': 'public UnityEngine.Vector3 m_Position',
    'Previous': 'public UnityEngine.Vector3 m_PrevPosition',
}


def declarations(data):
    namespaces = {
        'Text': 'UnityEngine.UI', 'CommonMiscs': 'MoleMole',
        'ElementManager': 'miHoYoEmotion', 'EmoMgrUser': 'miHoYoEmotion',
        'ClipShapeManager.CurveBinding': 'miHoYoEmotion',
        'DynamicBoneArray': 'VerletEngine', 'VerletParticle': 'VerletEngine',
    }
    methods, fields = {}, {}
    required = {v.lstrip('>') for v in (CORE | ACTORS | BASE).values() if isinstance(v, str) and '(' in v}
    owners = {v.split()[0] for v in required} | {'VerletParticle'}
    for block in data.split(b'// Namespace: ')[1:]:
        namespace, _, body = block.partition(b'\n')
        match = re.search(rb'\b(?:class|struct) (\S+)', body[:512])
        if not match:
            continue
        owner = match[1].decode()
        if owner not in owners or namespace.strip().decode() != namespaces.get(owner, 'UnityEngine'):
            continue
        text = body.decode()
        if owner == 'VerletParticle':
            for key, field in PARTICLE_FIELDS.items():
                offset, = re.findall(r'\s' + re.escape(field) + r'; // (0x[\da-fA-F]+)\b', text)
                fields[key] = int(offset, 16)
        for address, signature in re.findall(r'// RVA: (0x[\da-fA-F]+)[^\n]*\n\t([^\r\n]+)', text):
            key = owner + ' ' + signature
            if key in required:
                if key in methods:
                    raise ValueError('Ambiguous method: ' + key)
                methods[key] = int(address, 16)
    if required - methods.keys() or fields.keys() != PARTICLE_FIELDS.keys():
        raise ValueError(f'Incomplete metadata: {required - methods.keys()}, fields: {list(fields)}')
    return methods, fields


def resolve(image, methods, specs):
    decoder = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_64)
    decoder.detail = True
    entries = {}
    for name, source in specs.items():
        if isinstance(source, int):
            address = source
        else:
            key = source.lstrip('>')
            address = methods[key] if key in methods else entries[key][0]
            if source.startswith('>'):
                branch = next(i for i in decoder.disasm(image.read(address, 48), address)
                              if i.mnemonic in ('call', 'jmp', 'ret'))
                if branch.mnemonic == 'ret' or branch.operands[0].type != capstone.x86.X86_OP_IMM:
                    raise ValueError('Expected direct branch: ' + name)
                address = branch.operands[0].imm
        code = image.read(address, 32)
        if len(code) != 32 or not image.executable(address):
            raise ValueError('Invalid entry: ' + name)
        entries[name] = (address, code)
    return entries


def header(namespace, entries, constants):
    lines = ['#pragma once', '#include <cstdint>',
             '// CN 7.3.0. Generated by scripts/generate-gi73-profile.py.',
             f'namespace gimmd::{namespace} {{',
             f'inline constexpr char BuildSha256[] = "{EXE_SHA}";', *constants,
             'struct Entry { const char* name; uint32_t rva; uint8_t bytes[32]; };',
             'inline constexpr Entry Entries[] = {']
    for name, (address, code) in entries.items():
        lines.append('    {"' + name + '", ' + hex(address) + ', {' + ','.join(map(str, code)) + '}},')
    return '\n'.join(lines + ['};', '}', ''])


def generate(executable, dump, check=False):
    data = Path(dump).read_bytes()
    if hashlib.sha256(data).hexdigest().upper() != DUMP_SHA:
        raise ValueError('Unreviewed metadata dump')
    methods, fields = declarations(data)
    image = runpy.run_path(str(ROOT / 'scripts/inspect-gi-functions.py'))['Image'](executable)
    if hashlib.sha256(image.data).hexdigest().upper() != EXE_SHA:
        raise ValueError('Unreviewed executable')
    core = resolve(image, methods, CORE)
    actors = resolve(image, methods, ACTORS)
    base = resolve(image, methods, BASE)
    base['ChangeFOV'] = core['CameraFovNative']
    base['WorldPositionGet'] = core['WorldPositionGet']
    files = {
        'gi_profile.h': header('gi', base, []),
        'gi_hierarchy_profile.h': header('hierarchy_profile', core, [
            '#if defined(GIMMD_ACTOR_TEMPLATES) || defined(GIMMD_ACTOR_SURVEY) || defined(GIMMD_RESOURCE_TRACE)',
            '#error Legacy actor/resource interfaces are not supported on CN 7.3',
            '#endif',
            'inline constexpr uint32_t ClassName = 0x70;',
            'inline constexpr unsigned MethodInvokerIndex = 3;',
            'inline constexpr uint32_t ClassMethodTable = 0x28, ClassMethodCount = 0xc2;',
            'inline constexpr uint32_t AnimatorCache = 0x5632978, BehaviourCache = 0x56338b8;',
        ]),
        'gi_actor_profile.h': header('actor_profile', actors, [
            'inline constexpr bool ResourceLookupSupported = true;',
            'inline constexpr uint32_t ClassType = 0x80;',
            'namespace particle {',
            *(f'inline constexpr uint32_t {name} = {offset:#x};' for name, offset in fields.items()),
            '}',
        ]),
    }
    for name, text in files.items():
        path = ROOT / 'src/generated' / name
        if check:
            if path.read_text(encoding='utf-8') != text:
                raise ValueError('Stale profile: ' + name)
        else:
            path.write_text(text, encoding='utf-8')
    print(f'CN 7.3: {len(base)} base, {len(core)} hierarchy, {len(actors)} actor entries, {len(fields)} particle fields')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('executable')
    parser.add_argument('dump')
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args()
    generate(args.executable, args.dump, args.check)
