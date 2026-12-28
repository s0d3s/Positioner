"use strict";

const $ = id => document.getElementById(id);
const reduced = matchMedia("(prefers-reduced-motion: reduce)");
const {presets, featured, shuffles, layouts, palette, routes, fps} = motion;
const allowAuto = () => !reduced.matches && !navigator.connection?.saveData;
for (const key of ["base", "accent", "text", "muted"]) {
  document.documentElement.style.setProperty(`--${key}`, palette[key]);
}

// Each 3x2 WebP contains six adjacent native frames. Retain only a small
// working set, including the next sheet for each side of a comparison.
const sheets = new Map();
function loadSheet(sequence, index) {
  const url = `media/frames/${sequence}-${index}.webp`;
  if (!sheets.has(url)) {
    const image = new Image();
    image.src = url;
    sheets.set(url, image.decode().then(() => image, () => {
      sheets.delete(url);
      return null;
    }));
    if (sheets.size > 6) sheets.delete(sheets.keys().next().value);
  }
  return sheets.get(url);
}

async function tile(canvas, sequence, key, fraction) {
  const last = Math.round(presets[key].ms*fps/1000);
  const frame = Math.round(last*fraction);
  const index = Math.floor(frame/6);
  const current = loadSheet(sequence, index);
  if (!navigator.connection?.saveData && (index+1)*6 <= last) loadSheet(sequence, index+1);
  const image = await current;
  const {width, height} = canvas;
  if (!image || image.naturalWidth !== width*3 || image.naturalHeight !== height*2) {
    throw Error(`Could not load native frames for ${sequence}.`);
  }
  return () => {
    const context = canvas.getContext("2d");
    context.clearRect(0, 0, width, height);
    context.drawImage(image, frame%3*width, Math.floor(frame%6/3)*height, width, height,
                      0, 0, width, height);
  };
}

function place(item, [x,y]) {
  item.style.left = `${x}%`;
  item.style.top = `${y}%`;
}

const desktop = motion.names.map((name, index) => {
  const item = document.createElement("div");
  item.className = "item";
  const image = new Image();
  image.alt = "";
  image.src = `media/icon-${index}.png`;
  const label = document.createElement("span");
  label.textContent = name;
  item.append(image, label);
  $("desktop").append(item);
  place(item, layouts[shuffles[0]][index]);
  return item;
});

const slots = [...document.querySelectorAll("[data-layout]")];
for (const button of slots) {
  const points = layouts[button.dataset.layout];
  const map = document.createElement("span");
  map.className = "slot-map";
  map.setAttribute("aria-hidden", "true");
  for (const point of points) {
    const dot = document.createElement("i");
    place(dot, point);
    map.append(dot);
  }
  button.title = `Restore ${button.textContent} · ${points.length} icons`;
  button.prepend(map);
}
let current = layouts[shuffles[0]];
let active = "work";
$("effect").textContent = presets[featured].name;
let beforeHide;
let replay = [current, layouts.work];
let moving = false;

function selectSlot(target) {
  slots.forEach((button, index) => {
    const match = layouts[button.dataset.layout] === target;
    button.setAttribute("aria-pressed", match);
    if (match) {
      active = button.dataset.layout;
      $("demo").style.setProperty("--slot", palette.colors[index]);
    }
  });
}

function drawDesktop(points) {
  desktop.forEach((item, i) => place(item, points[i]));
  $("desktop").hidden = points === layouts.hide;
  $("overlay").hidden = true;
}

const nextPaint = () => new Promise(resolve => requestAnimationFrame(resolve));

async function move(target, start = current) {
  if (moving) return;
  const layout = points => Object.keys(layouts).find(key => layouts[key] === points);
  const route = `${layout(start)}-${layout(target)}`;
  const key = routes[route];
  const controls = $("demo").querySelectorAll("button");
  moving = true;
  controls.forEach(button => button.disabled = true);
  $("desktop").inert = true;
  $("effect").textContent = reduced.matches ? "Motion off" : presets[key || "smooth"].name;
  $("status").textContent = key ? "Loading transition…" : "Moving icons…";
  try {
    if (!reduced.matches && start !== target) {
      const duration = presets[key || "smooth"].ms;
      let elapsed = 0;
      let previous;
      while (true) {
        const fraction = elapsed/duration;
        if (key) {
          const draw = await tile($("overlay"), route, key, fraction);
          $("desktop").hidden = true;
          $("overlay").hidden = false;
          draw();
        } else {
          const t = motion.smooth[Math.round(fraction*120)];
          drawDesktop(start.map((point, i) => point.map((v,j) => v+(target[i][j]-v)*t)));
        }
        if (fraction === 0) $("status").textContent = "Moving icons…";
        if (fraction === 1) break;
        const now = await nextPaint();
        elapsed = Math.min(duration, elapsed + (previous ? Math.min(50, now-previous) : 0));
        previous = now;
      }
    }
    current = target;
    selectSlot(target);
    const hidden = target === layouts.hide;
    $("hide").textContent = hidden ? "Show icons" : "Hide icons";
    if (hidden) $("status").textContent = "Icons hidden. Select Show icons to bring them back.";
    else if (target !== layouts[active]) $("status").textContent = "Icons scattered. Select Restore layout to bring them back.";
    else $("status").textContent = {
      work: "Work restored. Try Focus to move everything to the right.",
      focus: "Focus restored. Try Play to line up your shortcuts.",
      play: "Play restored. Shuffle the icons or drag one yourself."
    }[active];
  } catch (error) {
    $("status").textContent = error.message;
  } finally {
    drawDesktop(current);
    moving = false;
    controls.forEach(button => button.disabled = false);
    $("desktop").inert = false;
  }
}

function restore(layout) {
  const target = layouts[layout];
  if (current !== target) replay = [current, target];
  move(target);
}
slots.forEach(button => button.onclick = () => restore(button.dataset.layout));
$("restore").onclick = () => restore(active);
$("shuffle").onclick = () => {
  const options = shuffles.filter(key => layouts[key] !== current);
  move(layouts[options[Math.floor(Math.random()*options.length)]]);
};
$("hide").onclick = () => {
  if (current === layouts.hide) move(beforeHide);
  else {
    beforeHide = current;
    move(layouts.hide);
  }
};
$("replay").onclick = () => move(replay[1], replay[0]);

desktop.forEach((item, index) => {
  item.onpointerdown = event => {
    if (event.button !== 0 || moving) return;
    item.setPointerCapture(event.pointerId);
    const bounds = $("desktop").getBoundingClientRect();
    item.onpointermove = drag => {
      if (moving) return;
      const x = Math.max(5, Math.min(95, 100*(drag.clientX-bounds.left)/bounds.width));
      let y = Math.max(6, Math.min(90, 100*(drag.clientY-bounds.top)/bounds.height));
      const panel = document.querySelector(".panel").getBoundingClientRect();
      if (panel.top < bounds.bottom && drag.clientX > panel.left-12 && drag.clientX < panel.right+12 &&
          drag.clientY > panel.top-24 && drag.clientY < panel.bottom+12) {
        y = 100*(panel.top-bounds.top)/bounds.height - 11;
      }
      current = current.slice();
      current[index] = [x,y];
      place(item, current[index]);
      selectSlot(null);
      $("effect").textContent = "Smooth";
      $("status").textContent = "Custom positions. Try Restore.";
    };
    item.onlostpointercapture = () => { item.onpointermove = null; };
  };
});

let presetKey = featured;
let progress = presets[featured].preview;
let generation = 0;
let playing = false;
let previewStill = true;
let introPending = true;
let introTimer;

function pause() {
  clearTimeout(introTimer);
  generation++;
  playing = false;
  $("play").textContent = progress === 1 ? "Replay" : "Play";
}

function updateTimeline(fraction) {
  const duration = presets[presetKey].ms;
  progress = fraction;
  $("seek").value = progress*1000;
  $("clock").textContent = `${(duration*progress/1000).toFixed(2)} / ${(duration/1000).toFixed(2)} s`;
}

function poster() {
  pause();
  previewStill = true;
  $("still").hidden = false;
  $("study").hidden = true;
  updateTimeline(presets[featured].preview);
  $("play").textContent = "Play";
  $("origin").textContent = `${fps} fps · Native preview`;
}

async function show(fraction, animate = false, intro = false) {
  introPending = false;
  clearTimeout(introTimer);
  const ticket = ++generation;
  const pattern = $("pattern").value;
  const duration = presets[presetKey].ms;
  const compare = $("compare").checked && presetKey !== "smooth";
  $("reference").hidden = !compare;
  $("comparisonLabel").hidden = !compare;
  $("origin").textContent = "Loading native frames…";
  $("play").textContent = animate ? "Pause" : "Play";
  playing = animate;
  let previous;
  try {
    while (generation === ticket) {
      const requests = [tile($("study"), `${pattern}-${presetKey}`, presetKey, fraction)];
      if (compare) requests.push(tile($("reference").querySelector("canvas"), `${pattern}-smooth`, "smooth", fraction));
      const draws = await Promise.all(requests);
      if (generation !== ticket) return;
      draws.forEach(draw => draw());
      $("study").hidden = false;
      $("still").hidden = true;
      updateTimeline(fraction);
      $("origin").textContent = `${fps} fps · Native frames${compare ? " · Matched progress" : ""}`;
      if (!animate || fraction === 1) {
        pause();
        if (intro) introTimer = setTimeout(poster, 650);
        return;
      }
      const now = await nextPaint();
      if (previous) fraction = Math.min(1, fraction + Math.min(50, now-previous)*Number($("speed").value)/duration);
      previous = now;
    }
  } catch (error) {
    if (generation === ticket) {
      pause();
      $("origin").textContent = error.message;
    }
  }
}

function selectStudy(key) {
  presetKey = key;
  const preset = presets[key];
  for (const button of $("presets").children) button.setAttribute("aria-pressed", button.value === key);
  $("selected").textContent = $("comparisonLabel").textContent = preset.name;
  $("duration").textContent = `${(preset.ms/1000).toFixed(2)} s`;
  $("description").textContent = preset.description;
  $("movie").href = `media/${$("pattern").value}-${key}.mp4`;
  if (key === "smooth") $("compare").checked = false;
  $("compare").disabled = key === "smooth";
}
function choose(key) {
  selectStudy(key);
  previewStill = !allowAuto();
  if (previewStill) show(presets[key].preview);
  else show(0, true);
}
for (const [key, preset] of Object.entries(presets)) {
  const button = document.createElement("button");
  button.textContent = preset.name;
  button.value = key;
  if (key === featured) {
    button.className = "featured";
    button.setAttribute("aria-label", preset.name);
  }
  button.onclick = () => choose(key);
  $("presets").append(button);
}
selectStudy(featured);
poster();
$("pattern").onchange = () => choose(presetKey);
$("compare").onchange = () => show(progress, playing);
$("play").onclick = () => {
  if (playing) pause();
  else show(previewStill || progress === 1 ? 0 : progress, true);
  previewStill = false;
};
$("seek").oninput = () => {
  previewStill = false;
  show($("seek").value/1000);
};

const descriptions = {
  layouts:"Search saved layouts, inspect their icon maps and assign up to three quick slots.",
  transitions:"Play, reverse or scrub the off-screen scene. Zoom in to inspect individual icons.",
  curves:"Shape each axis with Bézier handles or set exact keyframes.",
  advanced:"Use advanced preset JSON to keyframe effect intensity and override individual icons.",
  files:"Exchange presets as JSON or export an entire transparent scene as a PNG.",
  displays:"Compare saved and connected displays, then choose how to place icons.",
  recovery:"Retry a protected recovery or archive it to keep the current desktop.",
  flags:"Adjust Explorer preferences. Experimental settings are grouped separately.",
  settings:"Choose a startup layout, tune slot colors and pick a gathering point."
};

function choices(id, update) {
  const buttons = [...$(id).children];
  buttons.forEach(button => button.onclick = () => {
    for (const option of buttons) option.setAttribute("aria-pressed", option === button);
    update(button);
  });
}
choices("tour", button => {
  const key = button.dataset.shot;
  $("shot").src = $("enlarge").href = `media/${key}.webp`;
  $("shot").alt = button.textContent;
  $("annotation").textContent = descriptions[key];
});
choices("stories", button => {
  const film = $("film");
  film.src = `media/${button.dataset.film}.mp4`;
  film.setAttribute("aria-label", button.textContent);
  film.play().catch(error => {
    if (error.name !== "AbortError") film.after(`Playback failed: ${error.message}`);
  });
});
const preload = new IntersectionObserver(entries => {
  for (const entry of entries) {
    if (!entry.isIntersecting || document.hidden || !allowAuto()) continue;
    if (entry.target === $("demo")) loadSheet(`${shuffles[0]}-work`, 0);
    else if (introPending) loadSheet(`closeup-${featured}`, 0);
    preload.unobserve(entry.target);
  }
}, {rootMargin:"240px"});
preload.observe($("demo"));
preload.observe($("views"));

let inView = false;
function startIntro() {
  if (!introPending || !inView || document.hidden || !allowAuto()) return;
  clearTimeout(introTimer);
  introTimer = setTimeout(() => {
    if (!introPending || !inView || document.hidden || !allowAuto()) return;
    previewStill = false;
    show(0, true, true);
  }, 450);
}
const observer = new IntersectionObserver(entries => {
  for (const entry of entries) {
    if (entry.target === $("views")) {
      inView = entry.intersectionRatio >= 0.35;
      if (inView) startIntro();
      else if (!entry.isIntersecting) pause();
    } else if (!entry.isIntersecting) entry.target.pause();
  }
}, {threshold:[0,0.35]});
observer.observe($("views"));
document.querySelectorAll("video").forEach(video => observer.observe(video));
reduced.addEventListener("change", () => { if (reduced.matches) pause(); });
document.addEventListener("visibilitychange", () => {
  if (document.hidden) {
    pause();
    document.querySelectorAll("video").forEach(video => video.pause());
  } else startIntro();
});
