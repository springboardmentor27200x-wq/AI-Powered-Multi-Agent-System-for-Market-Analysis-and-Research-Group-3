import { jsPDF } from 'jspdf'
import autoTable from 'jspdf-autotable'
import Plotly from 'plotly.js-dist-min'

function fmtNum(val, suffix = '') {
  if (val === null || val === undefined || val === '') return 'N/A'
  const n = Number(val)
  if (!Number.isNaN(n) && Math.abs(n) >= 1000 && !suffix) {
    return n.toLocaleString('en-IN')
  }
  return `${val}${suffix}`
}

function fmtCrores(val) {
  if (val === null || val === undefined || Number.isNaN(Number(val))) return 'N/A'
  const cr = Number(val) / 1e7
  return `INR ${cr.toLocaleString('en-IN', { maximumFractionDigits: 0 })} Cr`
}

function sanitizePdfText(text) {
  if (!text) return ''
  return String(text)
    .replace(/₹/g, 'INR ')
    .replace(/[\u2018\u2019]/g, "'")
    .replace(/[\u201C\u201D]/g, '"')
    .replace(/[\u2013\u2014]/g, '-')
    .replace(/\u2022/g, '-')
    // Keep clickable link label without dumping 250-char Google redirect URLs into body text
    .replace(/\[([^\]]+)\]\((https?:\/\/[^)]+)\)/g, '$1')
    .replace(/https?:\/\/news\.google\.com\/rss\/articles\/\S+/g, '[Source]')
    .replace(/`([^`]+)`/g, '$1')
}

function stancePalette(rec) {
  const r = String(rec || 'NEUTRAL').toUpperCase()
  if (r === 'BUY') return { bg: [16, 185, 129], fg: [255, 255, 255] }
  if (r === 'SELL') return { bg: [220, 38, 38], fg: [255, 255, 255] }
  if (r === 'HOLD') return { bg: [217, 119, 6], fg: [255, 255, 255] }
  return { bg: [71, 85, 105], fg: [255, 255, 255] }
}

function drawSectionHeader(doc, title, state, checkPage) {
  checkPage(18)
  doc.setFillColor(241, 245, 249)
  doc.roundedRect(14, state.y, 182, 8.5, 1.5, 1.5, 'F')
  doc.setFillColor(26, 86, 219)
  doc.rect(14, state.y, 2.5, 8.5, 'F')
  doc.setFont('helvetica', 'bold')
  doc.setFontSize(10.8)
  doc.setTextColor(15, 23, 42)
  doc.text(sanitizePdfText(title), 19.5, state.y + 5.8)
  state.y += 12.5
}

function renderMarkdownSection(doc, title, markdown, state, checkPage) {
  drawSectionHeader(doc, title, state, checkPage)

  const raw = (markdown || 'Report content unavailable.').split('\n')
  raw.forEach((line) => {
    const trimmed = line.trim()
    if (!trimmed) {
      state.y += 1.8
      return
    }

    if (trimmed.startsWith('###') || trimmed.startsWith('##')) {
      const heading = sanitizePdfText(trimmed.replace(/^#+\s*/, '').replace(/\*\*/g, ''))
      checkPage(10)
      doc.setFont('helvetica', 'bold')
      doc.setFontSize(9.8)
      doc.setTextColor(26, 86, 219)
      doc.text(heading, 14, state.y)
      state.y += 5
      return
    }

    const isBullet = trimmed.startsWith('- ') || trimmed.startsWith('* ')
    const bodyRaw = (isBullet ? trimmed.slice(2) : trimmed).replace(/\*\*/g, '')
    const cleanLine = sanitizePdfText(bodyRaw)
    const xPos = isBullet ? 18.5 : 14
    const maxW = isBullet ? 176.5 : 182
    const wrapped = doc.splitTextToSize(cleanLine, maxW)

    checkPage(wrapped.length * 4.5 + 2)
    doc.setFontSize(9)
    doc.setTextColor(51, 65, 85)
    if (isBullet) {
      doc.setFont('helvetica', 'bold')
      doc.setTextColor(26, 86, 219)
      doc.text('-', 14.5, state.y)
    }

    const colonIdx = cleanLine.indexOf(':')
    if (isBullet && colonIdx > 0 && colonIdx <= 34 && wrapped.length > 0) {
      const label = cleanLine.slice(0, colonIdx + 1)
      const restFirst = wrapped[0].slice(label.length)
      doc.setFont('helvetica', 'bold')
      doc.setTextColor(15, 23, 42)
      doc.text(label, xPos, state.y)
      const labelW = doc.getTextWidth(label)
      doc.setFont('helvetica', 'normal')
      doc.setTextColor(51, 65, 85)
      if (restFirst) {
        doc.text(restFirst, xPos + labelW, state.y)
      }
      if (wrapped.length > 1) {
        doc.text(wrapped.slice(1), xPos, state.y + 4.3)
      }
    } else {
      doc.setFont('helvetica', 'normal')
      doc.setTextColor(51, 65, 85)
      doc.text(wrapped, xPos, state.y)
    }

    state.y += wrapped.length * 4.3 + 1.5
  })
  state.y += 4
}

export async function exportComprehensiveStockPdf(researchData, fallbackSymbol = 'STOCK') {
  const doc = new jsPDF({ orientation: 'portrait', unit: 'mm', format: 'a4' })
  const pageH = doc.internal.pageSize.getHeight()
  const state = { y: 14 }

  const checkPage = (needed = 16) => {
    if (state.y + needed > pageH - 16) {
      doc.addPage()
      state.y = 16
    }
  }

  const resolved = researchData?.resolved || {}
  const ticker = (resolved.symbol || fallbackSymbol).toUpperCase()
  const yfSymbol = resolved.yfinance_symbol || `${ticker}.NS`
  const company = resolved.company_name || ticker
  const period = (researchData?.period || '3mo').toUpperCase()
  const tech = researchData?.technical || {}
  const fund = researchData?.fundamentals || {}
  const risk = researchData?.risk || {}
  const report = researchData?.report || {}
  const agents = researchData?.agents || {}
  const newsList = agents?.news?.articles?.length ? agents.news.articles : (researchData?.news || [])

  // Header Banner
  doc.setFillColor(15, 23, 42)
  doc.rect(0, 0, 210, 34, 'F')
  doc.setFont('helvetica', 'bold')
  doc.setFontSize(16.5)
  doc.setTextColor(255, 255, 255)
  doc.text(sanitizePdfText(`${company} (${yfSymbol})`), 14, 13.5)

  doc.setFont('helvetica', 'normal')
  doc.setFontSize(9.2)
  doc.setTextColor(203, 213, 225)
  doc.text(
    `StockSage Comprehensive Equity Research Report | ${resolved.exchange || 'NSE'} | Analysis Window: ${period}`,
    14,
    20.5
  )
  doc.text(
    `Generated: ${new Date().toLocaleString('en-IN')} | Sector: ${sanitizePdfText(fund?.sector || resolved.sector || 'Equity')}`,
    14,
    26.5
  )

  // Stance Badge Pill
  const stance = String(report.recommendation || 'NEUTRAL').toUpperCase()
  const conf = report.confidence_score != null ? `${Math.round(report.confidence_score * 100)}%` : 'N/A'
  const pill = stancePalette(stance)
  doc.setFillColor(...pill.bg)
  doc.roundedRect(148, 8.5, 48, 16, 2.5, 2.5, 'F')
  doc.setFont('helvetica', 'bold')
  doc.setFontSize(10.5)
  doc.setTextColor(...pill.fg)
  doc.text(`STANCE: ${stance}`, 172, 15, { align: 'center' })
  doc.setFont('helvetica', 'normal')
  doc.setFontSize(8.2)
  doc.text(`Confidence: ${conf}`, 172, 20.5, { align: 'center' })

  state.y = 41

  // Key Statistics Snapshot Table
  autoTable(doc, {
    startY: state.y,
    theme: 'grid',
    headStyles: { fillColor: [26, 86, 219], fontSize: 8.2, halign: 'center' },
    bodyStyles: { fontSize: 8.5, textColor: [15, 23, 42], halign: 'center', fontStyle: 'bold' },
    head: [['Latest Close', `${period} Return`, 'P/E Ratio', 'P/B Ratio', 'ROE', 'RSI (14)', 'Risk Profile', 'Max Drawdown']],
    body: [[
      tech.latest_price != null ? `INR ${fmtNum(tech.latest_price)}` : 'N/A',
      fmtNum(tech.period_return_pct, '%'),
      fmtNum(fund?.valuation?.pe_ratio),
      fmtNum(fund?.valuation?.pb_ratio),
      fmtNum(fund?.profitability?.roe_pct, '%'),
      fmtNum(tech?.indicators?.rsi14),
      risk.risk_level || 'N/A',
      fmtNum(risk?.metrics?.max_drawdown_pct, '%'),
    ]],
    margin: { left: 14, right: 14 },
  })
  state.y = doc.lastAutoTable.finalY + 7

  // Embedded Price & Technical Indicator Chart PNG
  const chartEl = document.getElementById('stocksage-price-chart')
  if (chartEl && chartEl.data) {
    try {
      const imgData = await Plotly.toImage(chartEl, {
        format: 'png',
        width: 1120,
        height: 480,
        scale: 2,
      })
      checkPage(90)
      drawSectionHeader(doc, `Price & Technical Indicator Chart (${yfSymbol}, ${period})`, state, checkPage)
      doc.addImage(imgData, 'PNG', 14, state.y - 2, 182, 78)
      state.y += 81
    } catch {
      // Skip chart image if Plotly canvas is unavailable
    }
  }

  // Report 1 of 5: Consolidated Advisor Report
  renderMarkdownSection(
    doc,
    '1. Consolidated Supervisor & Advisor Report',
    report.report_markdown || report.executive_summary,
    state,
    checkPage
  )

  // Quantitative statistics tables
  drawSectionHeader(doc, 'Quantitative Financial, Technical & Risk Statistics', state, checkPage)
  autoTable(doc, {
    startY: state.y - 2,
    theme: 'striped',
    headStyles: { fillColor: [30, 41, 59], fontSize: 8.3 },
    bodyStyles: { fontSize: 8.1, textColor: [30, 41, 59] },
    columnStyles: { 0: { fontStyle: 'bold' }, 2: { fontStyle: 'bold' } },
    head: [['Fundamental Metric', 'Value', 'Technical & Risk Metric', 'Value']],
    body: [
      ['Market Capitalization', fmtCrores(fund?.valuation?.market_cap), '20-Day SMA / 50-Day SMA', `${fmtNum(tech?.indicators?.sma20)} / ${fmtNum(tech?.indicators?.sma50)}`],
      ['Earnings Per Share (EPS)', fmtNum(fund?.valuation?.eps), '20-Day EMA', fmtNum(tech?.indicators?.ema20)],
      ['Dividend Yield', fmtNum(fund?.valuation?.dividend_yield_pct, '%'), 'MACD / Signal', `${fmtNum(tech?.indicators?.macd)} / ${fmtNum(tech?.indicators?.macd_signal)}`],
      ['Operating Margin', fmtNum(fund?.profitability?.operating_margin_pct, '%'), 'RSI (14)', fmtNum(tech?.indicators?.rsi14)],
      ['Net Profit Margin', fmtNum(fund?.profitability?.net_margin_pct, '%'), 'Annualized Volatility', fmtNum(risk?.metrics?.annualized_volatility_pct, '%')],
      ['Revenue Growth (YoY)', fmtNum(fund?.growth?.revenue_growth_yoy_pct, '%'), '95% Daily Value at Risk', fmtNum(risk?.metrics?.var_95_daily_pct, '%')],
      ['Earnings Growth (YoY)', fmtNum(fund?.growth?.earnings_growth_yoy_pct, '%'), 'Sharpe Ratio Proxy', fmtNum(risk?.metrics?.sharpe_ratio_proxy)],
      ['Debt-to-Equity / Current Ratio', `${fmtNum(fund?.financial_stability?.debt_to_equity)} / ${fmtNum(fund?.financial_stability?.current_ratio)}`, 'Historical Price Trend', sanitizePdfText((tech?.signals?.overall_trend || 'N/A').replace(/_/g, ' ').toUpperCase())],
    ],
    margin: { left: 14, right: 14 },
  })
  state.y = doc.lastAutoTable.finalY + 7

  const histFin = fund?.historical_financials || []
  if (histFin.length > 0) {
    checkPage(35)
    autoTable(doc, {
      startY: state.y,
      theme: 'striped',
      headStyles: { fillColor: [30, 41, 59], fontSize: 8.3 },
      bodyStyles: { fontSize: 8.1 },
      head: [['Annual Period', 'Total Revenue', 'Net Income']],
      body: histFin.map((row) => [row.period, fmtCrores(row.revenue), fmtCrores(row.net_income)]),
      margin: { left: 14, right: 14 },
    })
    state.y = doc.lastAutoTable.finalY + 8
  }

  // Reports 2 to 5: All 4 Individual Specialist Agents
  renderMarkdownSection(
    doc,
    '2. Fundamental Analysis Agent Report',
    agents?.fundamental?.report_markdown || agents?.fundamental?.summary,
    state,
    checkPage
  )
  renderMarkdownSection(
    doc,
    '3. Technical Analysis Agent Report',
    agents?.technical?.report_markdown || agents?.technical?.summary,
    state,
    checkPage
  )
  renderMarkdownSection(
    doc,
    '4. News & Sentiment Agent Report',
    agents?.news?.report_markdown || agents?.news?.summary,
    state,
    checkPage
  )
  renderMarkdownSection(
    doc,
    '5. Risk Analysis Agent Report',
    agents?.risk?.report_markdown || agents?.risk?.summary,
    state,
    checkPage
  )

  // Grounding news table with clickable links
  if (newsList.length > 0) {
    const slicedNews = newsList.slice(0, 12)
    drawSectionHeader(doc, 'Grounding News & Supporting Sources', state, checkPage)
    autoTable(doc, {
      startY: state.y - 2,
      theme: 'grid',
      headStyles: { fillColor: [30, 41, 59], fontSize: 8.2 },
      bodyStyles: { fontSize: 7.9, cellPadding: 2.2, textColor: [30, 41, 59] },
      columnStyles: {
        0: { cellWidth: 94 },
        1: { cellWidth: 38 },
        2: { cellWidth: 24, halign: 'center' },
        3: { cellWidth: 26, halign: 'center', textColor: [26, 86, 219], fontStyle: 'bold' },
      },
      head: [['Headline', 'Publisher & Sentiment', 'Published', 'Reference']],
      body: slicedNews.map((n) => [
        sanitizePdfText(n.title || ''),
        sanitizePdfText(`${n.publisher || 'Source'}${n.sentiment ? ` (${n.sentiment.toUpperCase()})` : ''}`),
        n.published_at ? String(n.published_at).slice(0, 10) : 'Recent',
        n.source_url ? 'Open Article' : 'N/A',
      ]),
      didDrawCell: (hookData) => {
        if (hookData.section === 'body' && hookData.column.index === 3) {
          const item = slicedNews[hookData.row.index]
          if (item?.source_url) {
            doc.link(hookData.cell.x, hookData.cell.y, hookData.cell.width, hookData.cell.height, {
              url: item.source_url,
            })
          }
        }
      },
      margin: { left: 14, right: 14 },
    })
  }

  // Page Footers
  const pageCount = doc.internal.getNumberOfPages()
  for (let i = 1; i <= pageCount; i += 1) {
    doc.setPage(i)
    doc.setDrawColor(226, 232, 240)
    doc.line(14, pageH - 12, 196, pageH - 12)
    doc.setFont('helvetica', 'normal')
    doc.setFontSize(7.8)
    doc.setTextColor(148, 163, 184)
    doc.text('StockSage Equity Research Platform - Informational Advisory Only (Not a Registered Broker)', 14, pageH - 7.5)
    doc.text(`Page ${i} of ${pageCount}`, 196, pageH - 7.5, { align: 'right' })
  }

  doc.save(`StockSage_${ticker}_Research_Report.pdf`)
}
