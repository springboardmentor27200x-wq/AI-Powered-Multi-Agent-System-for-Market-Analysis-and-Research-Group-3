import { renderHook, waitFor } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { useDebouncedValue } from './useDebouncedValue'

describe('useDebouncedValue', () => {
  it('keeps the previous value until the delay elapses', async () => {
    const { result, rerender } = renderHook(
      ({ value }) => useDebouncedValue(value, 20),
      { initialProps: { value: 'a' } },
    )

    rerender({ value: 'b' })
    expect(result.current).toBe('a')
    await waitFor(() => expect(result.current).toBe('b'))
  })
})
