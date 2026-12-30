import Plotly from "plotly.js-dist-min";
import createPlotlyComponent from "react-plotly.js/factory";

// Some bundlers wrap CommonJS default exports; handle both shapes.
const factory = createPlotlyComponent.default ?? createPlotlyComponent;
export default factory(Plotly);
