'use client'

import { useCallback, useEffect, useRef, useState } from 'react'
import { Download, FilePlus2, Link2, Loader2, Plus, Save, Trash2 } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { Textarea } from '@/components/ui/textarea'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs'
import { MarkdownEditor } from '@/components/ui/markdown-editor'
import { researchWorkspaceApi, type ResearchTask, type ResearchTaskActivity, type ResearchTaskAttachment, type ResearchTaskNote, type ResearchTaskOutput, type ResearchTaskReference } from '@/lib/api/research-planner'

interface Props {
  task: ResearchTask | null
  open: boolean
  onOpenChange: (open: boolean) => void
}

const prettyDate = (value?: string) => value ? new Date(value).toLocaleString() : '—'
const readableSize = (size: number) => size < 1024 * 1024 ? `${Math.max(1, Math.round(size / 1024))} KB` : `${(size / 1024 / 1024).toFixed(1)} MB`

export function ResearchTaskWorkspaceDialog({ task, open, onOpenChange }: Props) {
  const [note, setNote] = useState<ResearchTaskNote>({ task_id: '', title: 'Research notes', content: '' })
  const [references, setReferences] = useState<ResearchTaskReference[]>([])
  const [attachments, setAttachments] = useState<ResearchTaskAttachment[]>([])
  const [activity, setActivity] = useState<ResearchTaskActivity[]>([])
  const [outputs, setOutputs] = useState<ResearchTaskOutput[]>([])
  const [refTitle, setRefTitle] = useState('')
  const [refUrl, setRefUrl] = useState('')
  const [refCitation, setRefCitation] = useState('')
  const [outputTitle, setOutputTitle] = useState('')
  const [outputContent, setOutputContent] = useState('')
  const [loading, setLoading] = useState(false)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')
  const fileInput = useRef<HTMLInputElement>(null)

  const refresh = useCallback(async () => {
    if (!task) return
    setLoading(true)
    setError('')
    try {
      const [nextNote, nextRefs, nextFiles, nextActivity, nextOutputs] = await Promise.all([
        researchWorkspaceApi.getNote(task.id),
        researchWorkspaceApi.listReferences(task.id),
        researchWorkspaceApi.listAttachments(task.id),
        researchWorkspaceApi.listActivity(task.id),
        researchWorkspaceApi.listOutputs(task.id),
      ])
      setNote(nextNote)
      setReferences(nextRefs)
      setAttachments(nextFiles)
      setActivity(nextActivity)
      setOutputs(nextOutputs)
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Không thể tải Research Workspace.')
    } finally {
      setLoading(false)
    }
  }, [task])

  useEffect(() => {
    if (open && task) void refresh()
  }, [open, task, refresh])

  async function saveNotes() {
    if (!task) return
    setSaving(true)
    setError('')
    try {
      setNote(await researchWorkspaceApi.saveNote(task.id, { title: note.title || 'Research notes', content: note.content }))
      await refresh()
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Không thể lưu ghi chú.')
    } finally {
      setSaving(false)
    }
  }

  async function addReference() {
    if (!task || !refTitle.trim()) return
    setSaving(true)
    try {
      await researchWorkspaceApi.createReference(task.id, { title: refTitle.trim(), url: refUrl.trim() || null, citation: refCitation.trim() || null, note: null })
      setRefTitle(''); setRefUrl(''); setRefCitation('')
      await refresh()
    } catch (e) { setError(e instanceof Error ? e.message : 'Không thể thêm tài liệu tham khảo.') }
    finally { setSaving(false) }
  }

  async function uploadFile(file?: File) {
    if (!task || !file) return
    setSaving(true)
    try {
      await researchWorkspaceApi.uploadAttachment(task.id, file)
      await refresh()
    } catch (e) { setError(e instanceof Error ? e.message : 'Không thể tải tệp lên.') }
    finally { setSaving(false); if (fileInput.current) fileInput.current.value = '' }
  }

  async function addOutput() {
    if (!task || !outputTitle.trim()) return
    setSaving(true)
    try {
      await researchWorkspaceApi.createOutput(task.id, { title: outputTitle.trim(), output_type: 'note', content: outputContent })
      setOutputTitle(''); setOutputContent('')
      await refresh()
    } catch (e) { setError(e instanceof Error ? e.message : 'Không thể lưu kết quả nghiên cứu.') }
    finally { setSaving(false) }
  }

  if (!task) return null

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="flex max-h-[92vh] w-[min(1100px,96vw)] max-w-[1100px] flex-col overflow-hidden">
        <DialogHeader>
          <DialogTitle className="pr-8">Research Workspace · {task.title}</DialogTitle>
          <DialogDescription>Ghi chú, nguồn tham khảo, tài liệu đính kèm và kết quả nghiên cứu. Các thao tác lưu trữ trực tiếp, không gọi AI hoặc tiêu thụ token.</DialogDescription>
        </DialogHeader>
        {error && <div role="alert" className="rounded-md border border-destructive/40 bg-destructive/5 px-3 py-2 text-sm text-destructive">{error}</div>}
        <Tabs defaultValue="notes" className="min-h-0 flex-1 overflow-hidden">
          <TabsList className="w-full flex-wrap">
            <TabsTrigger value="notes">Ghi chú</TabsTrigger>
            <TabsTrigger value="references">Tham khảo ({references.length})</TabsTrigger>
            <TabsTrigger value="files">Tài liệu ({attachments.length})</TabsTrigger>
            <TabsTrigger value="outputs">Kết quả ({outputs.length})</TabsTrigger>
            <TabsTrigger value="activity">Lịch sử</TabsTrigger>
          </TabsList>
          <TabsContent value="notes" className="min-h-0 space-y-3 overflow-y-auto">
            <Input value={note.title} onChange={(e) => setNote((v) => ({ ...v, title: e.target.value }))} placeholder="Tiêu đề ghi chú" />
            <MarkdownEditor value={note.content} onChange={(content) => setNote((v) => ({ ...v, content: content ?? '' }))} height={390} preview="live" />
            <div className="flex justify-end"><Button onClick={() => void saveNotes()} disabled={saving || loading}><Save className="mr-2 h-4 w-4" />Lưu ghi chú</Button></div>
          </TabsContent>
          <TabsContent value="references" className="min-h-0 space-y-3 overflow-y-auto">
            <div className="grid gap-2 rounded-lg border p-3 md:grid-cols-2">
              <Input value={refTitle} onChange={(e) => setRefTitle(e.target.value)} placeholder="Tên tài liệu / nguồn" />
              <Input value={refUrl} onChange={(e) => setRefUrl(e.target.value)} placeholder="URL (không bắt buộc)" />
              <Textarea className="md:col-span-2" value={refCitation} onChange={(e) => setRefCitation(e.target.value)} placeholder="Trích dẫn hoặc ghi chú nguồn" rows={2} />
              <div className="md:col-span-2 flex justify-end"><Button size="sm" onClick={() => void addReference()} disabled={saving || !refTitle.trim()}><Plus className="mr-2 h-4 w-4" />Thêm nguồn</Button></div>
            </div>
            {references.map((ref) => <article key={ref.id} className="flex items-start justify-between gap-3 rounded-lg border p-3">
              <div className="min-w-0"><p className="font-medium">{ref.title}</p>{ref.url && <a className="mt-1 flex items-center gap-1 break-all text-sm text-primary underline" href={ref.url} target="_blank" rel="noreferrer"><Link2 className="h-3 w-3 shrink-0" />{ref.url}</a>}{ref.citation && <p className="mt-1 whitespace-pre-wrap text-sm text-muted-foreground">{ref.citation}</p>}</div>
              <Button size="icon" variant="ghost" onClick={async () => { await researchWorkspaceApi.deleteReference(ref.id); await refresh() }} aria-label="Xóa nguồn"><Trash2 className="h-4 w-4" /></Button>
            </article>)}
            {!references.length && <p className="py-8 text-center text-sm text-muted-foreground">Chưa có nguồn tham khảo.</p>}
          </TabsContent>
          <TabsContent value="files" className="min-h-0 space-y-3 overflow-y-auto">
            <input ref={fileInput} type="file" className="hidden" onChange={(e) => void uploadFile(e.target.files?.[0])} />
            <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-dashed p-4"><div><p className="font-medium">Tài liệu đính kèm theo task</p><p className="text-xs text-muted-foreground">Tối đa 25 MB/tệp. Lưu trữ độc lập, không đưa vào Sources ingestion.</p></div><Button onClick={() => fileInput.current?.click()} disabled={saving}><FilePlus2 className="mr-2 h-4 w-4" />Tải tệp lên</Button></div>
            {attachments.map((file) => <article key={file.id} className="flex items-center justify-between gap-3 rounded-lg border p-3"><div className="min-w-0"><p className="truncate font-medium">{file.filename}</p><p className="text-xs text-muted-foreground">{readableSize(file.size_bytes)} · {prettyDate(file.created_at)}</p></div><div className="flex shrink-0 gap-1"><Button size="icon" variant="outline" onClick={() => void researchWorkspaceApi.downloadAttachment(file.id, file.filename)} aria-label="Tải xuống"><Download className="h-4 w-4" /></Button><Button size="icon" variant="ghost" onClick={async () => { await researchWorkspaceApi.deleteAttachment(file.id); await refresh() }} aria-label="Xóa tệp"><Trash2 className="h-4 w-4" /></Button></div></article>)}
            {!attachments.length && <p className="py-8 text-center text-sm text-muted-foreground">Chưa có tài liệu đính kèm.</p>}
          </TabsContent>
          <TabsContent value="outputs" className="min-h-0 space-y-3 overflow-y-auto">
            <div className="space-y-2 rounded-lg border p-3"><Input value={outputTitle} onChange={(e) => setOutputTitle(e.target.value)} placeholder="Tên kết quả nghiên cứu" /><Textarea value={outputContent} onChange={(e) => setOutputContent(e.target.value)} placeholder="Kết luận, phát hiện, nội dung đầu ra..." rows={4} /><div className="flex justify-end"><Button size="sm" onClick={() => void addOutput()} disabled={saving || !outputTitle.trim()}><Plus className="mr-2 h-4 w-4" />Lưu kết quả</Button></div></div>
            {outputs.map((output) => <article key={output.id} className="rounded-lg border p-3"><div className="flex items-start justify-between gap-2"><div><p className="font-medium">{output.title}</p><p className="text-xs text-muted-foreground">{output.output_type} · {prettyDate(output.updated_at)}</p></div><Button size="icon" variant="ghost" onClick={async () => { await researchWorkspaceApi.deleteOutput(output.id); await refresh() }} aria-label="Xóa kết quả"><Trash2 className="h-4 w-4" /></Button></div><p className="mt-2 whitespace-pre-wrap text-sm">{output.content}</p></article>)}
            {!outputs.length && <p className="py-8 text-center text-sm text-muted-foreground">Chưa có kết quả nghiên cứu.</p>}
          </TabsContent>
          <TabsContent value="activity" className="min-h-0 overflow-y-auto">
            <div className="space-y-3">{activity.map((item) => <div key={item.id} className="flex gap-3 border-l-2 pl-3"><div className="min-w-0"><p className="text-sm font-medium">{item.summary}</p><p className="text-xs text-muted-foreground">{item.action} · {prettyDate(item.created_at)}</p></div></div>)}{!activity.length && <p className="py-8 text-center text-sm text-muted-foreground">Chưa có hoạt động.</p>}</div>
          </TabsContent>
        </Tabs>
        {loading && <div className="absolute right-12 top-5 flex items-center gap-2 text-xs text-muted-foreground"><Loader2 className="h-3 w-3 animate-spin" />Đang tải</div>}
      </DialogContent>
    </Dialog>
  )
}
