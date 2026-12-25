export function BrandMark({ className = 'size-[22px]' }: { className?: string }) {
  return (
    <svg viewBox="0 0 24 24" aria-hidden="true" className={`${className} text-accent`}>
      <rect width="24" height="24" rx="5" fill="currentColor" />
      <path
        d="M5.5 16.5 10 11.3l3.2 2.9 5.3-6.4"
        fill="none"
        stroke="#ffffff"
        strokeWidth="1.9"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  )
}
import { Link } from 'react-router-dom'


export function BrandLink({ className = '' }: { className?: string }) {
  return (
    <Link to="/research" className={`inline-flex min-w-0 items-center gap-2.5 rounded-sm ${className}`}>
      <BrandMark className="size-6 shrink-0" />
      <span className="font-serif text-base font-semibold leading-tight tracking-tight sm:text-lg">
        Stock Research Analyst
      </span>
    </Link>
  )
}
