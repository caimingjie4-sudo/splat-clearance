'use strict';

const SpatialView = (() => {
  const add = (a, b) => [a[0] + b[0], a[1] + b[1], a[2] + b[2]];
  const sub = (a, b) => [a[0] - b[0], a[1] - b[1], a[2] - b[2]];
  const mul = (a, s) => [s * a[0], s * a[1], s * a[2]];
  const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
  const cross = (a, b) => [
    a[1] * b[2] - a[2] * b[1],
    a[2] * b[0] - a[0] * b[2],
    a[0] * b[1] - a[1] * b[0],
  ];
  const unit = (a) => mul(a, 1 / (Math.hypot(...a) || 1));
  const clamp = (x, a, b) => Math.min(b, Math.max(a, x));
  const mix = (a, b, t) => add(a, mul(sub(b, a), t));
  const rgb = (hex) => [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255);
  const css = (c) => 'rgb(' + c.map((v) => Math.round(clamp(v, 0, 1) * 255)).join(',') + ')';
  const Y = [0, 1, 0];
  const TAU = Math.PI * 2;

  function boxPoint(box, v) {
    let p = box.center;
    for (let j = 0; j < 3; j++) p = add(p, mul(box.axes[j], box.half_extents[j] * v[j]));
    return p;
  }

  function corners(box) {
    return Array.from({ length: 8 }, (_, i) =>
      boxPoint(box, [i & 1 ? 1 : -1, i & 2 ? 1 : -1, i & 4 ? 1 : -1]),
    );
  }

  function range(scene) {
    const lo = [Infinity, Infinity, Infinity],
      hi = [-Infinity, -Infinity, -Infinity];
    function include(p, r = 0) {
      for (let j = 0; j < 3; j++) {
        lo[j] = Math.min(lo[j], p[j] - r);
        hi[j] = Math.max(hi[j], p[j] + r);
      }
    }
    scene.scene.forEach((o) =>
      (o.type === 'box' ? corners(o) : o.vertices).forEach((p) => include(p)),
    );
    for (const m of scene.motions)
      for (const f of m.frames)
        for (const p of scene.body) {
          include(f.joints[p.a], p.radius);
          include(f.joints[p.b], p.radius);
        }
    return {
      center: mix(lo, hi, 0.5),
      size: Math.max(0.0001, Math.hypot(...sub(hi, lo))),
      bottom: lo[1],
    };
  }

  function skin(id, highlighted) {
    if (highlighted) return rgb('#ff6628');
    if (id === 'head' || id === 'neck' || id.endsWith('_hand')) return rgb('#efd3b0');
    if (id.includes('foot')) return rgb('#162e36');
    if (/shin|thigh|hips/.test(id)) return rgb('#254154');
    if (id === 'shoulders' || id === 'chest') return rgb('#167476');
    return rgb('#115e63');
  }

  const unitCircles = new Map();
  function cylinderProfile(sides, rings) {
    const key = sides + '-' + rings;
    if (!unitCircles.has(key)) {
      const rows = [];
      for (let row = 0; row <= 2 * rings + 1; row++) {
        const pitch = ((row <= rings ? row - rings : row - rings - 1) * Math.PI) / (2 * rings);
        rows.push(
          Array.from({ length: sides + 1 }, (_, i) => {
            const angle = (TAU * i) / sides;
            return [
              Math.sin(angle) * Math.cos(pitch),
              Math.sin(pitch),
              Math.cos(angle) * Math.cos(pitch),
            ];
          }),
        );
      }
      unitCircles.set(key, rows);
    }
    return unitCircles.get(key);
  }
  function capsule(buf, offset, p, q, r, col, name) {
    const d = sub(q, p);
    const axis = Math.hypot(...d) > 1e-10 ? unit(d) : Y;
    const right = unit(cross(axis, Math.abs(axis[1]) > 0.94 ? [0, 0, 1] : Y));
    const forward = cross(axis, right);
    const head = name === 'head';
    const sides = head ? 36 : 24,
      rings = head ? 12 : 7;
    const profile = cylinderProfile(sides, rings);
    const hair = rgb('#1a3340');
    const write = (v) => {
      buf.set(v, offset);
      offset += 9;
    };
    let last;
    for (let row = 0; row <= 2 * rings + 1; row++) {
      const begin = row <= rings;
      const ring = [];
      for (let i = 0; i <= sides; i++) {
        const [x, y, z] = profile[row][i];
        const n = add(mul(axis, y), add(mul(right, x), mul(forward, z)));
        const v = add(begin ? p : q, mul(n, r));
        let c = col;
        if (head && col[1] > 0.6) {
          c = mix(col, hair, clamp((n[1] - 0.32 - 0.42 * n[2] + 0.04 * n[0]) * 8 + 0.5, 0, 1));
        }
        ring.push([v[0], v[1], v[2], n[0], n[1], n[2], c[0], c[1], c[2]]);
        if (i && last) {
          write(last[i - 1]);
          write(last[i]);
          write(ring[i]);
          write(last[i - 1]);
          write(ring[i]);
          write(ring[i - 1]);
        }
      }
      last = ring;
    }
    return offset;
  }

  function quad(buf, a, b, c, d, n, col) {
    for (const p of [a, b, c, a, c, d]) buf.push(...p, ...n, ...col);
  }

  // All cabinet details are coplanar colour patches. They do not expand the boxes.
  function boxFaces(box, demo, emit) {
    const col = rgb(box.color);
    for (let i = 0; i < 3; i++)
      for (const side of [-1, 1]) {
        const a = i === 0 ? 2 : 0,
          b = i === 1 ? 2 : 1;
        const n = mul(box.axes[i], side);
        const map = (u, v) => {
          const local = [0, 0, 0];
          local[i] = side;
          local[a] = 2 * u - 1;
          local[b] = 2 * v - 1;
          return boxPoint(box, local);
        };
        const rect = (x, y, w, h, tint) =>
          emit(map(x, y), map(x + w, y), map(x + w, y + h), map(x, y + h), n, tint);
        if (!demo || i === 1) {
          rect(
            0,
            0,
            1,
            1,
            demo && side > 0 ? mix(col, [1, 0.98, 0.92], box.id === 'island' ? 0.32 : 0.19) : col,
          );
          continue;
        }
        const W = 2 * box.half_extents[a],
          H = 2 * box.half_extents[b];
        const head = 1 - 0.046 / H,
          foot = 0.063 / H;
        const dark = mul(col, 0.58);
        rect(0, 0, 1, foot, mul(col, 0.49));
        rect(0, head, 1, 1 - head, mix(col, [1, 0.98, 0.92], 0.16));
        rect(0, head - 0.009, 1, 0.009, dark);
        const high = head - 0.009 - foot;
        const slats = box.id === 'screen' || (box.id === 'island' && i === 2);
        const k = Math.max(1, Math.round(W / (slats ? 0.055 : 0.43)));
        for (let j = 0; j < k; j++) {
          const x = j / k,
            width = 1 / k;
          const seam = Math.min(width * 0.14, 0.004 / W);
          const tint = mul(col, 0.99 + 0.024 * Math.sin(14.1 * j));
          rect(x, foot, seam, high, slats ? mul(col, 0.82) : dark);
          if (slats) {
            rect(x + seam, foot, width - seam, high, tint);
          } else {
            const across = x + seam,
              w = width - seam;
            const mid = box.id === 'cabinet' ? 0.74 : 0.66;
            const f = foot + high * mid;
            const strip = 0.008 / H;
            rect(
              across,
              foot,
              w,
              high * mid,
              dark.map((v) => v * 1.68),
            );
            rect(across, f, w, strip, dark);
            if (W > 0.36) {
              const top = foot + high * 0.91,
                g = mul(col, 0.4);
              const h = 0.012 / H;
              rect(across, f + strip, w, top - f - strip, tint);
              rect(across, top, w * 0.31, h, tint);
              rect(across + 0.31 * w, top, w * 0.38, h, g);
              rect(across + 0.69 * w, top, w * 0.31, h, tint);
              rect(across, top + h, w, foot + high - top - h, tint);
            } else {
              rect(across, f + strip, w, high * (1 - mid) - strip, tint);
            }
          }
        }
      }
  }

  function makeObjects(report, demo) {
    const buffer = [];
    report.scene.forEach((o) => {
      if (o.type === 'box') boxFaces(o, demo, (...args) => quad(buffer, ...args));
      else {
        const color = rgb(o.color);
        for (const f of o.faces) {
          const [a, b, c] = f.map((i) => o.vertices[i]);
          const n = unit(cross(sub(b, a), sub(c, a)));
          buffer.push(...a, ...n, ...color, ...b, ...n, ...color, ...c, ...n, ...color);
        }
      }
    });
    return new Float32Array(buffer);
  }

  function makeBody(report, frame, active, buffer) {
    if (!buffer) {
      const quads = report.body.reduce((n, p) => n + (p.id === 'head' ? 36 * 25 : 24 * 15), 0);
      buffer = new Float32Array(quads * 6 * 9);
    }
    let offset = 0;
    for (const p of report.body) {
      offset = capsule(
        buffer,
        offset,
        frame.joints[p.a],
        frame.joints[p.b],
        p.radius,
        skin(p.id, p.id === active),
        p.id,
      );
    }
    return buffer;
  }

  function pathTriangles(view) {
    const pts = view.data.motion.frames.map((f) => f.joints.pelvis || f.joints[view.report.body[0].a]);
    const buf = [];
    const at = (p) => [p[0], view.ground + 0.00005 * view.extent.size, p[2]];
    let traveled = 0;
    for (let i = 1; i < pts.length; i++) {
      const p = at(pts[i - 1]),
        q = at(pts[i]);
      const length = Math.hypot(...sub(q, p));
      const dash = 0.033 * view.extent.size;
      if (!length) continue;
      const n = mul(unit(cross(sub(q, p), Y)), 0.0018 * view.extent.size);
      const num = Math.min(250, Math.ceil(length / (dash / 8)));
      for (let j = 0; j < num; j++) {
        const a = mix(p, q, j / num),
          b = mix(p, q, (j + 1) / num);
        if ((traveled + (length * j) / num) % dash < dash * 0.56) {
          quad(buf, sub(a, n), add(a, n), add(b, n), sub(b, n), Y, [0.2, 0.48, 0.49]);
        }
      }
      traveled += length;
    }
    return new Float32Array(buf);
  }

  const common = 'uniform vec3 rightDir,upDir,eyeDir,target,halfSpan;\n';
  const projection =
    common +
    'vec3 place(vec3 p){vec3 v=p-target;return vec3(dot(v,rightDir),dot(v,upDir),-dot(v,eyeDir))/halfSpan;}\n';
  const glslVersion = '#version 300 es\nprecision highp float;\n';
  const materialVS =
    glslVersion +
    projection +
    'layout(location=0) in vec3 point; layout(location=1) in vec3 normal; layout(location=2) in vec3 color;\n' +
    'out vec3 N,C,P; void main(){N=normal; C=color; P=point;gl_Position=vec4(place(point),1.0);}';
  const materialFS =
    glslVersion +
    'uniform vec3 eyeDir;in vec3 N,C,P;out vec4 frag;\n' +
    'void main(){vec3 n=normalize(N); if(dot(n,eyeDir)<0.) n=-n;\n' +
    'vec3 L=normalize(vec3(-.55,.98,.39)); float k=max(0.,dot(n,L));\n' +
    'float hemi=.7+.15*n.y; float rim=pow(1.-max(dot(n,eyeDir),0.),3.);\n' +
    'float spec=pow(max(0.,dot(n,normalize(L+eyeDir))),38.);\n' +
    'vec3 c=C*(hemi+.245*k)+vec3(.025,.036,.04)+.085*rim+.085*spec;\n' +
    'frag=vec4(clamp(c,0.,1.),1.);}';
  const floorVS =
    glslVersion +
    'out vec2 uv;void main(){uv=vec2(gl_VertexID==1?3.:-1.,gl_VertexID==2?3.:-1.);gl_Position=vec4(uv,0.,1.);}';
  const floorFS =
    glslVersion +
    common +
    'in vec2 uv;out vec4 frag;uniform float ground,cell,extent; uniform vec2 origin;\n' +
    'uniform vec4 shadow[8];uniform vec2 turn[8];uniform int boxes;uniform vec3 feet[2];\n' +
    'float grid(vec2 p){vec2 q=abs(fract(p-.5)-.5)/max(fwidth(p),vec2(.0001));return 1.-min(1.,min(q.x,q.y));}\n' +
    'void main(){vec3 x=target+uv.x*rightDir*halfSpan.x+uv.y*upDir*halfSpan.y;\n' +
    'vec2 p=(x+eyeDir*((ground-x.y)/eyeDir.y)).xz; vec2 loc=(p-origin)/extent;\n' +
    'float v=length(loc); float fade=1.-smoothstep(.28,.95,v);\n' +
    'vec3 bg=mix(vec3(.953,.964,.955),vec3(.886,.912,.901),min(1.,.83*length(uv)+.13*uv.y));\n' +
    'float g=grid(p/cell)*.034+grid(p/(cell*5.))*.048; bg-=g*fade;\n' +
    'float ao=0.; for(int i=0;i<8;i++){ if(i>=boxes)break;vec2 b=turn[i];vec2 q=p-shadow[i].xy;\n' +
    'mat2 m=mat2(b.x,-b.y,b.y,b.x);vec2 s=shadow[i].zw;\n' +
    'float d=length(max(abs(m*q)-s,0.))/extent; float soft=length(max(abs(m*(q+vec2(-.022,.019)*extent))-s,0.))/extent;\n' +
    'ao+=.18*exp(-d*98.)+.11*exp(-soft*25.);}\n' +
    'for(int i=0;i<2;i++){vec3 f=feet[i];vec2 d=(p-f.xy)/extent;ao+=max(0.,f.z)*(.27*exp(-length(d*vec2(1.4,.65))*74.)+.09*exp(-length(d)*17.));}\n' +
    'bg*=1.-min(.48,ao)*vec3(.97,.92,.9);frag=vec4(bg,1.);}';

  const splatVS =
    glslVersion +
    projection +
    'layout(location=0) in vec3 pos;layout(location=1) in vec4 color;\n' +
    'layout(location=2) in vec3 a;layout(location=3) in vec3 b;layout(location=4) in vec3 c;\n' +
    'uniform float pixel;out vec4 tint;out vec2 offset;\n' +
    'void main(){vec3 X=vec3(dot(a,rightDir),dot(b,rightDir),dot(c,rightDir));\n' +
    'vec3 Y=vec3(dot(a,upDir),dot(b,upDir),dot(c,upDir));float xx=dot(X,X)+pixel*pixel;\n' +
    'float yy=dot(Y,Y)+pixel*pixel;float xy=dot(X,Y);float l=sqrt(xx);float m=xy/l;\n' +
    'float n=sqrt(max(pixel*pixel,yy-m*m));vec3 center=place(pos);\n' +
    'offset=2.9*vec2((gl_VertexID&1)==0?-1.:1.,(gl_VertexID&2)==0?-1.:1.);\n' +
    'center.xy+=vec2(offset.x*l,offset.x*m+offset.y*n)/halfSpan.xy;\n' +
    'gl_Position=vec4(center,1.);tint=color;}';
  const splatFS =
    glslVersion +
    'in vec4 tint;in vec2 offset;out vec4 frag;void main(){float r=dot(offset,offset);if(r>8.41)discard;frag=vec4(tint.rgb,tint.a*exp(-0.5*r));}';

  function splatRecords(items) {
    const raw = new Float32Array(items.length * 16);
    items.forEach((v, i) => {
      const [px, py, pz, r, g, b, a, sx, sy, sz, w, x, y, z] = v;
      raw.set(
        [
          px,
          py,
          pz,
          r / 255,
          g / 255,
          b / 255,
          a,
          (1 - 2 * (y * y + z * z)) * sx,
          2 * (x * y + w * z) * sx,
          2 * (x * z - w * y) * sx,
          2 * (x * y - w * z) * sy,
          (1 - 2 * (x * x + z * z)) * sy,
          2 * (y * z + w * x) * sy,
          2 * (x * z + w * y) * sz,
          2 * (y * z - w * x) * sz,
          (1 - 2 * (x * x + y * y)) * sz,
        ],
        16 * i,
      );
    });
    return raw;
  }

  function gpu(canvas, view) {
    const gl = canvas.getContext('webgl2', {
      alpha: false,
      antialias: true,
      preserveDrawingBuffer: true,
    });
    if (!gl) return null;

    function program(vertex, fragment) {
      const id = gl.createProgram();
      for (const [kind, text] of [
        [gl.VERTEX_SHADER, vertex],
        [gl.FRAGMENT_SHADER, fragment],
      ]) {
        const shader = gl.createShader(kind);
        gl.shaderSource(shader, text);
        gl.compileShader(shader);
        if (!gl.getShaderParameter(shader, gl.COMPILE_STATUS))
          throw new Error(gl.getShaderInfoLog(shader));
        gl.attachShader(id, shader);
        gl.deleteShader(shader);
      }
      gl.linkProgram(id);
      if (!gl.getProgramParameter(id, gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(id));
      const loc = {};
      for (let i = 0; i < gl.getProgramParameter(id, gl.ACTIVE_UNIFORMS); i++) {
        const name = gl.getActiveUniform(id, i).name;
        loc[name.split('[')[0]] = gl.getUniformLocation(id, name);
      }
      return () => {
        gl.useProgram(id);
        gl.uniform3fv(loc.eyeDir, view.eye);
        gl.uniform3fv(loc.rightDir, view.right);
        gl.uniform3fv(loc.upDir, view.up);
        gl.uniform3fv(loc.target, view.center);
        gl.uniform3fv(loc.halfSpan, view.spans);
        return loc;
      };
    }

    const floor = program(floorVS, floorFS);
    const material = program(materialVS, materialFS);
    const splat = view.preview ? program(splatVS, splatFS) : null;
    function batch(data, layout = [3, 3, 3], divisor = 0) {
      const buffer = gl.createBuffer(),
        vao = gl.createVertexArray();
      gl.bindVertexArray(vao);
      const stride = layout.reduce((a, b) => a + b, 0);
      gl.bindBuffer(gl.ARRAY_BUFFER, buffer);
      gl.bufferData(gl.ARRAY_BUFFER, data, gl.STATIC_DRAW);
      let size = data.length / stride;
      let offset = 0;
      layout.forEach((n, i) => {
        gl.enableVertexAttribArray(i);
        gl.vertexAttribPointer(i, n, gl.FLOAT, false, 4 * stride, 4 * offset);
        gl.vertexAttribDivisor(i, divisor);
        offset += n;
      });
      gl.bindVertexArray(null);
      return {
        update(d) {
          gl.bindBuffer(gl.ARRAY_BUFFER, buffer);
          gl.bufferData(gl.ARRAY_BUFFER, d, gl.DYNAMIC_DRAW);
          size = d.length / stride;
        },
        draw() {
          gl.bindVertexArray(vao);
          if (divisor) gl.drawArraysInstanced(gl.TRIANGLE_STRIP, 0, 4, size);
          else gl.drawArrays(gl.TRIANGLES, 0, size);
          gl.bindVertexArray(null);
        },
      };
    }

    const props = batch(makeObjects(view.report, view.demo));
    const body = batch(new Float32Array()),
      path = batch(new Float32Array());
    const source = view.preview ? splatRecords(view.preview.items) : null;
    const ordered = source ? new Float32Array(source.length) : null;
    const cloud = source ? batch(source, [3, 4, 3, 3, 3], 1) : null;
    const sorted = source ? Array.from({ length: source.length / 16 }, (_, i) => i) : null;
    const z = source ? new Float64Array(sorted.length) : null;
    let lastAngle = null,
      prevFrame = null,
      prevPart = '',
      prevMotion = null;
    const boxes = view.report.scene
      .filter(
        (o) =>
          o.type === 'box' &&
          Math.abs(o.axes[1][1]) > 0.999 &&
          o.center[1] - o.half_extents[1] - view.ground < view.extent.size * 0.045,
      )
      .slice(0, 8);
    const shadows = boxes.flatMap((o) => [
      o.center[0],
      o.center[2],
      o.half_extents[0],
      o.half_extents[2],
    ]);
    const rotations = boxes.flatMap((o) => [o.axes[0][0], o.axes[0][2]]);
    return () => {
      const { frame, motion, item } = view.data;
      if (prevFrame !== frame || prevPart !== item.part) {
        view.bodyMesh = makeBody(view.report, frame, item.part, view.bodyMesh);
        body.update(view.bodyMesh);
        prevFrame = frame;
        prevPart = item.part;
      }
      if (prevMotion !== motion) {
        path.update(pathTriangles(view));
        prevMotion = motion;
      }
      gl.viewport(0, 0, canvas.width, canvas.height);
      gl.clearColor(0.94, 0.96, 0.95, 1);
      gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
      const loc = floor();
      gl.uniform1f(loc.ground, view.ground);
      gl.uniform1f(loc.cell, view.cell);
      gl.uniform1f(loc.extent, view.extent.size);
      gl.uniform2f(loc.origin, view.extent.center[0], view.extent.center[2]);
      gl.uniform1i(loc.boxes, boxes.length);
      if (boxes.length) {
        gl.uniform4fv(loc.shadow, shadows);
        gl.uniform2fv(loc.turn, rotations);
      }
      gl.uniform3fv(
        loc.feet,
        ['left_foot', 'right_foot'].flatMap((k) => {
          const p = frame.joints[k];
          return p
            ? [p[0], p[2] - 0.055, clamp(1 - (p[1] - view.ground - 0.055) / 0.3, 0, 1)]
            : [0, 0, 0];
        }),
      );
      gl.disable(gl.DEPTH_TEST);
      gl.drawArrays(gl.TRIANGLES, 0, 3);
      gl.enable(gl.DEPTH_TEST);
      gl.depthFunc(gl.LEQUAL);
      material();
      if (view.showPath) path.draw();
      if (view.mode === 'solid' || !source) props.draw();
      body.draw();
      if (view.mode === 'splats' && source) {
        const angle = view.eye.join(',');
        if (lastAngle !== angle) {
          const [a, b, c] = view.eye;
          for (let i = 0; i < sorted.length; i++)
            z[i] = source[16 * i] * a + source[16 * i + 1] * b + source[16 * i + 2] * c;
          sorted.sort((i, j) => z[i] - z[j] || i - j);
          sorted.forEach((index, i) =>
            ordered.set(source.subarray(index * 16, index * 16 + 16), i * 16),
          );
          cloud.update(ordered);
          lastAngle = angle;
        }
        const uniforms = splat();
        gl.uniform1f(uniforms.pixel, 0.36 / (view.mag * view.ratio));
        gl.enable(gl.BLEND);
        gl.blendFunc(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA);
        gl.depthMask(false);
        cloud.draw();
        gl.depthMask(true);
        gl.disable(gl.BLEND);
      }
    };
  }

  // A projection fallback keeps the numeric inspection usable without WebGL2.
  function flat(canvas, view) {
    const ctx = canvas.getContext('2d');
    return () => {
      const { frame, item, motion } = view.data;
      const { width: w, height: h, ratio } = view;
      ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
      ctx.lineCap = 'butt';
      ctx.fillStyle = '#e8eeeb';
      ctx.fillRect(0, 0, Math.ceil(w), Math.ceil(h));
      const primitives = [];
      const project = (p) => view.project(p);
      ctx.lineWidth = 0.7;
      ctx.strokeStyle = '#d7dfdb';
      const { center: c, size: e } = view.extent;
      function line(a, b) {
        const p = project(a),
          q = project(b);
        ctx.beginPath();
        ctx.moveTo(p.x, p.y);
        ctx.lineTo(q.x, q.y);
        ctx.stroke();
      }
      const step = Math.max(view.cell, e / 80);
      for (let j = -50; j <= 50; j++) {
        line([c[0] + step * j, view.ground, c[2] - e], [c[0] + step * j, view.ground, c[2] + e]);
        line([c[0] - e, view.ground, c[2] + step * j], [c[0] + e, view.ground, c[2] + step * j]);
      }
      if (view.showPath) {
        ctx.lineWidth = 2;
        ctx.strokeStyle = '#42847a';
        ctx.setLineDash([6, 5]);
        ctx.beginPath();
        for (const f of motion.frames) {
          const pos = f.joints.pelvis || f.joints[view.report.body[0].a];
          const p = project([pos[0], view.ground, pos[2]]);
          ctx.lineTo(p.x, p.y);
        }
        ctx.stroke();
        ctx.setLineDash([]);
      }
      function polygon(ps, n, col) {
        const pts = ps.map(project);
        const z = pts.reduce((a, b) => a + b.z, 0) / pts.length;
        const shade = css(mul(col, 0.79 + 0.24 * Math.abs(dot(n, [-0.4, 0.82, 0.4]))));
        primitives.push([
          z,
          () => {
            ctx.fillStyle = ctx.strokeStyle = shade;
            ctx.lineWidth = 0.8;
            ctx.beginPath();
            pts.forEach((p) => ctx.lineTo(p.x, p.y));
            ctx.closePath();
            ctx.fill();
            ctx.stroke();
          },
        ]);
      }
      if (view.preview && view.mode === 'splats') {
        for (const v of view.preview.items) {
          const p = project(v);
          const rad = Math.max(1, 1.45 * Math.max(...v.slice(7, 10)) * view.mag);
          primitives.push([
            p.z,
            () => {
              ctx.fillStyle = 'rgba(' + v.slice(3, 7).join(',') + ')';
              ctx.beginPath();
              ctx.arc(p.x, p.y, rad, 0, TAU);
              ctx.fill();
            },
          ]);
        }
      } else
        for (const o of view.report.scene) {
          if (o.type === 'box')
            boxFaces(o, view.demo, (a, b, c, d, n, col) => {
              if (dot(n, view.eye) > 0) polygon([a, b, c, d], n, col);
            });
          else {
            const stride = Math.max(1, Math.ceil(o.faces.length / 50000));
            for (let i = 0; i < o.faces.length; i += stride) {
              const [a, b, c] = o.faces[i].map((k) => o.vertices[k]);
              polygon([a, b, c], unit(cross(sub(b, a), sub(c, a))), rgb(o.color));
            }
          }
        }
      for (const part of view.report.body) {
        const a = project(frame.joints[part.a]),
          b = project(frame.joints[part.b]);
        primitives.push([
          (a.z + b.z) * 0.5 + part.radius * 0.32,
          () => {
            ctx.lineWidth = part.radius * view.mag * 2;
            ctx.lineCap = 'round';
            ctx.strokeStyle = css(skin(part.id, part.id === item.part));
            ctx.beginPath();
            ctx.moveTo(a.x, a.y);
            ctx.lineTo(b.x + 0.0001, b.y);
            ctx.stroke();
          },
        ]);
      }
      primitives.sort((a, b) => a[0] - b[0]).forEach((p) => p[1]());
    };
  }

  class View {
    constructor(canvas, labels, bundle) {
      this.canvas = canvas;
      this.labels = labels;
      this.report = bundle.report;
      this.demo = bundle.demo;
      this.preview = bundle.splats;
      this.mode = 'solid';
      this.showPath = true;
      this.wire = false;
      this.extent = range(this.report);
      this.ground = this.demo ? 0 : this.extent.bottom - 0.003 * this.extent.size;
      this.home();
      try {
        this.render = gpu(this.canvas, this);
      } catch (e) {
        this.render = null;
      }
      this.engine = this.render ? 'WebGL 2' : '2D';
      if (!this.render) {
        const replacement = canvas.cloneNode(false);
        canvas.replaceWith(replacement);
        this.canvas = replacement;
        this.render = flat(replacement, this);
      }
      this.events();
      this.resize = new ResizeObserver(() => this.draw());
      this.resize.observe(this.canvas);
    }

    home(top = false) {
      this.yaw = top ? 0 : this.demo ? -0.24 : -0.59;
      this.pitch = top ? Math.PI / 2 : this.demo ? 0.455 : 0.46;
      this.zoom = this.demo && !top ? 1.18 : 1;
      this.center = this.demo ? [0, 0.82, -0.09] : this.extent.center.slice();
      this.draw();
    }

    focus() {
      const { body, scene } = this.data.item;
      this.center = mix(body, scene, 0.5);
      const size = this.demo ? 4 : this.extent.size;
      this.zoom = clamp(size / Math.max(size * 0.12, Math.hypot(...sub(body, scene)) * 3), 1.25, 8);
      this.draw();
    }

    magnify(ratio) {
      this.zoom = clamp(this.zoom * ratio, 0.28, 36);
      this.draw();
    }

    events() {
      const el = this.canvas;
      const pointers = new Map();
      const distance = () => Math.hypot(...sub(...Array.from(pointers.values())));
      el.addEventListener('pointerdown', (e) => {
        el.setPointerCapture(e.pointerId);
        pointers.set(e.pointerId, [e.clientX, e.clientY, 0]);
        el.classList.add('drag');
      });
      el.addEventListener('pointermove', (e) => {
        if (!pointers.has(e.pointerId)) return;
        const [x, y] = pointers.get(e.pointerId);
        const initial = pointers.size === 2 ? distance() : 0;
        pointers.set(e.pointerId, [e.clientX, e.clientY, 0]);
        if (initial > 0) return this.magnify(distance() / initial);
        if (e.shiftKey || e.buttons > 1) {
          this.center = add(
            this.center,
            add(mul(this.right, (x - e.clientX) / this.mag), mul(this.up, (e.clientY - y) / this.mag)),
          );
        } else {
          this.yaw -= (e.clientX - x) * 0.009;
          this.pitch = clamp(this.pitch + (e.clientY - y) * 0.008, 0.035, Math.PI / 2);
        }
        this.draw();
      });
      for (const key of ['pointerup', 'pointercancel', 'lostpointercapture'])
        el.addEventListener(key, (e) => {
          pointers.delete(e.pointerId);
          if (!pointers.size) el.classList.remove('drag');
        });
      el.addEventListener('contextmenu', (e) => e.preventDefault());
      el.addEventListener(
        'wheel',
        (e) => {
          e.preventDefault();
          this.magnify(Math.exp(-clamp(e.deltaY, -300, 300) * 0.0016));
        },
        { passive: false },
      );
      el.addEventListener('dblclick', () => this.home());
      el.addEventListener('keydown', (e) => {
        const k = e.key;
        if (!['ArrowLeft', 'ArrowRight', 'ArrowUp', 'ArrowDown', '+', '=', '-', 'Home'].includes(k))
          return;
        e.preventDefault();
        e.stopPropagation();
        if (k === 'Home') return this.home();
        if (['+', '=', '-'].includes(k)) return this.magnify(k === '-' ? 0.8 : 1.25);
        if (k === 'ArrowLeft' || k === 'ArrowRight') this.yaw += k === 'ArrowLeft' ? 0.14 : -0.14;
        else this.pitch = clamp(this.pitch + (k === 'ArrowUp' ? 0.1 : -0.1), 0.035, Math.PI / 2);
        this.draw();
      });
      el.addEventListener('webglcontextlost', (e) => e.preventDefault());
      el.addEventListener('webglcontextrestored', () => {
        this.render = gpu(el, this);
        this.draw();
      });
    }

    project(point) {
      const a = sub(point, this.center);
      return {
        x: this.width / 2 + dot(a, this.right) * this.mag,
        y: this.height / 2 - dot(a, this.up) * this.mag,
        z: dot(a, this.eye),
      };
    }

    set(data) {
      this.data = data;
      this.draw();
    }

    draw() {
      if (!this.data || this.scheduled) return;
      this.scheduled = requestAnimationFrame(() => {
        this.scheduled = 0;
        this.paint();
      });
    }

    paint() {
      const rect = this.canvas.getBoundingClientRect();
      if (!rect.width || !rect.height) return;
      const ratio = (this.ratio = Math.min(2, devicePixelRatio || 1));
      const w = (this.width = rect.width),
        h = (this.height = rect.height);
      for (const el of [this.canvas, this.labels]) {
        if (el.width !== Math.round(w * ratio)) el.width = Math.round(w * ratio);
        if (el.height !== Math.round(h * ratio)) el.height = Math.round(h * ratio);
      }
      const { yaw, pitch } = this;
      this.eye = [Math.sin(yaw) * Math.cos(pitch), Math.sin(pitch), Math.cos(yaw) * Math.cos(pitch)];
      this.right = [Math.cos(yaw), 0, -Math.sin(yaw)];
      this.up = cross(this.eye, this.right);
      const span = this.extent.size;
      this.mag =
        this.zoom *
        (this.demo
          ? Math.min(w / (span * 0.8), h / (span * (pitch > 1.3 ? 0.93 : 0.755)))
          : Math.min(w, h) / (1.18 * span));
      this.spans = [w / (2 * this.mag), h / (2 * this.mag), span * 6];
      const ideal = 17 / this.mag,
        base = Math.pow(10, Math.floor(Math.log10(ideal)));
      this.cell = base * ([1, 2, 5, 10].find((n) => n * base >= ideal) || 10);
      this.render();
      this.annotate();
    }

    annotate() {
      const ctx = this.labels.getContext('2d');
      const { width: w, height: h, ratio } = this;
      ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
      ctx.clearRect(0, 0, w, h);
      const { item, label, tint } = this.data;
      const line = (a, b, col, size) => {
        ctx.lineWidth = size;
        ctx.strokeStyle = col;
        ctx.beginPath();
        ctx.moveTo(a.x, a.y);
        ctx.lineTo(b.x, b.y);
        ctx.stroke();
      };
      ctx.lineJoin = 'round';
      ctx.lineCap = 'round';
      if (this.wire)
        for (const o of this.report.scene) {
          const stroke = o.id === item.obstacle ? 'rgba(180,83,28,.84)' : 'rgba(20,61,69,.5)';
          if (o.type === 'box') {
            const pts = corners(o).map((p) => this.project(p));
            for (let i = 0; i < 8; i++)
              for (const bit of [1, 2, 4]) if (!(i & bit)) line(pts[i], pts[i | bit], stroke, 1.1);
          } else {
            const hit = this.data.frame.by_object.find((m) => m.obstacle === o.id);
            const face = o.faces[hit.face];
            const pts = face.map((i) => this.project(o.vertices[i]));
            for (let i = 0; i < 3; i++) line(pts[i], pts[(i + 1) % 3], stroke, 2);
          }
        }
      const A = this.project(item.body),
        B = this.project(item.scene);
      const mid = { x: (A.x + B.x) / 2, y: (A.y + B.y) / 2 };
      const circle = (p, r, c) => {
        ctx.fillStyle = c;
        ctx.beginPath();
        ctx.arc(p.x, p.y, r, 0, TAU);
        ctx.fill();
      };
      if (mid.x >= -30 && mid.x < w + 30 && mid.y >= -30 && mid.y < h + 30) {
        const dark = '#1a3337';
        const s = w < 520 ? 1 : 1.13;
        ctx.font = '600 ' + Math.round(s * 12) + 'px "Segoe UI", Arial, sans-serif';
        const width = ctx.measureText(label).width + 31;
        const top = this.mode === 'splats' || this.engine === '2D' ? 100 : 74;
        const below = mid.y < h * 0.34 || (w < 520 && mid.y < h * 0.57);
        const y = clamp(mid.y + (below ? 62 : -(w < 520 ? 56 : 82)), top, h - 57);
        const end = y < 220 ? w - (w < 550 ? 52 : 69) : w - 12;
        const lr = mid.x + width + 18 > end ? -1 : 1;
        const x = clamp(
          mid.x + (lr === 1 ? (w < 520 ? 42 : 95) : -(w < 520 ? 42 : 95) - width),
          12,
          end - width,
        );
        const corner = { x: lr === 1 ? x : x + width, y: y };
        const bend = { x: corner.x - lr * 18, y };
        for (const [color, size] of [
          ['rgba(255,255,255,.88)', 3.7],
          [dark, 1.2],
        ]) {
          line(mid, bend, color, size);
          line(bend, corner, color, size);
        }
        ctx.save();
        ctx.shadowColor = 'rgba(33,51,50,.17)';
        ctx.shadowBlur = 12;
        ctx.shadowOffsetY = 3;
        ctx.fillStyle = '#fff';
        ctx.beginPath();
        ctx.roundRect(x, y - 15, width, 30, 7);
        ctx.fill();
        ctx.restore();
        circle({ x: x + 13, y: y }, 4, tint);
        ctx.fillStyle = dark;
        ctx.textBaseline = 'middle';
        ctx.textAlign = 'left';
        ctx.fillText(label, x + 22, y);
        circle(mid, 15, 'rgba(255,255,255,.4)');
        line(A, B, 'white', 5);
        line(A, B, dark, 2);
        for (const [p, c] of [
          [A, '#fa682b'],
          [B, dark],
        ]) {
          circle(p, 4.6, 'white');
          circle(p, 3, c);
        }
        if (Math.hypot(A.x - B.x, A.y - B.y) < 4) {
          circle(mid, 6, 'white');
          circle(mid, 4, tint);
        }
      }
      // The scale bar uses the orthographic camera, independent of zoom.
      const ideal = Math.min(85, w * 0.21) / this.mag;
      const base = Math.pow(10, Math.floor(Math.log10(ideal)));
      const metres = base * ([5, 2, 1].find((x) => x * base <= ideal) || 1);
      const x = 19,
        y = h - 20,
        x2 = x + metres * this.mag;
      const ink = '#456060';
      line({ x, y }, { x: x2, y }, ink, 1.4);
      for (const x3 of [x, x2]) line({ x: x3, y: y - 4 }, { x: x3, y: y + 2 }, ink, 1.4);
      ctx.font = '600 10.5px "Segoe UI",sans-serif';
      ctx.fillStyle = ink;
      ctx.textBaseline = 'bottom';
      ctx.textAlign = 'left';
      ctx.fillText(
        metres < 0.01
          ? Number((metres * 1000).toPrecision(4)) + ' mm'
          : Number(metres.toPrecision(4)) + ' m',
        x,
        y - 6,
      );
      const pt = { x: w - 43, y: h - 43 };
      const axes = [
        [[1, 0, 0], 'X', '#bb5c3b'],
        [Y, 'Y', '#208465'],
        [[0, 0, 1], 'Z', '#4777ad'],
      ];
      for (const [v, text, color] of axes) {
        const a = dot(v, this.right),
          b = -dot(v, this.up);
        if (a * a + b * b < 0.02) continue;
        line(pt, { x: pt.x + 21 * a, y: pt.y + 21 * b }, color, 1.8);
        ctx.fillStyle = color;
        ctx.textAlign = 'center';
        ctx.textBaseline = 'middle';
        ctx.fillText(text, pt.x + a * 30, pt.y + b * 30);
      }
      circle(pt, 2.7, '#43595c');
    }
  }
  return View;
})();
