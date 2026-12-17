// Unity 2020.3+. Put in an Editor folder in a project containing the editable model.
#if UNITY_EDITOR && UNITY_2020_3_OR_NEWER
using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Security.Cryptography;
using System.Text;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;
using UnityEngine.SceneManagement;
using Object = UnityEngine.Object;

namespace GIMMD.Editor
{
    internal static class BarbaraOrnamentAuthoring
    {
        const string Menu = "Tools/GIMMD/Barbara Ornament/";
        const string Model = "Avatar_Girl_Catalyst_Barbara", Body = "Body";
        const string Source = "unity-editor-owned-body-v1", Shape = "GIMMD_Barbara_OrnamentMount_160";
        const string IndexHash = "1dd56c3184aa0d949ce976be0964a4efffbc985d3f2312233e7c209ed90875b7";
        const int Count = 12498, Start = 8478, Length = 451;
        const float Stretch = 1.6f, PoseTolerance = 0.0002f;
        static readonly CultureInfo Invariant = CultureInfo.InvariantCulture;

        [Serializable]
        sealed class Residual
        {
#pragma warning disable 0649 // Populated by JsonUtility, not by the inspector.
            public int schemaVersion, vertexCount, start;
            public string source, shapeName, indicesSHA256;
            public Vector3[] baseline, stretched, delta;
#pragma warning restore 0649
        }

        static void Require(bool test, string message)
        {
            if (!test) throw new InvalidDataException(message);
        }

        static bool Finite(float f) { return !float.IsNaN(f) && !float.IsInfinity(f); }
        static bool Finite(Vector3 v) { return Finite(v.x) && Finite(v.y) && Finite(v.z); }

        static void Match(Vector3 actual, Vector3 expected, float tolerance, int vertex, string phase)
        {
            float distance = (actual - expected).magnitude;
            if (!Finite(distance) || distance > tolerance)
                throw new InvalidDataException(phase + ": vertex " + vertex + ", error " + distance.ToString("G9", Invariant));
        }

        static SkinnedMeshRenderer SelectedBody(out Transform model)
        {
            Require(!EditorApplication.isPlayingOrWillChangePlaymode, "Use these tools only in Edit Mode.");
            GameObject go = Selection.activeGameObject;
            Require(Selection.gameObjects.Length == 1 && go && go.name == Body && !EditorUtility.IsPersistent(go) &&
                    go.scene.IsValid() && go.scene.isLoaded, "Select one editable Body scene or Prefab Mode instance.");
            var renderers = go.GetComponents<SkinnedMeshRenderer>();
            Require(renderers.Length == 1 && !go.GetComponent<Cloth>(), "Expected a single skinned Body without Cloth.");
            model = go.transform.parent;
            while (model && model.name != Model) model = model.parent;
            Require(model, "Body is not under " + Model + ".");
            var mesh = renderers[0].sharedMesh;
            Require(mesh && mesh.isReadable && mesh.vertexCount == Count, "Expected the readable original 12498-vertex Body.");
            Require(mesh.GetBlendShapeIndex(Shape) < 0, "Select the original Body, not a mesh already containing " + Shape + ".");
            return renderers[0];
        }

        static int[] CheckedTopology(Mesh mesh)
        {
            for (int s = 0; s < mesh.subMeshCount; ++s)
                Require(mesh.GetTopology(s) == MeshTopology.Triangles, "Body contains a non-triangle submesh.");
            int[] indices = mesh.triangles; // All submeshes in order, including base vertices.
            Require(mesh.vertexCount == Count && indices.Length == 48951, "Unexpected Body topology.");
            byte[] bytes = new byte[indices.Length * 4];
            for (int i = 0; i < indices.Length; ++i)
            {
                uint n = (uint)indices[i];
                Require(n < Count, "Out-of-range Body index.");
                for (int j = 0; j < 4; ++j) bytes[i * 4 + j] = (byte)((n >> (8 * j)) & 255);
            }
            using (var sha = SHA256.Create())
                Require(BitConverter.ToString(sha.ComputeHash(bytes)).Replace("-", "").ToLowerInvariant() == IndexHash,
                        "Barbara Body triangle order/hash mismatch. Do not reorder or optimize mesh indices.");
            return indices;
        }

        static Transform Breast(Transform model, string name)
        {
            Transform result = null;
            foreach (Transform t in model.GetComponentsInChildren<Transform>(true))
                if (t.name == name) { Require(!result, "Ambiguous bone: " + name); result = t; }
            Require(result, "Missing bone: " + name);
            return result;
        }

        // A transform-only pose snapshot in a private preview scene: no user scripts, animators,
        // constraints or prefab overrides. On every exit the source still has its original pose,
        // sharedMesh and shape weights; none of them are ever assigned to on the selected renderer.
        sealed class FrozenRig : IDisposable
        {
            readonly Scene scene;
            readonly Dictionary<Transform, Transform> copies = new Dictionary<Transform, Transform>();
            readonly List<GameObject> objects = new List<GameObject>();
            internal readonly SkinnedMeshRenderer renderer;
            internal readonly float[] weights;
            internal readonly Vector3 origin;
            internal readonly Vector3[] centers, baseline, stretched;

            Transform Copy(Transform t)
            {
                if (!t) return null;
                Transform copy;
                if (copies.TryGetValue(t, out copy)) return copy;
                Transform parent = Copy(t.parent); // Preserve ancestor scale/rotation, including shear.
                GameObject go = EditorUtility.CreateGameObjectWithHideFlags(t.name, HideFlags.HideAndDontSave);
                objects.Add(go); // Also owns it if moving/parenting in the preview scene fails.
                SceneManager.MoveGameObjectToScene(go, scene);
                copy = go.transform;
                copy.SetParent(parent, false);
                copy.localPosition = t.localPosition;
                copy.localRotation = t.localRotation;
                copy.localScale = t.localScale;
                copies.Add(t, copy);
                return copy;
            }

            internal FrozenRig(SkinnedMeshRenderer source, Transform model)
            {
                scene = EditorSceneManager.NewPreviewScene();
                try
                {
                    var l = Breast(model, "+Breast L A01");
                    var r = Breast(model, "+Breast R A01");
                    Require(!source.transform.IsChildOf(l) && !source.transform.IsChildOf(r), "Body origin must remain fixed.");
                    Transform left = Copy(l), right = Copy(r);
                    renderer = Copy(source.transform).gameObject.AddComponent<SkinnedMeshRenderer>();
                    var bones = source.bones;
                    Require(bones.Length > 0 && bones.Length == source.sharedMesh.bindposes.Length, "Invalid skin/bind pose tables.");
                    for (int i = 0; i < bones.Length; ++i) bones[i] = Copy(bones[i]);
                    renderer.sharedMesh = source.sharedMesh;
                    renderer.bones = bones;
                    renderer.rootBone = Copy(source.rootBone);
                    renderer.quality = source.quality;
                    renderer.updateWhenOffscreen = true;
                    weights = new float[source.sharedMesh.blendShapeCount];
                    for (int i = 0; i < weights.Length; ++i)
                    {
                        weights[i] = source.GetBlendShapeWeight(i);
                        Require(Finite(weights[i]), "Non-finite existing blendshape weight.");
                        renderer.SetBlendShapeWeight(i, weights[i]);
                    }
                    origin = renderer.transform.position;
                    centers = new[] { left.position - origin, right.position - origin };
                    Require(Finite(origin) && Finite(centers[0]) && Finite(centers[1]), "Invalid renderer origin/breast centers.");
                    baseline = BakeWorldRelative(renderer);
                    var original = BakeWorldRelative(source);
                    for (int i = 0; i < Count; ++i) Match(baseline[i], original[i], 0.00001f, i, "Frozen pose differs from selection");
                    Vector3 scale = new Vector3(Stretch, 1f + 0.85f * (Stretch - 1f), Stretch);
                    left.localScale = Vector3.Scale(left.localScale, scale);
                    right.localScale = Vector3.Scale(right.localScale, scale);
                    stretched = BakeWorldRelative(renderer);
                    bool moved = false;
                    for (int i = 0; i < Count; ++i) moved |= (stretched[i] - baseline[i]).sqrMagnitude > 1e-12f;
                    Require(moved, "Stretch had no measurable effect on this Body.");
                }
                catch { Dispose(); throw; }
            }

            public void Dispose()
            {
                try { for (int i = objects.Count - 1; i >= 0; --i) if (objects[i]) Object.DestroyImmediate(objects[i]); }
                finally { EditorSceneManager.ClosePreviewScene(scene); }
            }
        }

        static Vector3[] BakeWorldRelative(SkinnedMeshRenderer renderer)
        {
            var bake = new Mesh();
            try
            {
                renderer.BakeMesh(bake, false); // Renderer-local vertices; do not bake its scale twice.
                var vertices = bake.vertices;
                Require(vertices.Length == Count, "Unexpected baked vertex count.");
                var toWorld = renderer.transform.localToWorldMatrix;
                for (int i = 0; i < vertices.Length; ++i)
                {
                    vertices[i] = toWorld.MultiplyVector(vertices[i]); // TransformPoint(v) - renderer origin
                    Require(Finite(vertices[i]), "Non-finite baked position.");
                }
                return vertices;
            }
            finally { Object.DestroyImmediate(bake); }
        }

        [MenuItem(Menu + "Export neutral + 1.6 pose pair...")]
        static void Export()
        {
            try
            {
                Transform model;
                var body = SelectedBody(out model);
                int[] triangles = CheckedTopology(body.sharedMesh);
                string path = EditorUtility.SaveFilePanel("Export new Barbara pose pair", "", "barbara-pose-pair", "json");
                if (string.IsNullOrEmpty(path)) return;
                Require(Path.GetExtension(path).Equals(".json", StringComparison.OrdinalIgnoreCase), "Choose a new .json file.");
                using (var rig = new FrozenRig(body, model)) WritePair(path, rig, triangles);
                Debug.Log("Exported neutral and 1.6 Body poses: " + path);
            }
            catch (Exception e) { Debug.LogError("Barbara pose pair not exported: " + e.Message); }
        }

        static void Point(TextWriter w, Vector3 p)
        {
            w.Write('['); w.Write(p.x.ToString("G9", Invariant)); w.Write(','); w.Write(p.y.ToString("G9", Invariant));
            w.Write(','); w.Write(p.z.ToString("G9", Invariant)); w.Write(']');
        }

        static void Points(TextWriter w, string key, Vector3[] points)
        {
            w.Write(",\"" + key + "\":[");
            for (int i = 0; i < points.Length; ++i) { if (i != 0) w.Write(','); Point(w, points[i]); }
            w.Write(']');
        }

        static void WritePair(string path, FrozenRig rig, int[] triangles)
        {
            // CreateNew fails even if the user chose an existing path in the native save dialog.
            using (var file = new FileStream(path, FileMode.CreateNew, FileAccess.Write, FileShare.None))
            using (var w = new StreamWriter(file, new UTF8Encoding(false)))
            {
                w.Write("{\"authoringSource\":\"" + Source + "\",\"model\":\"" + Model + "\",\"renderer\":\"Body\"");
                w.Write(",\"space\":\"world-relative-to-origin\",\"projection\":0,\"baselineScale\":1,\"stretchedScale\":1.6");
                w.Write(",\"vertexCount\":" + Count.ToString(Invariant) + ",\"origin\":"); Point(w, rig.origin);
                Points(w, "breastCentersLR", rig.centers);
                Points(w, "baselineVertices", rig.baseline); Points(w, "stretchedVertices", rig.stretched);
                w.Write(",\"indices\":[");
                for (int i = 0; i < triangles.Length; ++i) { if (i != 0) w.Write(','); w.Write(triangles[i].ToString(Invariant)); }
                w.Write("]}");
            }
        }

        static Residual LoadResidual(string path)
        {
            Require(new FileInfo(path).Length <= 1024 * 1024, "Residual JSON unexpectedly large.");
            var d = JsonUtility.FromJson<Residual>(File.ReadAllText(path));
            Require(d != null && d.schemaVersion == 1 && d.source == Source && d.shapeName == Shape &&
                    d.indicesSHA256 == IndexHash && d.vertexCount == Count && d.start == Start,
                    "Wrong residual version, source, shape, topology or target range.");
            foreach (var list in new[] { d.baseline, d.stretched, d.delta })
            {
                Require(list != null && list.Length == Length, "Expected 451 Vector3 objects per residual array.");
                foreach (var v in list) Require(Finite(v), "Non-finite residual vector.");
            }
            return d;
        }

        static int EffectiveWeightLimit(SkinQuality quality)
        {
            if (quality == SkinQuality.Bone1) return 1;
            if (quality == SkinQuality.Bone2) return 2;
            if (quality == SkinQuality.Bone4) return 4;
            Require(quality == SkinQuality.Auto, "Unknown renderer skin quality.");
            switch (QualitySettings.skinWeights)
            {
                case SkinWeights.OneBone: return 1;
                case SkinWeights.TwoBones: return 2;
                case SkinWeights.FourBones: return 4;
                case SkinWeights.Unlimited: return 255;
                default: throw new InvalidDataException("Unknown project skin weight limit.");
            }
        }

        // At the stretched pose: d_world = sum(w_i * linear(bone_i.localToWorld * bind_i)) * d_bind.
        // Translation must not act on deltas. Invert the weighted matrix, not the individual matrices.
        static Vector3[] BindDeltas(SkinnedMeshRenderer renderer, Residual d)
        {
            Mesh mesh = renderer.sharedMesh;
            var bones = renderer.bones;
            var bind = mesh.bindposes;
            var matrices = new Matrix4x4[bones.Length];
            for (int i = 0; i < bones.Length; ++i) if (bones[i]) matrices[i] = bones[i].localToWorldMatrix * bind[i];
            // Read-only, mesh-owned NativeArray views. Do not dispose or mutate the mesh while using them.
            var counts = mesh.GetBonesPerVertex();
            var all = mesh.GetAllBoneWeights();
            Require(counts.Length == Count, "Missing per-vertex skin weights.");
            int limit = EffectiveWeightLimit(renderer.quality), cursor = 0;
            var deltas = new Vector3[Count]; // Non-target bind-space deltas stay exactly zero.
            for (int i = 0; i < Count; ++i)
            {
                int n = counts[i], first = cursor;
                cursor += n;
                Require(cursor <= all.Length, "Truncated skin weights.");
                if (i < Start || i >= Start + Length) continue;
                Require(n > 0 && n <= limit, "Missing or quality-truncated skin influences at vertex " + i);
                Matrix4x4 linear = Matrix4x4.zero;
                linear.m33 = 1f;
                float sum = 0;
                for (int j = first; j < cursor; ++j)
                {
                    var w = all[j];
                    Require(w.boneIndex >= 0 && w.boneIndex < bones.Length && bones[w.boneIndex] &&
                            Finite(w.weight) && w.weight > 0, "Invalid target bone/weight at vertex " + i);
                    sum += w.weight;
                    var m = matrices[w.boneIndex];
                    for (int r = 0; r < 3; ++r) for (int c = 0; c < 3; ++c) linear[r, c] += w.weight * m[r, c];
                }
                Require(Mathf.Abs(sum - 1f) <= 0.0002f, "Non-normalized target weights at vertex " + i);
                float maxColumn = Mathf.Max(linear.GetColumn(0).magnitude, Mathf.Max(linear.GetColumn(1).magnitude, linear.GetColumn(2).magnitude));
                float det = linear.determinant;
                Require(Finite(det) && Finite(maxColumn) && Mathf.Abs(det) > 1e-6f * maxColumn * maxColumn * maxColumn,
                        "Singular/ill-conditioned skin matrix at vertex " + i);
                Vector3 world = d.delta[i - Start]; // corrected MINUS stretched, in world axes
                deltas[i] = linear.inverse.MultiplyVector(world);
                Match(linear.MultiplyVector(deltas[i]), world, 0.00001f, i, "Skin inverse round trip");
            }
            Require(cursor == all.Length, "Extra skin weights after last vertex.");
            return deltas;
        }

        static Mesh VerifiedMesh(FrozenRig rig, Residual d)
        {
            for (int k = 0; k < Length; ++k)
            {
                Match(rig.baseline[Start + k], d.baseline[k], PoseTolerance, Start + k, "Neutral pose mismatch");
                Match(rig.stretched[Start + k], d.stretched[k], PoseTolerance, Start + k, "Stretched pose mismatch");
            }
            var deltas = BindDeltas(rig.renderer, d);
            Mesh copy = Object.Instantiate(rig.renderer.sharedMesh);
            try
            {
                copy.name = Body + "_" + Shape;
                copy.AddBlendShapeFrame(Shape, 100f, deltas, null, null);
                int index = copy.GetBlendShapeIndex(Shape);
                Require(index == rig.weights.Length && copy.blendShapeCount == index + 1 && copy.GetBlendShapeFrameCount(index) == 1 &&
                        copy.GetBlendShapeFrameWeight(index, 0) == 100f, "Unity did not append the requested frame.");
                rig.renderer.sharedMesh = copy;
                for (int i = 0; i < rig.weights.Length; ++i) rig.renderer.SetBlendShapeWeight(i, rig.weights[i]);
                rig.renderer.SetBlendShapeWeight(index, 100f);
                var baked = BakeWorldRelative(rig.renderer);
                for (int i = 0; i < Count; ++i)
                {
                    int k = i - Start;
                    if (k >= 0 && k < Length)
                    {
                        Match(baked[i], d.stretched[k] + d.delta[k], PoseTolerance, i, "Corrected position mismatch");
                        Match(baked[i] - rig.stretched[i], d.delta[k], 0.00002f, i, "Applied residual mismatch");
                    }
                    else Match(baked[i], rig.stretched[i], 0.000002f, i, "Non-target vertex moved");
                }
                return copy;
            }
            catch { Object.DestroyImmediate(copy); throw; }
        }

        static string NewAssetPath(string path)
        {
            Require(path.StartsWith("Assets/", StringComparison.Ordinal) && !path.Contains("\\") &&
                    !path.Contains("//") && !path.Contains(":") && !path.Contains("/../") && !path.Contains("/./") &&
                    Path.GetExtension(path).Equals(".asset", StringComparison.OrdinalIgnoreCase),
                    "Choose a new .asset file within Assets.");
            string absolute = Path.Combine(Application.dataPath, path.Substring("Assets/".Length));
            Require(AssetDatabase.IsValidFolder(Path.GetDirectoryName(path).Replace('\\', '/')) &&
                    !File.Exists(absolute) && !Directory.Exists(absolute) && !File.Exists(absolute + ".meta") &&
                    AssetDatabase.GenerateUniqueAssetPath(path) == path, "Destination already exists or is not an Assets folder.");
            return absolute;
        }

        [MenuItem(Menu + "Import residual as new mesh asset...")]
        static void Import()
        {
            Mesh candidate = null;
            try
            {
                Transform model;
                var body = SelectedBody(out model);
                CheckedTopology(body.sharedMesh);
                string input = EditorUtility.OpenFilePanel("Open Barbara sparse residual", "", "json");
                if (string.IsNullOrEmpty(input)) return;
                var d = LoadResidual(input);
                string output = EditorUtility.SaveFilePanelInProject("Save new validated Body mesh", Body + "_" + Shape,
                                                                   "asset", "Choose an unused name within Assets.");
                if (string.IsNullOrEmpty(output)) return;
                NewAssetPath(output);
                using (var rig = new FrozenRig(body, model)) candidate = VerifiedMesh(rig, d);
                string absolute = NewAssetPath(output);
                // CreateAsset itself permits overwrite. Atomically reserve an unused filename first;
                // the only file Unity may replace is the empty placeholder this operation owns.
                using (new FileStream(absolute, FileMode.CreateNew, FileAccess.Write, FileShare.None)) { }
                try
                {
                    AssetDatabase.CreateAsset(candidate, output);
                    Require(AssetDatabase.GetAssetPath(candidate) == output, "Unity could not create the new asset.");
                }
                catch
                {
                    var reservation = new FileInfo(absolute);
                    if (reservation.Exists && reservation.Length == 0) reservation.Delete();
                    throw;
                }
                Debug.Log("Saved verified Barbara mesh: " + output + ". No renderer or animation was changed.", candidate);
            }
            catch (Exception e) { Debug.LogError("Barbara residual import stopped: " + e.Message); }
            finally { if (candidate && !EditorUtility.IsPersistent(candidate)) Object.DestroyImmediate(candidate); }
        }
    }
}
#endif
