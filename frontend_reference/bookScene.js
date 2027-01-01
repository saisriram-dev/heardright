// HeardRight 3D book. Plain three.js, no React needed.
// const scene = createBookScene(canvasElement)
// scene.setProgress(0..1)   <- drive this with scroll
// scene.flip()              <- plays the page-turning intro once
// scene.speak(0..1)         <- how loud the sound wave is
// scene.dispose()           <- call when the page unmounts
import * as THREE from 'three';

const PAGE_W = 3, PAGE_H = 4.1;
const clamp = (v, a = 0, b = 1) => Math.min(b, Math.max(a, v));
const ease = t => t * t * (3 - 2 * t);
const part = (p, a, b) => ease(clamp((p - a) / (b - a)));
const mix = (a, b, t) => a + (b - a) * t;
const bend = x => 0.34 * Math.sin(Math.PI * Math.pow(clamp(x / PAGE_W), 0.5)) * (1 - 0.3 * x / PAGE_W);

// The graph: [time 0-12, distance 0-100]
const TORTOISE = [[0, 0], [10, 100], [12, 100]];
const HARE = [[0, 0], [3, 60], [10, 60], [11.5, 100], [12, 100]];
const G = { x0: 0.55, x1: 2.65, y0: -1.45, y1: 0.55 };
const toPage = ([t, d]) => {
  const x = mix(G.x0, G.x1, t / 12);
  return new THREE.Vector3(x, mix(G.y0, G.y1, d / 110), bend(x) + 0.03);
};

function pageTexture(withGraph) {
  const c = document.createElement('canvas');
  c.width = 1024; c.height = 1400;
  const g = c.getContext('2d');
  g.fillStyle = '#fdfdfb'; g.fillRect(0, 0, 1024, 1400);
  const px = x => x / PAGE_W * 1024, py = y => (1 - (y + PAGE_H / 2) / PAGE_H) * 1400;
  g.fillStyle = '#17130c';
  if (withGraph) {
    g.font = '800 62px "Anek Telugu", sans-serif';
    g.fillText('తాబేలు, కుందేలు పరుగు', 120, 170);
    g.font = '400 34px "Anek Telugu", sans-serif';
    ['ఈ గ్రాఫ్ కుందేలు, తాబేలు పరుగును చూపిస్తుంది.', 'పందెం దూరం 100 మీటర్లు. కుందేలు మధ్యలో ఆగి', 'విశ్రాంతి తీసుకుంది.'].forEach((t, i) => g.fillText(t, 120, 250 + i * 54));
    const X0 = px(G.x0), X1 = px(G.x1), Y0 = py(G.y0), Y1 = py(G.y1);
    for (let i = 0; i <= 48; i++) { g.strokeStyle = i % 4 ? '#e3e9f6' : '#b9c8ea'; g.lineWidth = i % 4 ? 1 : 2; const x = mix(X0, X1, i / 48); g.beginPath(); g.moveTo(x, Y0); g.lineTo(x, Y1); g.stroke(); }
    for (let i = 0; i <= 44; i++) { g.strokeStyle = i % 4 ? '#e3e9f6' : '#b9c8ea'; g.lineWidth = i % 4 ? 1 : 2; const y = mix(Y0, Y1, i / 44); g.beginPath(); g.moveTo(X0, y); g.lineTo(X1, y); g.stroke(); }
    g.strokeStyle = '#17130c'; g.lineWidth = 6; g.beginPath(); g.moveTo(X0, Y1 - 20); g.lineTo(X0, Y0); g.lineTo(X1 + 20, Y0); g.stroke();
    g.font = '600 26px "Anek Telugu", sans-serif'; g.textAlign = 'right';
    [0, 20, 40, 60, 80, 100].forEach(d => g.fillText(d, X0 - 14, mix(Y0, Y1, d / 110) + 9));
    g.textAlign = 'left'; g.fillText('సమయం', X1 - 90, Y0 + 44);
    g.fillRect(120, 1292, 760, 12); g.fillRect(120, 1326, 560, 12);
  } else {
    for (let i = 0; i < 24; i++) { g.globalAlpha = .82; g.fillRect(110, 190 + i * 46, i % 6 === 5 ? 420 : 760 + (i * 37 % 60), 12); }
    g.globalAlpha = 1; g.fillRect(110, 110, 460, 34);
  }
  const s = g.createLinearGradient(0, 0, 150, 0); s.addColorStop(0, 'rgba(30,20,0,.34)'); s.addColorStop(1, 'rgba(30,20,0,0)');
  g.fillStyle = s; g.fillRect(0, 0, 150, 1400);
  const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = 8; return t;
}

function sheet() { return new THREE.PlaneGeometry(PAGE_W, PAGE_H, 36, 1).translate(PAGE_W / 2, 0, 0); }
// Bends a flat sheet around the spine. turn 0 = lying on the right, 1 = lying on the left.
function pose(geo, turn, lift = 0) {
  const a = turn * Math.PI, p = geo.attributes.position, base = geo.userData.x || (geo.userData.x = Float32Array.from({ length: p.count }, (_, i) => p.getX(i)));
  const curl = Math.sin(a) * 0.9;
  for (let i = 0; i < p.count; i++) {
    const x = base[i], k = x / PAGE_W, aa = a - curl * k * k * .8;
    p.setX(i, x * Math.cos(aa)); p.setZ(i, x * Math.sin(aa) + bend(x) * Math.abs(Math.cos(a)) + lift);
  }
  p.needsUpdate = true; geo.computeVertexNormals();
}

export function createBookScene(canvas) {
  const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: true, powerPreference: 'high-performance' });
  const scene = new THREE.Scene(), camera = new THREE.PerspectiveCamera(30, 1, .1, 60);
  camera.position.set(0, 0, 13);
  const sun = new THREE.DirectionalLight('#ffffff', 2.1); sun.position.set(-3, 5, 7);
  const sky = new THREE.HemisphereLight('#ffffff', '#c9c2b0', 1.5); scene.add(sun, sky);

  const book = new THREE.Group(); scene.add(book);
  const mats = [], mat = o => { const m = new THREE.MeshStandardMaterial({ roughness: .92, side: THREE.DoubleSide, ...o }); m.userData.base = m.color.clone(); mats.push(m); return m; };
  const right = new THREE.Mesh(sheet(), mat({ map: pageTexture(true) })); pose(right.geometry, 0);
  const leftTex = pageTexture(false); leftTex.wrapS = THREE.RepeatWrapping; leftTex.repeat.x = -1;
  const left = new THREE.Mesh(sheet(), mat({ map: leftTex })); pose(left.geometry, 1);
  book.add(right, left);
  // page block and cover
  for (let i = 1; i < 9; i++) for (const side of [0, 1]) { const m = new THREE.Mesh(sheet(), mats[9 + side] || mat({ color: i % 2 ? '#e9e6dc' : '#f7f5ee' })); pose(m.geometry, side, -i * .035); m.scale.set(1 + i * .0022, 1, 1); book.add(m); }
  for (const side of [0, 1]) { const g = new THREE.PlaneGeometry(PAGE_W + .16, PAGE_H + .24, 1, 1).translate((PAGE_W + .16) / 2 * (side ? -1 : 1), 0, -.34); book.add(new THREE.Mesh(g, mat({ color: '#c3123c' }))); }
  // turning leaves for the intro
  const leaves = Array.from({ length: 5 }, (_, i) => { const m = new THREE.Mesh(sheet(), mat({ map: leftTex })); m.userData.t = 0; pose(m.geometry, 0, .012 * (5 - i)); book.add(m); return m; });

  // the two lines, as solid tubes that can draw themselves
  const graph = new THREE.Group(); book.add(graph);
  const tube = (pts, color) => {
    const v = pts.map(toPage), path = new THREE.CurvePath(); for (let i = 1; i < v.length; i++) path.add(new THREE.LineCurve3(v[i - 1], v[i]));
    const geo = new THREE.TubeGeometry(path, 260, .034, 10, false), m = new THREE.Mesh(geo, new THREE.MeshStandardMaterial({ color, roughness: .45, transparent: true }));
    const dot = new THREE.Mesh(new THREE.SphereGeometry(.095, 24, 24), m.material); graph.add(m, dot);
    return { path, m, n: geo.index.count, draw(k) { geo.setDrawRange(0, Math.floor(this.n * k / 60) * 60); path.getPoint(clamp(k, 0, .9999), dot.position); m.material.opacity = this.fade ?? 1; m.visible = dot.visible = (this.fade ?? 1) > .01 && k > .002; } };
  };
  const tortoise = tube(TORTOISE, '#0b6b46'), hare = tube(HARE, '#e11d48');

  // the same lines as dust: can sit on the graph, or fall into a sound wave
  const N = 5200, line = new Float32Array(N * 3), seed = new Float32Array(N * 3), tint = new Float32Array(N * 3);
  const cT = new THREE.Color('#0b6b46'), cH = new THREE.Color('#e11d48');
  for (let i = 0; i < N; i++) {
    const h = i % 2, q = (h ? hare : tortoise).path.getPoint(Math.random() * .9999);
    line.set([q.x + (Math.random() - .5) * .06, q.y + (Math.random() - .5) * .06, q.z + (Math.random() - .5) * .06], i * 3);
    seed.set([Math.random(), Math.random(), Math.random()], i * 3); const c = h ? cH : cT; tint.set([c.r, c.g, c.b], i * 3);
  }
  const dustGeo = new THREE.BufferGeometry();
  dustGeo.setAttribute('position', new THREE.BufferAttribute(line, 3)); dustGeo.setAttribute('aSeed', new THREE.BufferAttribute(seed, 3)); dustGeo.setAttribute('aTint', new THREE.BufferAttribute(tint, 3));
  const u = { uPage: { value: new THREE.Matrix4() }, uMix: { value: 0 }, uShow: { value: 0 }, uTime: { value: 0 }, uLoud: { value: .1 }, uWide: { value: 5 }, uDpr: { value: 1 }, uWhite: { value: 0 }, uY: { value: 0 } };
  const dust = new THREE.Points(dustGeo, new THREE.ShaderMaterial({
    uniforms: u, transparent: true, depthWrite: false,
    vertexShader: `uniform mat4 uPage;uniform float uMix,uTime,uLoud,uWide,uDpr,uY;attribute vec3 aSeed,aTint;varying vec3 vC;varying float vA;
      void main(){ vec3 a=(uPage*vec4(position,1.)).xyz;
        float x=(aSeed.x*2.-1.)*uWide; float env=exp(-x*x/(uWide*uWide*.22));
        float w=sin(x*3.1+uTime*5.)*.5+sin(x*7.3-uTime*7.)*.32+sin(x*13.-uTime*3.)*.18;
        vec3 b=vec3(x, uY+w*env*uLoud*1.5*(aSeed.y*1.2+.1) , 1.5+(aSeed.z-.5)*.2);
        float d=aSeed.y*.35; float k=smoothstep(d,d+.65,uMix);
        vec3 burst=(aSeed-.5)*vec3(5.,4.,4.)*sin(k*3.14159);
        vec3 p=mix(a,b,k)+burst; vec4 mv=viewMatrix*vec4(p,1.); gl_Position=projectionMatrix*mv;
        gl_PointSize=uDpr*mix(3.4,2.5,k)*(13./-mv.z)*(.6+aSeed.z*.8); vC=aTint; vA=.55+.45*aSeed.z; }`,
    fragmentShader: `uniform float uShow,uWhite;varying vec3 vC;varying float vA;void main(){float r=length(gl_PointCoord-.5);if(r>.5)discard;gl_FragColor=vec4(mix(vC,vec3(1.),uWhite),uShow*vA*smoothstep(.5,.28,r));
      #include <colorspace_fragment>
    }`
  })); dust.frustumCulled = false; scene.add(dust);

  // soft shadow under the book
  const sc = document.createElement('canvas'); sc.width = sc.height = 256; const sg = sc.getContext('2d'), rg = sg.createRadialGradient(128, 128, 10, 128, 128, 128); rg.addColorStop(0, 'rgba(40,20,0,.5)'); rg.addColorStop(1, 'rgba(40,20,0,0)'); sg.fillStyle = rg; sg.fillRect(0, 0, 256, 256);
  const shadow = new THREE.Mesh(new THREE.PlaneGeometry(9.4, 6.4), new THREE.MeshBasicMaterial({ map: new THREE.CanvasTexture(sc), transparent: true, depthWrite: false })); shadow.position.set(.1, -.35, -.75); shadow.renderOrder = -1; book.add(shadow);

  let p = 0, smooth = 0, loud = 0, flipT = -1, raf, last = performance.now(), dead = false; const mouse = { x: 0, y: 0 }, m = { x: 0, y: 0 };
  const onMove = e => { mouse.x = e.clientX / innerWidth - .5; mouse.y = e.clientY / innerHeight - .5; };
  addEventListener('pointermove', onMove, { passive: true });
  function resize() {
    const w = canvas.clientWidth || innerWidth, h = canvas.clientHeight || innerHeight, dpr = Math.min(devicePixelRatio || 1, 1.75);
    renderer.setPixelRatio(dpr); renderer.setSize(w, h, false); camera.aspect = w / h; camera.position.z = w / h < 1 ? 20 : 13; camera.updateProjectionMatrix(); u.uDpr.value = dpr; u.uWide.value = Math.min(6, 3.5 * camera.aspect);
  }
  const ro = new ResizeObserver(resize); ro.observe(canvas); resize();

  function frame(now) {
    if (dead) return; raf = requestAnimationFrame(frame);
    const dt = Math.min(.05, (now - last) / 1000); last = now; u.uTime.value += dt;
    smooth += (p - smooth) * Math.min(1, dt * 9); m.x += (mouse.x - m.x) * dt * 4; m.y += (mouse.y - m.y) * dt * 4;
    render(smooth, now / 1000, dt);
  }
  function render(p, time, dt) {
    if (p > .09) flipT = 9;                                  // never leave a page half turned
    // 1 hero, 2 close on the page, 3 eyes shut, 4 question, 5 rebuild, 6 end
    const near = part(p, .10, .24), dark = part(p, .31, .36), dusty = part(p, .30, .335), fall = part(p, .33, .43), build = part(p, .63, .76), light = part(p, .60, .66), out = part(p, .84, .95);
    const wide = camera.aspect < 1 ? .78 : clamp(camera.aspect / 1.6, .7, 1);
    const q = near * (1 - out);
    book.rotation.x = mix(-.92, -.16, q) + m.y * .18 + Math.sin(time * .7) * .02; book.rotation.y = mix(.0, -.30, q) + m.x * .30; book.rotation.z = mix(-.20, .0, q) + mix(0, .2, out);
    const tall = camera.aspect < 1;                          // phones: book sits under the words, not beside them
    book.position.set(mix(0, tall ? -1.15 : 1.72, q) + out * (tall ? 0 : 2.3), mix(-.95, tall ? -1.75 : .05, q) + Math.sin(time * .9) * .06 - out * (tall ? .2 : .75), mix(0, 2.4, q));
    book.scale.setScalar(mix(.98, .98, q) * mix(1, .72, out) * wide);
    const lit = 1 - dark + light; mats.forEach(k => k.color.copy(k.userData.base).multiplyScalar(lit)); shadow.material.opacity = lit * (1 - q * .7); book.visible = lit > .004;
    leaves.forEach((l, i) => { const t = flipT < 0 ? 1 : ease(clamp((flipT - i * .16) / .95)); if (l.userData.t !== t) { l.userData.t = t; pose(l.geometry, t, .01 * (t < .5 ? 5 - i : i) + .004); } l.visible = t < 1; });
    if (flipT >= 0) flipT += dt;
    const first = part(p, .11, .28); hare.fade = tortoise.fade = (1 - dusty) + part(p, .74, .79); const k = p < .5 ? first : part(p, .66, .80);
    tortoise.draw(k); hare.draw(k); graph.position.z = .28 * near * (1 - out);
    graph.updateWorldMatrix(true, false); u.uPage.value.copy(graph.matrixWorld);
    u.uY.value = (camera.aspect < 1 ? -4.3 : -2.35) * part(p, .48, .52);                 // flat line drops to the floor during the question
    u.uMix.value = fall * (1 - build); u.uShow.value = dusty * (1 - part(p, .77, .83)); u.uWhite.value = part(p, .33, .37) * (1 - part(p, .66, .74)); u.uLoud.value += (.05 + loud - u.uLoud.value) * .12;
    renderer.render(scene, camera);
  }
  raf = requestAnimationFrame(frame);
  return {
    setProgress(v) { p = clamp(v); }, jump(v) { p = smooth = clamp(v); }, speak(v) { loud = v; }, flip() { flipT = 0; },
    dispose() { dead = true; cancelAnimationFrame(raf); ro.disconnect(); removeEventListener('pointermove', onMove); scene.traverse(o => { o.geometry?.dispose(); o.material?.map?.dispose(); o.material?.dispose?.(); }); renderer.dispose(); }
  };
}
