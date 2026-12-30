import createPlotlyComponent from 'react-plotly.js/factory';
import Plotly from 'plotly.js/lib/core';
import bar from 'plotly.js/lib/bar';
import pie from 'plotly.js/lib/pie';
import scatter from 'plotly.js/lib/scatter';

Plotly.register([bar, pie, scatter]);
const Plot = createPlotlyComponent(Plotly);

function AnalysisCharts({ analysis, theme }) {
  const royal = theme === 'royal';
  const dark = theme === 'dark';
  const text = royal ? '#F1F5FF' : dark ? '#d1ddd5' : '#53636a';
  const grid = royal ? 'rgba(148,163,184,.22)' : dark ? '#34443a' : '#e8eeea';
  const surface = royal ? '#172440' : dark ? '#1b241e' : '#fff';
  const ratios = analysis.fundamental.data.ratios || {};
  const valuation = [
    ['P/E', ratios.pe],
    ['P/B', ratios.pb],
  ].filter(([, value]) => Number.isFinite(value));
  const roe = Number.isFinite(ratios.roe) ? ratios.roe : null;

  const technical = analysis.technical.data;
  const rsi = technical.latest.rsi_14;
  const macd = technical.series.macd || [];
  const macdSignal = technical.series.macd_signal || [];
  const macdHistogram = technical.series.macd_histogram || [];
  const sentimentScores = (analysis.news.data.articles || [])
    .map((article) => article.sentiment)
    .filter((value) => Number.isFinite(value));
  const sentimentCounts = [
    sentimentScores.filter((value) => value > 0.1).length,
    sentimentScores.filter((value) => value >= -0.1 && value <= 0.1).length,
    sentimentScores.filter((value) => value < -0.1).length,
  ];
  const hasSentiment = sentimentScores.length > 0;

  const risk = analysis.risk.data;
  const riskMeasures = [
    ['Annualized volatility', risk.annualized_volatility],
    ['Daily VaR (95%)', risk.historical_var_95_daily],
    ['Maximum drawdown', risk.max_drawdown == null ? null : Math.abs(risk.max_drawdown)],
  ].filter(([, value]) => Number.isFinite(value));

  const baseLayout = {
    autosize: true,
    margin: { t: 8, r: 12, b: 38, l: 48 },
    paper_bgcolor: 'rgba(0,0,0,0)',
    plot_bgcolor: 'rgba(0,0,0,0)',
    font: { color: text, family: 'Trebuchet MS, sans-serif', size: 11 },
    xaxis: { gridcolor: grid, zerolinecolor: grid, automargin: true },
    yaxis: { gridcolor: grid, zerolinecolor: grid, automargin: true },
    showlegend: false,
  };
  const plotConfig = { displayModeBar: false, responsive: true };

  return (
    <div className="agent-visualizations" aria-label="Agent analysis visualizations">
      <section className="visual-card">
        <div className="visual-card-heading">
          <h4>Fundamental valuation</h4>
          <span>Multiples</span>
        </div>
        {valuation.length ? (
          <>
            <Plot
              data={[{
                type: 'bar',
                x: valuation.map(([name]) => name),
                y: valuation.map(([, value]) => value),
                marker: { color: royal ? ['#22D3EE', '#8B5CF6'] : ['#258b5a', '#62b885'] },
                hovertemplate: '%{x}: %{y:.2f}×<extra></extra>',
              }]}
              layout={{ ...baseLayout, yaxis: { ...baseLayout.yaxis, title: 'Multiple (×)', rangemode: 'tozero' } }}
              config={plotConfig}
              style={{ width: '100%', height: '190px' }}
              useResizeHandler
            />
            <p className="visual-caption">ROE: {roe == null ? 'Unavailable' : `${(roe * 100).toFixed(2)}%`}</p>
          </>
        ) : <p className="visual-empty">Valuation ratios are unavailable from the fundamentals provider.</p>}
      </section>

      <section className="visual-card">
        <div className="visual-card-heading">
          <h4>Technical signals</h4>
          <span>RSI 14 · MACD</span>
        </div>
        <div className="technical-viz-grid">
          <div className="rsi-visual">
            {Number.isFinite(rsi) ? (
              <>
                <Plot
                  data={[{
                    type: 'pie',
                    values: [Math.max(0, Math.min(rsi, 100)), 100 - Math.max(0, Math.min(rsi, 100))],
                    labels: ['RSI', 'Remaining range'],
                    hole: 0.76,
                    sort: false,
                    direction: 'clockwise',
                    marker: { colors: [royal ? (rsi >= 70 ? '#FF7A85' : rsi <= 30 ? '#67B7FF' : '#38D996') : (rsi >= 70 ? '#d65d52' : rsi <= 30 ? '#4c83d1' : '#258b5a')], line: { width: 0 } },
                    hovertemplate: '%{label}: %{value:.1f}<extra></extra>',
                  }]}
                  layout={{
                    ...baseLayout,
                    margin: { t: 2, r: 2, b: 2, l: 2 },
                    annotations: [{ text: `${rsi.toFixed(1)}<br><span style="font-size:10px">RSI</span>`, showarrow: false, font: { color: text, size: 17 } }],
                  }}
                  config={plotConfig}
                  style={{ width: '100%', height: '135px' }}
                  useResizeHandler
                />
                <p className="visual-caption">{rsi >= 70 ? 'Upper range' : rsi <= 30 ? 'Lower range' : 'Middle range'}</p>
              </>
            ) : <p className="visual-empty">RSI needs 15 daily closes.</p>}
          </div>
          <div className="macd-visual">
            {macd.length ? (
              <Plot
                data={[
                  { type: 'bar', x: macdHistogram.map((point) => point.date), y: macdHistogram.map((point) => point.value), name: 'Histogram', marker: { color: '#9bb9a5' }, hovertemplate: '%{x}<br>Histogram %{y:.2f}<extra></extra>' },
                  { type: 'scatter', mode: 'lines', x: macd.map((point) => point.date), y: macd.map((point) => point.value), name: 'MACD', line: { color: '#258b5a', width: 2 }, hovertemplate: '%{x}<br>MACD %{y:.2f}<extra></extra>' },
                  { type: 'scatter', mode: 'lines', x: macdSignal.map((point) => point.date), y: macdSignal.map((point) => point.value), name: 'Signal', line: { color: '#d28a32', width: 1.5 }, hovertemplate: '%{x}<br>Signal %{y:.2f}<extra></extra>' },
                ]}
                layout={{ ...baseLayout, margin: { t: 8, r: 8, b: 32, l: 42 }, showlegend: false, xaxis: { ...baseLayout.xaxis, tickfont: { size: 9 } } }}
                config={plotConfig}
                style={{ width: '100%', height: '175px' }}
                useResizeHandler
              />
            ) : <p className="visual-empty">MACD needs at least 34 daily closes.</p>}
          </div>
        </div>
      </section>

      <section className="visual-card">
        <div className="visual-card-heading">
          <h4>News sentiment</h4>
          <span>{sentimentScores.length} scored articles</span>
        </div>
        {hasSentiment ? (
          <>
            <Plot
              data={[{
                type: 'pie',
                values: sentimentCounts,
                labels: ['Positive', 'Neutral', 'Negative'],
                hole: 0.58,
                sort: false,
                marker: { colors: royal ? ['#38D996', '#6E809F', '#FF7A85'] : ['#258b5a', dark ? '#58665d' : '#c8d1cb', '#d65d52'], line: { color: surface, width: 2 } },
                textinfo: 'label+percent',
                hovertemplate: '%{label}: %{value} article(s)<extra></extra>',
              }]}
              layout={{ ...baseLayout, margin: { t: 0, r: 4, b: 0, l: 4 }, showlegend: false }}
              config={plotConfig}
              style={{ width: '100%', height: '205px' }}
              useResizeHandler
            />
            <p className="visual-caption">Sentiment bands: positive &gt; 0.1, neutral −0.1 to 0.1, negative &lt; −0.1.</p>
          </>
        ) : <p className="visual-empty">The provider returned no article sentiment scores for this period.</p>}
      </section>

      <section className="visual-card">
        <div className="visual-card-heading">
          <h4>Risk profile</h4>
          <span>{risk.observations} daily returns</span>
        </div>
        {riskMeasures.length ? (
          <Plot
            data={[{
              type: 'bar',
              orientation: 'h',
              y: riskMeasures.map(([name]) => name),
              x: riskMeasures.map(([, value]) => value * 100),
              marker: { color: royal ? ['#F2C94C', '#FF7A85', '#A78BFA'] : ['#d28a32', '#d65d52', '#7358a5'] },
              text: riskMeasures.map(([, value]) => `${(value * 100).toFixed(2)}%`),
              textposition: 'outside',
              cliponaxis: false,
              hovertemplate: '%{y}: %{x:.2f}%<extra></extra>',
            }]}
            layout={{ ...baseLayout, margin: { t: 6, r: 35, b: 30, l: 125 }, xaxis: { ...baseLayout.xaxis, title: 'Risk measure (%)', rangemode: 'tozero' }, yaxis: { ...baseLayout.yaxis, autorange: 'reversed' } }}
            config={plotConfig}
            style={{ width: '100%', height: '220px' }}
            useResizeHandler
          />
        ) : <p className="visual-empty">Risk measures need more valid price observations.</p>}
        <p className="visual-caption">Maximum drawdown is shown as a positive loss magnitude.</p>
      </section>
    </div>
  );
}

export default AnalysisCharts;
