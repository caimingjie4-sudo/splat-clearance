'use strict';
(() => {
  const $ = (id) => document.getElementById(id);
  const text = (id, s) => {
    $(id).textContent = s;
  };
  const payload = JSON.parse($('payload').textContent);
  const { report: R, splats, demo } = payload;
  const view = new SpatialView($('world'), $('mark'), payload);
  const nf = new Intl.NumberFormat('en-US');
  const lex = {
    method: ['Method', '测量方法'],
    about: ['Measurement method and limits', '查看测量方法与限制'],
    export: ['Export', '导出'],
    csv: ['Measurements · CSV', '逐帧净距 · CSV'],
    intervalCsv: ['Interval bounds · CSV', '帧间范围 · CSV'],
    seekReview: ['Inspect interval', '定位区间'],
    ambiguous: [
      'Amber bands mark intervals where contact or overlap is uncertain.',
      '时间轴浅橙色区域的接触或重叠状态尚未确定。',
    ],
    json: ['Full report · JSON', '完整报告 · JSON'],
    png: ['Scene image · PNG', '场景截图 · PNG'],
    solid: ['Geometry', '测量几何'],
    wire: ['Show proxy edges or nearest triangles', '显示测量边界或最近三角面'],
    path: ['Show walking path', '显示行进轨迹'],
    control: [
      '3D view. Arrow keys rotate, + and − zoom, Home resets.',
      '三维视图。方向键旋转，加减键缩放，Home 复位。',
    ],
    reset: ['Reset view', '视角复位'],
    top: ['Top view', '俯视'],
    focus: ['Focus on nearest pair', '放大最近点对'],
    in: ['Zoom in', '放大'],
    out: ['Zoom out', '缩小'],
    hint: [
      'Drag to orbit · Scroll to zoom · Shift + drag to pan',
      '拖动旋转 · 滚轮缩放 · Shift 拖动平移',
    ],
    walk: ['Motion', '行走路线'],
    now: ['Current gap', '当前净距'],
    min: ['Minimum', '全程最小'],
    goMin: ['Jump to the closest measured pose', '跳到净距最小的姿态'],
    byObject: ['Gap by object', '各物体净距'],
    search: ['Minimum bounds', '最小净距范围'],
    review: ['Unresolved intervals', '待复核区间'],
    coordinates: ['Inspect closest points', '查看最近点坐标'],
    prev: ['Previous pose', '上一帧'],
    next: ['Next pose', '下一帧'],
    play: ['Play', '播放'],
    pause: ['Pause', '暂停'],
    speed: ['Playback speed', '播放速度'],
    scrub: ['Seek to a pose', '时间轴定位'],
    magnifyChart: [
      'Zoom near the minimum. Triangles above the plot indicate values beyond the scale.',
      '放大最小净距附近的曲线，顶部三角表示超出量程。',
    ],
    zoomChart: ['Zoom · mm', '放大净距 · mm'],
    allChart: ['Full scale · mm', '全量程 · mm'],
    close: ['Close', '关闭'],
    studio: ['Studio aisle', '工作间通道'],
    synthetic: ['Synthetic example', '合成示例'],
    user: ['Local case', '本地场景'],
    center: ['Center', '居中'],
    offset: ['Offset', '偏移'],
    edge: ['Edge', '贴边'],
    clear: ['Clear', '分离'],
    near: ['Close', '近距'],
    overlap: ['Overlap', '重叠'],
    touch: ['Touch', '接触'],
    unresolved: ['Review', '待复核'],
    input: ['Input pose', '输入帧'],
    refined: ['Between frames', '帧间补查'],
    part: ['Body witness', '人体见证点'],
    scene: ['Scene witness', '场景见证点'],
    axis: ['Axis point', '胶囊轴线点'],
    normal: ['Normal', '单位法向'],
    island: ['Island', '中岛柜'],
    bench: ['Bench', '工作台'],
    cabinet: ['Cabinet', '储物柜'],
    screen: ['Panel', '挡板'],
    left: ['Left', '左'],
    right: ['Right', '右'],
    forearm: ['forearm', '前臂'],
    arm: ['upper arm', '上臂'],
    foot: ['foot', '足部'],
    shin: ['shin', '小腿'],
    thigh: ['thigh', '大腿'],
    neck: ['Neck', '颈部'],
    head: ['Head', '头部'],
    torso: ['Torso', '腰腹'],
    shoulders: ['Shoulders', '肩部'],
    chest: ['Chest', '胸部'],
    hips: ['Hips', '髋部'],
    hand: ['hand', '手部'],
    local: ['Local analysis', '本地分析'],
    assume: ['Assumed error', '假设误差'],
    fit: ['Threshold', '近距阈值'],
    notSafety: ['Synthetic geometry · No safety rating', '合成几何验证 · 不作安全分级'],
    proxy: ['Measured on proxies · No safety rating', '按测量模型计算 · 不作安全分级'],
    low: ['Minimum', '最小值'],
    sampled: ['Recorded poses', '记录姿态'],
    uncertainty: ['Error range spans contact', '误差范围包含接触'],
    between: [
      'Check the bounds before interpreting this motion.',
      '请先核对最小净距范围，再解读这段运动。',
    ],
    fallback: ['Simplified preview', '简化预览'],
    measure: ['Measurement', '测量对象'],
    measureBody: [
      'Distances use the capsule volumes and the specified solid boxes or two-sided triangle sheets. The 3DGS layer displays a DC-colour approximation. Its opacity and scale never define a collision. Only the listed obstacles count.',
      '净距基于人体胶囊、实体箱体和双面三角薄壳。3DGS 用直流分量近似颜色，其透明度和大小不决定碰撞。只计算列表中的障碍物。',
    ],
    demoBody: [
      'This original synthetic scene shares one floor plan and body across three walking paths. The floor, guide lines and cabinet markings are visual aids.',
      '这个合成示例让同一个人体沿三条路径穿过相同布局。地面、辅助线与柜面纹理仅用于显示。',
    ],
    nominal: ['Reading a gap', '怎样看净距'],
    sign: [
      'Positive means separated. Zero is contact within numerical tolerance. Negative is local overlap, not the distance needed to move the whole body clear. Mesh interiors are not classified.',
      '正值代表分离，数值容差内的零代表接触。负值表示局部重叠，不能据此确定整个人应移动多远。网格只检测表面。',
    ],
    timing: ['Between poses', '帧间测量'],
    bounds: [
      'Joints move linearly between input poses. Each interval has a lower bound and a measured upper bound on its minimum. A marker can indicate an additional search sample. The curve connects reported samples for orientation. Unresolved gaps may conceal contact.',
      '相邻输入帧之间采用关节直线插值。每个区间都给出最小值下界与实际算到的上界。时间轴含帧间补查点，连线仅指示趋势。待复核区间可能藏有未检出的接触。',
    ],
    model: ['Model uncertainty', '模型误差'],
    err: [
      'This optional allowance comes from the case file. It is separate from the numerical search tolerance. A zero allowance does not establish accuracy. Check the scan, body fit and registration independently.',
      '误差余量来自场景文件，与数值搜索容差分开。填零不代表测量准确。请独立核查扫描、人体拟合和坐标标定。',
    ],
    visual: ['3DGS preview', '3DGS 预览'],
    preview: [
      'The display may subsample the PLY. Measurements use all specified proxies. The simplified 2D fallback approximates projection and occlusion.',
      '预览可能对 PLY 降采样。测量使用全部指定几何。无 WebGL 时二维备用视图只近似显示投影与遮挡。',
    ],
    privacy: ['Sharing files', '分享文件'],
    privacyBody: [
      'The HTML, JSON and CSV files can reveal body motion and scene geometry. Keep private reports local. No network requests are required.',
      'HTML、JSON、CSV 可能包含人体轨迹和场景几何。含真实数据的报告请留在本地，浏览时无需联网。',
    ],
    detail: ['Coordinates in metres · right-handed, Y up', '米制坐标 · 右手系，Y 轴向上'],
    witness: [
      'For overlaps, the body witness is on the selected axis sphere and can lie inside the capsule.',
      '重叠时，人体见证点取自轴线上对应球体，可能位于整条胶囊内部。',
    ],
  };
  const palette = {
    clear: '#067862',
    near: '#a76008',
    overlap: '#bd4225',
    touch: '#b8541a',
    unresolved: '#8b5b16',
  };
  const bg = {
    clear: '#e3f2eb',
    near: '#fdf0d4',
    overlap: '#ffe6df',
    touch: '#ffede0',
    unresolved: '#fdf0d4',
  };
  let zh = payload.language === 'zh';
  const t = (k) => (Object.hasOwn(lex, k) ? lex[k][zh ? 1 : 0] : k);
  const label = (id) =>
    !demo
      ? id
      : id
          .split('_')
          .map(t)
          .join(zh ? '' : ' ');
  const nearest = (f) => f.by_object[f.nearest];
  const mm = (g) => {
    const v = g * 1000,
      a = Math.abs(v);
    if (a <= R.touch_epsilon_m * 1000) return '0.0';
    if (a < 0.05) return (v < 0 ? '−' : '') + a.toPrecision(2);
    return (a >= 10000 ? v.toExponential(2) : v.toFixed(1)).replace(/^-/, '−');
  };
  const fmtRange = (lo, hi) => {
    const a = mm(lo),
      b = mm(hi);
    return (a === b ? '≈ ' + a : a + ' … ' + b) + ' mm';
  };
  const seconds = (s) => s.toFixed(3) + ' s';
  const tip = (el, str) => {
    el.setAttribute('aria-label', str);
    el.title = str;
  };
  const pressed = (id, on) => $(id).setAttribute('aria-pressed', String(on));
  const nav = $('motions'),
    scrub = $('scrub');
  let choice = demo ? Math.min(1, R.motions.length - 1) : 0;
  let motion = R.motions[choice],
    index = motion.minimum.index;
  let rows = [],
    playing = false,
    begin = 0,
    started = 0,
    raf = 0,
    speed = 1;
  let zoomChart = false,
    samples = [];
  const time = () => motion.frames[index].time_s;
  const first = () => motion.frames[0].time_s;
  const last = () => motion.frames.at(-1).time_s;

  function updateButtons() {
    $('playSymbol').setAttribute('href', playing ? '#pause' : '#play');
    tip($('playBtn'), t(playing ? 'pause' : 'play'));
    $('playBtn').disabled = motion.frames.length < 2;
    $('prevBtn').disabled = index === 0;
    $('nextBtn').disabled = index === motion.frames.length - 1;
    $('speed').textContent = speed + '×';
  }

  function languages() {
    document.documentElement.lang = zh ? 'zh-Hans' : 'en';
    for (const e of document.querySelectorAll('[data-key]')) e.textContent = t(e.dataset.key);
    for (const e of document.querySelectorAll('[data-tip]')) tip(e, t(e.dataset.tip));
    const title = demo ? t('studio') : R.title;
    text('sceneTitle', title);
    text('mobileTitle', title);
    text('kind', t(demo ? 'synthetic' : 'user'));
    text('mobileKind', t(demo ? 'synthetic' : 'user'));
    document.title = title + ' · Splat Clearance';
    text('lang', zh ? 'EN' : '中文');
    tip($('lang'), zh ? 'Switch to English' : '切换到中文');
    text('nearLabel', t('fit') + ' ' + mm(R.near_m).replace(/\.0$/, '') + ' mm');
    $('splats').hidden = !splats;
    if (!demo) document.querySelector('[data-key="walk"]').textContent = zh ? '动作' : 'Motion';
    text('foot', t(demo ? 'notSafety' : 'proxy'));
    text(
      'stats',
      R.body.length +
        (zh ? ' 个胶囊 · ' : R.body.length === 1 ? ' capsule · ' : ' capsules · ') +
        R.scene.length +
        (zh ? ' 个物体' : R.scene.length === 1 ? ' object' : ' objects') +
        '   /   ' +
        view.engine +
        '   /   v' +
        R.version,
    );
    drawNavigation();
  }

  function drawNavigation() {
    nav.replaceChildren();
    text(
      'number',
      String(choice + 1).padStart(2, '0') + ' / ' + String(R.motions.length).padStart(2, '0'),
    );
    if (!demo && (R.motions.length > 3 || R.motions.some((m) => m.id.length > 8))) {
      const select = document.createElement('select');
      R.motions.forEach((m, i) => select.add(new Option(m.id, String(i))));
      select.value = String(choice);
      select.onchange = () => change(+select.value);
      select.setAttribute('aria-label', zh ? '动作' : 'Motion');
      nav.append(select);
    } else
      R.motions.forEach((m, i) => {
        const b = document.createElement('button');
        const marker = document.createElement('i');
        marker.style.background = palette[m.assessment];
        b.append(marker, document.createTextNode(label(m.id)));
        b.setAttribute('aria-pressed', String(i === choice));
        b.onclick = () => change(i);
        tip(
          b,
          label(m.id) + ' · ' + t('min') + ' ' + mm(m.minimum.gap_m) + ' mm · ' + t(m.assessment),
        );
        nav.append(b);
      });
    scrub.max = String(motion.frames.length - 1);
    scrub.disabled = motion.frames.length === 1;
    const best = motion.minimum;
    samples = motion.frames.map((f) => nearest(f).gap_m * 1000);
    text('range', fmtRange(best.lower_m, best.gap_m));
    text('unknown', String(motion.unresolved_intervals) + ' / ' + motion.intervals.length);
    text('minTime', seconds(best.time_s));
    text('minGap', mm(best.gap_m) + ' mm');
    text('duration', '/ ' + seconds(last()));
    const warn =
      motion.unresolved_intervals > 0 || !best.within_tolerance || motion.assessment === 'unresolved';
    $('notice').hidden = !warn;
    const pending = motion.intervals.filter((item) => item.state === 'unresolved');
    text(
      'warning',
      pending.length ? t('review') + ' ' + pending.length + ' · ' + t('ambiguous') : t('between'),
    );
    $('nextReview').hidden = !pending.length;
    let cursor = 0;
    function reviewLabel() {
      const target = pending[cursor];
      text(
        'nextReview',
        t('seekReview') + ' ' + seconds(target.start_s) + ' – ' + seconds(target.end_s),
      );
    }
    if (pending.length) reviewLabel();
    $('nextReview').onclick = () => {
      stop();
      show(locate(pending[cursor].start_s));
      view.home();
      cursor = (cursor + 1) % pending.length;
      reviewLabel();
    };
    $('ranking').replaceChildren();
    rows = R.scene.map((o) => {
      const row = document.createElement('div');
      row.className = 'row';
      const name = document.createElement('div');
      name.className = 'objectLabel';
      const swatch = document.createElement('i');
      swatch.style.background = o.color;
      const txt = document.createElement('span');
      txt.textContent = label(o.id);
      name.append(swatch, txt);
      const track = document.createElement('div');
      track.className = 'track';
      const fill = document.createElement('div');
      track.append(fill);
      const value = document.createElement('span');
      row.append(name, track, value);
      $('ranking').append(row);
      return { row, fill, value };
    });
    updateMode();
    show(index);
  }

  function show(i) {
    index = Math.max(0, Math.min(motion.frames.length - 1, i));
    const frame = motion.frames[index],
      m = nearest(frame);
    text('gap', mm(m.gap_m));
    text('state', t(m.state));
    $('gap').style.fontSize = mm(m.gap_m).length > 6 ? '30px' : '';
    $('state').style.setProperty('--status', palette[m.state]);
    $('state').style.setProperty('--wash', bg[m.state]);
    text('part', label(m.part));
    text('obj', label(m.obstacle));
    const err = R.uncertainty_m;
    text(
      'estimate',
      t(frame.source) +
        '  ·  ' +
        (err && Math.abs(m.gap_m) <= err
          ? t('uncertainty')
          : t('assume') + ' ±' + mm(err).replace(/\.0$/, '') + ' mm'),
    );
    text('second', seconds(frame.time_s));
    scrub.value = String(index);
    scrub.setAttribute('aria-valuetext', seconds(frame.time_s) + ' · ' + mm(m.gap_m) + ' mm');
    const scale = Math.max(0.0001, ...frame.by_object.map((v) => Math.abs(v.gap_m)));
    frame.by_object.forEach((v, j) => {
      const row = rows[j];
      row.value.textContent = mm(v.gap_m);
      row.fill.style.width = Math.max(1.5, (100 * Math.abs(v.gap_m)) / scale) + '%';
      row.fill.style.background = v.state === 'clear' ? '#6a9c90' : palette[v.state];
      row.row.classList.toggle('isClosest', j === frame.nearest);
      row.row.title = label(v.obstacle) + ' · ' + label(v.part) + ' · ' + t(v.state);
    });
    view.set({ motion, frame, item: m, label: mm(m.gap_m) + ' mm', tint: palette[m.state] });
    updateButtons();
    chart();
  }

  function locate(x) {
    let a = 0,
      b = motion.frames.length - 1;
    while (b - a > 1) {
      const i = (a + b) >> 1;
      if (motion.frames[i].time_s < x) a = i;
      else b = i;
    }
    return x - motion.frames[a].time_s <= motion.frames[b].time_s - x ? a : b;
  }
  const axisPad = () => [$('graph').clientWidth < 470 ? 39 : 48, 16];
  $('signal').onclick = () => {
    zoomChart = !zoomChart;
    chart();
  };
  function chart() {
    const c = $('plot'),
      ctx = c.getContext('2d');
    const { width: w, height: h } = c.getBoundingClientRect(),
      d = Math.min(2, devicePixelRatio || 1);
    if (!w || !h) return;
    c.width = Math.floor(w * d);
    c.height = Math.floor(h * d);
    ctx.setTransform(d, 0, 0, d, 0, 0);
    const [L, pad] = axisPad(),
      H = h - 24,
      W = w - L - pad,
      top = 10;
    const threshold = R.near_m * 1000;
    const min = Math.min(
      0,
      samples.reduce((a, b) => Math.min(a, b), Infinity),
    );
    const peak = Math.max(
      1,
      samples.reduce((a, b) => Math.max(a, b), -Infinity),
    );
    const ceiling = Math.max(1, threshold * 2.5, motion.minimum.gap_m * 1300);
    $('signal').hidden = ceiling >= peak;
    pressed('signal', zoomChart);
    text('chartMode', t(zoomChart ? 'allChart' : 'zoomChart'));
    const max = zoomChart ? Math.min(peak, ceiling) : peak;
    const rough = (max - min) / 3.5;
    const magnitude = Math.pow(10, Math.floor(Math.log10(rough)));
    const step = ([1, 2, 2.5, 5, 10].find((x) => x * magnitude >= rough) || 10) * magnitude;
    const lo = Math.floor(min / step) * step,
      hi = Math.ceil(max / step) * step;
    const pos = (s) => (first() === last() ? L + W / 2 : L + (W * (s - first())) / (last() - first()));
    const y = (val) => H - ((H - top) * (val - lo)) / (hi - lo);
    function line(x1, y1, x2, y2, color, s = 1, dash = []) {
      ctx.strokeStyle = color;
      ctx.lineWidth = s;
      ctx.setLineDash(dash);
      ctx.beginPath();
      ctx.moveTo(x1, y1);
      ctx.lineTo(x2, y2);
      ctx.stroke();
      ctx.setLineDash([]);
    }
    ctx.font = '11px "Segoe UI", Arial, sans-serif';
    ctx.textBaseline = 'middle';
    ctx.fillStyle = '#627972';
    ctx.textAlign = 'right';
    for (let i = 0; i <= Math.round((hi - lo) / step); i++) {
      const v = lo + i * step;
      line(L, y(v), w - pad, y(v), v === 0 ? '#b7c8c3' : '#e8eeea');
      ctx.fillText(
        Math.abs(v) >= 10000 ? v.toExponential(1) : String(+v.toPrecision(4)),
        L - 8,
        y(v),
        L - 9,
      );
    }
    const count = first() === last() ? 0 : w < 470 ? 4 : 8;
    ctx.textAlign = 'center';
    for (let i = 0; i <= count; i++) {
      const v = first() + ((last() - first()) * i) / (count || 1);
      const tSpan = last() - first();
      ctx.fillText(
        v.toFixed(tSpan < 0.08 ? 4 : tSpan < 2 ? 2 : 1) + 's',
        pos(v),
        h - 8,
        Math.min(65, W / (count + 1)),
      );
    }
    ctx.save();
    ctx.beginPath();
    ctx.rect(L - 2, top - 1, W + 4, H - top + 2);
    ctx.clip();
    if (motion.unresolved_intervals) {
      ctx.fillStyle = 'rgba(226, 146, 39, .16)';
      for (const item of motion.intervals)
        if (item.state === 'unresolved') {
          const left = pos(item.start_s);
          ctx.fillRect(left, top, Math.max(2, pos(item.end_s) - left), H - top);
        }
    }
    const path = new Path2D();
    samples.forEach((s, i) => path.lineTo(pos(motion.frames[i].time_s), y(s)));
    const fp = new Path2D(path);
    fp.lineTo(pos(last()), y(0));
    fp.lineTo(pos(first()), y(0));
    fp.closePath();
    const band = ctx.createLinearGradient(0, top, 0, H);
    band.addColorStop(0, 'rgba(28,137,117,.18)');
    band.addColorStop(1, 'rgba(28,137,117,.03)');
    ctx.fillStyle = band;
    ctx.fill(fp);
    if (threshold > lo && threshold <= hi)
      line(L, y(threshold), w - pad, y(threshold), '#c1873d', 1.15, [4, 4]);
    for (const [a, b, color] of [
      [lo, 0, '#da542f'],
      [0, threshold, '#ce8329'],
      [threshold, hi, '#157c6e'],
    ]) {
      if (b <= a) continue;
      ctx.save();
      ctx.beginPath();
      ctx.rect(L - 2, y(b), W + 4, y(a) - y(b));
      ctx.clip();
      ctx.strokeStyle = color;
      ctx.lineWidth = 2.3;
      ctx.lineJoin = 'round';
      ctx.stroke(path);
      ctx.restore();
    }
    ctx.restore();
    const x = pos(time()),
      point = y(samples[index]);
    line(x, top, x, H, '#204943', 1.25);
    const b = motion.minimum;
    if (index !== b.index) {
      const by = y(b.gap_m * 1000),
        bx = pos(b.time_s);
      ctx.fillStyle = palette[motion.assessment];
      ctx.beginPath();
      ctx.moveTo(bx - 4, by - 11);
      ctx.lineTo(bx + 4, by - 11);
      ctx.lineTo(bx, by - 5);
      ctx.fill();
    }
    ctx.fillStyle = palette[nearest(motion.frames[index]).state];
    ctx.beginPath();
    if (point < top) {
      ctx.moveTo(x, top - 6);
      ctx.lineTo(x + 6, top + 4);
      ctx.lineTo(x - 6, top + 4);
      ctx.closePath();
    } else ctx.arc(x, point, 5, 0, Math.PI * 2);
    ctx.fill();
    ctx.strokeStyle = '#fff';
    ctx.lineWidth = 2;
    ctx.stroke();
  }

  function stop() {
    playing = false;
    cancelAnimationFrame(raf);
    updateButtons();
  }
  function start() {
    if (first() === last()) return;
    if (index === motion.frames.length - 1) show(0);
    playing = true;
    begin = time();
    started = performance.now();
    updateButtons();
    const step = (now) => {
      if (!playing) return;
      const at = begin + ((now - started) / 1000) * speed;
      const j = locate(at);
      if (j !== index) show(j);
      if (at >= last()) return stop();
      raf = requestAnimationFrame(step);
    };
    raf = requestAnimationFrame(step);
  }
  function shift(n) {
    stop();
    show(index + n);
  }
  function change(next) {
    stop();
    choice = next;
    motion = R.motions[next];
    index = motion.minimum.index;
    view.home();
    drawNavigation();
  }
  function seek(e) {
    const [pad, end] = axisPad();
    const rect = scrub.getBoundingClientRect();
    const ratio = (e.clientX - rect.x - pad) / (rect.width - pad - end);
    stop();
    show(locate(first() + ratio * (last() - first())));
  }
  scrub.onpointerdown = (e) => {
    e.preventDefault();
    scrub.setPointerCapture(e.pointerId);
    seek(e);
  };
  scrub.onpointermove = (e) => {
    if (scrub.hasPointerCapture(e.pointerId)) {
      e.preventDefault();
      seek(e);
    }
  };
  scrub.oninput = () => {
    stop();
    show(+scrub.value);
  };
  $('playBtn').onclick = () => (playing ? stop() : start());
  $('prevBtn').onclick = () => shift(-1);
  $('nextBtn').onclick = () => shift(1);
  $('speed').onclick = () => {
    const was = playing;
    stop();
    speed = speed === 1 ? 0.5 : speed === 0.5 ? 0.25 : speed === 0.25 ? 2 : 1;
    updateButtons();
    if (was) start();
  };
  $('jump').onclick = () => {
    stop();
    show(motion.minimum.index);
    view.home();
  };
  $('lang').onclick = () => {
    zh = !zh;
    languages();
  };
  $('zoomIn').onclick = () => view.magnify(1.3);
  $('zoomOut').onclick = () => view.magnify(1 / 1.3);
  $('topView').onclick = () => view.home(true);
  $('home').onclick = () => view.home();
  $('focus').onclick = () => {
    stop();
    view.focus();
  };
  function updateMode() {
    pressed('wire', view.wire);
    pressed('trail', view.showPath);
    pressed('solid', view.mode === 'solid');
    pressed('splats', view.mode === 'splats');
    let s =
      view.mode === 'splats' && splats
        ? nf.format(splats.items.length) +
          ' / ' +
          nf.format(splats.count) +
          (zh ? ' 个高斯 · DC 近似' : ' splats · DC preview')
        : '';
    if (view.engine === '2D') s = t('fallback') + (s ? ' · ' + s : '');
    text('modeDetails', s);
    view.draw();
  }
  $('wire').onclick = () => {
    view.wire = !view.wire;
    updateMode();
  };
  $('trail').onclick = () => {
    view.showPath = !view.showPath;
    updateMode();
  };
  for (const key of ['solid', 'splats'])
    $(key).onclick = () => {
      view.mode = key;
      updateMode();
    };

  function panel(header, sections) {
    stop();
    text('panelTitle', header);
    const target = $('panelContent');
    target.replaceChildren();
    for (const [title, body, code] of sections) {
      const h = document.createElement('h3'),
        p = document.createElement(code ? 'pre' : 'p');
      h.textContent = title;
      p.textContent = body;
      target.append(h, p);
    }
    $('panel').showModal();
    $('panel').scrollTop = 0;
  }
  $('closeBtn').onclick = () => $('panel').close();
  $('help').onclick = () =>
    panel(t('about'), [
      [t('measure'), t('measureBody') + (demo ? ' ' + t('demoBody') : '')],
      [t('nominal'), t('sign') + ' ' + t('fit') + ' ' + mm(R.near_m) + ' mm.'],
      [
        t('timing'),
        t('bounds') + ' ' + (zh ? '搜索容差 ' : 'Search tolerance ') + mm(R.tolerance_m) + ' mm.',
      ],
      [t('model'), t('err')],
      [t('visual'), t('preview')],
      [t('privacy'), t('privacyBody')],
    ]);
  $('points').onclick = () => {
    const f = motion.frames[index],
      m = nearest(f);
    const parts = ['body', 'scene', 'axis', 'normal'];
    const note = parts
      .map((k) => t(k) + '\n' + m[k].map((n) => n.toFixed(7)).join('   '))
      .join('\n\n');
    const more = m.face === null ? '' : '   ' + (zh ? '面索引 ' : 'Triangle ') + m.face;
    panel(t('coordinates'), [
      [
        label(m.part) + ' ↔ ' + label(m.obstacle),
        seconds(f.time_s) + '  /  ' + t(f.source) + '  /  ' + m.gap_m.toFixed(8) + ' m' + more,
      ],
      [t('detail'), note, true],
      [
        t('model'),
        t('assume') +
          ' ±' +
          mm(R.uncertainty_m) +
          ' mm. ' +
          (zh ? '全程最小值含误差范围 ' : 'Minimum including allowance ') +
          fmtRange(...motion.minimum.uncertainty_range_m),
      ],
      [t('part'), t('witness')],
    ]);
  };

  function closeMenu() {
    $('download').hidden = true;
    $('saveBtn').setAttribute('aria-expanded', 'false');
  }
  $('saveBtn').onclick = () => {
    $('download').hidden = !$('download').hidden;
    $('saveBtn').setAttribute('aria-expanded', String(!$('download').hidden));
  };
  document.addEventListener('click', (e) => {
    if (!e.target.closest('.menuHost')) closeMenu();
  });
  function download(name, blob) {
    closeMenu();
    const link = document.createElement('a');
    link.href = URL.createObjectURL(blob);
    link.download = name;
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 30000);
  }
  $('json').onclick = () =>
    download('report.json', new Blob([JSON.stringify(R) + '\n'], { type: 'application/json' }));
  $('csv').onclick = () => {
    const rows = [
      'motion,time_s,source,obstacle,part,gap_m,state,nearest_in_frame,face,axis_x_m,axis_y_m,axis_z_m,body_x_m,body_y_m,body_z_m,scene_x_m,scene_y_m,scene_z_m,normal_x,normal_y,normal_z',
    ];
    for (const mo of R.motions)
      for (const fr of mo.frames)
        fr.by_object.forEach((m, i) => {
          rows.push(
            [
              mo.id,
              fr.time_s,
              fr.source,
              m.obstacle,
              m.part,
              m.gap_m,
              m.state,
              +(fr.nearest === i),
              m.face,
              ...m.axis,
              ...m.body,
              ...m.scene,
              ...m.normal,
            ].join(','),
          );
        });
    download('measurements.csv', new Blob([rows.join('\n') + '\n'], { type: 'text/csv' }));
  };
  $('intervalCsv').onclick = () => {
    const rows = ['motion,start_s,end_s,lower_m,upper_m,state,probes,within_tolerance'];
    for (const mo of R.motions)
      for (const i of mo.intervals) {
        rows.push(
          [
            mo.id,
            i.start_s,
            i.end_s,
            i.lower_m,
            i.upper_m,
            i.state,
            i.probes,
            i.within_tolerance ? 'True' : 'False',
          ].join(','),
        );
      }
    download('intervals.csv', new Blob([rows.join('\n') + '\n'], { type: 'text/csv' }));
  };
  $('png').onclick = () => {
    stop();
    view.paint();
    const tmp = document.createElement('canvas');
    tmp.width = view.canvas.width;
    tmp.height = view.canvas.height;
    const g = tmp.getContext('2d');
    g.drawImage(view.canvas, 0, 0);
    g.drawImage(view.labels, 0, 0);
    g.scale(view.ratio, view.ratio);
    g.fillStyle = '#193d38';
    g.font = '600 13px "Segoe UI",sans-serif';
    g.fillText(
      'Splat Clearance   /   ' + label(motion.id) + '   /   ' + seconds(time()),
      17,
      26,
      view.width - 34,
    );
    tmp.toBlob((blob) => download(motion.id + '-' + time().toFixed(3) + '.png', blob));
  };
  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape') closeMenu();
    if ($('panel').open || /INPUT|SELECT|BUTTON|CANVAS/.test(e.target.tagName)) return;
    if (e.key === ' ') {
      e.preventDefault();
      $('playBtn').click();
    }
    if (e.key === 'ArrowLeft' || e.key === 'ArrowRight') {
      e.preventDefault();
      shift(e.key === 'ArrowLeft' ? -1 : 1);
    }
  });
  document.addEventListener('visibilitychange', () => {
    if (document.hidden) stop();
  });
  new ResizeObserver(chart).observe($('graph'));
  languages();
})();
