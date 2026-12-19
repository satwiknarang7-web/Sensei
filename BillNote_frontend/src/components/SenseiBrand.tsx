import { Link } from 'react-router-dom'
import logo from '@/assets/sensei-logo.png'

interface Props {
  to?: string
  size?: 'sm' | 'md' | 'lg'
  className?: string
}

const sizes = {
  sm: { img: 'h-7 w-7', text: 'text-lg' },
  md: { img: 'h-9 w-9', text: 'text-2xl' },
  lg: { img: 'h-12 w-12', text: 'text-3xl' },
}

/** The Sensei seal and wordmark. */
export default function SenseiBrand({ to = '/', size = 'md', className = '' }: Props) {
  const s = sizes[size]
  return (
    <Link to={to} className={`flex items-center gap-2.5 ${className}`} aria-label="Sensei home">
      <img src={logo} alt="" className={`${s.img} select-none`} draggable={false} />
      <span className={`font-display ${s.text} font-bold tracking-tight text-[var(--color-ink)]`}>
        Sensei
      </span>
    </Link>
  )
}
