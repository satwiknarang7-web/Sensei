/* -------------------- 常量 -------------------- */
import {
  BiliBiliLogo,
  DouyinLogo,
  KuaishouLogo,
  LocalLogo,
  YoutubeLogo,
} from '@/components/Icons/platform.tsx'

export const noteFormats = [
  { label: 'Table of contents', value: 'toc' },
  { label: 'Timestamp links', value: 'link' },
  { label: 'Screenshots', value: 'screenshot' },
  { label: 'Summary', value: 'summary' },
] as const

export const noteStyles = [
  { label: 'Sensei study notes', value: 'sensei' },
  { label: 'Concise', value: 'minimal' },
  { label: 'Detailed', value: 'detailed' },
  { label: 'Tutorial', value: 'tutorial' },
  { label: 'Academic', value: 'academic' },
  { label: 'Xiaohongshu (social)', value: 'xiaohongshu' },
  { label: 'Personal journal', value: 'life_journal' },
  { label: 'Task-oriented', value: 'task_oriented' },
  { label: 'Business', value: 'business' },
  { label: 'Meeting minutes', value: 'meeting_minutes' },
] as const

export const videoPlatforms = [
  { label: 'Bilibili', value: 'bilibili', logo: BiliBiliLogo },
  { label: 'YouTube', value: 'youtube', logo: YoutubeLogo },
  { label: 'Douyin', value: 'douyin', logo: DouyinLogo },
  { label: 'Kuaishou', value: 'kuaishou', logo: KuaishouLogo },
  { label: 'Local video', value: 'local', logo: LocalLogo },
] as const
