
'use client'

import { useEffect, useRef, useState, type FormEvent } from 'react'
import { Dialog, DialogContent, DialogHeader, DialogTitle } from '@/components/ui/dialog'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Download, Loader2, Maximize2, Send, ZoomIn, ZoomOut } from 'lucide-react'
import { useTranslation } from '@/lib/hooks/use-translation'

interface MindMapDialogProps {
  open: boolean
  onOpenChange: (open: boolean) => void
  title?: string | null
  markdown: string
  // Optional: when provided, a box is shown to ask the AI to revise the mind map.
  // Return false to keep the typed instruction (e.g. when the request failed).
  onRevise?: (instruction: string) => Promise<boolean | void>
  revising?: boolean
}

export function MindMapDialog({
  open,
  onOpenChange,
  title,
  markdown,
  onRevise,
  revising = false,
}: MindMapDialogProps) {
  const { language } = useTranslation()
  const vi = language?.startsWith('vi')
  const svgRef = useRef<SVGSVGElement | null>(null)
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  const mmRef = useRef<any>(null)
  const [instruction, setInstruction] = useState('')

  useEffect(() => {
    if (!open || !markdown) return
    let cancelled = false

    ;(async () => {
      // Dynamic import: markmap touches document, so keep it out of SSR
      const [{ Transformer }, { Markmap }] = await Promise.all([
        import('markmap-lib'),
        import('markmap-view'),
      ])
      if (cancelled || !svgRef.current) return
      const { root } = new Transformer().transform(markdown)
      svgRef.current.innerHTML = ''
      mmRef.current = Markmap.create(svgRef.current, { autoFit: true, duration: 300 }, root)
    })()

    return () => {
      cancelled = true
      mmRef.current?.destroy?.()
      mmRef.current = null
    }
  }, [open, markdown])

  const downloadSvg = () => {
    if (!svgRef.current) return
    const xml = new XMLSerializer().serializeToString(svgRef.current)
    const url = URL.createObjectURL(new Blob([xml], { type: 'image/svg+xml' }))
    const a = document.createElement('a')
    a.href = url
    a.download = (title || 'mindmap') + '.svg'
    a.click()
    URL.revokeObjectURL(url)
  }

  const submitRevision = async (e: FormEvent) => {
    e.preventDefault()
    const text = instruction.trim()
    if (!text || !onRevise || revising) return
    const ok = await onRevise(text)
    if (ok !== false) setInstruction('')
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="flex h-[80vh] max-w-5xl flex-col gap-3">
        <DialogHeader>
          <DialogTitle className="truncate">{title || 'Mind map'}</DialogTitle>
        </DialogHeader>
        <div className="relative min-h-0 flex-1 overflow-hidden rounded-xl bg-muted/30">
          <svg ref={svgRef} className="h-full w-full" />
          <div className="absolute left-3 top-3 flex flex-col gap-1">
            <Button size="icon" variant="outline" onClick={() => mmRef.current?.fit()}>
              <Maximize2 className="h-4 w-4" />
            </Button>
            <Button size="icon" variant="outline" onClick={() => mmRef.current?.rescale(1.25)}>
              <ZoomIn className="h-4 w-4" />
            </Button>
            <Button size="icon" variant="outline" onClick={() => mmRef.current?.rescale(0.8)}>
              <ZoomOut className="h-4 w-4" />
            </Button>
            <Button size="icon" variant="outline" onClick={downloadSvg}>
              <Download className="h-4 w-4" />
            </Button>
          </div>
        </div>
        {onRevise && (
          <form className="flex gap-2" onSubmit={submitRevision}>
            <Input
              value={instruction}
              onChange={(e) => setInstruction(e.target.value)}
              disabled={revising}
              placeholder={
                vi
                  ? 'Nhờ AI chỉnh sửa, ví dụ: thêm nhánh về chi phí, gộp nhánh 2 và 3...'
                  : 'Ask AI to revise, e.g. add a branch about costs, merge branches 2 and 3...'
              }
            />
            <Button type="submit" disabled={revising || !instruction.trim()}>
              {revising ? (
                <Loader2 className="h-4 w-4 animate-spin" />
              ) : (
                <Send className="h-4 w-4" />
              )}
            </Button>
          </form>
        )}
      </DialogContent>
    </Dialog>
  )
}
