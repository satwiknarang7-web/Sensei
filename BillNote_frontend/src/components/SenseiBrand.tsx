import { Link } from 'react-router-dom'
import logo from '@/assets/sensei-logo.png'

interface Props {
  to?: string
  size?: 'sm' | 'md' | 'lg'
  /** Hide the word on phones (the logo stays). */
  compact?: boolean
  className?: string
}

const sizes = {
  sm: { img: 'h-7 w-7', text: 'text-lg' },
  md: { img: 'h-9 w-9', text: 'text-2xl' },
  lg: { img: 'h-12 w-12', text: 'text-3xl' },
}

/** The Sensei seal and wordmark. */
export default function SenseiBrand({ to = '/', size = 'md', className = '', compact = false }: Props) {
  const s = sizes[size]
  return (
    <Link to={to} className={`flex items-center gap-2.5 ${className}`} aria-label="Sensei home">
      <img src={logo} alt="" className={`${s.img} select-none`} draggable={false} />
      <span className={`${compact ? 'hidden sm:inline ' : ''}font-display ${s.text} font-bold tracking-tight text-[var(--color-ink)]`}>
        Sensei
      </span>
    </Link>
  )
}
