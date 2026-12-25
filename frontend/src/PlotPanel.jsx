import createPlotlyComponent from "react-plotly.js/factory";
import Plotly from "plotly.js-dist-min";

const Plot = createPlotlyComponent(Plotly);

export default function PlotPanel({ data, title, theme, height = 320 }) {
  const dark = theme === "dark";
  return (
    <div className="intelligence-plot" role="img" aria-label={title}>
      <Plot
        data={data}
        layout={{
          title: { text: title, x: 0.02, xanchor: "left", font: { size: 15 } },
          autosize: true,
          height,
          margin: { l: 48, r: 24, t: 52, b: 48 },
          paper_bgcolor: "rgba(0,0,0,0)",
          plot_bgcolor: "rgba(0,0,0,0)",
          font: { family: "DM Sans, sans-serif", color: dark ? "#d9deea" : "#3d4654" },
          xaxis: { gridcolor: dark ? "#343949" : "#e8ebf0", automargin: true },
          yaxis: { gridcolor: dark ? "#343949" : "#e8ebf0", automargin: true },
          legend: { orientation: "h", y: -0.2 },
          showlegend: data.some((trace) => trace.name),
          hovermode: "closest",
        }}
        config={{ responsive: true, displaylogo: false, modeBarButtonsToRemove: ["lasso2d", "select2d"] }}
        useResizeHandler
        style={{ width: "100%", height }}
      />
    </div>
  );
}
