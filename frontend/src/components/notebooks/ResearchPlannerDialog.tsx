'use client'

import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { Plus, RefreshCw, Trash2, X, CalendarDays, ListTodo, BriefcaseBusiness } from 'lucide-react'
import { Button } from '@/components/ui/button'
import {
  Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle,
} from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { Textarea } from '@/components/ui/textarea'
import { researchPlannerApi, type ResearchPlan, type ResearchTask, type ResearchTaskStatus } from '@/lib/api/research-planner'
import { ResearchTaskWorkspaceDialog } from '@/components/notebooks/ResearchTaskWorkspaceDialog'

interface Props {
  open: boolean
  onOpenChange: (open: boolean) => void
  notebookId: string
}

const columns: { id: ResearchTaskStatus; label: string }[] = [
  { id: 'todo', label: 'Cần thực hiện' },
  { id: 'in_progress', label: 'Đang thực hiện' },
  { id: 'done', label: 'Hoàn thành' },
]

export function ResearchPlannerDialog({ open, onOpenChange, notebookId }: Props) {
  const [plans, setPlans] = useState<ResearchPlan[]>([])
  const [selected, setSelected] = useState<ResearchPlan | null>(null)
  const selectedIdRef = useRef<string | null>(null)
  const [tasks, setTasks] = useState<ResearchTask[]>([])
  const [loading, setLoading] = useState(false)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')
  const [newPlanTitle, setNewPlanTitle] = useState('')
  const [newPlanObjective, setNewPlanObjective] = useState('')
  const [newTaskTitle, setNewTaskTitle] = useState('')
  const [newTaskPhase, setNewTaskPhase] = useState('')
  const [newTaskDueDate, setNewTaskDueDate] = useState('')
  const [newTaskPriority, setNewTaskPriority] = useState<'low' | 'medium' | 'high'>('medium')
  const [workspaceTask, setWorkspaceTask] = useState<ResearchTask | null>(null)
  const [workspaceOpen, setWorkspaceOpen] = useState(false)

  const loadPlans = useCallback(async () => {
    setLoading(true)
    setError('')
    try {
      const items = await researchPlannerApi.list(notebookId)
      setPlans(items)

      const currentId = selectedIdRef.current
      if (currentId && !items.some((item) => item.id === currentId)) {
        selectedIdRef.current = null
        setSelected(null)
        setTasks([])
      } else if (!currentId && items.length > 0) {
        const detail = await researchPlannerApi.get(items[0].id)
        selectedIdRef.current = detail.plan.id
        setSelected(detail.plan)
        setTasks(detail.tasks ?? [])
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Không thể tải Research Planner.')
    } finally {
      setLoading(false)
    }
  }, [notebookId])

  useEffect(() => {
    if (open) void loadPlans()
  }, [open, loadPlans])

  const grouped = useMemo(
    () => Object.fromEntries(columns.map((column) => [
      column.id,
      tasks.filter((task) => task.status === column.id),
    ])) as Record<ResearchTaskStatus, ResearchTask[]>,
    [tasks]
  )

  async function createPlan() {
    if (!newPlanTitle.trim()) return
    setSaving(true)
    setError('')
    try {
      const plan = await researchPlannerApi.create({
        notebook_id: notebookId,
        title: newPlanTitle.trim(),
        objective: newPlanObjective.trim() || undefined,
      })
      setNewPlanTitle('')
      setNewPlanObjective('')
      const items = await researchPlannerApi.list(notebookId)
      setPlans(items)
      const detail = await researchPlannerApi.get(plan.id)
      selectedIdRef.current = detail.plan.id
      setSelected(detail.plan)
      setTasks(detail.tasks ?? [])
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Không thể tạo kế hoạch.')
    } finally {
      setSaving(false)
    }
  }

  async function choosePlan(plan: ResearchPlan) {
    setSelected(plan)
    setLoading(true)
    setError('')
    try {
      const detail = await researchPlannerApi.get(plan.id)
      selectedIdRef.current = detail.plan.id
      setSelected(detail.plan)
      setTasks(detail.tasks ?? [])
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Không thể tải kế hoạch.')
    } finally {
      setLoading(false)
    }
  }

  async function createTask() {
    if (!selected || !newTaskTitle.trim()) return
    setSaving(true)
    setError('')
    try {
      const task = await researchPlannerApi.createTask(selected.id, {
        title: newTaskTitle.trim(),
        phase: newTaskPhase.trim() || undefined,
        status: 'todo',
        priority: newTaskPriority,
        due_date: newTaskDueDate || undefined,
        sort_order: tasks.length,
      })
      setTasks((current) => [...current, task])
      setNewTaskTitle('')
      setNewTaskDueDate('')
      setNewTaskPhase('')
      setNewTaskPriority('medium')
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Không thể tạo công việc.')
    } finally {
      setSaving(false)
    }
  }

  async function moveTask(task: ResearchTask, status: ResearchTaskStatus) {
    if (!selected) return
    const payload = {
      title: task.title,
      description: task.description ?? undefined,
      phase: task.phase ?? undefined,
      status,
      priority: task.priority ?? 'medium',
      due_date: task.due_date ?? undefined,
      progress_note: task.progress_note ?? undefined,
      sort_order: task.sort_order ?? 0,
    }
    try {
      const updated = await researchPlannerApi.updateTask(task.id, payload)
      setTasks((current) => current.map((item) => item.id === task.id ? updated : item))
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Không thể cập nhật trạng thái.')
    }
  }

  async function deleteTask(task: ResearchTask) {
    if (!window.confirm(`Xóa công việc "${task.title}"?`)) return
    try {
      await researchPlannerApi.removeTask(task.id)
      setTasks((current) => current.filter((item) => item.id !== task.id))
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Không thể xóa công việc.')
    }
  }

  async function deletePlan() {
    if (!selected || !window.confirm(`Xóa kế hoạch "${selected.title}" và toàn bộ công việc?`)) return
    try {
      await researchPlannerApi.remove(selected.id)
      selectedIdRef.current = null
      setSelected(null)
      setTasks([])
      await loadPlans()
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Không thể xóa kế hoạch.')
    }
  }

  return (
    <>
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="flex max-h-[90vh] w-[min(1200px,96vw)] max-w-[1200px] flex-col overflow-hidden">
        <DialogHeader>
          <div className="flex items-center gap-2">
            <ListTodo className="h-5 w-5 text-teal" />
            <DialogTitle>Research Planner</DialogTitle>
          </div>
          <DialogDescription>
            Lập kế hoạch nghiên cứu và theo dõi tiến độ công việc. Dữ liệu được lưu trực tiếp, không gọi AI hoặc sử dụng token.
          </DialogDescription>
        </DialogHeader>

        {error && <div role="alert" className="rounded-md border border-destructive/40 bg-destructive/5 px-3 py-2 text-sm text-destructive">{error}</div>}

        <div className="grid min-h-0 flex-1 gap-4 overflow-hidden md:grid-cols-[260px_minmax(0,1fr)]">
          <aside className="flex min-h-0 flex-col gap-3 overflow-y-auto rounded-lg border p-3">
            <div className="flex items-center justify-between">
              <h3 className="text-sm font-semibold">Kế hoạch</h3>
              <Button size="icon" variant="ghost" onClick={() => void loadPlans()} aria-label="Tải lại">
                <RefreshCw className="h-4 w-4" />
              </Button>
            </div>
            <div className="space-y-2">
              <Input value={newPlanTitle} onChange={(e) => setNewPlanTitle(e.target.value)} placeholder="Tên kế hoạch mới" />
              <Textarea value={newPlanObjective} onChange={(e) => setNewPlanObjective(e.target.value)} placeholder="Mục tiêu nghiên cứu (không bắt buộc)" rows={2} />
              <Button className="w-full" size="sm" disabled={saving || !newPlanTitle.trim()} onClick={() => void createPlan()}>
                <Plus className="mr-2 h-4 w-4" /> Tạo kế hoạch
              </Button>
            </div>
            <div className="border-t pt-2">
              {loading && !plans.length ? <p className="text-xs text-muted-foreground">Đang tải...</p> : plans.map((plan) => (
                <button key={plan.id} onClick={() => void choosePlan(plan)} className={`mb-1 w-full rounded-md px-3 py-2 text-left text-sm ${selected?.id === plan.id ? 'bg-primary/10 text-primary' : 'hover:bg-muted'}`}>
                  <span className="block truncate font-medium">{plan.title}</span>
                  <span className="text-xs text-muted-foreground">{plan.status}</span>
                </button>
              ))}
              {!loading && plans.length === 0 && <p className="text-xs text-muted-foreground">Chưa có kế hoạch nào.</p>}
            </div>
          </aside>

          <section className="flex min-h-0 flex-col overflow-hidden">
            {selected ? (
              <>
                <div className="mb-3 flex items-start justify-between gap-3 border-b pb-3">
                  <div className="min-w-0">
                    <h3 className="truncate text-base font-semibold">{selected.title}</h3>
                    {selected.objective && <p className="mt-1 text-sm text-muted-foreground">{selected.objective}</p>}
                    {selected.due_date && <p className="mt-1 flex items-center gap-1 text-xs text-muted-foreground"><CalendarDays className="h-3 w-3" /> Hạn: {selected.due_date}</p>}
                  </div>
                  <Button size="icon" variant="ghost" className="text-destructive" onClick={() => void deletePlan()} aria-label="Xóa kế hoạch">
                    <Trash2 className="h-4 w-4" />
                  </Button>
                </div>
                <div className="mb-3 grid gap-2 rounded-lg border p-3 md:grid-cols-[minmax(180px,1fr)_140px_150px_150px_auto]">
                  <Input value={newTaskTitle} onChange={(e) => setNewTaskTitle(e.target.value)} placeholder="Tên công việc mới" />
                  <Input value={newTaskPhase} onChange={(e) => setNewTaskPhase(e.target.value)} placeholder="Giai đoạn" />
                  <Input type="date" value={newTaskDueDate} onChange={(e) => setNewTaskDueDate(e.target.value)} aria-label="Hạn hoàn thành" />
                  <select className="h-9 rounded-md border bg-background px-2 text-sm" value={newTaskPriority} onChange={(e) => setNewTaskPriority(e.target.value as 'low' | 'medium' | 'high')} aria-label="Mức ưu tiên">
                    <option value="low">Ưu tiên thấp</option><option value="medium">Ưu tiên vừa</option><option value="high">Ưu tiên cao</option>
                  </select>
                  <Button size="sm" disabled={saving || !newTaskTitle.trim()} onClick={() => void createTask()}><Plus className="mr-1 h-4 w-4" /> Thêm task</Button>
                </div>
                <div className="mb-3 grid grid-cols-2 gap-2 rounded-lg bg-muted/30 p-3 text-sm md:grid-cols-4">
                  <div><p className="text-xs text-muted-foreground">Tổng công việc</p><p className="text-lg font-semibold">{tasks.length}</p></div>
                  <div><p className="text-xs text-muted-foreground">Hoàn thành</p><p className="text-lg font-semibold">{tasks.filter((t) => t.status === 'done').length}</p></div>
                  <div><p className="text-xs text-muted-foreground">Đang thực hiện</p><p className="text-lg font-semibold">{tasks.filter((t) => t.status === 'in_progress').length}</p></div>
                  <div><p className="text-xs text-muted-foreground">Quá hạn</p><p className="text-lg font-semibold text-destructive">{tasks.filter((t) => t.due_date && t.status !== 'done' && new Date(t.due_date) < new Date(new Date().toDateString())).length}</p></div>
                  <div className="col-span-2 md:col-span-4"><div className="h-2 overflow-hidden rounded-full bg-muted"><div className="h-full rounded-full bg-primary transition-all" style={{ width: `${tasks.length ? tasks.filter((t) => t.status === 'done').length / tasks.length * 100 : 0}%` }} /></div><p className="mt-1 text-right text-xs text-muted-foreground">{tasks.length ? Math.round(tasks.filter((t) => t.status === 'done').length / tasks.length * 100) : 0}% hoàn thành</p></div>
                </div>
                <div className="grid min-h-0 flex-1 gap-3 overflow-y-auto md:grid-cols-3">
                  {columns.map((column) => (
                    <div key={column.id} className="min-h-[180px] rounded-lg bg-muted/40 p-2">
                      <div className="mb-2 flex items-center justify-between px-1">
                        <h4 className="text-sm font-semibold">{column.label}</h4>
                        <span className="text-xs text-muted-foreground">{grouped[column.id].length}</span>
                      </div>
                      <div className="space-y-2">
                        {grouped[column.id].map((task) => (
                          <article key={task.id} className="rounded-md border bg-background p-3 shadow-sm">
                            <div className="flex items-start justify-between gap-2">
                              <p className="text-sm font-medium">{task.title}</p>
                              <button className="text-muted-foreground hover:text-destructive" onClick={() => void deleteTask(task)} aria-label="Xóa task"><X className="h-4 w-4" /></button>
                            </div>
                            {task.phase && <p className="mt-1 text-xs text-muted-foreground">{task.phase}</p>}
                            <div className="mt-2 flex flex-wrap gap-2 text-[11px] text-muted-foreground"><span className={task.priority === 'high' ? 'font-semibold text-destructive' : ''}>Ưu tiên: {task.priority === 'high' ? 'Cao' : task.priority === 'low' ? 'Thấp' : 'Vừa'}</span>{task.due_date && <span>Hạn: {task.due_date}</span>}</div>
                            <Button className="mt-3 w-full" size="sm" variant="secondary" onClick={() => { setWorkspaceTask(task); setWorkspaceOpen(true) }}><BriefcaseBusiness className="mr-2 h-4 w-4" />Mở Research Workspace</Button>
                            <div className="mt-2 flex flex-wrap gap-1">
                              {columns.filter((c) => c.id !== task.status).map((c) => (
                                <Button key={c.id} size="sm" variant="outline" onClick={() => void moveTask(task, c.id)}>→ {c.label}</Button>
                              ))}
                            </div>
                          </article>
                        ))}
                        {grouped[column.id].length === 0 && <p className="px-2 py-4 text-center text-xs text-muted-foreground">Chưa có task</p>}
                      </div>
                    </div>
                  ))}
                </div>
              </>
            ) : (
              <div className="flex flex-1 items-center justify-center text-sm text-muted-foreground">
                {loading ? 'Đang tải kế hoạch...' : 'Tạo hoặc chọn một kế hoạch để bắt đầu.'}
              </div>
            )}
          </section>
        </div>
      </DialogContent>
    </Dialog>
    <ResearchTaskWorkspaceDialog task={workspaceTask} open={workspaceOpen} onOpenChange={setWorkspaceOpen} />
    </>
  )
}