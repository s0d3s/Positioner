"use strict";

const $ = id => document.getElementById(id);

function setupDownloads() {
  const repo = "https://github.com/s0d3s/Positioner/releases";
  const key = "positioner:latest-release:v1";
  const metadata = document.querySelector('script[type="application/ld+json"]');
  const app = JSON.parse(metadata.textContent);
  const downloads = [
    ["installer", "positioner_installer_x64.exe", "Get installer ↓", "Find installer on GitHub ↗"],
    ["portable", "positioner_installer_x64.zip", "Portable ZIP ↓", "Find portable ZIP ↗"],
  ];

  function display({tag_name:tag, published_at:date, assets, draft, prerelease}, cached) {
    const published = Date.parse(date);
    if (draft || prerelease || typeof tag !== "string" || !/^[a-zA-Z0-9.+_-]{1,32}$/.test(tag) ||
        tag === "." || tag === ".." || typeof date !== "string" || !Number.isFinite(published) ||
        !Array.isArray(assets) || !assets.every(a => typeof a?.name === "string" && typeof a.state === "string")) {
      throw Error("Invalid GitHub release metadata.");
    }
    // Release tags need not sort in publication order.
    const current = Date.parse(app.datePublished);
    if (published < current || (published === current && tag !== app.softwareVersion)) return false;
    const uploaded = assets.filter(a => a.state === "uploaded").map(a => a.name);
    for (const [id, name, direct, fallback] of downloads) {
      const link = $(id);
      const url = `${repo}/download/${tag}/${name}`;
      if (cached && link.href === url) continue;
      const available = uploaded.includes(name);
      link.href = available ? url : `${repo}/latest`;
      link.textContent = available ? direct : fallback;
    }
    app.softwareVersion = tag;
    app.datePublished = date;
    app.downloadUrl = `${repo}/tag/${tag}`;
    metadata.textContent = JSON.stringify(app);
    $("release").href = app.downloadUrl;
    $("release").textContent = `${tag} & changelog ↗`;
    return true;
  }

  try {
    const cached = JSON.parse(localStorage.getItem(key));
    if (cached && Number.isFinite(cached.checked) && cached.checked <= Date.now() &&
        display(cached, true) && Date.now() - cached.checked < 15*60*1000) return;
  } catch (error) {
    console.warn("Release cache read failed", error);
  }

  window.addEventListener("load", async () => {
    let release;
    try {
      const response = await fetch("https://api.github.com/repos/s0d3s/Positioner/releases/latest", {
        signal:AbortSignal.timeout(5000), priority:"low", credentials:"omit",
      });
      if (!response.ok) throw Error(`GitHub returned ${response.status}.`);
      release = await response.json();
      if (!display(release, false)) return;
    } catch (error) {
      console.warn("Release check failed", error);
      return;
    }
    try {
      const {tag_name, published_at, assets} = release;
      localStorage.setItem(key, JSON.stringify({
        checked:Date.now(), tag_name, published_at, assets:assets.map(({name, state}) => ({name, state})),
      }));
    } catch (error) {
      console.warn("Release cache write failed", error);
    }
  }, {once:true});
}
setupDownloads();

const reduced = matchMedia("(prefers-reduced-motion: reduce)");
const {presets, featured, shuffles, layouts, palette, routes, fps} = motion;
const allowAuto = () => !reduced.matches && !navigator.connection?.saveData;
for (const key of ["base", "accent", "text", "muted"]) {
  document.documentElement.style.setProperty(`--${key}`, palette[key]);
}

// Lossless sheets are only fetched for explicit, paused frame inspection.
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
    if (sheets.size > 2) sheets.delete(sheets.keys().next().value);
  }
  return sheets.get(url);
}

async function tile(canvas, sequence, key, fraction) {
  const last = Math.round(presets[key].ms*fps/1000);
  const frame = Math.round(last*fraction);
  const index = Math.floor(frame/6);
  const current = loadSheet(sequence, index);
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

// Keep the CSS wallpaper as a fallback when the browser cannot preload the idle frame.
const wallpaper = $("wallpaper");
wallpaper.addEventListener("loadeddata", () => { wallpaper.hidden = false; });
wallpaper.addEventListener("error", () => {
  wallpaper.hidden = true;
  console.warn("Using the static wallpaper because video decoding failed.", wallpaper.error);
});
function loadWallpaper() {
  if (!reduced.matches && !wallpaper.src) wallpaper.src = "media/desktop-still.mp4";
}
loadWallpaper();
reduced.addEventListener("change", loadWallpaper);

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
let pendingMove;
const desktopLoader = clips.loader($("desktopLoad"));
let desktopRequest = 0;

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

function cancelMove() {
  desktopRequest++;
  desktopLoader.cancel();
  pendingMove = null;
  $("status").textContent = "Choose a layout to try again.";
}

function predict(target) {
  if (!allowAuto() || clips.profile() === "lite") return;
  if (target === layouts.work) clips.prefetch("work-focus");
  if (target === layouts.focus) clips.prefetch("focus-play");
  if (target === layouts.play) clips.prefetch("play-work");
}

async function move(target, start = current, requestedTier) {
  if (moving) return;
  const ticket = ++desktopRequest;
  desktopLoader.cancel();
  const layout = points => Object.keys(layouts).find(key => layouts[key] === points);
  const route = `${layout(start)}-${layout(target)}`;
  const key = routes[route];
  const controls = $("demo").querySelectorAll(".controls button,.slots button,#replay");
  $("effect").textContent = reduced.matches ? "Motion off" : presets[key || "smooth"].name;
  try {
    if (!reduced.matches && start !== target) {
      let video;
      if (key) {
        const tier = requestedTier || clips.bufferedProfile(route);
        pendingMove = () => move(target, start);
        const result = await desktopLoader.load([route], tier, q => move(target, start, q), cancelMove);
        if (!result || ticket !== desktopRequest) return;
        [video] = result;
      }
      moving = true;
      controls.forEach(button => button.disabled = true);
      $("desktop").inert = true;
      $("status").textContent = "Moving icons…";
      if (video) {
        $("overlay").replaceChildren(video);
        $("desktop").hidden = true;
        $("overlay").hidden = false;
        await new Promise((resolve,reject) => {
          video.onended = resolve;
          video.onerror = () => reject(Error("Transition playback failed. Please retry."));
          video.play().catch(reject);
        });
      } else {
        const began = performance.now();
        let fraction = 0;
        while (fraction < 1) {
          fraction = Math.max(0, Math.min(1, ((await nextPaint())-began)/presets.smooth.ms));
          const t = motion.smooth[Math.round(fraction*120)];
          drawDesktop(start.map((point, i) => point.map((v,j) => v+(target[i][j]-v)*t)));
        }
      }
    }
    current = target;
    selectSlot(target);
    predict(target);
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
    if (ticket === desktopRequest) {
      pendingMove = null;
      drawDesktop(current);
      if (moving) {
        moving = false;
        desktopLoader.cancel();
        $("overlay").replaceChildren();
        controls.forEach(button => button.disabled = false);
        $("desktop").inert = false;
      }
    }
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
    desktopRequest++;
    desktopLoader.cancel();
    pendingMove = null;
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
let seekTimer;
const playground = $("motion");
const viewer = $("views");
let controlsTimer;

function revealControls() {
  clearTimeout(controlsTimer);
  playground.classList.remove("quiet");
  if (playing && playground.classList.contains("expanded")) {
    controlsTimer = setTimeout(() => {
      if (playing && !$("labSettings").matches(":popover-open") &&
          !playground.querySelector("button:focus-visible,select:focus-visible,input:focus-visible")) {
        playground.classList.add("quiet");
      }
    }, 900);
  }
}

function expanded(value) {
  playground.classList.toggle("expanded", value);
  $("expand").textContent = value ? "Exit fullscreen" : "Fullscreen";
  revealControls();
  if (value) viewer.focus({preventScroll:true});
  else {
    $("expand").focus({preventScroll:true});
    playground.scrollIntoView({block:"center", behavior:"instant"});
  }
}

async function toggleFullscreen() {
  try {
    if (document.fullscreenElement === playground) await document.exitFullscreen();
    else if (document.fullscreenEnabled && playground.requestFullscreen) await playground.requestFullscreen();
    else expanded(!playground.classList.contains("expanded"));
  } catch (error) {
    $("origin").textContent = `Fullscreen unavailable: ${error.message}`;
  }
}

document.addEventListener("fullscreenchange", () => expanded(document.fullscreenElement === playground));
$("expand").onclick = toggleFullscreen;
viewer.ondblclick = event => {
  if (!event.target.closest("input,button")) toggleFullscreen();
};
$("split").oninput = event => $("screens").style.setProperty("--split", `${event.target.value}%`);
for (const type of ["pointermove","pointerdown","focusin"]) {
  playground.addEventListener(type, revealControls);
}

const studyLoader = clips.loader($("studyLoad"));
const referencePlayer = $("reference").querySelector(".player");
const referenceCanvas = $("reference").querySelector("canvas");
let selection;

function pause() {
  clearTimeout(introTimer);
  clearTimeout(seekTimer);
  generation++;
  for (const video of selection?.videos || []) video.pause();
  playing = false;
  revealControls();
  $("play").textContent = progress === 1 ? "Replay" : "Play";
}

function clearStudy() {
  pause();
  studyLoader.cancel();
  selection = null;
  $("primary").replaceChildren();
  referencePlayer.replaceChildren();
  $("still").hidden = false;
  $("study").hidden = $("primary").hidden = true;
  $("reference").hidden = $("comparisonLabel").hidden = true;
}

function updateTimeline(fraction) {
  const duration = presets[presetKey].ms;
  progress = fraction;
  $("seek").value = progress*1000;
  $("clock").textContent = `${(duration*progress/1000).toFixed(2)} / ${(duration/1000).toFixed(2)} s`;
}

function poster() {
  clearStudy();
  previewStill = true;
  updateTimeline(presets[featured].preview);
  $("play").textContent = "Play";
  $("origin").textContent = `${fps} fps · Native preview`;
}

function cancelStudy() {
  $("compare").checked = $("inspect").checked = false;
  $("pattern").value = "closeup";
  selectStudy(featured);
  poster();
}

function playbackRate() {
  if (!selection?.videos) return;
  const [main, reference] = selection.videos;
  main.playbackRate = Number($("speed").value);
  if (reference) reference.playbackRate = main.playbackRate*reference.duration/main.duration;
}

function follow(video, ticket) {
  const tick = () => {
    if (generation !== ticket || !playing) return;
    updateTimeline(Math.min(1,video.currentTime/video.duration));
    if (video.requestVideoFrameCallback) video.requestVideoFrameCallback(tick);
    else requestAnimationFrame(tick);
  };
  tick();
}

async function show(fraction, animate = false, intro = false, requestedTier) {
  introPending = false;
  pause();
  const pattern = $("pattern").value;
  const compare = $("compare").checked && presetKey !== "smooth";
  const names = [`${pattern}-${presetKey}`];
  if (compare) names.push(`${pattern}-smooth`);
  const inspect = $("inspect").checked && !animate;
  $("inspect").checked = inspect;
  const id = names.join(",");
  if ((inspect && selection) || (!inspect && selection?.id !== id) || requestedTier || selection?.stale) clearStudy();
  const ticket = generation;
  try {
    if (inspect) {
      $("origin").textContent = "Loading original frame…";
      const requests = [tile($("study"), names[0], presetKey, fraction)];
      if (compare) requests.push(tile(referenceCanvas, names[1], "smooth", fraction));
      const draws = await Promise.all(requests);
      if (generation !== ticket) return;
      draws.forEach(draw => draw());
      $("origin").textContent = "Lossless inspection · Play returns to buffered video";
    } else {
      if (!selection) {
        const tier = requestedTier || clips.bufferedProfile(names[0]);
        const ready = studyLoader.load(names, tier, q => show(fraction, animate, false, q), cancelStudy);
        selection = {id, tier, ready};
      }
      const videos = await selection.ready;
      if (generation !== ticket) return;
      if (!videos) {
        selection = null;
        $("origin").textContent = "Animation unavailable";
        return;
      }
      if (!selection.videos) {
        selection.videos = videos;
        $("primary").replaceChildren(videos[0]);
        if (compare) referencePlayer.replaceChildren(videos[1]);
      }
      $("origin").textContent = `${clips.labels[selection.tier]} · Buffered${compare ? " · Matched progress" : ""}`;
      playbackRate();
      for (const video of videos) {
        const time = fraction*video.duration;
        if (Math.abs(video.currentTime-time) > 0.001) video.currentTime = time;
      }
    }
    $("study").hidden = referenceCanvas.hidden = !inspect;
    $("primary").hidden = referencePlayer.hidden = inspect;
    $("reference").hidden = $("comparisonLabel").hidden = !compare;
    $("still").hidden = true;
    updateTimeline(fraction);
    if (animate) {
      playing = true;
      revealControls();
      $("play").textContent = "Pause";
      const [main] = selection.videos;
      main.onended = () => {
        if (generation !== ticket) return;
        updateTimeline(1);
        pause();
        if (intro) introTimer = setTimeout(poster, 650);
      };
      await Promise.all(selection.videos.map(video => video.play()));
      follow(main, ticket);
    }
  } catch (error) {
    if (generation === ticket) {
      clearStudy();
      $("origin").textContent = error.message;
    }
  }
}

function selectStudy(key) {
  presetKey = key;
  const preset = presets[key];
  $("presetMenu").value = key;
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
  previewStill = !allowAuto() || $("inspect").checked;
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
  $("presetMenu").add(new Option(preset.name, key));
}
selectStudy(featured);
poster();
$("presetMenu").onchange = event => choose(event.target.value);
$("pattern").onchange = () => choose(presetKey);
$("compare").onchange = () => show(progress, playing);
$("inspect").onchange = () => {
  $("labSettings").hidePopover();
  show(progress);
};
$("speed").onchange = playbackRate;
$("play").onclick = () => {
  if (playing) pause();
  else show(previewStill || progress === 1 ? 0 : progress, true);
  previewStill = false;
};
$("seek").oninput = () => {
  previewStill = false;
  const fraction = $("seek").value/1000;
  if ($("inspect").checked) {
    pause();
    updateTimeline(fraction);
    seekTimer = setTimeout(() => show(fraction), 100);
  } else show(fraction);
};

document.addEventListener("keydown", event => {
  if (event.ctrlKey || event.altKey || event.metaKey || event.defaultPrevented) return;
  if (!playground.contains(event.target) && !(inView && event.target === document.body)) return;
  if ($("labSettings").matches(":popover-open")) return;
  revealControls();
  if (event.key === "Escape" && playground.classList.contains("expanded")) {
    toggleFullscreen();
    return;
  }
  if (event.target.closest("select,input:not(#seek),a")) return;
  if (event.key.toLowerCase() === "f") {
    if (!event.repeat) toggleFullscreen();
  } else if (event.code === "Space" && !event.target.closest("button")) {
    if (!event.repeat) $("play").click();
  } else if (event.key === "ArrowLeft" || event.key === "ArrowRight") {
    const sequence = `${$("pattern").value}-${presetKey}`;
    const tier = selection?.tier || clips.bufferedProfile(sequence);
    const inspect = $("inspect").checked;
    const rate = !inspect && tier === "lite" ? 30 : fps;
    const count = Math.round((selection?.videos?.[0].duration ?? presets[presetKey].ms/1000)*rate);
    const frame = Math.round(progress*count) + (event.key === "ArrowLeft" ? -1 : 1);
    previewStill = false;
    show(Math.min(1,Math.max(0,frame/count)));
  } else return;
  event.preventDefault();
});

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
function setStory(video, name) {
  video.cancelBuffer();
  video.preload = "none";
  video.dataset.story = name;
  video.src = motion.clips[name][clips.profile()].url;
}
const stories = document.querySelectorAll("video[data-story]");
for (const video of stories) {
  const notice = document.createElement("div");
  notice.className = "buffer";
  notice.hidden = true;
  const message = document.createElement("span");
  message.setAttribute("role", "status");
  const action = document.createElement("button");
  notice.append(message, action);
  video.after(notice);
  let preparing = false;
  let timeout;
  let indicator;
  video.cancelBuffer = () => {
    preparing = false;
    clearTimeout(timeout);
    clearTimeout(indicator);
    notice.hidden = true;
  };
  function failed() {
    video.cancelBuffer();
    notice.hidden = false;
    message.textContent = "Could not play the video.";
    action.textContent = "Retry";
    action.onclick = () => {
      setStory(video, video.dataset.story);
      video.startStory();
    };
  }
  video.startStory = () => {
    video.play().catch(error => {
      if (error.name !== "AbortError") failed();
    });
  };
  function playBuffered() {
    if (!preparing || !video.buffered.length) return;
    // Buffer through the first particle burst; the remaining story streams normally.
    if (video.buffered.start(0) > 0.1 || video.buffered.end(0) < Math.min(3, video.duration-0.1)) return;
    video.cancelBuffer();
    video.startStory();
  }
  video.addEventListener("play", () => {
    if (video.currentTime > 0 || video.readyState >= 3 || location.protocol === "file:") return;
    video.pause();
    if (preparing) return;
    preparing = true;
    video.preload = "auto";
    indicator = setTimeout(() => {
      notice.hidden = false;
      message.textContent = "Buffering video…";
      action.textContent = "Cancel";
      action.onclick = () => setStory(video, video.dataset.story);
    }, 150);
    timeout = setTimeout(failed, 20000);
    playBuffered();
  });
  video.addEventListener("progress", playBuffered);
  video.addEventListener("loadeddata", playBuffered);
  video.addEventListener("error", failed);
  setStory(video, video.dataset.story);
}
document.addEventListener("throughput", () => {
  for (const video of stories) {
    if (video.paused && video.readyState === 0 && video.preload === "none") {
      const url = motion.clips[video.dataset.story][clips.profile()].url;
      if (video.getAttribute("src") !== url) video.src = url;
    }
  }
});
document.addEventListener("qualitychange", () => {
  if (pendingMove && !moving) pendingMove();
  else if (!moving) desktopLoader.cancel();
  for (const video of stories) {
    if (video.paused) setStory(video, video.dataset.story);
  }
  if (selection && playing) {
    selection.stale = true;
  } else if (selection) {
    clearStudy();
    show(progress);
  }
});
choices("stories", button => {
  const film = $("film");
  setStory(film, button.dataset.film);
  film.setAttribute("aria-label", button.textContent);
  film.startStory();
});
const preload = new IntersectionObserver(entries => {
  for (const entry of entries) {
    if (!entry.isIntersecting || document.hidden || !allowAuto()) continue;
    if (entry.target === $("demo")) clips.prefetch(`${shuffles[0]}-work`);
    else if (introPending) clips.prefetch(`closeup-${featured}`);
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
      else if (!entry.isIntersecting) {
        if (selection && !selection.videos) cancelStudy();
        else pause();
      }
    } else if (!entry.isIntersecting) {
      entry.target.cancelBuffer();
      entry.target.pause();
    }
  }
}, {threshold:[0,0.35]});
observer.observe($("views"));
stories.forEach(video => observer.observe(video));
reduced.addEventListener("change", () => { if (reduced.matches) pause(); });
document.addEventListener("visibilitychange", () => {
  if (document.hidden) {
    pause();
    stories.forEach(video => {
      video.cancelBuffer();
      video.pause();
    });
  } else startIntro();
});
