import { useState, useEffect, useCallback, useRef } from 'react'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { Button } from '@/components/ui/button'
import { Badge } from '@/components/ui/badge'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Input } from '@/components/ui/input'
import { AudioLines, AlertTriangle, CheckCircle2, Download, Loader2, Save, XCircle, Plus, Trash2, Boxes } from 'lucide-react'
import { toast } from 'react-hot-toast'
import {
  getTranscriberConfig,
  updateTranscriberConfig,
  getModelsStatus,
  downloadModel,
  addWhisperModel,
  deleteWhisperModel,
  TranscriberConfig,
  ModelStatus,
} from '@/services/transcriber'

const isWhisperType = (type: string) =>
  type === 'fast-whisper' || type === 'mlx-whisper'

export default function Transcriber() {
  const [config, setConfig] = useState<TranscriberConfig | null>(null)
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [selectedType, setSelectedType] = useState('')
  const [selectedModelSize, setSelectedModelSize] = useState('')
  const [modelStatuses, setModelStatuses] = useState<ModelStatus[]>([])
  const [mlxModelStatuses, setMlxModelStatuses] = useState<ModelStatus[]>([])
  const [mlxAvailable, setMlxAvailable] = useState(false)
  // Custom models表单
  const [newModelName, setNewModelName] = useState('')
  const [newModelTarget, setNewModelTarget] = useState('')
  const [addingModel, setAddingModel] = useState(false)
  // 已提示过的Download failed key（whisper 用 model_size，mlx 用 mlx-{size}）。
  // null 表示尚未首次加载——首次加载只建立基线、不对历史失败弹窗。
  const prevFailedRef = useRef<Set<string> | null>(null)

  // 重新拉取配置（不重置用户当前的选择），用于增删Custom models后刷新下拉与列表
  const reloadConfig = useCallback(async () => {
    try {
      setConfig(await getTranscriberConfig())
    } catch {
      // 静默
    }
  }, [])

  const fetchModelsStatus = useCallback(async () => {
    try {
      const data = await getModelsStatus()
      setModelStatuses(data.whisper)
      setMlxModelStatuses(data.mlx_whisper)
      setMlxAvailable(data.mlx_available)

      // Download failed主动提示：只对「本次新出现的失败」弹一次，避免轮询期间反复弹窗
      const failedNow = new Map<string, ModelStatus>()
      data.whisper.forEach(m => m.failed && failedNow.set(m.model_size, m))
      data.mlx_whisper.forEach(m => m.failed && failedNow.set(`mlx-${m.model_size}`, m))
      if (prevFailedRef.current === null) {
        // 首次加载：建立基线，不对进入页面前就已失败的项弹窗（仍会在列表里红字展示）
        prevFailedRef.current = new Set(failedNow.keys())
      } else {
        failedNow.forEach((m, key) => {
          if (!prevFailedRef.current!.has(key)) {
            const detail = m.error ? `: ${m.error.slice(0, 120)}` : ''
            toast.error(`Download of model ${m.model_size} failed${detail}`, { duration: 6000 })
          }
        })
        prevFailedRef.current = new Set(failedNow.keys())
      }
    } catch {
      // 静默失败，不阻塞主流程
    }
  }, [])

  useEffect(() => {
    const load = async () => {
      try {
        const data = await getTranscriberConfig()
        setConfig(data)
        setSelectedType(data.transcriber_type)
        setSelectedModelSize(data.whisper_model_size)
      } catch {
        toast.error('Could not load the transcription settings')
      } finally {
        setLoading(false)
      }
    }
    load()
    fetchModelsStatus()
  }, [fetchModelsStatus])

  // 有Downloading的模型时自动轮询状态
  useEffect(() => {
    const hasDownloading =
      modelStatuses.some(m => m.downloading) || mlxModelStatuses.some(m => m.downloading)
    if (!hasDownloading) return

    const timer = setInterval(fetchModelsStatus, 3000)
    return () => clearInterval(timer)
  }, [modelStatuses, mlxModelStatuses, fetchModelsStatus])

  const handleSave = async () => {
    // 切到本地 whisper 引擎且选了未下载的模型时，提前 confirm，避免用户保存后到首次任务才发现要下 GB 级模型
    if (isWhisperType(selectedType)) {
      const pool = selectedType === 'mlx-whisper' ? mlxModelStatuses : modelStatuses
      const target = pool.find(m => m.model_size === selectedModelSize)
      if (target && !target.downloaded && !target.downloading) {
        const sizeHint: Record<string, string> = {
          'tiny': '~75MB',
          'base': '~150MB',
          'small': '~500MB',
          'medium': '~1.5GB',
          'large-v3': '~3GB',
          'large-v3-turbo': '~1.6GB',
        }
        const ok = window.confirm(
          `With ${selectedType} / ${selectedModelSize}, the model is downloaded the first time you transcribe (${sizeHint[selectedModelSize] || 'size unknown'}).\n` +
          `Slow connections often interrupt the download; an online engine such as Groq is recommended.\n\n` +
          'Save anyway?',
        )
        if (!ok) return
      }
    }

    setSaving(true)
    try {
      const payload: { transcriber_type: string; whisper_model_size?: string } = {
        transcriber_type: selectedType,
      }
      if (isWhisperType(selectedType)) {
        payload.whisper_model_size = selectedModelSize
      }
      await updateTranscriberConfig(payload)
      toast.success('Transcription settings saved')
    } catch {
      toast.error('Could not save')
    } finally {
      setSaving(false)
    }
  }

  const handleDownload = async (modelSize: string, transcriberType: string) => {
    try {
      await downloadModel({ model_size: modelSize, transcriber_type: transcriberType })
      toast.success(`Downloading model ${modelSize}`)
      // 立即刷新状态
      setTimeout(fetchModelsStatus, 1000)
    } catch {
      toast.error('The download request failed')
    }
  }

  const handleAddCustomModel = async () => {
    const name = newModelName.trim()
    const target = newModelTarget.trim()
    if (!name || !target) {
      toast.error('Enter a model name and a Hugging Face repo_id or local path')
      return
    }
    setAddingModel(true)
    try {
      await addWhisperModel({ name, target })
      toast.success(`Added custom model ${name}`)
      setNewModelName('')
      setNewModelTarget('')
      await reloadConfig()
      await fetchModelsStatus()
    } catch {
      // 后端的具体错误（如重名）已由请求拦截器 toast，这里不重复提示
    } finally {
      setAddingModel(false)
    }
  }

  const handleDeleteCustomModel = async (name: string) => {
    try {
      await deleteWhisperModel(name)
      toast.success(`Deleted custom model ${name}`)
      // 删的正好是当前选中的，回退到 tiny，避免选中一个不存在的名称
      if (selectedModelSize === name) setSelectedModelSize('tiny')
      await reloadConfig()
      await fetchModelsStatus()
    } catch {
      // 拦截器已提示
    }
  }

  if (loading) {
    return (
      <div className="flex h-64 items-center justify-center">
        <Loader2 className="h-6 w-6 animate-spin text-neutral-400" />
      </div>
    )
  }

  if (!config) {
    return <div className="p-6 text-center text-neutral-500">Could not load the settings</div>
  }

  const currentModels = selectedType === 'mlx-whisper' ? mlxModelStatuses : modelStatuses

  return (
    <div className="space-y-6 p-6">
      <div>
        <h2 className="text-2xl font-semibold">Audio transcription</h2>
        <p className="mt-1 text-sm text-neutral-500">
          Choose the engine that turns a video's audio into text. Changes apply to new notes right away.
        </p>
      </div>

      {/* 转写引擎选择 */}
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2 text-lg">
            <AudioLines className="h-5 w-5" />
            Transcription engine
          </CardTitle>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="space-y-2">
            <label className="text-sm font-medium">Engine</label>
            <Select value={selectedType} onValueChange={setSelectedType}>
              <SelectTrigger className="w-full max-w-xs">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                {config.available_types.map(t => (
                  <SelectItem key={t.value} value={t.value}>
                    {t.label}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>

          {isWhisperType(selectedType) && (
            <div className="space-y-2">
              <label className="text-sm font-medium">Whisper model size</label>
              <Select value={selectedModelSize} onValueChange={setSelectedModelSize}>
                <SelectTrigger className="w-full max-w-xs">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  {config.whisper_model_sizes.map(size => {
                    const status = currentModels.find(m => m.model_size === size)
                    return (
                      <SelectItem key={size} value={size}>
                        <span className="flex items-center gap-2">
                          {size}
                          {status?.downloaded && (
                            <CheckCircle2 className="h-3 w-3 text-green-500" />
                          )}
                        </span>
                      </SelectItem>
                    )
                  })}
                </SelectContent>
              </Select>
              <p className="text-xs text-neutral-400">
                Larger models are more accurate but slower and use more memory
              </p>
            </div>
          )}

          {selectedType === 'mlx-whisper' && !config.mlx_whisper_available && (
            <Alert variant="warning" className="text-sm">
              <AlertTriangle className="h-4 w-4" />
              <AlertDescription>
                MLX Whisper is not available. It needs macOS and{' '}
                <code className="rounded bg-neutral-100 px-1">pip install mlx_whisper</code>;
                restart the backend after installing.
              </AlertDescription>
            </Alert>
          )}

          <Button onClick={handleSave} disabled={saving || (selectedType === 'mlx-whisper' && !config.mlx_whisper_available)} className="mt-2">
            {saving ? (
              <Loader2 className="mr-2 h-4 w-4 animate-spin" />
            ) : (
              <Save className="mr-2 h-4 w-4" />
            )}
            Save settings
          </Button>
        </CardContent>
      </Card>

      {/* Whisper Models */}
      {isWhisperType(selectedType) && currentModels.length > 0 && (
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-lg">
              <Download className="h-5 w-5" />
              Models
              <span className="text-sm font-normal text-neutral-400">
                {selectedType === 'mlx-whisper' ? 'MLX Whisper' : 'Faster Whisper'}
              </span>
            </CardTitle>
          </CardHeader>
          <CardContent>
            <div className="space-y-3">
              {currentModels.map(model => (
                <div
                  key={model.model_size}
                  className="rounded-md border px-4 py-3"
                >
                  <div className="flex items-center justify-between">
                    <div className="flex items-center gap-3">
                      <span className="font-medium">{model.model_size}</span>
                      {model.downloaded ? (
                        <Badge variant="default" className="bg-green-500 hover:bg-green-600">
                          Downloaded
                        </Badge>
                      ) : model.downloading ? (
                        <Badge variant="secondary" className="flex items-center gap-1">
                          <Loader2 className="h-3 w-3 animate-spin" />
                          Downloading
                        </Badge>
                      ) : model.failed ? (
                        <Badge variant="destructive" className="flex items-center gap-1" title={model.error}>
                          <XCircle className="h-3 w-3" />
                          Download failed
                        </Badge>
                      ) : (
                        <Badge variant="outline">Not downloaded</Badge>
                      )}
                    </div>
                    {!model.downloaded && !model.downloading && (
                      <Button
                        size="sm"
                        variant="outline"
                        onClick={() => handleDownload(model.model_size, selectedType)}
                      >
                        <Download className="mr-1 h-4 w-4" />
                        {model.failed ? 'Retry' : 'Download'}
                      </Button>
                    )}
                  </div>
                  {model.failed && model.error && (
                    <p className="mt-2 break-all text-xs text-red-500" title={model.error}>
                      {model.error}
                    </p>
                  )}
                </div>
              ))}
            </div>
          </CardContent>
        </Card>
      )}

      {/* 自定义 Whisper 模型（仅 fast-whisper：名称不符合内置 Systran 约定的模型在此登记映射） */}
      {selectedType === 'fast-whisper' && (
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-lg">
              <Boxes className="h-5 w-5" />
              Custom models
              <span className="text-sm font-normal text-neutral-400">
                Register a model whose name is not one of the built-in sizes
              </span>
            </CardTitle>
          </CardHeader>
          <CardContent className="space-y-4">
            <Alert className="text-sm">
              <AlertDescription>
                Enter a <strong>Hugging Face repo_id</strong> (for example{' '}
                <code className="rounded bg-neutral-100 px-1">Systran/faster-whisper-large-v3</code>
                , downloaded automatically) or a <strong>local model folder</strong> (for example{' '}
                <code className="rounded bg-neutral-100 px-1">/app/backend/models/my-whisper</code>
                , which must contain <code className="rounded bg-neutral-100 px-1">model.bin</code>; nothing is downloaded).
                It then appears in the model size list above. With Docker, mount the model folder into the container (see the README's{' '}
                <code className="rounded bg-neutral-100 px-1">models</code> volume).
              </AlertDescription>
            </Alert>

            {config.whisper_custom_models &&
            Object.keys(config.whisper_custom_models).length > 0 ? (
              <div className="space-y-2">
                {Object.entries(config.whisper_custom_models).map(([name, target]) => {
                  const status = modelStatuses.find(m => m.model_size === name)
                  return (
                    <div
                      key={name}
                      className="flex items-center justify-between gap-3 rounded-md border px-4 py-2.5"
                    >
                      <div className="min-w-0">
                        <div className="flex items-center gap-2 font-medium">
                          {name}
                          {status?.downloaded && (
                            <CheckCircle2 className="h-3.5 w-3.5 text-green-500" />
                          )}
                          {status?.downloading && (
                            <Loader2 className="h-3.5 w-3.5 animate-spin text-neutral-400" />
                          )}
                          {status?.failed && (
                            <XCircle className="h-3.5 w-3.5 text-red-500" />
                          )}
                        </div>
                        <div className="truncate text-xs text-neutral-400" title={target}>
                          {target}
                        </div>
                        {status?.failed && status?.error && (
                          <div className="truncate text-xs text-red-500" title={status.error}>
                            {status.error}
                          </div>
                        )}
                      </div>
                      <Button
                        size="sm"
                        variant="ghost"
                        className="text-red-500 hover:text-red-600"
                        onClick={() => handleDeleteCustomModel(name)}
                      >
                        <Trash2 className="h-4 w-4" />
                      </Button>
                    </div>
                  )
                })}
              </div>
            ) : (
              <p className="text-sm text-neutral-400">No custom models yet</p>
            )}

            <div className="flex flex-col gap-2 sm:flex-row sm:items-center">
              <Input
                placeholder="Model name (for example my-large-v3)"
                value={newModelName}
                onChange={e => setNewModelName(e.target.value)}
                className="sm:max-w-[220px]"
              />
              <Input
                placeholder="Hugging Face repo_id or local path"
                value={newModelTarget}
                onChange={e => setNewModelTarget(e.target.value)}
                className="flex-1"
              />
              <Button onClick={handleAddCustomModel} disabled={addingModel}>
                {addingModel ? (
                  <Loader2 className="mr-1 h-4 w-4 animate-spin" />
                ) : (
                  <Plus className="mr-1 h-4 w-4" />
                )}
                Add
              </Button>
            </div>
          </CardContent>
        </Card>
      )}
    </div>
  )
}
