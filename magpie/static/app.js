(() => {
  const $ = (id) => document.getElementById(id);
  const compact = (v) => { const n = Number(v) || 0; if (n >= 1e9) return `${(n / 1e9).toFixed(1)}B`; if (n >= 1e6) return `${(n / 1e6).toFixed(1)}M`; if (n >= 1e3) return `${(n / 1e3).toFixed(1)}K`; return String(Math.round(n)); };
  const pct = (v) => `${((Number(v) || 0) * 100).toFixed(2)}%`;
  const money = (v) => `$${Number(v || 0).toFixed(3)}`;
  const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
  const duration = (v) => v ? `${(v / 1000).toFixed(1)}s` : "—";
  async function load() {
    const data = await (await fetch(`/api/data?period=${encodeURIComponent($("period").value)}`)).json(); const t = data.totals || {};
    $("cards").innerHTML = [["请求",t.requests],["总 Token",compact(t.tokens)],["输入",compact(t.input)],["输出",compact(t.output)],["缓存命中率",pct(t.cache_hit)],["估算费用",money(t.cost)]].map(([l,v])=>`<div class="card"><div class="label">${esc(l)}</div><div class="value">${esc(v)}</div></div>`).join("");
    $("models").innerHTML = (data.models||[]).map(m=>`<tr><td><b>${esc(m.model)}</b></td><td>${m.requests}</td><td>${esc(compact(m.tokens))}</td><td>${esc(pct(m.cache_hit))}</td><td>${esc(money(m.cost))}</td></tr>`).join("");
    $("days").innerHTML = (data.days||[]).map(d=>`<tr><td>${esc(d.day)}</td><td>${d.requests}</td><td>${esc(compact(d.tokens))}</td></tr>`).join("");
    $("requests").innerHTML = (data.requests||[]).slice(0,100).map(r=>{const input=r.input+r.cache_read+r.cache_write;const den=r.input+r.cache_read;const time=new Date(r.time).toLocaleString("zh-CN",{month:"numeric",day:"numeric",hour:"2-digit",minute:"2-digit",second:"2-digit"});return `<tr><td>${esc(time)}</td><td><b>${esc(r.model)}</b></td><td>${esc(compact(input))}</td><td>${esc(compact(r.output))}</td><td>${esc(pct(den?r.cache_read/den:0))}</td><td>${duration(r.ttft_ms)}</td><td>${duration(r.duration_ms)}</td><td>${r.speed?`${Math.round(r.speed)} tok/s`:"—"}</td></tr>`}).join("");
    $("updated").textContent = `范围：${data.period} · 更新时间：${data.generated_at}`;
  }
  $("period").addEventListener("change", load); $("refresh").addEventListener("click", load); load();
})();
