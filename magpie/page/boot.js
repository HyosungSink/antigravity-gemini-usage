(async () => {
  const withTimeout = (promise, ms) => {
    if (!promise || typeof promise.then !== "function") return Promise.resolve(promise);
    return Promise.race([
      promise,
      new Promise((resolve) => setTimeout(() => resolve(null), ms)),
    ]);
  };
  let port = 3498;
  let lang = (navigator.language || "zh").toLowerCase().startsWith("zh") ? "zh" : "en";
  let theme = "";
  const [helloRes, optRes] = await Promise.allSettled([
    withTimeout(window.magpie?.ready, 1500),
    withTimeout(window.magpie?.options?.get?.(), 1500),
  ]);
  const hello = helloRes.status === "fulfilled" ? helloRes.value : null;
  if (typeof hello?.lang === "string" && hello.lang.trim()) {
    lang = hello.lang.toLowerCase().startsWith("zh") ? "zh" : "en";
  }
  if (hello?.theme === "dark" || hello?.theme === "light") theme = hello.theme;
  const options = optRes.status === "fulfilled" ? optRes.value : null;
  const value = Number(options?.port);
  if (Number.isInteger(value) && value > 0 && value < 65536) port = value;
  const fallback = `http://127.0.0.1:${port}/`;
  let target = "";
  try {
    if (typeof window.magpie?.service === "string" && /^https?:\/\//i.test(window.magpie.service)) {
      target = window.magpie.service;
    }
  } catch {}
  let url;
  try {
    url = new URL(target || fallback, location.href);
  } catch {
    url = new URL(fallback);
  }
  url.searchParams.set("lang", lang);
  if (theme) url.searchParams.set("theme", theme);
  location.replace(url.href);
})().catch(() => {
  try {
    location.replace("http://127.0.0.1:3498/");
  } catch {}
});
