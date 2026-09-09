// viewer.js — the only file that knows three.js.
//
// Three sources of geometry:
//   ifc.js meshes      read from the IFC in the browser, already in metres
//   model.glb          IfcConvert --use-element-guids, node name == gid
//   placeholder boxes  built from pos/size in model.json, for as long as
//                      there is neither
//
// Everything above this file addresses elements by gid and asks for a colour.

import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { mergeGeometries } from 'three/addons/utils/BufferGeometryUtils.js';

const MM = 0.001;   // IFC is millimetres, three.js prefers metres

// web-ifc normalises to Y-up on the way out: IFC (x, y, z) leaves as
// (x, z, -y). A quarter turn about X puts it back, so that boxes, glb and
// wasm meshes all live in the same Z-up frame the camera is set up for.
const IFC_UP = new THREE.Matrix4().makeRotationX(Math.PI / 2);

export class Viewer {
  constructor(canvas) {
    this.meshes = new Map();          // gid -> Mesh
    this.onPick = () => {};

    this.scene = new THREE.Scene();
    this.root = new THREE.Group();      // everything a model brings, so that
    this.scene.add(this.root);          // swapping models is one clear()

    this.scene.background = new THREE.Color(
      matchMedia('(prefers-color-scheme: dark)').matches ? 0x16171a : 0xf6f6f4);

    this.camera = new THREE.PerspectiveCamera(45, 1, 0.05, 500);
    this.camera.up.set(0, 0, 1);                 // IFC is Z-up
    this.camera.position.set(12, -14, 9);

    this.renderer = new THREE.WebGLRenderer({ canvas, antialias: true });
    this.renderer.setPixelRatio(Math.min(devicePixelRatio, 2));

    this.controls = new OrbitControls(this.camera, canvas);
    this.controls.enableDamping = true;

    this.scene.add(new THREE.HemisphereLight(0xffffff, 0x707070, 2.2));
    const sun = new THREE.DirectionalLight(0xffffff, 1.1);
    sun.position.set(8, -12, 20);
    this.scene.add(sun);

    this.raycaster = new THREE.Raycaster();
    canvas.addEventListener('pointerdown', e => this._pick(e));
    new ResizeObserver(() => this._resize()).observe(canvas.parentElement);
    this._resize();
    this._loop();
  }

  /** Placeholder geometry straight from model.json. */
  buildBoxes(model) {
    for (const el of model.elements) {
      if (!el.pos || !el.size) continue;
      const [sx, sy, sz] = el.size.map(v => v * MM);
      const mesh = new THREE.Mesh(
        new THREE.BoxGeometry(sx, sy, sz),
        new THREE.MeshStandardMaterial({ roughness: 0.75, metalness: 0.05 }));
      mesh.position.set(...el.pos.map(v => v * MM));
      mesh.name = el.gid;
      this.root.add(mesh);
      this.meshes.set(el.gid, mesh);
    }
    this.frameAll();
  }

  /** Real geometry. Node names are GlobalIds thanks to --use-element-guids. */
  async loadGlb(url) {
    const gltf = await new GLTFLoader().loadAsync(url);
    gltf.scene.scale.setScalar(MM);
    gltf.scene.traverse(node => {
      if (!node.isMesh) return;
      node.material = new THREE.MeshStandardMaterial({ roughness: 0.75 });
      this.meshes.set(node.name, node);
    });
    this.root.add(gltf.scene);
    this.frameAll();
  }

  /**
   * Triangles straight out of ifc.js. One element can carry several placed
   * geometries; they are merged so that every gid keeps exactly one mesh and
   * paint(), highlight() and _pick() stay as simple as they are.
   */
  buildIfc(geometry) {
    for (const [gid, parts] of geometry) {
      const pieces = parts.map(part => {
        const g = new THREE.BufferGeometry();
        g.setAttribute('position', new THREE.BufferAttribute(part.position, 3));
        g.setAttribute('normal', new THREE.BufferAttribute(part.normal, 3));
        g.setIndex(new THREE.BufferAttribute(part.index, 1));
        g.applyMatrix4(new THREE.Matrix4().fromArray(part.matrix));
        return g.applyMatrix4(IFC_UP);
      });
      const merged = pieces.length === 1 ? pieces[0] : mergeGeometries(pieces, false);
      if (!merged) continue;
      if (merged !== pieces[0]) for (const g of pieces) g.dispose();
      const mesh = new THREE.Mesh(merged, new THREE.MeshStandardMaterial({
        roughness: 0.75, metalness: 0.05, side: THREE.DoubleSide,
      }));
      mesh.name = gid;
      this.root.add(mesh);
      this.meshes.set(gid, mesh);
    }
    this.frameAll();
  }

  /** Drop the current model. Called before every load, never by a lens. */
  clear() {
    this.root.traverse(node => {
      node.geometry?.dispose();
      node.material?.dispose();
    });
    this.root.clear();
    this.meshes.clear();
  }

  /** Ask the lens for every element, once per state change. */
  paint(model, lens, ctx) {
    for (const el of model.elements) {
      const mesh = this.meshes.get(el.gid);
      if (!mesh) continue;
      const { colour, opacity } = lens.paint(el, ctx);
      mesh.material.color.set(colour);
      mesh.material.opacity = opacity;
      mesh.material.transparent = opacity < 1;
      mesh.material.depthWrite = opacity >= 1;
    }
  }

  highlight(gid) {
    for (const [id, mesh] of this.meshes) {
      mesh.material.emissive?.set(id === gid ? 0x4488cc : 0x000000);
    }
  }

  frameAll() {
    const box = new THREE.Box3();
    for (const mesh of this.meshes.values()) box.expandByObject(mesh);
    if (box.isEmpty()) return;
    const centre = box.getCenter(new THREE.Vector3());
    const radius = box.getSize(new THREE.Vector3()).length() / 2 || 1;
    this.controls.target.copy(centre);
    this.camera.position.copy(centre).add(
      new THREE.Vector3(radius * 1.3, -radius * 1.6, radius * 1.0));
    this.camera.near = radius / 100;
    this.camera.far = radius * 50;
    this.camera.updateProjectionMatrix();
  }

  _pick(event) {
    const rect = this.renderer.domElement.getBoundingClientRect();
    const ndc = new THREE.Vector2(
      ((event.clientX - rect.left) / rect.width) * 2 - 1,
      -((event.clientY - rect.top) / rect.height) * 2 + 1);
    this.raycaster.setFromCamera(ndc, this.camera);
    const hit = this.raycaster.intersectObjects([...this.meshes.values()], false)[0];
    this.onPick(hit ? hit.object.name : null);
  }

  _resize() {
    const parent = this.renderer.domElement.parentElement;
    const w = parent.clientWidth, h = parent.clientHeight;
    if (!w || !h) return;
    this.renderer.setSize(w, h, false);
    this.camera.aspect = w / h;
    this.camera.updateProjectionMatrix();
  }

  _loop() {
    requestAnimationFrame(() => this._loop());
    this.controls.update();
    this.renderer.render(this.scene, this.camera);
  }
}
