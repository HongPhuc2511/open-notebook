'use client'

import { useEffect, useMemo, useState } from 'react'
import { Check, Image as ImageIcon, Languages, Sparkles } from 'lucide-react'
import {
  Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle,
} from '@/components/ui/dialog'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Textarea } from '@/components/ui/textarea'
import { Checkbox } from '@/components/ui/checkbox'
import type { SourceListResponse } from '@/lib/types/api'

export type InfographicAspectRatio = 'landscape' | 'portrait' | 'square'
export type InfographicDetail = 'concise' | 'standard' | 'detailed'
export type InfographicOutputFormat = 'png' | 'pdf' | 'svg'

export interface InfographicGenerationRequest {
  title: string
  language: string
  aspectRatio: InfographicAspectRatio
  style: string
  detail: InfographicDetail
  layout: 'auto' | 'timeline' | 'comparison' | 'process' | 'anatomy'
  imageCount: number | 'auto'
  outputFormat: InfographicOutputFormat
  preserveAllContent: boolean
  instructions: string
  sourceIds: string[]
}

interface Props {
  open: boolean
  onOpenChange: (open: boolean) => void
  sources: SourceListResponse[]
  defaultSelectedIds: string[]
  onSubmit: (request: InfographicGenerationRequest) => void
  isSubmitting?: boolean
}

const languages = [
  ['auto', 'Tự động theo nguồn'], ['vi', 'Tiếng Việt'], ['en', 'English'],
  ['zh-CN', '中文（简体）'], ['zh-TW', '中文（繁體）'], ['ja', '日本語'],
  ['ko', '한국어'], ['th', 'ไทย'], ['id', 'Bahasa Indonesia'],
  ['ms', 'Bahasa Melayu'], ['km', 'ភាសាខ្មែរ'], ['lo', 'ລາວ'],
  ['my', 'မြန်မာ'], ['hi', 'हिन्दी'], ['bn', 'বাংলা'], ['ta', 'தமிழ்'],
  ['ur', 'اردو'], ['ar', 'العربية'], ['fa', 'فارسی'], ['he', 'עברית'],
  ['tr', 'Türkçe'], ['de', 'Deutsch'], ['fr', 'Français'], ['es', 'Español'],
  ['pt', 'Português'], ['it', 'Italiano'], ['nl', 'Nederlands'],
  ['pl', 'Polski'], ['uk', 'Українська'], ['ru', 'Русский'],
  ['sv', 'Svenska'], ['no', 'Norsk'], ['da', 'Dansk'], ['fi', 'Suomi'],
  ['el', 'Ελληνικά'], ['sw', 'Kiswahili'], ['zu', 'isiZulu'],
] as const

const styles = [
  { id: 'auto', title: 'Tự động', description: 'AI chọn phong cách phù hợp', mark: '✦' },
  { id: 'kawaii', title: 'Kawaii', description: 'Dễ thương, màu pastel', mark: '♡' },
  { id: 'clay', title: 'Đất sét', description: 'Minh họa 3D chất liệu clay', mark: '◉' },
  { id: 'sketch', title: 'Bản phác họa', description: 'Nét vẽ tay, tối giản', mark: '✎' },
  { id: 'anime', title: 'Hoạt hình Nhật Bản', description: 'Anime, màu sắc nổi bật', mark: '☆' },
  { id: 'bento', title: 'Lưới Bento', description: 'Khối nội dung dạng module', mark: '▦' },
  { id: 'blocks', title: 'Gạch', description: 'Minh họa khối lắp ghép', mark: '▧' },
  { id: 'science', title: 'Khoa học', description: 'Sơ đồ kỹ thuật, chính xác', mark: '⚛' },
  { id: 'professional', title: 'Chuyên nghiệp', description: 'Biên tập, doanh nghiệp', mark: '▤' },
  { id: 'comic', title: 'Truyện tranh', description: 'Khung truyện và chuyển động', mark: '▣' },
  { id: 'isometric', title: 'Isometric', description: 'Minh họa phối cảnh 3D', mark: '◇' },
  { id: 'minimal', title: 'Tối giản', description: 'Ít chi tiết, dễ đọc', mark: '○' },
] as const

const sourceTitle = (source: SourceListResponse) =>
  (source as SourceListResponse & { title?: string | null }).title || source.id

export function InfographicCreationDialog({
  open, onOpenChange, sources, defaultSelectedIds, onSubmit, isSubmitting = false,
}: Props) {
  const [title, setTitle] = useState('')
  const [language, setLanguage] = useState('vi')
  const [languageSearch, setLanguageSearch] = useState('')
  const [aspectRatio, setAspectRatio] = useState<InfographicAspectRatio>('landscape')
  const [style, setStyle] = useState('auto')
  const [detail, setDetail] = useState<InfographicDetail>('standard')
  const [layout, setLayout] = useState<InfographicGenerationRequest['layout']>('auto')
  const [imageCount, setImageCount] = useState<number | 'auto'>('auto')
  const [outputFormat, setOutputFormat] = useState<InfographicOutputFormat>('pdf')
  const [preserveAllContent, setPreserveAllContent] = useState(true)
  const [instructions, setInstructions] = useState('')
  const [selectedIds, setSelectedIds] = useState<string[]>(defaultSelectedIds)

  useEffect(() => {
    if (open) setSelectedIds(defaultSelectedIds)
  }, [open, defaultSelectedIds])

  const filteredLanguages = useMemo(
    () => languages.filter(([code, name]) =>
      `${code} ${name}`.toLowerCase().includes(languageSearch.toLowerCase())
    ),
    [languageSearch]
  )

  const toggleSource = (id: string) => setSelectedIds((current) =>
    current.includes(id) ? current.filter((item) => item !== id) : [...current, id]
  )

  const submit = () => {
    if (!selectedIds.length) return
    onSubmit({
      title: title.trim() || 'Infographic', language, aspectRatio, style, detail,
      layout, imageCount, outputFormat, preserveAllContent,
      instructions: instructions.trim(), sourceIds: selectedIds,
    })
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-h-[92vh] overflow-y-auto sm:max-w-4xl">
        <DialogHeader>
          <div className="flex items-center gap-3">
            <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-primary/10">
              <ImageIcon className="h-5 w-5 text-primary" />
            </div>
            <div>
              <DialogTitle>Tạo Infographic</DialogTitle>
              <DialogDescription>
                Biến nội dung trong Notebook thành infographic có hình minh họa và dẫn chứng.
              </DialogDescription>
            </div>
          </div>
        </DialogHeader>

        <div className="space-y-6">
          <section className="space-y-2">
            <label className="text-sm font-medium">Tên infographic</label>
            <Input value={title} onChange={(e) => setTitle(e.target.value)} placeholder="Nhập tên infographic..." />
          </section>

          <div className="grid gap-4 sm:grid-cols-2">
            <section className="space-y-2">
              <label className="flex items-center gap-2 text-sm font-medium"><Languages className="h-4 w-4" /> Ngôn ngữ đầu ra</label>
              <Input value={languageSearch} onChange={(e) => setLanguageSearch(e.target.value)} placeholder="Tìm ngôn ngữ..." />
              <select value={language} onChange={(e) => setLanguage(e.target.value)} className="h-10 w-full rounded-md border border-input bg-background px-3 text-sm">
                {filteredLanguages.map(([code, name]) => <option key={code} value={code}>{name}</option>)}
              </select>
            </section>
            <section className="space-y-2">
              <label className="text-sm font-medium">Hướng và tỷ lệ</label>
              <div className="grid grid-cols-3 gap-2">
                {([['landscape', 'Khổ ngang', '16:9'], ['portrait', 'Khổ dọc', '9:16'], ['square', 'Hình vuông', '1:1']] as const).map(([value, label, ratio]) => (
                  <button key={value} type="button" onClick={() => setAspectRatio(value)} className={`rounded-lg border p-3 text-center text-sm ${aspectRatio === value ? 'border-primary bg-primary/5 ring-1 ring-primary' : 'hover:bg-muted'}`}>
                    <span className="block font-medium">{label}</span><span className="text-xs text-muted-foreground">{ratio}</span>
                    {aspectRatio === value && <Check className="mx-auto mt-1 h-4 w-4 text-primary" />}
                  </button>
                ))}
              </div>
            </section>
          </div>

          <section className="space-y-3">
            <h3 className="text-sm font-medium">Phong cách hình ảnh</h3>
            <div className="grid grid-cols-2 gap-2 sm:grid-cols-3">
              {styles.map((item) => (
                <button key={item.id} type="button" onClick={() => setStyle(item.id)} className={`flex items-start gap-3 rounded-xl border p-3 text-left ${style === item.id ? 'border-primary bg-primary/5 ring-1 ring-primary' : 'hover:bg-muted'}`}>
                  <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-muted text-lg">{item.mark}</span>
                  <span className="min-w-0"><span className="block text-sm font-medium">{item.title}</span><span className="mt-1 block text-xs text-muted-foreground">{item.description}</span></span>
                  {style === item.id && <Check className="ml-auto h-4 w-4 shrink-0 text-primary" />}
                </button>
              ))}
            </div>
          </section>

          <div className="grid gap-4 sm:grid-cols-2">
            <section className="space-y-2">
              <label className="text-sm font-medium">Mức độ chi tiết</label>
              <div className="grid grid-cols-3 gap-1 rounded-lg border p-1">
                {([['concise', 'Ngắn gọn'], ['standard', 'Tiêu chuẩn'], ['detailed', 'Chi tiết']] as const).map(([value, label]) => (
                  <button key={value} type="button" onClick={() => setDetail(value)} className={`rounded-md px-2 py-2 text-sm ${detail === value ? 'bg-muted font-medium' : 'hover:bg-muted/60'}`}>{label}</button>
                ))}
              </div>
            </section>
            <section className="space-y-2">
              <label className="text-sm font-medium">Bố cục nội dung</label>
              <select value={layout} onChange={(e) => setLayout(e.target.value as InfographicGenerationRequest['layout'])} className="h-10 w-full rounded-md border border-input bg-background px-3 text-sm">
                <option value="auto">Tự động chọn</option><option value="timeline">Dòng thời gian</option><option value="comparison">So sánh</option><option value="process">Quy trình</option><option value="anatomy">Cấu tạo / thành phần</option>
              </select>
            </section>
          </div>

          <div className="grid gap-4 sm:grid-cols-2">
            <section className="space-y-2">
              <label className="text-sm font-medium">Số lượng hình minh họa</label>
              <select value={imageCount} onChange={(e) => setImageCount(e.target.value === 'auto' ? 'auto' : Number(e.target.value))} className="h-10 w-full rounded-md border border-input bg-background px-3 text-sm">
                <option value="auto">AI tự quyết định</option>{[1, 2, 3, 4, 6, 8].map((n) => <option key={n} value={n}>{n} hình</option>)}
              </select>
            </section>
            <section className="space-y-2">
              <label className="text-sm font-medium">Định dạng xuất</label>
              <select value={outputFormat} onChange={(e) => setOutputFormat(e.target.value as InfographicOutputFormat)} className="h-10 w-full rounded-md border border-input bg-background px-3 text-sm">
                <option value="pdf">PDF – nhiều trang, giữ đầy đủ nội dung</option><option value="png">PNG – ảnh</option><option value="svg">SVG – vector</option>
              </select>
            </section>
          </div>

          <section className="rounded-xl border p-4">
            <label className="flex cursor-pointer items-start gap-3">
              <Checkbox checked={preserveAllContent} onCheckedChange={(v) => setPreserveAllContent(v === true)} />
              <span><span className="block text-sm font-medium">Bảo toàn đầy đủ nội dung nguồn</span><span className="mt-1 block text-xs text-muted-foreground">Mặc định bật. Không tự ý bỏ số liệu, luận điểm hoặc thuật ngữ. Nếu nội dung dài, tự chia nhiều trang thay vì thu nhỏ chữ hoặc lược bỏ.</span></span>
            </label>
          </section>

          <section className="space-y-3">
            <div className="flex items-center justify-between"><h3 className="text-sm font-medium">Nguồn dữ liệu</h3><span className="text-xs text-muted-foreground">{selectedIds.length}/{sources.length} đã chọn</span></div>
            <div className="max-h-48 space-y-1 overflow-y-auto rounded-xl border p-2">
              {sources.length === 0 ? <p className="p-3 text-sm text-muted-foreground">Notebook chưa có nguồn dữ liệu.</p> : sources.map((source) => (
                <label key={source.id} className="flex cursor-pointer items-center gap-3 rounded-lg px-2 py-2 hover:bg-muted">
                  <Checkbox checked={selectedIds.includes(source.id)} onCheckedChange={() => toggleSource(source.id)} />
                  <span className="truncate text-sm">{sourceTitle(source)}</span>
                </label>
              ))}
            </div>
          </section>

          <section className="space-y-2">
            <label className="text-sm font-medium">Mô tả và yêu cầu bổ sung</label>
            <Textarea value={instructions} onChange={(e) => setInstructions(e.target.value)} rows={4} placeholder="Mô tả chủ đề, thông điệp và thông tin cần nhấn mạnh..." />
          </section>
        </div>

        <DialogFooter>
          <Button variant="outline" onClick={() => onOpenChange(false)} disabled={isSubmitting}>Hủy</Button>
          <Button onClick={submit} disabled={!selectedIds.length || isSubmitting}><Sparkles className="mr-2 h-4 w-4" />{isSubmitting ? 'Đang tạo...' : 'Tạo infographic'}</Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
