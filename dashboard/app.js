"use strict";
const $=id=>document.getElementById(id);
const text={
 "pt-BR":{overview:"Visão geral",services:"Serviços",storage:"Armazenamento",downloads:"Downloads",alerts:"Alertas",local:"Somente local · leitura",intro:"Acompanhe a saúde da sua infraestrutura de mídia.",refresh:"Atualizar",loading:"Carregando métricas…",application:"Aplicação",queue:"Fila",warnings:"Avisos",stalled:"Travados",waiting:"Aguardando",importBlocked:"Importação",noProgress:"Sem progresso 30 min",queueNote:"Amostra de até 250 itens por aplicativo. A ausência de ETA não prova travamento.",note:"Métricas do host e filas são coletadas pelo monitor; a disponibilidade HTTP é consultada separadamente. Nenhuma ação destrutiva é executada pelo painel.",footer:"Jelly Stack · Acesso via localhost ou túnel SSH · Sem Docker socket",cpu:"CPU do host",memory:"RAM utilizada",disk:"Sistemas de arquivos",online:"Serviços respondendo",unavailable:"Indisponível",stale:"Dados desatualizados",updated:"Coletado em",missing:"Sem snapshot. Execute sudo python3 scripts/check-health.py --diagnostics ou instale o timer com --diagnostics.",up:"Respondendo",down:"Indisponível",internal:"Interno",filesystem:"Sistema de arquivos",free:"livres",mounts:"montagens",same:"Mesmo dispositivo detectado: candidato a hardlinks; não é garantia.",separate:"Dispositivos distintos ou dados insuficientes: revise os caminhos.",missingMounts:"Montagens indisponíveis",indexers:"Indexadores",applications:"Aplicações",noData:"Sem dados",cores:"CPUs lógicas",load:"Carga 1 min",statusError:"Consulta HTTP indisponível",statusUpdated:"HTTP atualizado",sample:"amostrados"},
 en:{overview:"Overview",services:"Services",storage:"Storage",downloads:"Downloads",alerts:"Alerts",local:"Local only · read-only",intro:"Monitor the health of your media infrastructure.",refresh:"Refresh",loading:"Loading metrics…",application:"Application",queue:"Queue",warnings:"Warnings",stalled:"Stalled",waiting:"Waiting",importBlocked:"Import",noProgress:"No progress 30 min",queueNote:"Up to 250 sampled items per application. Missing ETA alone does not prove a stall.",note:"Host and queue metrics are collected by the monitor; HTTP readiness is checked separately. The dashboard performs no destructive actions.",footer:"Jelly Stack · localhost or SSH tunnel · No Docker socket",cpu:"Host CPU",memory:"Memory used",disk:"Filesystems",online:"Responding services",unavailable:"Unavailable",stale:"Stale data",updated:"Collected at",missing:"No snapshot. Run sudo python3 scripts/check-health.py --diagnostics or install the timer with --diagnostics.",up:"Responding",down:"Unavailable",internal:"Internal",filesystem:"Filesystem",free:"free",mounts:"mounts",same:"Same device detected: hardlink candidate, not a guarantee.",separate:"Separate devices or insufficient data: review storage paths.",missingMounts:"Unavailable mounts",indexers:"Indexers",applications:"Applications",noData:"No data",cores:"logical CPUs",load:"1 min load",statusError:"HTTP status unavailable",statusUpdated:"HTTP updated",sample:"sampled"}
};
let lang=(new URLSearchParams(location.search).get("lang")||navigator.language||"pt-BR").toLowerCase().startsWith("pt")?"pt-BR":"en";
let serial=0,lastServices=null,lastSnapshot=null,servicesFailed=false;
const t=k=>text[lang][k]||k;
const value=v=>typeof v==="number"&&Number.isFinite(v)?v.toLocaleString(lang):"—";
const percent=v=>typeof v==="number"&&Number.isFinite(v)?value(v)+"%":"—";
const gib=v=>typeof v==="number"&&Number.isFinite(v)?(v/1073741824).toLocaleString(lang,{maximumFractionDigits:1})+" GiB":"—";
function element(tag,cls,content){const e=document.createElement(tag);if(cls)e.className=cls;if(content!==undefined)e.textContent=content;return e;}
function card(label,number,detail){const e=element("div","metric");e.append(element("span","",label),element("strong","",number),element("small","",detail));return e;}
function localize(){document.documentElement.lang=lang;$("locale").value=lang;document.querySelectorAll("[data-i]").forEach(e=>{e.textContent=t(e.dataset.i)});render();}
function render(){
 const s=lastSnapshot?.available?lastSnapshot.snapshot:null;
 const h=s?.host||{},storage=s?.storage||{},files=storage.filesystems||[],alerts=s?.alerts||{};
 const memory=typeof h.memory_total==="number"&&typeof h.memory_available==="number"?h.memory_total-h.memory_available:null;
 $("metrics").replaceChildren(card(t("cpu"),percent(h.cpu_percent),value(h.logical_cpus)+" "+t("cores")+" · "+t("load")+" "+value(h.load_1m)),card(t("memory"),gib(memory),gib(h.memory_total)),card(t("disk"),s?value(files.length):"—",s?gib(files.reduce((a,b)=>a+b.free,0))+" "+t("free"):"—"),card(t("online"),lastServices?lastServices.filter(x=>x.available).length+" / "+lastServices.length:"—","HTTP"));
 $("notice").className="notice"+(!s||lastSnapshot.stale?" warn":"");
 $("notice").textContent=s?(lastSnapshot.stale?t("stale")+" · ":"")+t("updated")+" "+new Date(s.generated_at*1000).toLocaleString(lang):t("missing");
 $("service-status").textContent=servicesFailed?t("statusError"):lastServices?t("statusUpdated"):"";
 $("service-grid").replaceChildren(...(lastServices||[]).map(item=>{
  const a=element(item.port?"a":"div","service");if(item.port){const url=new URL(location.href);url.protocol="http:";url.port=String(item.port);url.pathname="/";url.search="";url.hash="";a.href=url.href;a.target="_blank";a.rel="noopener noreferrer";}
  a.append(element("strong","",item.name),element("small",item.available?"up":"down",(item.available?t("up"):t("down"))+" · "+(item.port||t("internal"))));return a;
 }));
 $("disk-grid").replaceChildren(...files.map(row=>{const e=element("div","disk");e.append(element("small","",t("filesystem")+" "+row.id),element("strong","",gib(row.free)+" / "+gib(row.total)));const bar=element("div","bar"),p=element("progress");p.max=100;p.value=Math.max(0,Math.min(100,row.used_percent));p.setAttribute("aria-label",t("storage"));bar.append(p);e.append(bar,element("small","",percent(row.used_percent)+" · "+value(row.mounts)+" "+t("mounts")));return e;}));
 if(!files.length)$("disk-grid").append(element("div","empty",t("noData")));
 $("storage-note").textContent=s?(storage.same_device_candidate?t("same"):t("separate"))+" "+t("missingMounts")+": "+value(storage.unavailable_mounts):"";
 $("queue-body").replaceChildren(...["radarr","sonarr"].map(name=>{const row=element("tr"),q=s?.applications?.[name]?.queue||{};row.append(element("td","",name==="radarr"?"Radarr":"Sonarr"));for(const key of ["total","warning_or_error","reported_stalled","waiting_or_paused","import_blocked","no_progress_30m"]){let label=value(q[key]);if(key==="total"&&typeof q.sampled==="number")label+=" ("+value(q.sampled)+" "+t("sample")+")";row.append(element("td","",label));}return row;}));
 $("alert-grid").replaceChildren(...["storage","indexers","downloads","applications"].map(key=>{const e=element("div","alert"+(alerts[key]>0?" warn":""));e.append(element("small","",t(key)),element("strong","",value(alerts[key])));return e;}));
}
async function refresh(){
 const id=++serial;$("refresh").disabled=true;
 const results=await Promise.allSettled([fetch("/api/status",{cache:"no-store"}).then(r=>{if(!r.ok)throw Error();return r.json()}),fetch("/api/overview",{cache:"no-store"}).then(r=>{if(!r.ok&&r.status!==503)throw Error();return r.json()})]);
 if(id!==serial)return;
 servicesFailed=results[0].status!=="fulfilled"||!Array.isArray(results[0].value);
 if(!servicesFailed)lastServices=results[0].value;
 if(results[1].status==="fulfilled")lastSnapshot=results[1].value;
 else if(lastSnapshot)lastSnapshot={...lastSnapshot,stale:true};
 $("refresh").disabled=false;render();
}
$("locale").addEventListener("change",()=>{lang=$("locale").value;localize()});
$("refresh").addEventListener("click",refresh);
localize();refresh();setInterval(refresh,15000);
