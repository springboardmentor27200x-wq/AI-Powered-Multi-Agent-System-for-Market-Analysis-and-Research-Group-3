declare module 'plotly.js-finance-dist-min' {
  export interface PlotlyModule {
    react: (
      element: HTMLElement,
      data: unknown[],
      layout?: Record<string, unknown>,
      config?: Record<string, unknown>,
    ) => Promise<unknown>
    purge: (element: HTMLElement) => void
  }

  const Plotly: PlotlyModule
  export default Plotly
}
