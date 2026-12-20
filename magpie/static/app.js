(()=>{var Pt={"gemini-4-neon":"#d81b60","gemini-4-hydrogen":"#0d9488","gemini-4-helium":"#7c3aed","gemini-4-carbon":"#2563eb","gemini-4-argon":"#ea580c","gemini-4-argon-trial":"#f59e0b","gemini-flash-worker-agy":"#0891b2","gemini-pro-orchestrator-g1-pro":"#6366f1",Antigravity:"#4f46e5","Antigravity Insiders":"#7c3aed","Antigravity CLI":"#0d9488","Antigravity ACP":"#ea580c"},Ht=["#d81b60","#0d9488","#7c3aed","#2563eb","#ea580c","#0891b2","#16a34a","#db2777","#d97706","#64748b"],Ot={zh:{title:"Antigravity Gemini \u672C\u5730\u7528\u91CF",localOnly:"\u4EC5\u672C\u5730\u6570\u636E",updatedAt:(a,o)=>`\u66F4\u65B0\u4E8E ${a}${o!=null?` \xB7 ${o}ms`:""}`,loading:"\u6B63\u5728\u8BFB\u53D6\u672C\u5730\u4F1A\u8BDD\u2026",refresh:"\u5237\u65B0",periods:{today:"\u4ECA\u5929","7d":"\u8FD1 7 \u5929","30d":"\u8FD1 30 \u5929",all:"\u5168\u90E8",custom:"\u81EA\u5B9A\u4E49"},rangeStart:"\u8D77\u59CB\u65E5\u671F",rangeEnd:"\u7ED3\u675F\u65E5\u671F",rangeApply:"\u5E94\u7528\u8303\u56F4",rangeToToday:"\u81F3\u4ECA",rangeBounds:(a,o)=>`\u672C\u5730\u8BB0\u5F55\uFF1A${a} ~ ${o}`,kpi:{tokens:"Token",requests:"\u8BF7\u6C42",cost:"\u4F30\u7B97\u8D39\u7528",cacheHit:"\u7F13\u5B58\u547D\u4E2D\u7387",speed:"\u8F93\u51FA\u901F\u5EA6",input:"\u8F93\u5165",output:"\u8F93\u51FA",cache:"\u7F13\u5B58",sessions:a=>`${a} \u4E2A\u4F1A\u8BDD`,activeDays:a=>`\u6D3B\u8DC3 ${a} \u5929`,unpriced:a=>`${a} \u6B21\u8C03\u7528\u672A\u8BA1\u4EF7`,allPriced:"\u6309\u516C\u5F00\u4EF7\u76EE\u672C\u5730\u4F30\u7B97",cacheDetail:(a,o)=>`\u547D\u4E2D ${a} / \u8F93\u5165 ${o}`,timedCount:a=>`${a} \u6B21\u8BA1\u65F6`,avgTtft:a=>`\u9996\u5B57\u5E73\u5747 ${a}`,tokPerSec:"token/\u79D2"},metrics:{tokens:"Token",cost:"\u8D39\u7528",requests:"\u8BF7\u6C42",speed:"\u901F\u5EA6",ttft_ms:"\u9996\u5B57\u8017\u65F6"},chartBar:"\u67F1\u72B6\u56FE",chartArea:"\u9762\u79EF\u6298\u7EBF\u56FE",heatmapTitle:"\u7528\u91CF\u70ED\u529B\u56FE",heatmapSub:a=>`\u6700\u8FD1 8 \u5468\u7684\u6BCF\u65E5\u7528\u91CF \xB7 \u6D3B\u8DC3 ${a} \u5929`,heatmapHint:"\u70B9\u51FB\u6709\u8BB0\u5F55\u7684\u65E5\u671F\u53EF\u7B5B\u9009\u4E0B\u65B9\u660E\u7EC6",hmTotal:"\u8FD1 8 \u5468\u603B\u91CF",hmAvg:"\u6D3B\u8DC3\u65E5\u5747",hmPeak:"\u5355\u65E5\u5CF0\u503C",hmActive:"\u6D3B\u8DC3\u5929\u6570",hmActiveSub:(a,o)=>`\u5360\u6BD4 ${Math.round(a/o*100)}%`,hmPeakHint:"\u70B9\u51FB\u7B5B\u9009\u5F53\u65E5",less:"\u5C11",more:"\u591A",weekdays:["\u5468\u4E00","","\u5468\u4E09","","\u5468\u4E94","","\u5468\u65E5"],months:["1\u6708","2\u6708","3\u6708","4\u6708","5\u6708","6\u6708","7\u6708","8\u6708","9\u6708","10\u6708","11\u6708","12\u6708"],searchPlaceholder:"\u641C\u7D22\u6A21\u578B\u3001\u5F3A\u5EA6\u6216\u4F1A\u8BDD ID\u2026",clearFilter:"\u6E05\u9664\u7B5B\u9009",cols:{time:"\u65F6\u95F4",agent:"Agent",model:"\u5B9E\u9645\u6A21\u578B",input:"\u8F93\u5165\uFF08\u542B\u7F13\u5B58\uFF09",output:"\u8F93\u51FA",cacheHit:"\u7F13\u5B58\u547D\u4E2D\u7387",cost:"\u4F30\u7B97\u8D39\u7528",ttft:"\u9996\u5B57\u8017\u65F6",duration:"\u603B\u8017\u65F6",speed:"\u8F93\u51FA\u901F\u5EA6"},detail:{fullTime:"\u5B8C\u6574\u65F6\u95F4",conversation:"\u4F1A\u8BDD ID",step:"Step \u5E8F\u53F7",rawModel:"\u8BF7\u6C42\u6A21\u578B",effort:"\u63A8\u7406\u5F3A\u5EA6",uncachedIn:"\u672A\u7F13\u5B58\u8F93\u5165",cacheRead:"\u7F13\u5B58\u8BFB\u53D6",cacheWrite:"\u7F13\u5B58\u5199\u5165",decodeTime:"\u89E3\u7801\u8017\u65F6"},loadMore:a=>`\u663E\u793A\u66F4\u591A\uFF08\u8FD8\u6709 ${a} \u6761\uFF09`,noData:"\u5F53\u524D\u7B5B\u9009\u6761\u4EF6\u4E0B\u6682\u65E0\u8BB0\u5F55",noChartData:"\u8BE5\u65F6\u95F4\u8303\u56F4\u5185\u6682\u65E0\u6570\u636E",summaryLine:(a,o,m,t,y)=>`${a} \u4E2A\u8BF7\u6C42 \xB7 \u8F93\u5165 ${o} \xB7 \u8F93\u51FA ${m} \xB7 \u7F13\u5B58\u5199\u5165 ${t} \xB7 \u7F13\u5B58\u8BFB\u53D6 ${y}`,breakdownMeta:(a,o,m,t,y,x)=>`${a} \u4E2A\u8BF7\u6C42${o?` \xB7 ${o}`:""}${m?` \xB7 ${m}`:""}${t?` \xB7 \u9996\u5B57 ${t}`:""} \xB7 \u547D\u4E2D\u7387 ${y} \xB7 ${x}`,footerNote:a=>`\u53EA\u8BFB\u89E3\u6790\u672C\u673A ${a} \u4E2A Antigravity \u4F1A\u8BDD\u6587\u4EF6 \xB7 \u8D39\u7528\u4E3A\u672C\u5730\u4F30\u7B97\uFF0C\u672A\u67E5\u8BE2 Google \u670D\u52A1\u7AEF\u5269\u4F59\u989D\u5EA6`,dedupNote:a=>`\u5DF2\u53BB\u91CD ${a} \u6761 Side question \u8BF7\u6C42`,totalLabel:"\u5408\u8BA1",secUnit:"\u79D2",retry:"\u91CD\u8BD5",themeToggle:"\u5207\u6362\u660E\u6697\u4E3B\u9898"},en:{title:"Antigravity Gemini Usage",localOnly:"Local only",updatedAt:(a,o)=>`Updated ${a}${o!=null?` \xB7 ${o}ms`:""}`,loading:"Reading local sessions\u2026",refresh:"Refresh",periods:{today:"Today","7d":"7D","30d":"30D",all:"All",custom:"Custom"},rangeStart:"From",rangeEnd:"To",rangeApply:"Apply",rangeToToday:"To Today",rangeBounds:(a,o)=>`Local history: ${a} ~ ${o}`,kpi:{tokens:"Tokens",requests:"Requests",cost:"Est. Cost",cacheHit:"Cache Hit Rate",speed:"Output Speed",input:"In",output:"Out",cache:"Cache",sessions:a=>`${a} sessions`,activeDays:a=>`${a} active days`,unpriced:a=>`${a} unpriced calls`,allPriced:"Local list-price estimate",cacheDetail:(a,o)=>`${a} hit / ${o} input`,timedCount:a=>`${a} timed`,avgTtft:a=>`avg TTFT ${a}`,tokPerSec:"tok/s"},metrics:{tokens:"Tokens",cost:"Cost",requests:"Requests",speed:"Speed",ttft_ms:"TTFT"},chartBar:"Bar chart",chartArea:"Area chart",heatmapTitle:"Activity Heatmap",heatmapSub:a=>`Daily usage over the past 8 weeks \xB7 ${a} active days`,heatmapHint:"Click any active day to filter requests below",hmTotal:"8-Week Total",hmAvg:"Active Daily Avg",hmPeak:"Peak Day",hmActive:"Active Days",hmActiveSub:(a,o)=>`${Math.round(a/o*100)}% of days`,hmPeakHint:"Click to filter",less:"Less",more:"More",weekdays:["Mon","","Wed","","Fri","","Sun"],months:["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"],searchPlaceholder:"Filter model, effort, or session\u2026",clearFilter:"Clear",cols:{time:"Time",agent:"Agent",model:"Served Model",input:"Input (incl. cache)",output:"Output",cacheHit:"Cache Hit",cost:"Est. Cost",ttft:"TTFT",duration:"Duration",speed:"Speed"},detail:{fullTime:"Timestamp",conversation:"Conversation ID",step:"Step Index",rawModel:"Requested Model",effort:"Effort",uncachedIn:"Uncached Input",cacheRead:"Cache Read",cacheWrite:"Cache Write",decodeTime:"Decode Time"},loadMore:a=>`Load more (${a} remaining)`,noData:"No matching requests",noChartData:"No usage data in this period",summaryLine:(a,o,m,t,y)=>`${a} requests \xB7 In ${o} \xB7 Out ${m} \xB7 Cache write ${t} \xB7 Cache read ${y}`,breakdownMeta:(a,o,m,t,y,x)=>`${a} reqs${o?` \xB7 ${o}`:""}${m?` \xB7 ${m}`:""}${t?` \xB7 TTFT ${t}`:""} \xB7 Hit ${y} \xB7 ${x}`,footerNote:a=>`Read-only from ${a} local Antigravity transcripts \xB7 Cost is estimated; server quota is never queried`,dedupNote:a=>`${a} duplicate Side question calls removed`,totalLabel:"Total",secUnit:"s",retry:"Retry",themeToggle:"Toggle light/dark theme"}};function e(a){return String(a??"").replace(/[&<>"']/g,o=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"})[o])}function Dt(a){if(Pt[a])return Pt[a];let o=0;for(let m=0;m<a.length;m++)o=o*31+a.charCodeAt(m)>>>0;return Ht[o%Ht.length]}function L(a){let o=Number(a)||0;return o>=1e9?`${(o/1e9).toFixed(o>=1e10?0:1).replace(/\.0$/,"")}B`:o>=1e6?`${(o/1e6).toFixed(o>=1e8?0:1).replace(/\.0$/,"")}M`:o>=1e3?`${(o/1e3).toFixed(o>=1e5?0:1).replace(/\.0$/,"")}K`:String(Math.round(o))}function ut(a,o=!1){let m=Number(a)||0;return o?m>=100?`$${m.toFixed(1)}`:m>=1?`$${m.toFixed(2)}`:`$${m.toFixed(3)}`:m>=100?`$${m.toFixed(2)}`:m>=1?`$${m.toFixed(2)}`:`$${m.toFixed(3)}`}function Lt(a,o=2){return`${((Number(a)||0)*100).toFixed(o)}%`}function yt(a,o){if(!a||a<=0)return"\u2014";let m=a/1e3,t=m>=10?m.toFixed(0):m.toFixed(1);return o==="zh"?`${t} \u79D2`:`${t}s`}function Bt(a,o){return!a||a<=0?"\u2014":`${Math.round(a)} ${o==="zh"?"token/\u79D2":"tok/s"}`}function _t(a,o,m){let t=Number(o)||0;return a==="tokens"?L(t):a==="cost"?ut(t,!0):a==="requests"?String(Math.round(t)):a==="speed"?t>0?`${Math.round(t)} tok/s`:"0":a==="ttft_ms"?t>0?`${(t/1e3).toFixed(1)}s`:"0s":String(t)}function Qt(a){if(!a||a<=0)return 4;let o=Math.floor(Math.log10(a)),m=Math.pow(10,o),t=a/m,y;return t<=1?y=1:t<=2?y=2:t<=2.5?y=2.5:t<=4?y=4:t<=5?y=5:t<=8?y=8:y=10,y*m}function te(a,o,m){let t=a.length;if(t===0)return"";if(t===1)return`M ${a[0].x.toFixed(1)} ${a[0].y.toFixed(1)}`;let y=new Array(t-1),x=new Array(t-1);for(let u=0;u<t-1;u++)y[u]=a[u+1].x-a[u].x||1,x[u]=(a[u+1].y-a[u].y)/y[u];let q=new Array(t);q[0]=x[0],q[t-1]=x[t-2];for(let u=1;u<t-1;u++)if(x[u-1]*x[u]<=0)q[u]=0;else{let R=2*y[u]+y[u-1],K=y[u]+2*y[u-1];q[u]=(R+K)/(R/x[u-1]+K/x[u])}for(let u=0;u<t-1;u++)if(Math.abs(x[u])<1e-9)q[u]=0,q[u+1]=0;else{let R=q[u]/x[u],K=q[u+1]/x[u],Z=Math.hypot(R,K);if(Z>3){let st=3/Z;q[u]=st*R*x[u],q[u+1]=st*K*x[u]}}let z=u=>Math.max(m,Math.min(o,u)),ht=`M ${a[0].x.toFixed(1)} ${a[0].y.toFixed(1)}`;for(let u=0;u<t-1;u++){let R=y[u]/3,K=a[u].x+R,Z=z(a[u].y+q[u]*R),st=a[u+1].x-R,St=z(a[u+1].y-q[u+1]*R);ht+=` C ${K.toFixed(1)} ${Z.toFixed(1)}, ${st.toFixed(1)} ${St.toFixed(1)}, ${a[u+1].x.toFixed(1)} ${a[u+1].y.toFixed(1)}`}return ht}var U={brand:'<svg width="17" height="17" viewBox="0 0 128 128" fill="none"><path d="M23 90l30-38c10-12 21-18 34-18h18" stroke="currentColor" stroke-width="13" stroke-linecap="round"/><path d="M96 90 65 52" stroke="#f59553" stroke-width="13" stroke-linecap="round"/><circle cx="32" cy="90" r="11" fill="currentColor"/><circle cx="96" cy="90" r="11" fill="#f59553"/></svg>',refresh:'<svg width="13.5" height="13.5" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round"><path d="M21 12a9 9 0 1 1-2.64-6.36"/><polyline points="21 3 21 9 15 9"/></svg>',bar:'<svg width="14" height="14" viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><line x1="5" y1="16" x2="5" y2="10"/><line x1="10" y1="16" x2="10" y2="5"/><line x1="15" y1="16" x2="15" y2="8"/></svg>',area:'<svg width="14" height="14" viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polyline points="3 14 7.5 9.5 11.5 12 17 5.5"/></svg>',search:'<svg class="search-icon" width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round"><circle cx="11" cy="11" r="7.5"/><line x1="16.65" y1="16.65" x2="21" y2="21"/></svg>',sun:'<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><circle cx="12" cy="12" r="4.5"/><path d="M12 2v2M12 20v2M4.93 4.93l1.41 1.41M17.66 17.66l1.41 1.41M2 12h2M20 12h2M4.93 19.07l1.41-1.41M17.66 6.34l1.41-1.41"/></svg>',moon:'<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z"/></svg>',calendar:'<svg width="12.5" height="12.5" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="4" width="18" height="18" rx="3"/><line x1="16" y1="2" x2="16" y2="6"/><line x1="8" y1="2" x2="8" y2="6"/><line x1="3" y1="10" x2="21" y2="10"/></svg>',agyMark:'<svg width="14" height="14" viewBox="0 0 24 24" fill="none"><path d="M4.5 19L11 5.5c.4-.8 1.6-.8 2 0L19.5 19" stroke="#4f6ef7" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"/><path d="M8 14.5c2.2-1.8 5.8-1.8 8 0" stroke="#7c3aed" stroke-width="2.2" stroke-linecap="round"/></svg>',cliMark:'<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="#0d9488" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><polyline points="5 8 10 12 5 16"/><line x1="12" y1="16" x2="19" y2="16"/></svg>'};function It(a,o){let t={lang:(o.initialLang||navigator.language||"zh").toLowerCase().startsWith("zh")?"zh":"en",period:o.initialPeriod||"7d",customStart:o.initialStart||"",customEnd:o.initialEnd||"",rangeOpen:o.initialPeriod==="custom",metric:"tokens",chartType:"area",heatmapMetric:"tokens",selectedSeries:null,selectedDay:null,search:"",visibleLimit:50,fetchLimit:o.defaultLimit||250,expandedKey:null,data:null,loading:!1,error:null,lastLatencyMs:null,themeOverride:o.initialTheme||null};(t.themeOverride==="dark"||t.themeOverride==="light")&&document.documentElement.setAttribute("data-theme",t.themeOverride);let y=0,x=null,q=null,z=null,ht=null,u=()=>Ot[t.lang]||Ot.zh;function R(){return x||(x=document.createElement("div"),x.className="floating-tip",document.body.appendChild(x)),x}function K(i,s,l){let r=R();r.innerHTML=i,r.classList.add("visible");let p=r.getBoundingClientRect(),$=12,f=s+14,b=l-12;f+p.width+$>window.innerWidth&&(f=s-p.width-14),b+p.height+$>window.innerHeight&&(b=window.innerHeight-p.height-$),f<$&&(f=$),b<$&&(b=$),r.style.left=`${f}px`,r.style.top=`${b}px`}function Z(){x&&x.classList.remove("visible")}function st(i){if(!i)return"";let s=new Date(i);return Number.isNaN(s.getTime())?i:s.toLocaleTimeString(t.lang==="zh"?"zh-CN":"en-US",{hour:"2-digit",minute:"2-digit",second:"2-digit",hour12:!1})}function St(i){let s=new Date(i);if(Number.isNaN(s.getTime()))return String(i||"");let l=String(s.getHours()).padStart(2,"0"),r=String(s.getMinutes()).padStart(2,"0"),p=String(s.getSeconds()).padStart(2,"0");if(t.period==="today"||t.period==="custom"&&t.data&&t.data.start_date===t.data.end_date)return`${l}:${r}:${p}`;let f=String(s.getMonth()+1).padStart(2,"0"),b=String(s.getDate()).padStart(2,"0");return`${f}-${b} ${l}:${r}:${p}`}function At(){let i=document.documentElement.getAttribute("data-theme");return i==="dark"?!0:i==="light"?!1:window.matchMedia&&window.matchMedia("(prefers-color-scheme: dark)").matches}function zt(){let i=At()?"light":"dark";t.themeOverride=i,document.documentElement.setAttribute("data-theme",i),E()}async function it({keepScroll:i=!0}={}){let s=++y;t.loading=!0,t.error=null,Ut();let l=performance.now();try{let r=await o.fetchData({period:t.period,start:t.period==="custom"?t.customStart:"",end:t.period==="custom"?t.customEnd:"",limit:t.fetchLimit});if(s!==y)return;t.data=r,r.period==="custom"&&(r.start_date&&(t.customStart=r.start_date),r.end_date&&(t.customEnd=r.end_date)),t.lastLatencyMs=Math.max(1,Math.round(performance.now()-l)),t.loading=!1,t.error=null;let p=i?window.scrollY:0;E(),i&&p>0&&window.scrollTo(0,p)}catch(r){if(s!==y)return;t.loading=!1,t.error=r?.message||String(r),E()}}function Wt(i,s=null){i&&(y++,t.data=i,i.period&&(t.period=i.period),i.period==="custom"&&(i.start_date&&(t.customStart=i.start_date),i.end_date&&(t.customEnd=i.end_date),t.rangeOpen=!0),t.loading=!1,t.error=null,s!=null&&(t.lastLatencyMs=s),E())}function Yt(i){let s=String(i||"").toLowerCase().startsWith("zh")?"zh":"en";s!==t.lang&&(t.lang=s,E())}function Ut(){let i=a.querySelector("[data-action='refresh']");i&&i.classList.toggle("spinning",t.loading),!t.data&&t.loading&&Mt()}function Mt(){let i=u();a.innerHTML=`
      <div class="shell">
        <header class="topbar">
          <div class="brand">
            <div class="brand-icon" style="color:var(--accent)">${U.brand}</div>
            <div class="brand-meta">
              <div class="brand-title-row">
                <h1 class="brand-title">${e(i.title)}</h1>
                <span class="local-badge"><span class="local-dot"></span>${e(i.localOnly)}</span>
              </div>
              <div class="brand-sub">${e(i.loading)}</div>
            </div>
          </div>
        </header>
        <div class="skeleton-wrap">
          <div class="skel" style="height:106px"></div>
          <div class="skel" style="height:336px"></div>
          <div class="skel" style="height:175px"></div>
          <div class="skel" style="height:240px"></div>
        </div>
      </div>`}function Kt(i){return(i.models||[]).map(s=>({...s,key:s.model}))}function kt(i,s){return s==="tokens"?i.tokens||0:s==="cost"?i.cost||0:s==="requests"?i.requests||0:s==="speed"?i.avg_speed||0:s==="ttft_ms"&&i.avg_ttft_ms||0}function Vt(i){let s=u(),l=i.totals||{},r=l.tokens||0,p=l.input||0,$=l.output||0,f=l.cache_read||0,b=l.cache_write||0,h=f+b,n=r?p/r*100:0,v=r?$/r*100:0,S=r?h/r*100:0,d=l.cost_unknown||0,M=`${ut(l.cost||0)}${d>0?"+":""}`,O=d>0?s.kpi.unpriced(d):s.kpi.allPriced,_=(l.cache_hit||0)*100,N=p+f,A=l.avg_speed?Math.round(l.avg_speed):0,W=A?`${A}<span class="unit">${e(s.kpi.tokPerSec)}</span>`:"\u2014",C=[];l.speed_count&&C.push(s.kpi.timedCount(l.speed_count)),l.avg_ttft_ms&&C.push(s.kpi.avgTtft(yt(l.avg_ttft_ms,t.lang)));let P=[];return l.conversations!=null&&P.push(s.kpi.sessions(l.conversations)),l.active_days!=null&&P.push(s.kpi.activeDays(l.active_days)),`
      <section class="card kpi-strip">
        <div class="kpi-cell">
          <div class="kpi-label">${e(s.kpi.tokens)}</div>
          <div class="kpi-value">${e(L(r))}</div>
          <div class="kpi-bar" title="${e(`${s.kpi.input} ${L(p)} \xB7 ${s.kpi.output} ${L($)} \xB7 ${s.kpi.cache} ${L(h)}`)}">
            <div class="kpi-bar-seg" style="width:${n.toFixed(1)}%;background:#6366f1"></div>
            <div class="kpi-bar-seg" style="width:${v.toFixed(1)}%;background:#f59e0b"></div>
            <div class="kpi-bar-seg" style="width:${S.toFixed(1)}%;background:#10b981"></div>
          </div>
          <div class="kpi-sub">${e(s.kpi.input)} ${e(L(p))} \xB7 ${e(s.kpi.output)} ${e(L($))} \xB7 ${e(s.kpi.cache)} ${e(L(h))}</div>
        </div>
        <div class="kpi-cell">
          <div class="kpi-label">${e(s.kpi.requests)}</div>
          <div class="kpi-value">${e(String(l.requests||0))}</div>
          <div class="kpi-sub">${e(P.join(" \xB7 ")||"\u2014")}</div>
        </div>
        <div class="kpi-cell">
          <div class="kpi-label">${e(s.kpi.cost)}</div>
          <div class="kpi-value money">${e(M)}</div>
          <div class="kpi-sub">${e(O)}</div>
        </div>
        <div class="kpi-cell">
          <div class="kpi-label">${e(s.kpi.cacheHit)}</div>
          <div class="kpi-value">${e(Lt(l.cache_hit||0))}</div>
          <div class="kpi-bar">
            <div class="kpi-bar-fill" style="width:${Math.min(100,Math.max(0,_)).toFixed(1)}%;background:linear-gradient(90deg,#10b981,#059669)"></div>
          </div>
          <div class="kpi-sub">${e(s.kpi.cacheDetail(L(f),L(N)))}</div>
        </div>
        <div class="kpi-cell">
          <div class="kpi-label">${e(s.kpi.speed)}</div>
          <div class="kpi-value">${W}</div>
          <div class="kpi-sub">${e(C.join(" \xB7 ")||"\u2014")}</div>
        </div>
      </section>`}function Xt(i){let s=u(),l=Kt(i),r=t.metric,p=[...l].sort((n,v)=>kt(v,r)-kt(n,r)),$=p.reduce((n,v)=>Math.max(n,kt(v,r)),0),b=["tokens","cost","requests","speed","ttft_ms"].map(n=>`<button class="seg-btn${r===n?" active":""}" data-metric="${n}">${e(s.metrics[n])}</button>`).join(""),h=p.length?p.map(n=>{let v=Dt(n.key),S=kt(n,r),d=$>0?Math.max(2,S/$*100):0,M=t.selectedSeries===n.key,O=t.selectedSeries&&!M,_=`${Math.round((n.share||0)*100)}%`,N=n.cost_known>0?`${ut(n.cost,!0)}${n.cost_unknown?"+":""}`:"",A=n.avg_speed>0?Bt(n.avg_speed,t.lang):"",W=n.avg_ttft_ms>0?yt(n.avg_ttft_ms,t.lang):"",C=s.breakdownMeta(n.requests,N,A,W,Lt(n.cache_hit,1),_);return`
              <button class="breakdown-item${M?" selected":""}${O?" dimmed":""}" data-series="${e(n.key)}">
                <div class="breakdown-head">
                  <div class="breakdown-name-wrap">
                    <span class="swatch" style="background:${v}"></span>
                    <span class="breakdown-name" title="${e(n.key)}">${e(n.key)}</span>
                  </div>
                  <span class="breakdown-val">${e(_t(r,S,t.lang))}</span>
                </div>
                <div class="breakdown-track">
                  <div class="breakdown-fill" style="width:${d.toFixed(1)}%;background:${v}"></div>
                </div>
                <div class="breakdown-meta">${e(C)}</div>
              </button>`}).join(""):`<div class="chart-empty" style="height:120px">${e(s.noChartData)}</div>`;return`
      <section class="card analytics-card">
        <div class="card-toolbar">
          <div class="toolbar-group">
            <div class="seg" role="tablist">${b}</div>
            <div class="seg">
              <button class="seg-btn icon-only${t.chartType==="bar"?" active":""}" data-chart="bar" title="${e(s.chartBar)}">${U.bar}</button>
              <button class="seg-btn icon-only${t.chartType==="area"?" active":""}" data-chart="area" title="${e(s.chartArea)}">${U.area}</button>
            </div>
          </div>
        </div>
        <div class="analytics-body">
          <div class="chart-stage" id="usage-chart-stage"></div>
          <div class="breakdown-list">${h}</div>
        </div>
      </section>`}function Ft(){let i=a.querySelector("#usage-chart-stage");if(!i||!t.data)return;q=i;let s=u(),l=t.data.series;if(!l||!l.buckets||!l.buckets.length){i.innerHTML=`<div class="chart-empty">${e(s.noChartData)}</div>`;return}let r=t.metric,p=r==="tokens"||r==="cost"||r==="requests",$=l.by_model||{},f=Object.keys($);t.selectedSeries&&$[t.selectedSeries]?f=[t.selectedSeries]:f=f.slice(0,6);let b=l.buckets,h=l.labels||b,n=b.length,v=f.map(c=>({key:c,color:Dt(c),values:$[c]&&$[c][r]||new Array(n).fill(0)})),S=0;if(t.chartType==="bar"&&p)for(let c=0;c<n;c++){let g=0;for(let w of v)g+=Number(w.values[c])||0;g>S&&(S=g)}else for(let c of v)for(let g=0;g<n;g++){let w=Number(c.values[g])||0;w>S&&(S=w)}if(S<=0){i.innerHTML=`<div class="chart-empty">${e(s.noChartData)}</div>`;return}let d=i.getBoundingClientRect(),M=Math.max(320,Math.round(d.width||640)),O=Math.max(210,Math.round(d.height||274)),_=r==="cost"?50:46,N=14,A=14,W=28,C=M-_-N,P=O-A-W,V=A+P,nt=Qt(S*1.08),X=4,J=c=>{if(n===1)return _+C/2;if(t.chartType==="bar"){let g=C/n;return _+g*(c+.5)}return _+c/(n-1)*C},H=c=>V-Math.max(0,Number(c)||0)/nt*P,tt=c=>c===0?"0":r==="tokens"?L(c):r==="cost"?c>=10?`$${Math.round(c)}`:`$${c.toFixed(c<1?2:1)}`:r==="requests"?L(c):r==="speed"?`${Math.round(c)}`:r==="ttft_ms"?`${(c/1e3).toFixed(c>=1e4?0:1)}s`:String(c),et="";for(let c=0;c<=X;c++){let g=nt/X*c,w=H(g);et+=`<line class="chart-grid-line" x1="${_}" y1="${w.toFixed(1)}" x2="${M-N}" y2="${w.toFixed(1)}" ${c>0?'stroke-dasharray="3 3"':""}/>`,et+=`<text class="chart-axis-text" x="${_-8}" y="${(w+4).toFixed(1)}" text-anchor="end">${e(tt(g))}</text>`}let pt=Math.max(4,Math.floor(C/66)),vt=n<=pt?1:Math.ceil(n/pt),mt="";for(let c=0;c<n;c++){if(!(c===0||c===n-1||c%vt===0&&n-1-c>=Math.floor(vt/2)))continue;let w=c===0&&t.chartType==="area"?"start":c===n-1&&t.chartType==="area"?"end":"middle";mt+=`<text class="chart-axis-text" x="${J(c).toFixed(1)}" y="${O-6}" text-anchor="${w}">${e(h[c])}</text>`}let gt="",at="";if(t.chartType==="area"&&n>=2)[...v].reverse().forEach((g,w)=>{let T=`cg-${w}-${r}`;gt+=`<linearGradient id="${T}" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="${g.color}" stop-opacity="0.24"/><stop offset="100%" stop-color="${g.color}" stop-opacity="0.01"/></linearGradient>`;let D=g.values.map((Y,G)=>({x:J(G),y:H(Y)})),B=te(D,V,A),F=`${B} L ${D[D.length-1].x.toFixed(1)} ${V.toFixed(1)} L ${D[0].x.toFixed(1)} ${V.toFixed(1)} Z`;at+=`<path d="${F}" fill="url(#${T})"/>`,at+=`<path d="${B}" fill="none" stroke="${g.color}" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round"/>`});else{let c=C/n,g=Math.min(34,Math.max(4,c*.66));if(p){let w=new Array(n).fill(0);for(let T of[...v].reverse())for(let D=0;D<n;D++){let B=Number(T.values[D])||0;if(B<=0)continue;let F=H(w[D]+B),Y=H(w[D]),G=Math.max(1.5,Y-F),Q=J(D)-g/2;at+=`<rect x="${Q.toFixed(1)}" y="${F.toFixed(1)}" width="${g.toFixed(1)}" height="${G.toFixed(1)}" rx="2.5" fill="${T.color}" opacity="0.9"/>`,w[D]+=B}}else{let w=Math.max(1,v.length),T=Math.max(3,(g-(w-1)*2)/w);v.forEach((D,B)=>{for(let F=0;F<n;F++){let Y=Number(D.values[F])||0;if(Y<=0)continue;let G=H(Y),Q=Math.max(2,V-G),$t=J(F)-g/2+B*(T+2);at+=`<rect x="${$t.toFixed(1)}" y="${G.toFixed(1)}" width="${T.toFixed(1)}" height="${Q.toFixed(1)}" rx="2" fill="${D.color}" opacity="0.9"/>`}})}}let xt=v.map((c,g)=>`<circle class="hover-dot" data-si="${g}" cx="-20" cy="-20" r="4.2" fill="${c.color}" stroke="var(--surface)" stroke-width="2" style="display:none;pointer-events:none"/>`).join("");i.innerHTML=`
      <svg class="chart-svg" viewBox="0 0 ${M} ${O}">
        <defs>${gt}</defs>
        ${et}
        ${at}
        ${mt}
        <line class="chart-crosshair" x1="-10" y1="${A}" x2="-10" y2="${V}" style="display:none"/>
        ${xt}
        <rect class="chart-hit" x="${_}" y="${A}" width="${C}" height="${P}" fill="transparent" style="cursor:crosshair"/>
      </svg>`;let ot=i.querySelector("svg"),rt=ot.querySelector(".chart-hit"),ct=ot.querySelector(".chart-crosshair"),wt=Array.from(ot.querySelectorAll(".hover-dot")),k=c=>{let g=ot.getBoundingClientRect(),w=(c.clientX-g.left)/(g.width||1)*M,T=0,D=1/0;for(let I=0;I<n;I++){let lt=Math.abs(J(I)-w);lt<D&&(D=lt,T=I)}let B=J(T);ct.setAttribute("x1",B.toFixed(1)),ct.setAttribute("x2",B.toFixed(1)),ct.style.display="";let F=[],Y=0;v.forEach((I,lt)=>{let dt=Number(I.values[T])||0;Y+=dt;let ft=wt[lt];ft&&(t.chartType==="area"&&dt>=0?(ft.setAttribute("cx",B.toFixed(1)),ft.setAttribute("cy",H(dt).toFixed(1)),ft.style.display=dt>0?"":"none"):ft.style.display="none"),dt>0&&F.push({key:I.key,color:I.color,val:dt})}),F.sort((I,lt)=>lt.val-I.val);let G=l.granularity==="hour"?`${h[T]}`:b[T],Q=p&&F.length>1?`<span class="tip-val">${e(_t(r,Y,t.lang))}</span>`:"",$t=F.length?F.map(I=>`<div class="tip-row"><span class="tip-name"><span class="swatch" style="background:${I.color}"></span>${e(I.key)}</span><span class="tip-val">${e(_t(r,I.val,t.lang))}</span></div>`).join(""):`<div class="tip-row"><span class="tip-name">${e(s.noChartData)}</span></div>`;K(`<div class="tip-title"><span>${e(G)}</span>${Q}</div>${$t}`,c.clientX,c.clientY)},j=()=>{ct.style.display="none",wt.forEach(c=>c.style.display="none"),Z()};rt.addEventListener("mousemove",k),rt.addEventListener("mouseleave",j)}function Gt(i){let s=u(),l=i.heatmap||{end_day:new Date().toISOString().slice(0,10),weeks:8,days:{}},r=l.days||{},p=t.heatmapMetric,$=p==="requests"?0:p==="cost"?2:1,f=String(l.end_day).split("-").map(Number),b=f.length===3?new Date(f[0],f[1]-1,f[2]):new Date,h=(b.getDay()+6)%7,n=new Date(b.getFullYear(),b.getMonth(),b.getDate()+(6-h)),v=l.weeks||8,S=new Date(n.getFullYear(),n.getMonth(),n.getDate()-(v*7-1)),d=[],M=0,O=0,_=0,N="",A=0;for(let k=0;k<v;k++)for(let j=0;j<7;j++){let c=new Date(S.getFullYear(),S.getMonth(),S.getDate()+k*7+j);if(c>b)continue;A++;let g=`${c.getFullYear()}-${String(c.getMonth()+1).padStart(2,"0")}-${String(c.getDate()).padStart(2,"0")}`,w=r[g];if(!w)continue;w[0]>0&&M++;let T=Number(w[$])||0;T>0&&(d.push(T),O+=T,T>_&&(_=T,N=g))}d.sort((k,j)=>k-j);let W=k=>d.length?d[Math.min(d.length-1,Math.floor(d.length*k))]:0,C=W(.25),P=W(.55),V=W(.82),nt=k=>!k||k<=0?0:k<=C?1:k<=P?2:k<=V?3:4,X=22,H=X+5,tt=34,et=20,pt=tt+v*H+4,vt=et+7*H+2,mt="",gt="",at=`${b.getFullYear()}-${String(b.getMonth()+1).padStart(2,"0")}-${String(b.getDate()).padStart(2,"0")}`;for(let k=0;k<v;k++){let j=new Date(S.getFullYear(),S.getMonth(),S.getDate()+k*7),c=tt+k*H;if((v-1-k)%2===0){let g=`${String(j.getMonth()+1).padStart(2,"0")}/${String(j.getDate()).padStart(2,"0")}`;mt+=`<text class="chart-axis-text" x="${(c+X/2).toFixed(1)}" y="12" text-anchor="middle">${e(g)}</text>`}for(let g=0;g<7;g++){let w=new Date(S.getFullYear(),S.getMonth(),S.getDate()+k*7+g);if(w>b)continue;let T=`${w.getFullYear()}-${String(w.getMonth()+1).padStart(2,"0")}-${String(w.getDate()).padStart(2,"0")}`,D=r[T],B=D&&Number(D[$])||0,F=nt(B),Y=c,G=et+g*H,Q=t.selectedDay===T,$t=T===at;gt+=`<rect class="hm-cell${Q?" selected":""}" data-day="${T}" x="${Y.toFixed(1)}" y="${G.toFixed(1)}" width="${X}" height="${X}" rx="5" fill="var(--hm-${F})"${$t&&!Q?' stroke="var(--accent)" stroke-width="1.3"':""}/>`}}let xt="";s.weekdays.forEach((k,j)=>{if(!k)return;let c=et+j*H+X/2+4;xt+=`<text class="chart-axis-text" x="0" y="${c.toFixed(1)}">${e(k)}</text>`});let ot=["tokens","requests","cost"].map(k=>`<button class="seg-btn${p===k?" active":""}" data-hm="${k}">${e(s.metrics[k])}</button>`).join(""),rt=k=>p==="cost"?ut(k,!0):p==="requests"?String(Math.round(k)):L(k),ct=M>0?O/M:0,wt=N?`<button class="hm-stat" data-peak-day="${e(N)}">
           <div class="hm-stat-label">${e(s.hmPeak)}</div>
           <div class="hm-stat-val">${e(rt(_))}</div>
           <div class="hm-stat-sub">${e(N)} \xB7 ${e(s.hmPeakHint)}</div>
         </button>`:`<div class="hm-stat">
           <div class="hm-stat-label">${e(s.hmPeak)}</div>
           <div class="hm-stat-val">\u2014</div>
           <div class="hm-stat-sub">\u2014</div>
         </div>`;return`
      <section class="card heatmap-card">
        <div class="heatmap-head">
          <div>
            <h2 class="section-title">${e(s.heatmapTitle)}</h2>
            <div class="section-sub">${e(s.heatmapSub(M))}</div>
          </div>
          <div class="seg">${ot}</div>
        </div>
        <div class="heatmap-body">
          <div class="heatmap-scroll">
            <div class="heatmap-inner">
              <svg class="heatmap-svg" width="${pt}" height="${vt}" viewBox="0 0 ${pt} ${vt}">
                ${mt}
                ${xt}
                ${gt}
              </svg>
            </div>
          </div>
          <div class="hm-stats">
            <div class="hm-stat">
              <div class="hm-stat-label">${e(s.hmTotal)}</div>
              <div class="hm-stat-val">${e(rt(O))}</div>
              <div class="hm-stat-sub">${e(s.metrics[p])}</div>
            </div>
            <div class="hm-stat">
              <div class="hm-stat-label">${e(s.hmAvg)}</div>
              <div class="hm-stat-val">${e(M?rt(ct):"\u2014")}</div>
              <div class="hm-stat-sub">${e(s.kpi.activeDays(M))}</div>
            </div>
            ${wt}
            <div class="hm-stat">
              <div class="hm-stat-label">${e(s.hmActive)}</div>
              <div class="hm-stat-val">${e(`${M} / ${A}`)}</div>
              <div class="hm-stat-sub">${e(s.hmActiveSub(M,Math.max(1,A)))}</div>
            </div>
          </div>
        </div>
        <div class="heatmap-foot">
          <span>${e(s.heatmapHint)}</span>
          <div class="heatmap-legend">
            <span>${e(s.less)}</span>
            <span class="hm-swatch" style="background:var(--hm-0)"></span>
            <span class="hm-swatch" style="background:var(--hm-1)"></span>
            <span class="hm-swatch" style="background:var(--hm-2)"></span>
            <span class="hm-swatch" style="background:var(--hm-3)"></span>
            <span class="hm-swatch" style="background:var(--hm-4)"></span>
            <span>${e(s.more)}</span>
          </div>
        </div>
      </section>`}function Jt(i){let s=u(),l=i.totals||{},r=i.requests||[],p=t.search.trim().toLowerCase(),$=r.filter(d=>!(t.selectedDay&&d.day!==t.selectedDay||t.selectedSeries&&d.model!==t.selectedSeries||p&&!`${d.model} ${d.raw_model||""} ${d.agent||""} ${d.effort||""} ${d.conversation||""}`.toLowerCase().includes(p))),f=$.slice(0,t.visibleLimit),b=Math.max(0,(i.requests_total||r.length)-r.length),h=Math.max(0,$.length-f.length)+(p||t.selectedDay||t.selectedSeries?0:b),n=[];t.selectedSeries&&n.push(`<button class="filter-chip" data-clear="series">${e(t.selectedSeries)} <span>\xD7</span></button>`),t.selectedDay&&n.push(`<button class="filter-chip" data-clear="day">${e(t.selectedDay)} <span>\xD7</span></button>`);let v=f.length?f.map((d,M)=>{let O=`${d.conversation}:${d.step??M}:${d.time}`,_=t.expandedKey===O,N=(d.input||0)+(d.cache_read||0)+(d.cache_write||0),A=(d.input||0)+(d.cache_read||0),W=A?(d.cache_read||0)/A:0,C=Dt(d.model),P=d.duration_ms||0,V=P?P<1e4?"lat-fast":P<25e3?"lat-med":"lat-slow":"muted-cell",nt=d.kind==="cli"?U.cliMark:U.agyMark,X=d.cost!=null?`<td class="num cost-cell">${e(ut(d.cost))}</td>`:'<td class="num muted-cell">\u2014</td>',J=d.effort?`<span class="effort-pill">${e(d.effort)}</span>`:"",H="";if(_){let tt=P>0&&d.ttft_ms>0?Math.max(0,P-d.ttft_ms):0;H=`
                <tr class="detail-row">
                  <td colspan="10">
                    <div class="detail-grid">
                      <div><div class="detail-item-label">${e(s.detail.fullTime)}</div><div class="detail-item-val">${e(d.time)}</div></div>
                      <div><div class="detail-item-label">${e(s.detail.conversation)}</div><div class="detail-item-val">${e(d.conversation)}</div></div>
                      <div><div class="detail-item-label">${e(s.detail.step)}</div><div class="detail-item-val">${e(d.step!=null?`#${d.step}`:"\u2014")}</div></div>
                      <div><div class="detail-item-label">${e(s.detail.rawModel)}</div><div class="detail-item-val">${e(d.raw_model||"\u2014")}</div></div>
                      <div><div class="detail-item-label">${e(s.detail.effort)}</div><div class="detail-item-val">${e(d.effort||"\u2014")}</div></div>
                      <div><div class="detail-item-label">${e(s.detail.uncachedIn)}</div><div class="detail-item-val">${e(String(d.input||0))}</div></div>
                      <div><div class="detail-item-label">${e(s.detail.cacheRead)}</div><div class="detail-item-val">${e(String(d.cache_read||0))}</div></div>
                      <div><div class="detail-item-label">${e(s.detail.cacheWrite)}</div><div class="detail-item-val">${e(String(d.cache_write||0))}</div></div>
                      <div><div class="detail-item-label">${e(s.detail.decodeTime)}</div><div class="detail-item-val">${e(tt?yt(tt,t.lang):"\u2014")}</div></div>
                    </div>
                  </td>
                </tr>`}return`
              <tr class="req-row${_?" expanded":""}" data-row="${e(O)}">
                <td class="left num">${e(St(d.time))}</td>
                <td class="left"><span class="agent-cell">${nt}<span>${e(d.agent||"Antigravity")}</span></span></td>
                <td class="left"><span class="model-cell"><span class="model-dot" style="background:${C}"></span><span>${e(d.model)}</span>${J}</span></td>
                <td class="num">${e(L(N))}</td>
                <td class="num">${e(L(d.output||0))}</td>
                <td class="num">${e(Lt(W))}</td>
                ${X}
                <td class="num muted-cell">${e(yt(d.ttft_ms,t.lang))}</td>
                <td class="num ${V}">${e(yt(P,t.lang))}</td>
                <td class="num">${e(Bt(d.speed,t.lang))}</td>
              </tr>${H}`}).join(""):`<tr><td class="empty-row" colspan="10">${e(s.noData)}</td></tr>`,S=h>0?`<div class="table-more-bar"><button class="more-btn" data-action="more">${e(s.loadMore(h))}</button></div>`:"";return`
      <section class="requests-section">
        <div class="requests-meta-bar">
          <div class="requests-summary-text">
            <span>${e(s.summaryLine(l.requests||0,L(l.input||0),L(l.output||0),L(l.cache_write||0),L(l.cache_read||0)))}</span>
            ${n.join("")}
          </div>
          <div class="search-wrap">
            ${U.search}
            <input class="search-input" id="usage-search" type="search" value="${e(t.search)}" placeholder="${e(s.searchPlaceholder)}" />
          </div>
        </div>
        <div class="card table-card">
          <div class="table-scroll">
            <table class="req-table">
              <thead>
                <tr>
                  <th class="left">${e(s.cols.time)}</th>
                  <th class="left">${e(s.cols.agent)}</th>
                  <th class="left">${e(s.cols.model)}</th>
                  <th>${e(s.cols.input)}</th>
                  <th>${e(s.cols.output)}</th>
                  <th>${e(s.cols.cacheHit)}</th>
                  <th>${e(s.cols.cost)}</th>
                  <th>${e(s.cols.ttft)}</th>
                  <th>${e(s.cols.duration)}</th>
                  <th>${e(s.cols.speed)}</th>
                </tr>
              </thead>
              <tbody>${v}</tbody>
            </table>
          </div>
          ${S}
        </div>
      </section>`}function Zt(i){if(!t.rangeOpen)return"";let s=u(),l=i.data_bounds||{},r=i.heatmap&&i.heatmap.end_day||new Date().toISOString().slice(0,10),p=t.customStart||i.start_date||r,$=t.customEnd||i.end_date||r,f=l.min_day&&l.max_day?s.rangeBounds(l.min_day,l.max_day):"";return`
      <div class="card custom-range-bar">
        <div class="range-fields">
          <span class="range-label">${e(s.rangeStart)}</span>
          <input class="date-input" id="custom-start" type="date" value="${e(p)}" ${l.max_day?`max="${e(r)}"`:""}/>
          <span class="range-sep">\u2014</span>
          <span class="range-label">${e(s.rangeEnd)}</span>
          <input class="date-input" id="custom-end" type="date" value="${e($)}" max="${e(r)}"/>
        </div>
        <div class="range-actions">
          ${f?`<span class="range-hint">${e(f)}</span>`:""}
          <button class="more-btn" data-action="range-to-today">${e(s.rangeToToday)}</button>
          <button class="primary-btn" data-action="range-apply">${e(s.rangeApply)}</button>
        </div>
      </div>`}function E(){Z();let i=u();if(!t.data){t.error?(a.innerHTML=`
          <div class="shell">
            <div class="error-banner">
              <span>${e(t.error)}</span>
              <button class="more-btn" data-action="refresh">${e(i.retry)}</button>
            </div>
          </div>`,Ct()):Mt();return}let s=t.data,l=t.period==="custom"&&s.start_date?s.start_date===s.end_date?s.start_date.slice(5).replace("-","/"):`${s.start_date.slice(5).replace("-","/")}~${(s.end_date||s.start_date).slice(5).replace("-","/")}`:i.periods.custom,r=["today","7d","30d","all"].map(v=>`<button class="seg-btn${t.period===v&&!t.rangeOpen?" active":""}" data-period="${v}">${e(i.periods[v])}</button>`).join("")+`<button class="seg-btn${t.period==="custom"||t.rangeOpen?" active":""}" data-action="toggle-custom">${U.calendar}<span>${e(l)}</span></button>`,p=o.showThemeToggle?`<button class="icon-btn square" data-action="theme" title="${e(i.themeToggle)}">${At()?U.sun:U.moon}</button>`:"",$=t.error?`<div class="error-banner"><span>${e(t.error)}</span><button class="more-btn" data-action="refresh">${e(i.retry)}</button></div>`:"",f=s.side_question_duplicates?`<span>${e(i.dedupNote(s.side_question_duplicates))}</span>`:"",b=document.activeElement&&document.activeElement.id==="usage-search",h=b?document.activeElement.selectionStart:null;if(a.innerHTML=`
      <div class="shell">
        <header class="topbar">
          <div class="brand">
            <div class="brand-icon" style="color:var(--accent)">${U.brand}</div>
            <div class="brand-meta">
              <div class="brand-title-row">
                <h1 class="brand-title">${e(i.title)}</h1>
                <span class="local-badge"><span class="local-dot"></span>${e(i.localOnly)}</span>
              </div>
              <div class="brand-sub">${e(i.updatedAt(st(s.generated_at),t.lastLatencyMs))}</div>
            </div>
          </div>
          <div class="topbar-controls">
            <div class="seg" role="tablist">${r}</div>
            ${p}
            <button class="icon-btn${t.loading?" spinning":""}" data-action="refresh" title="${e(i.refresh)}">
              ${U.refresh}<span>${e(i.refresh)}</span>
            </button>
          </div>
        </header>
        ${$}
        ${Zt(s)}
        ${Vt(s)}
        ${Xt(s)}
        ${Gt(s)}
        ${Jt(s)}
        <footer class="foot">
          <span>${e(i.footerNote(s.files??0))}</span>
          ${f}
        </footer>
      </div>`,b){let v=a.querySelector("#usage-search");v&&(v.focus(),h!=null&&v.setSelectionRange(h,h))}Ft(),Ct(),z&&z.disconnect();let n=a.querySelector("#usage-chart-stage");n&&typeof ResizeObserver<"u"&&(z=new ResizeObserver(()=>{clearTimeout(ht),ht=setTimeout(Ft,40)}),z.observe(n))}function Et(i){if(!i)return;let s=t.selectedDay===i?null:i;if(t.selectedDay=s,t.visibleLimit=50,s&&t.data&&!(t.data.requests||[]).some(r=>r.day===s)){t.period="custom",t.customStart=s,t.customEnd=s,t.rangeOpen=!1,t.fetchLimit=Math.max(t.fetchLimit,500),it();return}E()}function Tt(){let i=a.querySelector("#custom-start"),s=a.querySelector("#custom-end"),l=i?i.value.trim():"",r=s?s.value.trim():"";!l&&!r||(t.period="custom",t.customStart=l||r,t.customEnd=r||t.data&&t.data.heatmap&&t.data.heatmap.end_day||new Date().toISOString().slice(0,10),t.selectedDay=null,t.visibleLimit=50,t.expandedKey=null,it())}function Ct(){a.querySelectorAll("[data-period]").forEach(h=>{h.addEventListener("click",()=>{let n=h.getAttribute("data-period");if(n){let v=n!==t.period;t.period=n,t.rangeOpen=!1,t.selectedDay=null,t.visibleLimit=50,t.expandedKey=null,v?it():E()}})});let i=a.querySelector("[data-action='toggle-custom']");i&&i.addEventListener("click",()=>{t.rangeOpen=!t.rangeOpen,t.rangeOpen&&!t.customStart&&t.data&&(t.customStart=t.data.start_date||"",t.customEnd=t.data.end_date||t.data.heatmap&&t.data.heatmap.end_day||""),E()});let s=a.querySelector("[data-action='range-apply']");s&&s.addEventListener("click",Tt);let l=a.querySelector("[data-action='range-to-today']");l&&l.addEventListener("click",()=>{let h=a.querySelector("#custom-end"),n=t.data&&t.data.heatmap&&t.data.heatmap.end_day||new Date().toISOString().slice(0,10);h&&(h.value=n),Tt()}),["#custom-start","#custom-end"].forEach(h=>{let n=a.querySelector(h);n&&n.addEventListener("keydown",v=>{v.key==="Enter"&&Tt()})}),a.querySelectorAll("[data-metric]").forEach(h=>{h.addEventListener("click",()=>{t.metric=h.getAttribute("data-metric"),E()})}),a.querySelectorAll("[data-chart]").forEach(h=>{h.addEventListener("click",()=>{t.chartType=h.getAttribute("data-chart"),E()})}),a.querySelectorAll("[data-series]").forEach(h=>{h.addEventListener("click",()=>{let n=h.getAttribute("data-series");t.selectedSeries=t.selectedSeries===n?null:n,t.visibleLimit=50,E()})}),a.querySelectorAll("[data-hm]").forEach(h=>{h.addEventListener("click",()=>{t.heatmapMetric=h.getAttribute("data-hm"),E()})});let r=a.querySelector("[data-peak-day]");r&&r.addEventListener("click",()=>Et(r.getAttribute("data-peak-day")));let p=t.data&&t.data.heatmap&&t.data.heatmap.days||{};a.querySelectorAll(".hm-cell").forEach(h=>{let n=h.getAttribute("data-day"),v=S=>{let d=p[n]||[0,0,0],M=u();K(`<div class="tip-title"><span>${e(n)}</span></div>
           <div class="tip-row"><span class="tip-name">${e(M.metrics.tokens)}</span><span class="tip-val">${e(L(d[1]))}</span></div>
           <div class="tip-row"><span class="tip-name">${e(M.metrics.requests)}</span><span class="tip-val">${e(String(d[0]))}</span></div>
           <div class="tip-row"><span class="tip-name">${e(M.metrics.cost)}</span><span class="tip-val">${e(ut(d[2]))}</span></div>`,S.clientX,S.clientY)};h.addEventListener("mouseenter",v),h.addEventListener("mousemove",S=>{x&&x.classList.contains("visible")&&v(S)}),h.addEventListener("mouseleave",Z),h.addEventListener("click",()=>{p[n]&&Et(n)})}),a.querySelectorAll("[data-clear]").forEach(h=>{h.addEventListener("click",()=>{let n=h.getAttribute("data-clear");n==="series"&&(t.selectedSeries=null),n==="day"&&(t.selectedDay=null),E()})}),a.querySelectorAll(".req-row").forEach(h=>{h.addEventListener("click",()=>{let n=h.getAttribute("data-row");t.expandedKey=t.expandedKey===n?null:n,E()})});let $=a.querySelector("#usage-search");$&&$.addEventListener("input",()=>{t.search=$.value,t.visibleLimit=50,E()});let f=a.querySelector("[data-action='more']");f&&f.addEventListener("click",()=>{t.visibleLimit+=60,t.data&&t.visibleLimit>(t.data.requests||[]).length&&(t.data.requests||[]).length<(t.data.requests_total||0)?(t.fetchLimit=Math.max(t.fetchLimit+300,t.visibleLimit),it()):E()}),a.querySelectorAll("[data-action='refresh']").forEach(h=>{h.addEventListener("click",()=>it())});let b=a.querySelector("[data-action='theme']");b&&b.addEventListener("click",zt)}return{refresh:it,setData:Wt,setLang:Yt,renderSkeleton:Mt,getState:()=>t}}var bt=new URLSearchParams(location.search),ee=bt.get("lang")||navigator.language||"zh",qt=bt.get("theme"),Nt=bt.get("period")||"7d",Rt=bt.get("start")||"",jt=bt.get("end")||"",ae=document.getElementById("app"),se=It(ae,{initialLang:ee,initialTheme:qt==="dark"||qt==="light"?qt:null,initialPeriod:Rt||jt?"custom":["today","7d","30d","all","custom"].includes(Nt)?Nt:"7d",initialStart:Rt,initialEnd:jt,defaultLimit:400,showThemeToggle:!0,fetchData:async({period:a,start:o,end:m,limit:t})=>{let y=new URLSearchParams({period:a||"7d",limit:String(t||400)});o&&y.set("start",o),m&&y.set("end",m);let x=await fetch(`/api/data?${y.toString()}`,{cache:"no-store"});if(!x.ok){let q=`HTTP ${x.status}`;try{let z=await x.json();z&&z.error&&(q=z.error)}catch{}throw new Error(q)}return x.json()}});se.refresh({keepScroll:!1});})();
