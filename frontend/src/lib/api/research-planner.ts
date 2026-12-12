import apiClient from './client'

export type ResearchPlanStatus = 'active' | 'completed' | 'archived'
export type ResearchTaskStatus = 'todo' | 'in_progress' | 'done'
export type ResearchTaskPriority = 'low' | 'medium' | 'high'

export interface ResearchTask {
  id: string
  plan_id: string
  title: string
  description?: string | null
  phase?: string | null
  status: ResearchTaskStatus
  priority: ResearchTaskPriority
  due_date?: string | null
  progress_note?: string | null
  sort_order: number
}

export interface ResearchPlan {
  id: string
  notebook_id: string
  title: string
  description?: string | null
  objective?: string | null
  start_date?: string | null
  due_date?: string | null
  status: ResearchPlanStatus
}

export interface ResearchPlanDetail {
  plan: ResearchPlan
  tasks: ResearchTask[]
}

export const researchPlannerApi = {
  list: async (notebookId: string) => {
    const { data } = await apiClient.get<ResearchPlan[]>(
      `/notebooks/${encodeURIComponent(notebookId)}/research-plans`
    )
    return data
  },
  get: async (planId: string) => {
    const { data } = await apiClient.get<ResearchPlanDetail>(
      `/research-plans/${encodeURIComponent(planId)}`
    )
    return data
  },
  create: async (payload: {
    notebook_id: string
    title: string
    description?: string
    objective?: string
    start_date?: string
    due_date?: string
  }) => {
    const { data } = await apiClient.post<ResearchPlan>('/research-plans', payload)
    return data
  },
  update: async (planId: string, payload: Partial<ResearchPlan>) => {
    const { data } = await apiClient.put<ResearchPlan>(
      `/research-plans/${encodeURIComponent(planId)}`, payload
    )
    return data
  },
  remove: async (planId: string) => {
    await apiClient.delete(`/research-plans/${encodeURIComponent(planId)}`)
  },
  createTask: async (planId: string, payload: Partial<ResearchTask> & { title: string }) => {
    const { data } = await apiClient.post<ResearchTask>(
      `/research-plans/${encodeURIComponent(planId)}/tasks`, payload
    )
    return data
  },
  updateTask: async (taskId: string, payload: Partial<ResearchTask> & { title: string }) => {
    const { data } = await apiClient.put<ResearchTask>(
      `/research-tasks/${encodeURIComponent(taskId)}`, payload
    )
    return data
  },
  removeTask: async (taskId: string) => {
    await apiClient.delete(`/research-tasks/${encodeURIComponent(taskId)}`)
  },
}
export interface ResearchTaskNote {
  id?: string
  task_id: string
  title: string
  content: string
  updated_at?: string
}

export interface ResearchTaskReference {
  id: string
  task_id: string
  title: string
  url?: string | null
  citation?: string | null
  note?: string | null
  created_at?: string
}

export interface ResearchTaskAttachment {
  id: string
  task_id: string
  filename: string
  mime_type?: string | null
  size_bytes: number
  created_at?: string
}

export interface ResearchTaskActivity {
  id: string
  task_id: string
  action: string
  summary: string
  details?: string | null
  created_at?: string
}

export interface ResearchTaskOutput {
  id: string
  task_id: string
  title: string
  output_type: string
  content: string
  artifact_id?: string | null
  created_at?: string
  updated_at?: string
}

export const researchWorkspaceApi = {
  getNote: async (taskId: string) => {
    const { data } = await apiClient.get<ResearchTaskNote>(`/research-tasks/${encodeURIComponent(taskId)}/notes`)
    return data
  },
  saveNote: async (taskId: string, payload: Pick<ResearchTaskNote, 'title' | 'content'>) => {
    const { data } = await apiClient.put<ResearchTaskNote>(`/research-tasks/${encodeURIComponent(taskId)}/notes`, payload)
    return data
  },
  listReferences: async (taskId: string) => {
    const { data } = await apiClient.get<ResearchTaskReference[]>(`/research-tasks/${encodeURIComponent(taskId)}/references`)
    return data
  },
  createReference: async (taskId: string, payload: Omit<ResearchTaskReference, 'id' | 'task_id' | 'created_at'>) => {
    const { data } = await apiClient.post<ResearchTaskReference>(`/research-tasks/${encodeURIComponent(taskId)}/references`, payload)
    return data
  },
  deleteReference: async (id: string) => apiClient.delete(`/research-task-references/${encodeURIComponent(id)}`),
  listAttachments: async (taskId: string) => {
    const { data } = await apiClient.get<ResearchTaskAttachment[]>(`/research-tasks/${encodeURIComponent(taskId)}/attachments`)
    return data
  },
  uploadAttachment: async (taskId: string, file: File) => {
    const form = new FormData()
    form.append('file', file)
    const { data } = await apiClient.post<ResearchTaskAttachment>(`/research-tasks/${encodeURIComponent(taskId)}/attachments`, form)
    return data
  },
  downloadAttachment: async (id: string, filename: string) => {
    const { data } = await apiClient.get<Blob>(`/research-task-attachments/${encodeURIComponent(id)}/download`, { responseType: 'blob' })
    const url = URL.createObjectURL(data)
    const link = document.createElement('a')
    link.href = url
    link.download = filename
    document.body.appendChild(link)
    link.click()
    link.remove()
    URL.revokeObjectURL(url)
  },
  deleteAttachment: async (id: string) => apiClient.delete(`/research-task-attachments/${encodeURIComponent(id)}`),
  listActivity: async (taskId: string) => {
    const { data } = await apiClient.get<ResearchTaskActivity[]>(`/research-tasks/${encodeURIComponent(taskId)}/activity`)
    return data
  },
  listOutputs: async (taskId: string) => {
    const { data } = await apiClient.get<ResearchTaskOutput[]>(`/research-tasks/${encodeURIComponent(taskId)}/outputs`)
    return data
  },
  createOutput: async (taskId: string, payload: Pick<ResearchTaskOutput, 'title' | 'output_type' | 'content'>) => {
    const { data } = await apiClient.post<ResearchTaskOutput>(`/research-tasks/${encodeURIComponent(taskId)}/outputs`, payload)
    return data
  },
  updateOutput: async (id: string, payload: Partial<Pick<ResearchTaskOutput, 'title' | 'output_type' | 'content'>>) => {
    const { data } = await apiClient.put<ResearchTaskOutput>(`/research-task-outputs/${encodeURIComponent(id)}`, payload)
    return data
  },
  deleteOutput: async (id: string) => apiClient.delete(`/research-task-outputs/${encodeURIComponent(id)}`),
}
