import { fireEvent, render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { BeforeYouInvestModal } from './BeforeYouInvestModal'

describe('BeforeYouInvestModal', () => {
  it('renders the inline strip and opens the modal with intended uses and explicit limitations', () => {
    render(<BeforeYouInvestModal />)

    expect(screen.getByText(/Research aid only/i)).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Before You Invest: How to Use This Tool' }))

    const dialog = screen.getByRole('dialog', { name: 'Before You Invest: How to Use This Tool' })
    expect(dialog).toBeTruthy()
    expect(screen.getByText('What this tool IS good for')).toBeTruthy()
    expect(screen.getByText('What this tool DOES NOT do (Important Limitations)')).toBeTruthy()
    expect(screen.getByText('No buy/sell advice')).toBeTruthy()
    expect(screen.getByText('Annual fundamentals only')).toBeTruthy()
    expect(screen.getByText('No personal risk tolerance or diversification check')).toBeTruthy()

    fireEvent.click(screen.getByRole('button', { name: 'Got it' }))
    expect(screen.queryByRole('dialog')).toBeNull()
  })

  it('supports button variant and closes on Escape', () => {
    render(<BeforeYouInvestModal variant="button" />)

    expect(screen.queryByText(/Research aid only/i)).toBeNull()
    fireEvent.click(screen.getByRole('button', { name: 'Before You Invest: How to Use This Tool' }))
    expect(screen.getByRole('dialog')).toBeTruthy()

    fireEvent.keyDown(document, { key: 'Escape' })
    expect(screen.queryByRole('dialog')).toBeNull()
  })
})
