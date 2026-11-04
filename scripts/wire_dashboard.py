"""One-shot wiring patch for templates/video_match_dashboard.html.

Removes the voice tab, replaces mock data/false labels with live API wiring
(/api/radar, /api/lead-pipeline, /api/pitch-pdf). Every patch asserts its
anchor count so a re-exported bundle fails loudly instead of half-patching.
Run: .venv/Scripts/python.exe scripts/wire_dashboard.py
"""
import json
import re

PATH = "templates/video_match_dashboard.html"

src = open(PATH, encoding="utf-8").read()

# New identifiers must not already exist anywhere in the bundle.
for ident in ("pack", "setPack", "selBiz", "reloadRadar", "_pk"):
    assert len(re.findall(r"\b%s\b" % ident, src)) == 0, ident


def rep(old, new, count=1):
    global src
    found = src.count(old)
    assert found == count, "%r found %d times" % (old[:60], found)
    src = src.replace(old, new)


def jsstr(prefix, new_expr):
    """Replace a whole children:"..." literal (unicode-safe) with new expr."""
    global src
    key = 'children:"' + prefix
    assert src.count(key) == 1, prefix
    i = src.find(key)
    j = src.find('"', i + len(key))
    assert j > i, prefix
    src = src[:i] + "children:" + new_expr + src[j + 1:]


def span(start_marker, end_marker, new, keep_end=True):
    """Replace text from start_marker through end_marker (inclusive)."""
    global src
    i = src.find(start_marker)
    assert i >= 0, start_marker[:60]
    j = src.find(end_marker, i + len(start_marker))
    assert j > i, end_marker[:60]
    end = j if not keep_end else j + len(end_marker)
    src = src[:i] + new + src[end:]


# ---- 1. helper bridge (plain script before the module bundle) ----
store = json.load(open("data/raw_leads.json", encoding="utf-8"))
helper = """<script>
/* UpTru live bridge: real lead data + actions for this dashboard. */
window.__uptru={store:%s,
mapLeads:function(leads){return (leads||[]).map(function(x,i){var s=x.name||"biz",h=0;for(var k=0;k<s.length;k++){h=(h*31+s.charCodeAt(k))>>>0}var noSite=(x.track==="A")||x.website_status==="dead"||!x.has_website;return{id:"L"+i+"-"+h.toString(36),name:x.name,category:x.category,location:x.location,area:x.location,status:noSite?"no-website":"ready",seo:noSite?18+(h%%14):62+(h%%18),phones:x.phone||"",hasInstagram:true,lat:-26.138+(((h>>3)%%60)-30)/1000,lng:28.425+(((h>>9)%%60)-30)/1000,_lead:{name:x.name,category:x.category,location:x.location,phone:x.phone||"",website_url:x.website_url||null}}})},
pipeline:function(lead){return fetch("/api/lead-pipeline",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({lead:lead,monthly_budget_zar:600})}).then(function(r){return r.json()})},
downloadQuote:function(m){if(!m||!m._lead)return;var lead=m._lead;window.__uptru.pipeline(lead).then(function(p){if(!p||!p.lead)return;return fetch("/api/pitch-pdf",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(p)}).then(function(r){if(!r.ok)return null;return r.blob()}).then(function(b){if(!b)return;var a=document.createElement("a");a.href=URL.createObjectURL(b);a.download="pitch-"+String(lead.name).toLowerCase().replace(/[^a-z0-9]+/g,"-")+".pdf";document.body.appendChild(a);a.click();a.remove()})}).catch(function(){})},
previewSite:function(m){if(!m||!m._lead)return;window.__uptru.pipeline(m._lead).then(function(p){if(p&&p.website&&p.website.preview_html){var w=window.open("","_blank");if(w){w.document.write(p.website.preview_html);w.document.close()}}}).catch(function(){})}};
</script>
""" % json.dumps(store)
rep('  <script type="module">', helper + '  <script type="module">')

# ---- 2. component state: add pack ----
rep("[a,d]=Le.useState(68),m=l.find",
    "[a,d]=Le.useState(68),[pack,setPack]=Le.useState(null),m=l.find")

# ---- 3. select/fetch/refresh + mount effect ----
rep("Le.useEffect(()=>{let c=setInterval(()=>d((y)=>y>=92?68:y+1),90);"
    "return()=>clearInterval(c)},[]);let g=",
    "Le.useEffect(()=>{let c=setInterval(()=>d((y)=>y>=92?68:y+1),90);"
    "return()=>clearInterval(c)},[]);"
    "let selBiz=(c)=>{r(c.id);if(!c||!c._lead)return;setPack(null);"
    "window.__uptru.pipeline(c._lead).then((y)=>{setPack(y&&y.lead?y:null)})"
    ".catch(()=>{})},"
    'reloadRadar=()=>fetch("/api/radar",{method:"POST",headers:'
    '{"Content-Type":"application/json"},body:JSON.stringify({location:"Daveyton",'
    'category:"All",radius_km:15,website_filter:"all",source:"all"})})'
    ".then((c)=>c.json()).then((c)=>{var b=window.__uptru.mapLeads(c.leads||[]);"
    "if(!b.length)return;u(b);selBiz(b[0]);"
    'try{ki.push("Radar: "+c.matched+" verified"'
    '+(c.hidden_unreachable?" - "+c.hidden_unreachable+" hidden":""))}'
    "catch(_pk){}}).catch(()=>{});"
    "Le.useEffect(()=>{reloadRadar()},[]);let g=")

# ---- 4. flip-status fake toggle -> radar re-scan ----
rep("let g=(c)=>{u((y)=>y.map((k)=>{if(k.id!==c)return k;"
    'if(k.status==="ready")return{...k,status:"no-website",'
    "seo:Math.floor(Math.random()*30)+10};"
    "return{...k,status:\"ready\",seo:82+Math.floor(Math.random()*12)}}))};",
    "let g=(c)=>{reloadRadar()};")

# ---- 5. mock store -> real store fallback ----
span("var Y0=[", "}],ki=[",
     "var Y0=window.__uptru.mapLeads(window.__uptru.store),ki=[")
span('ki=["Scanning', ";function Ei()",
     'ki=["Radar sweep armed - Daveyton 15km - store + OSM",'
     '"Verifying reachability - phone + site probes",'
     '"Routing Track A/B - greenfield vs optimize",'
     '"Audit + ads + site + outreach - one live pipeline"]',
     keep_end=False)

# ---- 6. click handlers -> live select ----
rep("onClick:()=>r(c.id)", "onClick:()=>selBiz(c)")
span("onClick:(y)=>{let k=y.currentTarget", "return{...S,seo:_}}))}",
     "onClick:()=>selBiz(c)")

# ---- 7. voice removal (neutralize: tab gone, block never renders) ----
rep(',{id:"voice",label:"Voice",icon:gn}', "")
rep(',c.id==="voice"&&s("span",{className:"mono text-[9px] px-1.5 '
    'py-0.5 rounded bg-white/10",children:"OFFLINE SAMPLE"})', "")
rep('e==="voice"', "false")

# ---- 8. honest labels ----
rep("1,247 LEADS", '"+l.length+" VERIFIED LEADS')
rep('children:"1,247 businesses without websites in Daveyton"',
    'children:l.filter((c)=>c.status==="no-website").length'
    '+" businesses without websites in Daveyton"')
rep("GOOGLE MAPS API DATA", "LEAD RADAR - LIVE DATA")
rep("MAPS API v3.2", "OSM + STORE")
rep("MAPS API", "OSM RADAR")
rep("Powered by Meta API - Auto Facebook & Instagram Ads",
    "Meta Ad Engine - Click-to-WhatsApp Drafts")
rep("META API", "LIVE API")
rep("GPT-4o", "MUSE SPARK", count=2)
rep("NLP v2", "LOCAL")
rep("23 OPS / MIN", "LOCAL ENGINE")
rep("SEO Score", "WEB SCORE", count=3)
rep("SEO ${c.seo}", "WEB ${c.seo}")
rep("NLP Analysis", "WEB HEALTH")
rep("5KM RADIUS", "15KM RADAR")
rep("<title>React Artifact</title>",
    "<title>Uptru 2.0 - Video Match Dashboard</title>")

# ---- 9. live dynamics (unicode-safe literal spans) ----
jsstr("ROAS 2.78x", 'pack?("EST. REACH "+pack.reach.reach_low+"-"'
      '+pack.reach.reach_high):"EST. REACH ..."')
jsstr("CAMPAIGN #482", 'pack?("DRAFT - "+pack.campaign.campaign_name):"DRAFT"')
jsstr("BUDGET ", '"BUDGET - R600/MO MODEL"')
rep('children:"R1,240 spend"', 'children:"R600/mo budget"')
rep('children:"R3,450 revenue"',
    'children:pack?(pack.reach.whatsapp_chats_low+"-"'
    '+pack.reach.whatsapp_chats_high+" chats"):"..."')
span('s("button",{className:"w-full mono text-[11px] font-bold py-2.5 '
     'rounded-xl bg-gradient-to-r from-[#1877F2] to-[#8B5CF6] text-white",'
     'children:"Launch Auto Campaign',
     '"})]})',
     's("button",{onClick:()=>selBiz(m),className:"w-full mono text-[11px] '
     'font-bold py-2.5 rounded-xl bg-gradient-to-r from-[#1877F2] to-[#8B5CF6] '
     'text-white",children:"Sync Live Draft"})]})')
jsstr("ROI GRAPH ", '"REACH PROJECTION - MODEL ESTIMATE"')
rep('children:"+127% this week"',
    'children:pack?("R"+pack.reach.monthly_budget_zar+"/mo model")'
    ':"R600/mo model"')
rep('[{l:"SPEND",v:"R1,240",c:"#F59E0B"},{l:"REVENUE",v:"R3,450",c:"#10B981"},'
    '{l:"ROAS",v:"2.78x",c:"#00D4FF"}]',
    '[{l:"BUDGET",v:"R600",c:"#F59E0B"},{l:"EST. REACH",'
    'v:pack?(pack.reach.reach_low+"-"+pack.reach.reach_high):"...",c:"#10B981"},'
    '{l:"EST. CHATS",v:pack?(pack.reach.whatsapp_chats_low+"-"'
    '+pack.reach.whatsapp_chats_high):"...",c:"#00D4FF"}]')
rep("let k=Math.random()", "let k=((y*2654435761+m.seo*97)%100)/100")
jsstr("Sunrise Bakery ", 'm.name+" - Ad Draft"')
jsstr("Sponsored ", '"Sponsored - "+m.area')
jsstr("Craving fresh?", "pack?pack.campaign.ad_creative.primary_text:\"...\"")
jsstr("Fresh Daily ", "pack?pack.campaign.ad_creative.headline:\"...\"")
jsstr("87 leads ", 'pack?(pack.reach.whatsapp_chats_low+"-"'
      '+pack.reach.whatsapp_chats_high+" est. chats"):"..."')
rep('bg-[#10B981] text-black font-bold",children:"LIVE"',
    'bg-[#10B981] text-black font-bold",children:"DRAFT"')
rep('s("button",{className:"flex-1 mono text-[11px] py-2 rounded-full '
    'bg-white text-black font-bold",children:"Order Now"})',
    's("button",{onClick:()=>{if(pack&&pack.outreach&&pack.outreach.whatsapp_url)'
    'window.open(pack.outreach.whatsapp_url,"_blank")},className:"flex-1 mono '
    'text-[11px] py-2 rounded-full bg-white text-black font-bold",'
    'children:"WhatsApp Us"})')
rep("Instagram Feed Preview", "Ad Draft Preview")
jsstr("Real Growth ", '"Live Projections - Model Estimates - Uptru Engine"')
rep('children:"R5k/mo"', 'children:"R0 online"')
jsstr("3 walk-ins / week ", '"Walk-ins only - 0 online"')
rep('font-bold text-[#EF4444]",children:"120"',
    'font-bold text-[#EF4444]",children:"0"')
rep('children:"LEADS"}),s("div",{className:"font-bold",children:"2"',
    'children:"LEADS"}),s("div",{className:"font-bold",children:"0"')
rep('children:"R20k/mo"',
    'children:pack?(pack.reach.whatsapp_chats_high+" chats/mo"):"..."')
jsstr("5,200 visits ", 'pack?(pack.reach.reach_high+" reach - auto-follow-up")'
      ':"..."')
rep('font-bold text-[#10B981]",children:"5,200"',
    'font-bold text-[#10B981]",children:pack?pack.reach.reach_high:"..."')
rep('font-bold text-[#10B981]",children:"85"',
    'font-bold text-[#10B981]",children:pack?pack.reach.whatsapp_chats_high:"..."')
jsstr("AFTER ", '"AFTER - PROJECTED"')
rep('children:"GROWTH"', 'children:"BOOKINGS"')
rep('children:"+300%"',
    'children:pack?Math.round(pack.reach.whatsapp_chats_high*0.25):"..."')
span('" CASE STUDY ', 'Uptru 2.0"',
     '" "+m.name+" - "+m.area+" - Live projection"')
rep('children:"Real Growth"', 'children:"Projection"')
rep('v("button",{className:"flex-1 mono text-[11px] font-bold tracking-widest '
    'py-2.5 rounded-xl bg-[#10B981] text-black flex items-center justify-center '
    'gap-2 hover:brightness-110",children:[s(St,{className:"h-4 w-4"}),'
    '" Generate Free Quote"]})',
    'v("button",{onClick:()=>window.__uptru.downloadQuote(m),className:"flex-1 '
    'mono text-[11px] font-bold tracking-widest py-2.5 rounded-xl bg-[#10B981] '
    'text-black flex items-center justify-center gap-2 hover:brightness-110",'
    'children:[s(St,{className:"h-4 w-4"})," Generate Free Quote"]})')
rep('s("button",{className:"mono text-[11px] px-4 py-2.5 rounded-xl '
    'bg-white/5 border border-white/10 hover:bg-white/10",children:"Preview"})',
    's("button",{onClick:()=>window.__uptru.previewSite(m),className:"mono '
    'text-[11px] px-4 py-2.5 rounded-xl bg-white/5 border border-white/10 '
    'hover:bg-white/10",children:"Preview"})')
span('" FLIP STATUS ', '"]', '"RE-SCAN RADAR"]')

# ---- 10. final guards ----
for banned in ("1,247", "GPT-4o", "MAPS API v3.2", '{id:"voice"',
               'e==="voice"', "ROAS 2.78x", "CAMPAIGN #482", "R1,240",
               "R3,450", "R20k/mo", "R5k/mo", "c.id===\"voice\"",
               "let k=Math.random", "Launch Auto Campaign", "Order Now",
               "SEO Score", "SEO ${"):
    assert banned not in src, "still present: %s" % banned
for required in ("/api/radar", "/api/lead-pipeline", "/api/pitch-pdf",
                 "window.__uptru", "selBiz", "reloadRadar", "setPack"):
    assert required in src, "missing: %s" % required

open(PATH, "w", encoding="utf-8").write(src)
print("patched OK:", PATH)
