"use client"

import { useMemo, useState } from "react"
import { Download, FileJson, Pencil, Printer, Save, X, Sparkles, ArrowUpRight } from "lucide-react"
import { toast } from "sonner"
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { Button } from "@/components/ui/button"
import { Textarea } from "@/components/ui/textarea"
import { Input } from "@/components/ui/input"

export interface InfographicArtifact {
  id: string
  notebook_id: string
  title: string
  description?: string
  status: string
  config: Record<string, unknown>
  content: {
    title?: string
    summary?: string
    language?: string
    aspect_ratio?: string
    pages?: Array<{
      page_number: number
      title: string
      subtitle?: string
      sections?: Array<Record<string, unknown>>
      visual_guidance?: string
      hero_image?: string
      visual_engine?: string
      source_refs?: Array<Record<string, unknown>>
    }>
    [key: string]: unknown
  }
  source_refs?: Array<Record<string, unknown>>
  validation_report?: Record<string, unknown>
  current_version: number
}
interface Props { open: boolean; onOpenChange: (open: boolean) => void; artifact: InfographicArtifact | null; onSaved: (artifact: InfographicArtifact) => void }

const safeFileName = (v: string) => v.trim().replace(/[^\p{L}\p{N}-]+/gu, "-").replace(/^-|-$/g, "") || "infographic"
const esc = (v: unknown) => String(v ?? "").replace(/[<>&"']/g, c => ({ "<":"&lt;", ">":"&gt;", "&":"&amp;", '"':"&quot;", "'":"&apos;" }[c] || c))
const sectionText = (s: Record<string, unknown>) => [s.heading, s.body, ...(Array.isArray(s.bullets) ? s.bullets : [])].filter(Boolean).join(" ")
const palette = ["#155e75", "#7c3aed", "#c2410c", "#047857", "#1d4ed8", "#a21caf"]

function downloadBlob(blob: Blob, name: string) {
  const url = URL.createObjectURL(blob); const a = document.createElement("a")
  a.href = url; a.download = name; a.click(); setTimeout(() => URL.revokeObjectURL(url), 1000)
}
function VisualMark({ index, type }: { index: number; type: string }) {
  const color = palette[index % palette.length]
  return <div className="relative flex h-24 w-full items-center justify-center overflow-hidden rounded-2xl" style={{ background: `linear-gradient(135deg, ${color}18, ${color}38)` }}>
    <svg viewBox="0 0 240 100" className="h-full w-full" aria-hidden="true">
      <circle cx="190" cy="18" r="42" fill={color} opacity=".12"/><circle cx="28" cy="92" r="48" fill={color} opacity=".12"/>
      {type === "timeline" || type === "process" ? <>
        <path d="M35 52 H205" stroke={color} strokeWidth="5" strokeLinecap="round" opacity=".45"/>
        {[45,120,195].map((x,i)=><g key={x}><circle cx={x} cy="52" r="13" fill={color}/><circle cx={x} cy="52" r="5" fill="white"/><path d={`M${x} 32 v-10`} stroke={color} strokeWidth="3"/><rect x={x-18} y="70" width="36" height="5" rx="2.5" fill={color} opacity=".35"/></g>)}
      </> : type === "comparison" ? <>
        <rect x="45" y="25" width="55" height="58" rx="9" fill={color} opacity=".35"/><rect x="140" y="12" width="55" height="71" rx="9" fill={color} opacity=".8"/><path d="M72 18 V10 M167 8 V3" stroke={color} strokeWidth="4" strokeLinecap="round"/>
      </> : type === "stat" ? <>
        {[30,75,120,165].map((x,i)=><rect key={x} x={x} y={78-i*14} width="24" height={18+i*14} rx="5" fill={color} opacity={.35+i*.15}/>)}<path d="M25 78 H205" stroke={color} strokeWidth="3" opacity=".5"/>
      </> : <>
        <path d="M120 13 L194 52 L120 88 L46 52 Z" fill={color} opacity=".18" stroke={color} strokeWidth="3"/><circle cx="120" cy="52" r="21" fill={color}/><path d="M110 52 l7 7 14-16" stroke="white" strokeWidth="4" fill="none" strokeLinecap="round" strokeLinejoin="round"/>
      </>}
    </svg>
  </div>
}
function buildSvg(title: string, page: NonNullable<InfographicArtifact["content"]["pages"]>[number], pageIndex: number, total: number) {
  const sections = page.sections ?? []
  const width = 1200, height = 1500
  const cards = sections.map((s, i) => {
    const x = i % 2 ? 620 : 60, y = 430 + Math.floor(i / 2) * 300, color = palette[i % palette.length]
    const heading = esc(s.heading || `Điểm ${i+1}`)
    const body = esc(s.body || "")
    const bullets = Array.isArray(s.bullets) ? s.bullets.slice(0,4).map((b,j)=>`<text x="${x+28}" y="${y+190+j*30}" font-size="19" fill="#334155">• ${esc(b)}</text>`).join("") : ""
    const kind = String(s.visual_type || "list")
    const art = kind === "stat" ? `<rect x="${x+30}" y="${y+92}" width="70" height="90" rx="12" fill="${color}" opacity=".18"/><rect x="${x+120}" y="${y+62}" width="70" height="120" rx="12" fill="${color}" opacity=".38"/><rect x="${x+210}" y="${y+35}" width="70" height="147" rx="12" fill="${color}" opacity=".75"/>` : `<circle cx="${x+260}" cy="${y+125}" r="55" fill="${color}" opacity=".12"/><circle cx="${x+260}" cy="${y+125}" r="27" fill="${color}" opacity=".7"/><path d="M${x+248} ${y+125} l9 9 18-22" stroke="white" stroke-width="6" fill="none" stroke-linecap="round"/>`
    return `<g><rect x="${x}" y="${y}" width="520" height="260" rx="26" fill="#ffffff" stroke="#e2e8f0" stroke-width="2"/><rect x="${x}" y="${y}" width="9" height="260" rx="4" fill="${color}"/><text x="${x+28}" y="${y+48}" font-size="26" font-weight="700" fill="#0f172a">${heading}</text><text x="${x+28}" y="${y+82}" font-size="18" fill="#475569">${body.slice(0,105)}</text>${art}${bullets}</g>`
  }).join("")
  return `<svg xmlns="http://www.w3.org/2000/svg" width="${width}" height="${height}" viewBox="0 0 ${width} ${height}"><defs><linearGradient id="bg" x2="1" y2="1"><stop stop-color="#eff6ff"/><stop offset="1" stop-color="#f5f3ff"/></linearGradient><linearGradient id="hero" x2="1" y2="1"><stop stop-color="#0e7490"/><stop offset="1" stop-color="#4338ca"/></linearGradient></defs><rect width="1200" height="1500" fill="url(#bg)"/><circle cx="1080" cy="70" r="210" fill="#6366f1" opacity=".08"/><circle cx="70" cy="1380" r="180" fill="#0891b2" opacity=".08"/><rect x="45" y="38" width="1110" height="340" rx="42" fill="url(#hero)"/><text x="88" y="105" font-size="20" font-weight="700" fill="#bae6fd" letter-spacing="4">INFOGRAPHIC • PAGE ${pageIndex+1}</text><text x="88" y="190" font-size="48" font-weight="800" fill="white">${esc(page.title || title).slice(0,46)}</text><text x="88" y="245" font-size="23" fill="#e0f2fe">${esc(page.subtitle || "").slice(0,88)}</text><text x="88" y="315" font-size="17" fill="#dbeafe">${esc(title).slice(0,90)}</text>${cards}<text x="1140" y="1460" text-anchor="end" font-size="18" fill="#64748b">${pageIndex+1} / ${total}</text></svg>`
}

export function InfographicViewerDialog({ open, onOpenChange, artifact, onSaved }: Props) {
  const [editing, setEditing] = useState(false)
  const [title, setTitle] = useState(artifact?.title ?? "")
  const [jsonText, setJsonText] = useState(artifact ? JSON.stringify(artifact.content, null, 2) : "{}")
  const [saving, setSaving] = useState(false)
  const pages = useMemo(() => artifact?.content?.pages ?? [], [artifact])
  const beginEdit = () => { if (!artifact) return; setTitle(artifact.title); setJsonText(JSON.stringify(artifact.content, null, 2)); setEditing(true) }
  const save = async () => {
    if (!artifact) return
    let content: InfographicArtifact["content"]
    try { content = JSON.parse(jsonText); if (!Array.isArray(content.pages)) throw new Error("JSON phải có thuộc tính pages dạng mảng.") }
    catch (e) { toast.error(e instanceof Error ? e.message : "JSON không hợp lệ"); return }
    setSaving(true)
    try {
      const r = await fetch(`/api/infographics/${encodeURIComponent(artifact.id)}`, { method:"PUT", headers:{"Content-Type":"application/json"}, credentials:"include", body:JSON.stringify({title:title.trim(),content,status:"review"}) })
      if (!r.ok) { const b = await r.json().catch(()=>({})); throw new Error(b.detail || `Save failed (${r.status})`) }
      const saved = await r.json(); onSaved(saved); setEditing(false); toast.success("Đã lưu Infographic và tạo phiên bản mới.")
    } catch(e) { toast.error(e instanceof Error ? e.message : "Không thể lưu Infographic") } finally { setSaving(false) }
  }
  const exportSvg = () => { if (!artifact) return; const svg = pages.map((p,i)=>buildSvg(artifact.title,p,i,pages.length)).join(""); downloadBlob(new Blob([svg],{type:"image/svg+xml;charset=utf-8"}),`${safeFileName(artifact.title)}.svg`) }
  const exportPng = async () => {
    if (!artifact || !pages.length) return
    const svgs = pages.map((p,i)=>buildSvg(artifact.title,p,i,pages.length))
    const width=1200, pageHeight=1500, canvas=document.createElement("canvas"); canvas.width=width; canvas.height=pageHeight*svgs.length
    const ctx=canvas.getContext("2d"); if(!ctx) return
    for(let i=0;i<svgs.length;i++){ const blob=new Blob([svgs[i]],{type:"image/svg+xml"}); const url=URL.createObjectURL(blob); const img=new Image(); await new Promise<void>((resolve,reject)=>{img.onload=()=>resolve();img.onerror=()=>reject(new Error("Không render được SVG"));img.src=url}); ctx.drawImage(img,0,i*pageHeight); URL.revokeObjectURL(url) }
    canvas.toBlob(b=>{if(b)downloadBlob(b,`${safeFileName(artifact.title)}.png`)},"image/png")
  }
  const exportPdf = () => {
    if(!artifact) return
    const w=window.open("","_blank"); if(!w){toast.error("Hãy cho phép pop-up để xuất PDF.");return}
    const svgs=pages.map((p,i)=>buildSvg(artifact.title,p,i,pages.length))
    w.document.write(`<!doctype html><html><head><title>${esc(artifact.title)}</title><style>@page{size:A4 portrait;margin:0}body{margin:0}.page{page-break-after:always;width:210mm;height:262.5mm}svg{width:100%;height:100%}</style></head><body>${svgs.map(s=>`<div class="page">${s}</div>`).join("")}<script>window.onload=()=>window.print()</script></body></html>`);w.document.close()
  }
  const exportJson=()=>{if(artifact)downloadBlob(new Blob([JSON.stringify(artifact.content,null,2)],{type:"application/json"}),`${safeFileName(artifact.title)}.json`)}
  return <Dialog open={open} onOpenChange={onOpenChange}>
    <DialogContent className="max-h-[96vh] max-w-7xl overflow-y-auto">
      <DialogHeader><DialogTitle>{artifact?.title ?? "Infographic"}</DialogTitle><DialogDescription>{artifact ? `Phiên bản ${artifact.current_version} · ${pages.length} trang · ${artifact.status}` : ""}</DialogDescription></DialogHeader>
      {artifact && editing ? <div className="space-y-3"><label className="text-sm font-medium">Tên Infographic</label><Input value={title} onChange={e=>setTitle(e.target.value)}/><label className="text-sm font-medium">Nội dung JSON có cấu trúc</label><Textarea value={jsonText} onChange={e=>setJsonText(e.target.value)} className="min-h-[55vh] font-mono text-xs"/><p className="text-xs text-muted-foreground">Chỉnh sửa JSON trực tiếp; phiên bản cũ được giữ trong lịch sử.</p></div> :
      <div id="infographic-print-area" className="space-y-8 bg-slate-100 p-3 md:p-6">{pages.map((page,i)=><section key={page.page_number ?? i} className="relative mx-auto aspect-[4/5] w-full max-w-[760px] overflow-hidden rounded-[28px] border bg-gradient-to-br from-sky-50 via-white to-violet-50 p-6 shadow-xl md:p-10">
        <div className="absolute -right-20 -top-20 h-64 w-64 rounded-full bg-indigo-200/40 blur-2xl"/><div className="absolute -bottom-20 -left-20 h-64 w-64 rounded-full bg-cyan-200/40 blur-2xl"/>
        <div className="relative rounded-[24px] bg-gradient-to-br from-cyan-800 to-indigo-700 p-7 text-white shadow-lg"><div className="mb-5 flex items-center gap-2 text-xs font-bold tracking-[.25em] text-cyan-100"><Sparkles className="h-4 w-4"/> INFOGRAPHIC · {i+1}</div><h2 className="text-3xl font-black leading-tight md:text-4xl">{page.title || artifact?.title}</h2>{page.subtitle && <p className="mt-4 max-w-2xl text-sm leading-6 text-cyan-50 md:text-base">{page.subtitle}</p>}<div className="mt-6 flex items-center gap-2 text-xs text-cyan-100"><span className="h-1.5 w-1.5 rounded-full bg-cyan-200"/>{artifact?.title}</div></div>
        {page.hero_image && <div className="relative mt-4 overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-lg"><img src={page.hero_image} alt={page.title || "AI infographic illustration"} className="h-auto max-h-[560px] w-full object-cover" /><span className="absolute bottom-3 right-3 rounded-full bg-black/60 px-3 py-1 text-[10px] font-semibold tracking-wide text-white">AI VISUAL · GEMINI</span></div>}
        <div className="relative mt-5 grid grid-cols-1 gap-4 sm:grid-cols-2">{(page.sections ?? []).map((s,j)=>{const color=palette[j%palette.length];const kind=String(s.visual_type||"list");return <article key={String(s.id??j)} className="overflow-hidden rounded-2xl border border-slate-200 bg-white/95 p-4 shadow-sm"><div className="mb-3 flex items-center justify-between gap-3"><span className="text-sm font-bold text-slate-900">{String(s.heading||`Nội dung ${j+1}`)}</span><span className="rounded-full px-2 py-1 text-[10px] font-bold uppercase" style={{background:`${color}18`,color}}>{kind}</span></div><VisualMark index={j} type={kind}/>{typeof s.body==="string"&&<p className="mt-3 text-sm leading-6 text-slate-600">{s.body}</p>}{Array.isArray(s.bullets)&&<ul className="mt-3 space-y-2">{s.bullets.map((b,k)=><li key={k} className="flex gap-2 text-xs leading-5 text-slate-700"><span className="mt-1 h-1.5 w-1.5 shrink-0 rounded-full" style={{background:color}}/>{String(b)}</li>)}</ul>}{s.data!==undefined&&<pre className="mt-3 overflow-auto rounded-lg bg-slate-50 p-2 text-[10px] text-slate-600">{JSON.stringify(s.data,null,2)}</pre>}</article>})}</div>
        <div className="relative mt-5 flex items-center justify-between border-t border-slate-200 pt-3 text-[10px] uppercase tracking-widest text-slate-400"><span>Visual knowledge brief</span><span>{i+1} / {pages.length}</span></div>
      </section>)}{!pages.length&&<p className="text-sm text-muted-foreground">Infographic chưa có trang nội dung.</p>}</div>}
      <DialogFooter className="flex-wrap sm:justify-between"><div className="flex flex-wrap gap-2">{!editing&&<><Button variant="outline" size="sm" onClick={exportPdf}><Printer className="mr-2 h-4 w-4"/>PDF</Button><Button variant="outline" size="sm" onClick={exportPng}><Download className="mr-2 h-4 w-4"/>PNG</Button><Button variant="outline" size="sm" onClick={exportSvg}><ArrowUpRight className="mr-2 h-4 w-4"/>SVG</Button><Button variant="outline" size="sm" onClick={exportJson}><FileJson className="mr-2 h-4 w-4"/>JSON</Button><Button variant="outline" size="sm" onClick={beginEdit}><Pencil className="mr-2 h-4 w-4"/>Chỉnh sửa</Button></>}</div>{editing?<div className="flex gap-2"><Button variant="outline" onClick={()=>setEditing(false)} disabled={saving}>Hủy</Button><Button onClick={save} disabled={saving}><Save className="mr-2 h-4 w-4"/>{saving?"Đang lưu...":"Lưu phiên bản"}</Button></div>:<Button variant="outline" onClick={()=>onOpenChange(false)}><X className="mr-2 h-4 w-4"/>Đóng</Button>}</DialogFooter>
    </DialogContent>
  </Dialog>
}
