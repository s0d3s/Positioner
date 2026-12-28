"use strict";

// Short interactions use complete blobs. No frame on the playback clock needs a network read.
const clips = (() => {
  const memory = new Map();
  const pending = new Map();
  const local = location.protocol === "file:";
  const cacheName = `positioner-clips:${new URL(".", location.href).pathname}`;
  const labels = {lite:"360p30", balanced:"480p60"};
  const menus = document.querySelectorAll(".quality");
  let bytes = 0;
  let quality = "auto";
  let mbps;
  let disk;

  function automatic() {
    const connection = navigator.connection;
    const slow = mbps === undefined
      ? /2g|3g/.test(connection?.effectiveType) || connection?.downlink < 4
      : mbps < 4;
    return connection?.saveData || slow ? "lite" : "balanced";
  }
  function profile() {
    return quality === "auto" ? automatic() : quality;
  }
  function bufferedProfile(name) {
    const tier = profile();
    if (quality !== "auto" || navigator.connection?.saveData) return tier;
    const other = tier === "lite" ? "balanced" : "lite";
    const available = key => memory.has(motion.clips[name][key].url) || pending.has(motion.clips[name][key].url);
    return !available(tier) && available(other) ? other : tier;
  }
  function updateMenus() {
    for (const menu of menus) {
      menu.value = quality;
    }
  }
  for (const menu of menus) {
    menu.add(new Option("Auto", "auto"));
    menu.add(new Option("Lite · 360p30", "lite"));
    menu.add(new Option("Balanced · 480p60", "balanced"));
    menu.onchange = () => {
      quality = menu.value;
      for (const [url, task] of pending) {
        if (!task.claimed) {
          pending.delete(url);
          task.controller.abort();
        }
      }
      updateMenus();
      document.dispatchEvent(new Event("qualitychange"));
    };
  }
  updateMenus();

  // Cache Storage is optional (e.g. private browsing). Scope it to this Pages project.
  async function storage() {
    if (!disk && !local && "caches" in window) {
      disk = caches.open(cacheName).catch(error => {
        console.warn("Persistent clip cache unavailable", error);
        return null;
      });
    }
    return disk;
  }
  async function persist(cache, url, blob) {
    await cache.put(url, new Response(blob, {headers:{"Content-Type":"video/mp4"}}));
    const keys = await cache.keys();
    const path = new URL(url, location.href).pathname;
    await Promise.all(keys.filter((key, index) => index < keys.length-32 ||
      (new URL(key.url).pathname === path && key.url !== new URL(url, location.href).href)
    ).map(key => cache.delete(key)));
  }
  function remember(url, blob) {
    if (memory.has(url)) bytes -= memory.get(url).size;
    memory.set(url, blob);
    bytes += blob.size;
    while (bytes > 12*1024*1024) {
      const oldest = memory.keys().next().value;
      bytes -= memory.get(oldest).size;
      memory.delete(oldest);
    }
    return blob;
  }
  async function download(info, task) {
    const {url} = info;
    const cache = await storage();
    if (cache) {
      const hit = await cache.match(url).catch(error => console.warn("Clip cache read failed", error));
      if (hit) {
        const blob = await hit.blob();
        if (blob.size === info.bytes) return remember(url, blob);
      }
    }
    const start = performance.now();
    const response = await fetch(url, {signal:task.controller.signal, priority:task.claimed ? "high" : "low"});
    if (!response.ok) throw Error(`Video download failed (${response.status}).`);
    const reader = response.body.getReader();
    const parts = [];
    while (true) {
      const {done,value} = await reader.read();
      if (done) break;
      parts.push(value);
      task.loaded += value.byteLength;
    }
    const blob = new Blob(parts, {type:"video/mp4"});
    if (blob.size !== info.bytes) throw Error("Incomplete video. Refresh the page or retry.");
    const elapsed = performance.now()-start;
    if (elapsed > 60 && blob.size >= 60000) {
      mbps = blob.size*8/elapsed/1000;
      document.dispatchEvent(new Event("throughput"));
    }
    if (cache) persist(cache, url, blob).catch(error => console.warn("Clip cache write failed", error));
    return remember(url, blob);
  }

  function request(info) {
    const {url} = info;
    if (memory.has(url)) {
      const blob = memory.get(url);
      memory.delete(url);
      memory.set(url, blob);
      return {loaded:blob.size, promise:Promise.resolve(blob)};
    }
    if (!pending.has(url)) {
      const task = {loaded:0, controller:new AbortController()};
      task.promise = download(info, task).finally(() => {
        if (pending.get(url) === task) pending.delete(url);
      });
      pending.set(url, task);
    }
    return pending.get(url);
  }
  function prefetch(name) {
    if (local || document.hidden || navigator.connection?.saveData) return;
    const info = motion.clips[name][bufferedProfile(name)];
    request(info).promise.catch(error => {
      if (error.name !== "AbortError") console.warn(`Prefetch failed: ${name}`, error);
    });
  }

  function prepare(url, signal) {
    const video = document.createElement("video");
    video.muted = true;
    video.playsInline = true;
    video.preload = "auto";
    return new Promise((resolve, reject) => {
      signal.addEventListener("abort", () => {
        video.pause();
        video.removeAttribute("src");
        video.load();
        if (!local) URL.revokeObjectURL(url);
        reject(signal.reason);
      }, {once:true});
      video.addEventListener("error", () => reject(Error("This video could not be decoded.")), {once:true});
      video.addEventListener("canplaythrough", () => resolve(video), {once:true});
      video.src = url;
    });
  }

  // Each player owns one cancellable selection, including both tracks of a comparison.
  function loader(panel) {
    let controller;
    let timer;
    let timeout;
    const message = panel.querySelector("span");
    const retry = panel.querySelector('[data-action="retry"]');
    const lite = panel.querySelector('[data-action="lite"]');
    function cancel() {
      clearInterval(timer);
      clearTimeout(timeout);
      controller?.abort();
      panel.hidden = true;
    }
    async function load(names, tier, restart, stop) {
      cancel();
      controller = new AbortController();
      const {signal} = controller;
      const entries = names.map(name => motion.clips[name][tier]);
      const tasks = local ? [] : entries.map(request);
      for (const task of tasks) task.claimed = true;
      const total = entries.reduce((sum, entry) => sum+entry.bytes, 0);
      const start = performance.now();
      retry.hidden = lite.hidden = true;
      retry.onclick = () => restart(tier);
      lite.onclick = () => restart("lite");
      panel.querySelector('[data-action="cancel"]').onclick = stop;
      timer = setInterval(() => {
        const elapsed = performance.now()-start;
        const loaded = tasks.reduce((sum, task) => sum+task.loaded, 0);
        panel.hidden = false;
        lite.hidden = tier === "lite" || elapsed < 1200;
        message.textContent = elapsed > 500 && !local ? `Preparing · ${Math.round(loaded*100/total)}%` : "Preparing…";
      }, 150);
      timeout = setTimeout(() => {
        cancel();
        panel.hidden = retry.hidden = false;
        lite.hidden = tier === "lite";
        message.textContent = "Video preparation timed out.";
      }, 30000);
      signal.addEventListener("abort", () => {
        tasks.forEach((task, i) => {
          if (pending.get(entries[i].url) === task) {
            pending.delete(entries[i].url);
            task.controller.abort();
          }
        });
      }, {once:true});
      try {
        const videos = await Promise.all(entries.map(async (info, i) => {
          const blob = local ? null : await tasks[i].promise;
          signal.throwIfAborted();
          return prepare(local ? info.url : URL.createObjectURL(blob), signal);
        }));
        signal.throwIfAborted();
        clearInterval(timer);
        clearTimeout(timeout);
        panel.hidden = true;
        return videos;
      } catch (error) {
        if (!signal.aborted) {
          cancel();
          panel.hidden = retry.hidden = false;
          lite.hidden = tier === "lite";
          message.textContent = `Couldn't load the animation. ${error.message}`;
        }
        return null;
      }
    }
    return {load,cancel};
  }
  return {profile, bufferedProfile, labels, loader, prefetch};
})();
