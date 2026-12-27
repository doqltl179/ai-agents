// Measure faults of a VRChat avatar that performance ranks, the SDK's checks, and pictures of still poses miss.
//
// Copy this file to Assets/AvatarProbe/Editor/ of a COPY of the Unity project, and run one method at a time:
//
//     Unity.exe -batchmode -projectPath COPY -logFile probe.log -executeMethod AvatarProbe.Check -avatar Assets/My/Avatar.prefab
//
// -avatar names a prefab or a scene that holds the avatar. Leave out -quit and -nographics. The results are the lines of
// the log that start with "PROBE". The exit code is 0 without an ERROR, 1 with one, and 2 when the probe itself failed.
//
// Check   Components: PhysBones that move a human bone, visemes, eyelids, performance ranks.
// View    First person: the share of the screen that shows the inside of clothes, and the nearest surface, per view
//         position, pose, and direction. A modelled lining counts as an outside, so look at the pictures too.
//         -view "x,y,z;x,y,z"  candidates; without it, the position that the avatar has
//         -pitch 0,45,80,90  -yaw 0,45  degrees down and to the side     -near 0.05  near clipping distance in meters
//         -out FOLDER  writes a picture per line, and eyes.png: the face, a red line at the height of the first
//         candidate, and a tick for each centimeter
// Crouch  Play mode: from standing to crouching, with the PhysBones and constraints and without them. The head has to
//         arrive at the same place.
//
// -clips names other poses for View, from the SDK's ProxyAnim folder. Only the game itself shows the final result.
using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;
using UnityEngine.Animations;
using UnityEngine.Playables;
using VRC.Dynamics;
using VRC.SDK3.Avatars.Components;
using VRC.SDK3.Dynamics.PhysBone.Components;
using VRC.SDKBase;
using VRC.SDKBase.Validation.Performance;
using VRC.SDKBase.Validation.Performance.Stats;
using Object = UnityEngine.Object;

public static class AvatarProbe
{
    const string Clips = "Packages/com.vrchat.avatars/Samples/AV3 Demo Assets/Animation/ProxyAnim/";
    const string Playing = "AvatarProbe.Crouch";   // survives the reload of the scripts when play mode starts
    const float InsideLimit = .5f;   // percent of the screen
    const float HeadLimit = .02f;   // meters
    static int errors;

    static void Say(string text) => Debug.Log("PROBE " + text);
    static void Error(string text) { errors++; Say("ERROR " + text); }
    static void Warn(string text) => Say("WARNING " + text);

    static string Arg(string name, string fallback = "")
    {
        var args = Environment.GetCommandLineArgs();
        int i = Array.IndexOf(args, "-" + name);
        return i >= 0 && i + 1 < args.Length ? args[i + 1] : fallback;
    }

    static float[] Numbers(string text) => text.Split(',').Select(s => float.Parse(s, CultureInfo.InvariantCulture)).ToArray();
    static string F(float value, string format = "F3") => value.ToString(format, CultureInfo.InvariantCulture);
    static string F(Vector3 v) => $"({F(v.x)}, {F(v.y)}, {F(v.z)})";

    static void Run(Action work)
    {
        if (!Application.isBatchMode) { Debug.LogError("AvatarProbe closes the Editor when it is done, so it runs only with -batchmode."); return; }
        errors = 0;
        try { work(); }
        catch (Exception e) { Say("FAILED " + e); EditorApplication.Exit(2); return; }
        if (!SessionState.GetBool(Playing, false)) Finish();
    }

    static void Finish()
    {
        Say(errors == 0 ? "done, no ERROR" : $"done, {errors} ERROR");
        EditorApplication.Exit(errors == 0 ? 0 : 1);
    }

    static VRCAvatarDescriptor Open()
    {
        string path = Arg("avatar");
        if (path.EndsWith(".unity")) EditorSceneManager.OpenScene(path);
        else
        {
            EditorSceneManager.NewScene(NewSceneSetup.EmptyScene, NewSceneMode.Single);
            var prefab = AssetDatabase.LoadAssetAtPath<GameObject>(path);
            if (!prefab) throw new Exception($"-avatar {path}: no prefab or scene there");
            Object.Instantiate(prefab).name = prefab.name;
        }
        var found = Object.FindObjectsOfType<VRCAvatarDescriptor>();
        if (found.Length != 1) throw new Exception($"{path} holds {found.Length} active avatars, not one");
        var animator = found[0].GetComponent<Animator>();
        if (!animator || !animator.isHuman) throw new Exception("the avatar has no Animator with a humanoid rig");
        return found[0];
    }

    static Dictionary<Transform, HumanBodyBones> HumanBones(Animator animator)
    {
        var bones = new Dictionary<Transform, HumanBodyBones>();
        for (var b = HumanBodyBones.Hips; b < HumanBodyBones.LastBone; b++)
            if (animator.GetBoneTransform(b) is Transform t && t) bones[t] = b;
        return bones;
    }

    // ---------- Check

    public static void Check() => Run(() =>
    {
        var avatar = Open();
        var human = HumanBones(avatar.GetComponent<Animator>());
        CheckPhysBones(avatar, human);
        CheckFace(avatar);
        if ((avatar.transform.lossyScale - Vector3.one).magnitude > .001f) Warn($"the avatar is scaled by {F(avatar.transform.lossyScale)}: apply the scale before setting the view position");
        var head = human.First(b => b.Value == HumanBodyBones.Head).Key;
        Say($"view position {F(avatar.ViewPosition)}, head bone {F(avatar.transform.InverseTransformPoint(head.position))}: compare its height with the pupils in eyes.png of View");
        var pipeline = avatar.GetComponent<VRC.Core.PipelineManager>();
        Say(pipeline && !string.IsNullOrEmpty(pipeline.blueprintId) ? "has an avatar ID: an upload updates that avatar" : "has no avatar ID: an upload makes a new avatar");
        CheckRanks(avatar.gameObject);
    });

    static void CheckPhysBones(VRCAvatarDescriptor avatar, Dictionary<Transform, HumanBodyBones> human)
    {
        var movedBy = new Dictionary<Transform, string>();
        var constrained = new HashSet<Transform>(avatar.GetComponentsInChildren<VRCConstraintBase>(true).Select(c => c.TargetTransform ? c.TargetTransform : c.transform)
            .Concat(avatar.GetComponentsInChildren<IConstraint>(true).Select(c => ((Component)c).transform)));
        var all = avatar.GetComponentsInChildren<VRCPhysBone>(true);
        foreach (var bone in all)
        {
            var root = Root(bone);
            string name = $"PhysBone {bone.name} with the root {root.name}";
            var ignored = new HashSet<Transform>(bone.ignoreTransforms ?? new List<Transform>());
            if (bone.ignoreOtherPhysBones) ignored.UnionWith(all.Select(Root).Where(t => t != root));
            var moved = Moved(root, ignored).ToList();
            var body = moved.Where(human.ContainsKey).Select(t => t.name).ToList();
            if (body.Count > 0) Error($"{name}: moves the human bones {string.Join(", ", body.Take(5))}. The body trembles or does not follow a crouch; put an extra joint under the human bone and hang the loose bones on it");
            foreach (var t in moved)
            {
                if (constrained.Contains(t)) Error($"{name}: also moves {t.name}, which a constraint turns; put an extra joint between them");
                if (movedBy.TryGetValue(t, out string other)) Warn($"{t.name} is moved by two PhysBones, {other} and {bone.name}");
                movedBy[t] = bone.name;
            }
        }
        Say($"{movedBy.Count} bones are moved by PhysBones");
    }

    static Transform Root(VRCPhysBone bone) => bone.rootTransform ? bone.rootTransform : bone.transform;

    static IEnumerable<Transform> Moved(Transform root, HashSet<Transform> ignored)
    {
        if (ignored.Contains(root)) yield break;
        yield return root;
        foreach (Transform child in root)
            foreach (var t in Moved(child, ignored)) yield return t;
    }

    static void CheckFace(VRCAvatarDescriptor avatar)
    {
        if (avatar.lipSync != VRC_AvatarDescriptor.LipSyncStyle.VisemeBlendShape) Warn($"lip sync is {avatar.lipSync}, so the visemes were not checked");
        else if (!avatar.VisemeSkinnedMesh) Error("lip sync has no face mesh");
        else
        {
            var names = Enum.GetNames(typeof(VRC_AvatarDescriptor.Viseme)).Where(n => n != "Count").ToArray();
            for (int i = 0; i < names.Length; i++)
            {
                string key = avatar.VisemeBlendShapes != null && i < avatar.VisemeBlendShapes.Length ? avatar.VisemeBlendShapes[i] : null;
                int index = string.IsNullOrEmpty(key) ? -1 : avatar.VisemeSkinnedMesh.sharedMesh.GetBlendShapeIndex(key);
                if (index < 0) Error($"viseme {names[i]}: the face mesh has no blend shape '{key}'");
            }
        }
        var eyes = avatar.customEyeLookSettings;
        if (!avatar.enableEyeLook || !eyes.leftEye || !eyes.rightEye) Warn("eye movement is off or lacks an eye bone");
        if (avatar.enableEyeLook && eyes.eyelidType == VRCAvatarDescriptor.EyelidType.Blendshapes)
        {
            // The descriptor stores numbers, which point to another shape when the order in the mesh changes. So name them.
            var mesh = eyes.eyelidsSkinnedMesh ? eyes.eyelidsSkinnedMesh.sharedMesh : null;
            var names = (eyes.eyelidsBlendshapes ?? new int[0]).Select(i => mesh && i >= 0 && i < mesh.blendShapeCount ? mesh.GetBlendShapeName(i) : "none").ToList();
            if (names.Count == 0 || names[0] == "none") Error("eyelids use blend shapes, but no blink is set");
            else Say($"eyelids: {string.Join(", ", names)} for blinking, looking up, and looking down; check that these are the right ones");
        }
    }

    static void CheckRanks(GameObject avatar)
    {
        var stats = new AvatarPerformanceStats(false);
        AvatarPerformance.CalculatePerformanceStats(avatar.name, avatar, stats, false);
        Say($"performance rank on PC: {stats.GetPerformanceRatingForCategory(AvatarPerformanceCategory.Overall)}");
        foreach (AvatarPerformanceCategory c in Enum.GetValues(typeof(AvatarPerformanceCategory)))
        {
            if (c == AvatarPerformanceCategory.None || c == AvatarPerformanceCategory.Overall || c == AvatarPerformanceCategory.AvatarPerformanceCategoryCount) continue;
            var rank = stats.GetPerformanceRatingForCategory(c);
            if (rank <= PerformanceRating.Good) continue;
            SDKPerformanceDisplay.GetSDKPerformanceInfoText(stats, c, out string text, out _, out _);
            Warn($"{c} is {rank}: {(text ?? "").Replace("\n", " ")}");
        }
    }

    // ---------- View

    const string InsideShader = @"Shader ""Hidden/AvatarProbe/Inside"" { SubShader { Cull Off Pass { CGPROGRAM
#pragma vertex vert
#pragma fragment frag
#include ""UnityCG.cginc""
float4 vert(float4 p : POSITION) : SV_POSITION { return UnityObjectToClipPos(p); }
fixed4 frag(fixed side : VFACE) : SV_Target { return side > 0 ? fixed4(0, 1, 0, 1) : fixed4(1, 0, 0, 1); }
ENDCG } } }";

    static AnimationClip Clip(string name)
    {
        var clip = AssetDatabase.LoadAssetAtPath<AnimationClip>(Clips + name + ".anim");
        return clip ? clip : throw new Exception($"no animation {name} in {Clips}");
    }

    static Camera NewCamera(int width, int height)
    {
        var camera = new GameObject("probe camera").AddComponent<Camera>();
        camera.enabled = false;
        camera.clearFlags = CameraClearFlags.SolidColor;
        camera.backgroundColor = new Color(.5f, .6f, .75f);
        camera.allowHDR = false;
        camera.targetTexture = new RenderTexture(width, height, 24);
        camera.aspect = width / (float)height;
        return camera;
    }

    static Texture2D Picture(Camera camera)
    {
        camera.Render();
        var target = camera.targetTexture;
        RenderTexture.active = target;
        var picture = new Texture2D(target.width, target.height, TextureFormat.RGB24, false);
        picture.ReadPixels(new Rect(0, 0, target.width, target.height), 0, 0);
        picture.Apply();
        return picture;
    }

    static void Save(Texture2D picture, string path) { File.WriteAllBytes(path, picture.EncodeToPNG()); Object.DestroyImmediate(picture); }

    public static void View() => Run(() =>
    {
        var avatar = Open();
        var body = avatar.transform;
        body.SetPositionAndRotation(Vector3.zero, Quaternion.identity);
        foreach (var other in Object.FindObjectsOfType<Renderer>().Where(r => !r.transform.IsChildOf(body))) other.enabled = false;
        foreach (var c in avatar.GetComponentsInChildren<VRCConstraintBase>()) c.enabled = false;   // they do not run outside play mode
        var head = avatar.GetComponent<Animator>().GetBoneTransform(HumanBodyBones.Head);
        Vector3 headAt = head.position;
        Quaternion headTurn = head.rotation;
        var views = Arg("view").Split(new[] { ';' }, StringSplitOptions.RemoveEmptyEntries).Select(Numbers).Select(v => new Vector3(v[0], v[1], v[2])).ToList();
        if (views.Count == 0) views.Add(avatar.ViewPosition);
        var light = new GameObject("probe light").AddComponent<Light>();
        light.type = LightType.Directional;
        light.transform.rotation = Quaternion.Euler(50, 150, 0);
        RenderSettings.ambientMode = UnityEngine.Rendering.AmbientMode.Flat;
        RenderSettings.ambientLight = Color.white * .4f;
        string folder = Arg("out");
        if (folder != "") { Directory.CreateDirectory(folder); Eyes(views[0], Path.Combine(folder, "eyes.png")); }
        var meshes = avatar.GetComponentsInChildren<Renderer>().Where(r => r.enabled && (r is SkinnedMeshRenderer || r is MeshRenderer)).ToList();
        var camera = NewCamera(folder == "" ? 256 : 640, folder == "" ? 144 : 360);
        camera.fieldOfView = 60;
        camera.nearClipPlane = Numbers(Arg("near", "0.05"))[0];
        var shader = ShaderUtil.CreateShaderAsset(InsideShader, false);
        if (!shader || ShaderUtil.ShaderHasError(shader)) throw new Exception("the shader that marks the inside did not compile");
        var inside = new Material(shader);
        var rest = avatar.GetComponentsInChildren<Transform>().ToDictionary(t => t, t => (t.localPosition, t.localRotation, t.localScale));
        var worst = new float[views.Count];
        bool first = true;
        foreach (string name in Arg("clips", "proxy_stand_still,proxy_crouch_still,proxy_low_crawl_still,proxy_sit").Split(','))
            foreach (float yaw in Numbers(Arg("yaw", "0,45")))
                foreach (float pitch in Numbers(Arg("pitch", "0,45,80,90")))
                {
                    foreach (var r in rest) { r.Key.localPosition = r.Value.localPosition; r.Key.localRotation = r.Value.localRotation; r.Key.localScale = r.Value.localScale; }
                    Clip(name).SampleAnimation(avatar.gameObject, 0);
                    body.SetPositionAndRotation(Vector3.zero, Quaternion.identity);
                    // The game turns the camera around the head bone and hides the head from its wearer.
                    var look = Quaternion.Euler(pitch, yaw, 0);
                    head.rotation = look * headTurn;
                    var baked = Bake(meshes, head);
                    var points = baked.SelectMany(b => Points(b)).ToList();
                    for (int i = 0; i < views.Count; i++)
                    {
                        camera.transform.SetPositionAndRotation(head.position + look * (views[i] - headAt), look);
                        if (first) { camera.Render(); first = false; }   // new objects are missing from the first picture
                        string file = $"{name}_down{pitch:F0}_side{yaw:F0}_{i}.png";
                        if (folder != "") Save(Picture(camera), Path.Combine(folder, file));
                        foreach (var b in baked) b.sharedMaterials = b.sharedMaterials.Select(_ => inside).ToArray();
                        var marked = Picture(camera);
                        float share = marked.GetPixels32().Count(p => p.r > 200 && p.g < 60 && p.b < 60) * 100f / (marked.width * marked.height);
                        Object.DestroyImmediate(marked);
                        foreach (var b in baked) b.sharedMaterials = materials[b];
                        worst[i] = Mathf.Max(worst[i], share);
                        Say($"{name} down {pitch:F0} side {yaw:F0} view {F(views[i])}: inside {F(share, "F1")}% of the screen, nearest surface {Nearest(points, camera)}");
                    }
                    foreach (var b in baked) { Object.DestroyImmediate(b.GetComponent<MeshFilter>().sharedMesh); Object.DestroyImmediate(b.gameObject); }
                    materials.Clear();
                }
        for (int i = 0; i < views.Count; i++)
            if (worst[i] > InsideLimit) Warn($"view {F(views[i])} shows the inside on up to {F(worst[i], "F1")}% of the screen");
            else Say($"view {F(views[i])}: at most {F(worst[i], "F1")}% inside");
    });

    static readonly Dictionary<MeshRenderer, Material[]> materials = new Dictionary<MeshRenderer, Material[]>();

    // A skinned mesh is computed once per frame, so several poses in one frame need meshes made from each pose.
    static List<MeshRenderer> Bake(List<Renderer> meshes, Transform head)
    {
        var scale = head.localScale;
        head.localScale = Vector3.one * .0001f;
        var result = new List<MeshRenderer>();
        foreach (var r in meshes)
        {
            if (!(r is SkinnedMeshRenderer) && r.transform.IsChildOf(head)) { r.enabled = false; continue; }
            var mesh = new Mesh { indexFormat = UnityEngine.Rendering.IndexFormat.UInt32 };
            var copy = new GameObject("baked");
            if (r is SkinnedMeshRenderer skinned) skinned.BakeMesh(mesh, true);
            else { Object.DestroyImmediate(mesh); mesh = Object.Instantiate(r.GetComponent<MeshFilter>().sharedMesh); }
            copy.transform.SetPositionAndRotation(r.transform.position, r.transform.rotation);
            copy.transform.localScale = r.transform.lossyScale;
            copy.AddComponent<MeshFilter>().sharedMesh = mesh;
            var renderer = copy.AddComponent<MeshRenderer>();
            materials[renderer] = renderer.sharedMaterials = r.sharedMaterials;
            r.enabled = false;
            result.Add(renderer);
        }
        head.localScale = scale;
        return result;
    }

    static IEnumerable<Vector3> Points(MeshRenderer renderer)
    {
        var mesh = renderer.GetComponent<MeshFilter>().sharedMesh;
        var place = renderer.transform.localToWorldMatrix;
        var vertices = mesh.vertices;
        return mesh.triangles.Distinct().Select(i => place.MultiplyPoint3x4(vertices[i]));
    }

    static string Nearest(List<Vector3> points, Camera camera)
    {
        float nearest = float.MaxValue, up = Mathf.Tan(camera.fieldOfView * Mathf.Deg2Rad / 2), side = up * camera.aspect;
        var turn = Quaternion.Inverse(camera.transform.rotation);
        foreach (var p in points)
        {
            var v = turn * (p - camera.transform.position);
            if (v.z > 0 && Mathf.Abs(v.x) < side * v.z + .01f && Mathf.Abs(v.y) < up * v.z + .01f) nearest = Mathf.Min(nearest, v.z);
        }
        return nearest == float.MaxValue ? "none" : F(nearest * 100, "F1") + " cm";
    }

    static void Eyes(Vector3 view, string path)
    {
        var camera = NewCamera(800, 400);
        camera.orthographic = true;
        camera.orthographicSize = .07f;
        camera.nearClipPlane = .01f;
        camera.transform.SetPositionAndRotation(new Vector3(0, view.y, 1), Quaternion.Euler(0, 180, 0));
        camera.Render();
        var picture = Picture(camera);
        int middle = picture.height / 2;
        for (int x = 0; x < picture.width; x++) picture.SetPixel(x, middle, Color.red);
        for (int cm = -6; cm <= 6; cm++)
            for (int x = 0; x < 14; x++) picture.SetPixel(x, middle + Mathf.RoundToInt(cm * picture.height / 14f), Color.red);
        Save(picture, path);
        Object.DestroyImmediate(camera.gameObject);
    }

    // ---------- Crouch

    static readonly List<Animator> pair = new List<Animator>();
    static int start;
    static bool crouched;
    static float stood;
    static double deadline;

    public static void Crouch() => Run(() =>
    {
        Open();
        SessionState.SetBool(Playing, true);
        EditorSettings.enterPlayModeOptionsEnabled = false;
        Continue();
        EditorApplication.EnterPlaymode();
    });

    [InitializeOnLoadMethod]
    static void Continue()
    {
        if (!Application.isBatchMode || !SessionState.GetBool(Playing, false)) return;
        deadline = EditorApplication.timeSinceStartup + 120;
        EditorApplication.update += Step;
    }

    static void Step()
    {
        try
        {
            if (EditorApplication.timeSinceStartup > deadline) throw new Exception("play mode did not start or did not get through both poses in two minutes");
            if (!EditorApplication.isPlaying) return;
            if (pair.Count == 0) { SetUp(); start = Time.frameCount; return; }
            if (Time.frameCount - start < 180) return;
            if (!crouched)
            {
                stood = Compare("standing");
                foreach (var a in pair) Play(a, "proxy_crouch_still");
                crouched = true;
                start = Time.frameCount;
                return;
            }
            float height = Compare("crouching");
            if (height > stood * .85f) Error($"even without PhysBones and constraints the head only came down from {F(stood)} m to {F(height)} m, so the crouch did not play and nothing was tested");
            EditorApplication.update -= Step;
            SessionState.SetBool(Playing, false);
            Finish();
        }
        catch (Exception e)
        {
            EditorApplication.update -= Step;
            SessionState.SetBool(Playing, false);
            Say("FAILED " + e);
            EditorApplication.Exit(2);
        }
    }

    static void SetUp()
    {
        Time.captureDeltaTime = 1 / 60f;
        var original = Object.FindObjectOfType<VRCAvatarDescriptor>().gameObject;
        original.SetActive(false);
        for (int i = 0; i < 2; i++)
        {
            var copy = Object.Instantiate(original, new Vector3(3 * i, 0, 0), Quaternion.identity);
            if (i == 1)
            {
                foreach (var c in copy.GetComponentsInChildren<VRCPhysBone>(true)) Object.DestroyImmediate(c);
                foreach (var c in copy.GetComponentsInChildren<VRCConstraintBase>(true)) Object.DestroyImmediate(c);
                foreach (var c in copy.GetComponentsInChildren<IConstraint>(true)) Object.DestroyImmediate((Component)c);
            }
            copy.SetActive(true);
            var animator = copy.GetComponent<Animator>();
            animator.cullingMode = AnimatorCullingMode.AlwaysAnimate;   // without a window nothing is visible, and the animation would stop
            animator.applyRootMotion = false;
            pair.Add(animator);
            Play(animator, "proxy_stand_still");
        }
    }

    static void Play(Animator animator, string clip) => AnimationPlayableUtilities.PlayClip(animator, Clip(clip), out _);

    /// The height of the head without PhysBones and constraints.
    static float Compare(string pose)
    {
        Vector3 Head(Animator a) => a.transform.InverseTransformPoint(a.GetBoneTransform(HumanBodyBones.Head).position);
        Vector3 with = Head(pair[0]), without = Head(pair[1]);
        float apart = (with - without).magnitude;
        string text = $"{pose}: the head is {F(with.y)} m high, {F(without.y)} m without PhysBones and constraints, {F(apart * 100, "F1")} cm apart";
        if (apart > HeadLimit) Error(text + ". A PhysBone or a constraint holds the body back; see Check");
        else Say(text);
        return without.y;
    }
}
