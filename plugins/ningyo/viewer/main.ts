import {
  type VRM,
  VRMHumanBoneList,
  type VRMHumanBoneName,
  VRMLoaderPlugin,
  VRMSpringBoneColliderHelper,
  VRMSpringBoneJointHelper,
  VRMUtils,
} from "@pixiv/three-vrm";
import {
  createVRMAnimationClip,
  type VRMAnimation,
  VRMAnimationLoaderPlugin,
  VRMLookAtQuaternionProxy,
} from "@pixiv/three-vrm-animation";
import {
  type AnimationAction,
  AnimationMixer,
  Color,
  DirectionalLight,
  DoubleSide,
  Group,
  LoopOnce,
  LoopRepeat,
  type Material,
  MathUtils,
  Mesh,
  type Object3D,
  PerspectiveCamera,
  Raycaster,
  Scene,
  SkeletonHelper,
  SkinnedMesh,
  Timer,
  Vector2,
  Vector3,
  WebGLRenderer,
} from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
import { GLTFLoader } from "three/addons/loaders/GLTFLoader.js";
import { accessoryName } from "./accessory.ts";
import { nextBlink } from "./blink.ts";

interface Artifact {
  name: string;
  path: string;
  url: string;
}

/** One frame of stepping (seconds). The motions are written at 30 fps. */
const FRAME = 1 / 30;
/** The waist-up view: shows from 0.3 m above the head bone down to the hips in 480px. */
const UPPER = { above: 0.3, height: 480 };
/** The directions of the views to compare with the design sheets (radians), and the height to show (m). */
const ART = {
  "art-front": 0,
  "art-left": Math.PI / 2,
  "art-back": Math.PI,
  "art-right": -Math.PI / 2,
};
const ART_HEIGHT = 1.8;
const FOV = 30;

const $ = <T extends HTMLElement>(id: string) =>
  document.getElementById(id) as T;
const input = (id: string) => $<HTMLInputElement>(id);
const canvas = $<HTMLCanvasElement>("view");
const modelSelect = $<HTMLSelectElement>("model");
const motionSelect = $<HTMLSelectElement>("motion");

const renderer = new WebGLRenderer({ canvas, antialias: true });
renderer.setPixelRatio(devicePixelRatio);
const scene = new Scene();
scene.background = new Color(0xe9e7f2);
const light = new DirectionalLight(0xffffff, Math.PI);
light.position.set(1, 1, 1).normalize();
scene.add(light);
const camera = new PerspectiveCamera(FOV, 1, 0.05, 50);
const controls = new OrbitControls(camera, canvas);
const loader = new GLTFLoader();
loader.register(
  (parser) => new VRMLoaderPlugin(parser, { autoUpdateHumanBones: true }),
);
loader.register((parser) => new VRMAnimationLoaderPlugin(parser));

let vrm: VRM | undefined;
let mixer: AnimationMixer | undefined;
let action: AnimationAction | undefined;
let playing = true;
/** While the pose stopped by simulate is shown as it is, including the swinging parts. */
let frozen = false;
let view = "full";
const boneOverlay = new Group();
const springOverlay = new Group();
scene.add(boneOverlay, springOverlay);

const files: { models: Artifact[]; motions: Artifact[] } = await (
  await fetch("/api/files")
).json();

function fail(what: string, error: unknown) {
  const p = $("error");
  p.textContent = `${what}\n${error instanceof Error ? error.message : error}`;
  p.hidden = false;
  console.error(what, error);
}

const bonePosition = (name: VRMHumanBoneName) =>
  vrm?.humanoid.getNormalizedBoneNode(name)?.getWorldPosition(new Vector3()) ??
  new Vector3();

function setView(name: string) {
  view = name;
  const flat = name.startsWith("art-");
  camera.fov = flat ? 2 : FOV;
  [camera.near, camera.far] = flat ? [45, 60] : [0.05, 50];
  camera.updateProjectionMatrix();
  const head = bonePosition("head");
  const hips = bonePosition("hips");
  const tan = Math.tan(MathUtils.degToRad(camera.fov / 2));
  const look = (y: number, height: number, direction: Vector3) => {
    const distance = height / 2 / tan;
    controls.target.set(0, y, 0);
    camera.position.copy(controls.target).addScaledVector(direction, distance);
  };
  const front = new Vector3(0, 0, 1);
  if (name === "upper") {
    // The distance at which the hips are at the bottom edge, and 480px is exactly from above the head to the hips
    const height =
      ((head.y + UPPER.above - hips.y) * canvas.clientHeight) / UPPER.height;
    look(hips.y + height / 2, height, front);
  } else if (name.startsWith("art-")) {
    // The view to compare with the design sheets. It has almost no perspective, and shows from the feet to above the head over the full height
    const angle = ART[name as keyof typeof ART];
    look(
      ART_HEIGHT / 2,
      ART_HEIGHT,
      new Vector3(Math.sin(angle), 0, Math.cos(angle)),
    );
  } else if (name === "face") look(head.y + 0.08, 0.42, front);
  else {
    const top = head.y + 0.32;
    const direction =
      name === "side"
        ? new Vector3(1, 0, 0)
        : name === "back"
          ? new Vector3(0, 0, -1)
          : front;
    look(top / 2, top * 1.08, direction);
  }
  controls.update();
}

function resize() {
  const { clientWidth: w, clientHeight: h } = canvas;
  renderer.setSize(w, h, false);
  camera.aspect = w / h;
  camera.updateProjectionMatrix();
}
new ResizeObserver(() => {
  resize();
  if (view === "upper") setView(view);
}).observe(canvas);
controls.addEventListener("start", () => {
  if (!view.startsWith("art-")) view = "free";
});

/** Draw the overlay lines without looking at the depth, so that the body does not hide them. */
function onTop(object: Object3D) {
  object.traverse((o) => {
    o.renderOrder = 10;
    if (o instanceof Mesh || "material" in o) {
      const material = (o as Mesh).material;
      for (const m of [material].flat()) {
        m.depthTest = false;
        m.transparent = true;
      }
    }
  });
  return object;
}

function showInfo(model: VRM, artifact: Artifact) {
  let triangles = 0;
  let meshes = 0;
  model.scene.traverse((o) => {
    if (!(o instanceof Mesh)) return;
    meshes += 1;
    triangles += (o.geometry.index ?? o.geometry.attributes.position).count / 3;
  });
  const missing = VRMHumanBoneList.filter(
    (bone) => !model.humanoid.getRawBoneNode(bone),
  );
  const rows: [string, string][] = [
    ["File", artifact.path],
    ["Triangles", Math.round(triangles).toLocaleString("en")],
    ["Meshes", String(meshes)],
    ["Spring bones", `joints: ${model.springBoneManager?.joints.size ?? 0}`],
    ["Missing bones", missing.join(", ") || "none"],
  ];
  $("info").replaceChildren(
    ...rows.flatMap(([k, v]) => {
      const dt = document.createElement("dt");
      const dd = document.createElement("dd");
      dt.textContent = k;
      dd.textContent = v;
      return [dt, dd];
    }),
  );
}

function showExpressions(model: VRM) {
  const names = Object.keys(model.expressionManager?.expressionMap ?? {});
  $("expressions").replaceChildren(
    ...names
      .filter((name) => name !== "neutral")
      .map((name) => {
        const label = document.createElement("label");
        label.className = "slider";
        const range = Object.assign(document.createElement("input"), {
          type: "range",
          min: "0",
          max: "1",
          step: "0.01",
          value: "0",
        });
        range.dataset.expression = name;
        const out = document.createElement("output");
        out.textContent = "0.00";
        range.addEventListener("input", () => {
          out.textContent = Number(range.value).toFixed(2);
          model.expressionManager?.setValue(name, Number(range.value));
        });
        label.append(name, range, out);
        return label;
      }),
  );
}

/** Make it possible to put on and take off each accessory. */
function showAccessories(model: VRM) {
  const nodes: Object3D[] = [];
  model.scene.traverse((o) => {
    // With more than one material, it is split into children whose names start with the same name. Only the parent needs to be taken off
    if (accessoryName(o.name) && !nodes.includes(o.parent as Object3D))
      nodes.push(o);
  });
  const section = $("accessories");
  section.hidden = !nodes.length;
  section.querySelector("div")?.replaceChildren(
    ...nodes.map((node) => {
      const label = document.createElement("label");
      label.className = "check";
      const box = Object.assign(document.createElement("input"), {
        type: "checkbox",
        checked: true,
      });
      const name = accessoryName(node.name) ?? "";
      box.dataset.accessory = name;
      box.addEventListener("input", () => {
        node.visible = box.checked;
      });
      label.append(box, name);
      return label;
    }),
  );
}

let modelRequest = 0;
async function loadModel(artifact: Artifact) {
  modelRequest += 1;
  const request = modelRequest;
  const gltf = await loader.loadAsync(artifact.url);
  if (request !== modelRequest) return;
  const next: VRM | undefined = gltf.userData.vrm;
  if (!next) throw new Error("the file has no VRM information (VRMC_vrm)");
  if (vrm) {
    scene.remove(vrm.scene);
    VRMUtils.deepDispose(vrm.scene);
  }
  vrm = next;
  VRMUtils.rotateVRM0(next);
  next.scene.traverse((o) => {
    o.frustumCulled = false;
  });
  if (next.lookAt) {
    // Receives the gaze of a VRMA. Without it, a warning appears at every load
    const proxy = new VRMLookAtQuaternionProxy(next.lookAt);
    proxy.name = "VRMLookAtQuaternionProxy";
    next.scene.add(proxy);
  }
  scene.add(next.scene);
  boneOverlay.clear();
  springOverlay.clear();
  const hips = next.humanoid.getRawBoneNode("hips");
  if (hips) boneOverlay.add(onTop(new SkeletonHelper(hips)));
  for (const joint of next.springBoneManager?.joints ?? [])
    springOverlay.add(onTop(new VRMSpringBoneJointHelper(joint)));
  for (const collider of next.springBoneManager?.colliders ?? [])
    springOverlay.add(onTop(new VRMSpringBoneColliderHelper(collider)));
  mixer = new AnimationMixer(next.scene);
  action = undefined;
  showInfo(next, artifact);
  showExpressions(next);
  showAccessories(next);
  setView("full");
}

let motionRequest = 0;
async function loadMotion(artifact: Artifact | undefined) {
  motionRequest += 1;
  const request = motionRequest;
  const gltf = artifact && (await loader.loadAsync(artifact.url));
  if (request !== motionRequest || !vrm || !mixer) return;
  mixer.stopAllAction();
  frozen = false;
  vrm.scene.rotation.y = 0;
  vrm.humanoid.resetNormalizedPose();
  action = undefined;
  if (gltf) {
    const animation: VRMAnimation | undefined =
      gltf.userData.vrmAnimations?.[0];
    if (!animation)
      throw new Error("the file has no VRMA information (VRMC_vrm_animation)");
    action = mixer.clipAction(createVRMAnimationClip(animation, vrm));
    applyLoop();
    action.play();
  }
  settle();
  updateTransport();
}

/** After the pose jumped, restart the swinging parts from the current pose. */
function settle() {
  mixer?.update(0);
  vrm?.humanoid.update();
  vrm?.scene.updateMatrixWorld(true);
  vrm?.springBoneManager?.reset();
}

function applyLoop() {
  if (!action) return;
  const loop = input("loop").checked;
  action.setLoop(loop ? LoopRepeat : LoopOnce, loop ? Infinity : 1);
  action.clampWhenFinished = true;
}

function updateTransport() {
  const duration = action?.getClip().duration ?? 0;
  const time = action?.time ?? 0;
  $("play").textContent = playing && !action?.paused ? "Pause" : "Play";
  for (const id of ["play", "back", "next", "seek"])
    ($(id) as HTMLButtonElement).disabled = !action;
  input("seek").max = String(duration || 1);
  input("seek").value = String(time);
  $("time").textContent = `${time.toFixed(2)} / ${duration.toFixed(2)} s`;
}

function seek(time: number) {
  if (!action) return;
  playing = false;
  frozen = false;
  const duration = action.getClip().duration;
  action.paused = false;
  action.enabled = true;
  action.play();
  action.time = MathUtils.clamp(time, 0, duration);
  mixer?.update(0);
  updateTransport();
}

/** Advance from the start of the motion to time seconds in steps of 1/60 second, and stop. The swinging parts also have the same shape whatever the drawing speed is (used by tools/shoot.ts). */
function simulate(time: number, turn: number) {
  if (!action || !vrm) return;
  playing = false;
  frozen = true;
  vrm.scene.rotation.y = MathUtils.degToRad(turn);
  action.reset().play();
  settle();
  for (let i = 0; i < Math.round(time * 60); i++) {
    mixer?.update(1 / 60);
    vrm.update(1 / 60);
  }
  updateTransport();
}

/** List the surfaces of the body at a point of the image (0 to 1 from the top left to the bottom right), from front to back. position is the vertices before moving (used by tools/shoot.ts). */
function pick(x: number, y: number) {
  if (!vrm) return [];
  const ray = new Raycaster();
  camera.updateMatrixWorld();
  vrm.scene.updateMatrixWorld(true);
  ray.setFromCamera(new Vector2(x * 2 - 1, 1 - y * 2), camera);
  const hits: { distance: number; [key: string]: unknown }[] = [];
  vrm.scene.traverse((o) => {
    if (!(o instanceof SkinnedMesh)) return;
    o.computeBoundingSphere(); // after the pose changes, the old bounds miss the body
    const materials: Material[] = [o.material].flat();
    // Also pick up surfaces that face away. Where the outline comes to the front, a surface that faces away is often the cause
    const sides = materials.map((m) => m.side);
    for (const m of materials) m.side = DoubleSide;
    for (const { distance, face } of ray.intersectObject(o, false)) {
      const material = materials[face?.materialIndex ?? 0];
      if (!face || (material as { isOutline?: boolean }).isOutline) continue;
      hits.push({
        distance,
        mesh: o.name,
        material: material.name,
        position: [face.a, face.b, face.c].map((i) =>
          new Vector3()
            .fromBufferAttribute(o.geometry.attributes.position, i)
            .toArray()
            .map((v) => Number(v.toFixed(4))),
        ),
      });
    }
    materials.forEach((m, i) => {
      m.side = sides[i];
    });
  });
  return hits.sort((a, b) => a.distance - b.distance);
}
/** Show from any direction. yaw and pitch are in degrees (0 is the front), y is the height of the center, height is the height to show (m), and x is the left-right offset of the center (used by tools/shoot.ts). */
function orbit(yaw: number, pitch: number, y: number, height: number, x = 0) {
  setView("free");
  const [a, b] = [yaw, pitch].map(MathUtils.degToRad);
  const distance = height / 2 / Math.tan(MathUtils.degToRad(camera.fov / 2));
  controls.target.set(x, y, 0);
  camera.position
    .set(Math.sin(a) * Math.cos(b), Math.sin(b), Math.cos(a) * Math.cos(b))
    .multiplyScalar(distance)
    .add(controls.target);
  controls.update();
}
/** Change the background color. The window of the consuming app may be transparent, so also look at the model on a dark background (used by tools/shoot.ts). */
function backdrop(color: string) {
  scene.background = new Color(color);
}
Object.assign(window, { simulate, pick, orbit, backdrop });

$("play").addEventListener("click", () => {
  if (!action) return;
  frozen = false;
  if (action.paused) {
    // It ended without looping. Play again from the start
    action.reset().play();
    playing = true;
  } else playing = !playing;
  updateTransport();
});
$("back").addEventListener("click", () => seek((action?.time ?? 0) - FRAME));
$("next").addEventListener("click", () => seek((action?.time ?? 0) + FRAME));
input("seek").addEventListener("input", () =>
  seek(Number(input("seek").value)),
);
input("loop").addEventListener("change", applyLoop);
$("reset").addEventListener("click", () => {
  for (const range of document.querySelectorAll<HTMLInputElement>(
    "[data-expression]",
  )) {
    range.value = "0";
    range.dispatchEvent(new Event("input"));
  }
});
$("cameras").addEventListener("click", (event) => {
  const name = (event.target as HTMLElement).dataset.view;
  if (name) setView(name);
});

const option = (value: string, text: string) => new Option(text, value);
modelSelect.replaceChildren(
  ...files.models.map((f, i) => option(String(i), f.name)),
);
motionSelect.replaceChildren(
  option("", "None (T-pose)"),
  ...files.motions.map((f, i) => option(String(i), f.name)),
);
const chosenMotion = () =>
  motionSelect.value ? files.motions[Number(motionSelect.value)] : undefined;

async function changeMotion() {
  $("error").hidden = true;
  const motion = chosenMotion();
  await loadMotion(motion).catch((e) =>
    fail(`Cannot load ${motion?.path}.`, e),
  );
}
async function changeModel() {
  $("error").hidden = true;
  const model = files.models[Number(modelSelect.value)];
  try {
    await loadModel(model);
  } catch (e) {
    fail(`Cannot load ${model.path}.`, e);
    return;
  }
  await changeMotion();
}
let loading = 0;
/** While something is being loaded, take the mark off the page. tools/shoot.ts waits for the mark to come back before it goes on. */
async function load(change: () => Promise<void>) {
  loading += 1;
  delete document.body.dataset.ready;
  await change();
  loading -= 1;
  if (!loading) document.body.dataset.ready = "true";
}
modelSelect.addEventListener("change", () => load(changeModel));
motionSelect.addEventListener("change", () => load(changeMotion));

const timer = new Timer();
let blinkStart = 0;
let blinkGap = 2;
function draw(now: number) {
  timer.update(now);
  // So that the swinging parts do not jump when returning from a background tab
  const delta = Math.min(timer.getDelta(), 0.1);
  if (vrm) {
    if (action && playing) {
      mixer?.update(delta);
      updateTransport();
    }
    const blinkRange = document.querySelector<HTMLInputElement>(
      '[data-expression="blink"]',
    );
    const elapsed = timer.getElapsed() - blinkStart;
    const blink = nextBlink(elapsed, blinkGap);
    if (blink.done) {
      blinkStart = timer.getElapsed();
      blinkGap = 2 + Math.random() * 4;
    }
    vrm.expressionManager?.setValue(
      "blink",
      Math.max(
        Number(blinkRange?.value ?? 0),
        input("blink").checked ? blink.weight : 0,
      ),
    );
    if (vrm.lookAt) {
      vrm.lookAt.target = input("gaze").checked ? camera : null;
      if (!input("gaze").checked) vrm.lookAt.reset();
    }
    if (!frozen) vrm.update(delta);
    // In the views of the design sheets, stop the motion and return to the pose the model was generated with (the same as in the design sheets)
    if (view.startsWith("art-"))
      vrm.scene.traverse((o) => {
        if (o instanceof SkinnedMesh) o.skeleton.pose();
      });
  }
  boneOverlay.visible = input("bones").checked;
  springOverlay.visible = input("springs").checked;
  renderer.render(scene, camera);
}
renderer.setAnimationLoop(draw);
/** Draw one more frame, then stop and keep it on the screen. resume starts drawing again (used by tools/shoot.ts). */
const hold = () =>
  new Promise<void>((done) => {
    renderer.setAnimationLoop((now) => {
      draw(now);
      renderer.setAnimationLoop(null);
      done();
    });
  });
const resume = () => renderer.setAnimationLoop(draw);
Object.assign(window, { hold, resume });

resize();
if (files.models.length) {
  const idle = files.motions.findIndex((f) => f.name === "graceful-idle");
  if (idle >= 0) motionSelect.value = String(idle);
  await load(changeModel);
} else {
  fail(
    "There are no models.",
    "Build one with `ningyo model:build <name>`, or get it from where it is kept. Then the VRM in characters/*/dist/ appears in the list.",
  );
  document.body.dataset.ready = "true";
}
