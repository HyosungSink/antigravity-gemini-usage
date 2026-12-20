(async () => {
  let port = 3498;
  let lang = (navigator.language || "zh").toLowerCase().startsWith("zh") ? "zh" : "en";
  let theme = "";
  const [helloRes, optRes] = await Promise.allSettled([
    window.magpie?.ready,
    window.magpie?.options?.get?.(),
  ]);
  const hello = helloRes.status === "fulfilled" ? helloRes.value : null;
  if (hello?.lang) lang = hello.lang.toLowerCase().startsWith("zh") ? "zh" : "en";
  if (hello?.theme === "dark" || hello?.theme === "light") theme = hello.theme;
  const options = optRes.status === "fulfilled" ? optRes.value : null;
  const value = Number(options?.port);
  if (Number.isInteger(value) && value > 0 && value < 65536) port = value;
  let target = "";
  try {
    if (/^https?:\/\//.test(window.magpie?.service || "")) target = window.magpie.service;
  } catch {}
  if (!target) target = `http://127.0.0.1:${port}/`;
  const url = new URL(target, location.href);
  url.searchParams.set("lang", lang);
  if (theme) url.searchParams.set("theme", theme);
  location.replace(url.href);
})();
