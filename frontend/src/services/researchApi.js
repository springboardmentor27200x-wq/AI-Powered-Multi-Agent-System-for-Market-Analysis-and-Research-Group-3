
import { API_BASE_URL } from "./marketApi";

/**
 * Run complete multi-agent stock research.
 */
export async function analyzeStock({
  symbol,
  start,
  end,
  interval = "1d",
}) {
  try {
    const response = await fetch(
      `${API_BASE_URL}/api/research/analyze`,
      {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
        },
        body: JSON.stringify({
          symbol,
          start: start || null,
          end: end || null,
          interval,
        }),
      }
    );

    const data = await response.json();

    if (!response.ok) {
      const message =
        typeof data.detail === "string"
          ? data.detail
          : JSON.stringify(data.detail || data);

      throw new Error(message);
    }

    return data;
  } catch (error) {
    console.error("Stock research API error:", error);
    throw error;
  }
}

/**
 * Generate and download the complete stock research PDF.
 */
export async function downloadResearchPdf(researchData) {
  try {
    const response = await fetch(
      `${API_BASE_URL}/api/research/pdf`,
      {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
        },
        body: JSON.stringify(researchData),
      }
    );

    if (!response.ok) {
      let message = "Unable to generate PDF report.";

      try {
        const errorData = await response.json();
        message =
          typeof errorData.detail === "string"
            ? errorData.detail
            : JSON.stringify(errorData.detail || errorData);
      } catch {
        // Keep the default error message if the response isn't JSON.
      }

      throw new Error(message);
    }

    const pdfBlob = await response.blob();

    const downloadUrl = window.URL.createObjectURL(pdfBlob);
    const link = document.createElement("a");

    const symbol = String(researchData.symbol || "STOCK")
      .toUpperCase()
      .replace(/[^A-Z0-9_-]/g, "");

    link.href = downloadUrl;
    link.download = `${symbol || "STOCK"}_Research_Report.pdf`;

    document.body.appendChild(link);
    link.click();
    link.remove();

    window.URL.revokeObjectURL(downloadUrl);

  } catch (error) {
    console.error("PDF download error:", error);
    throw error;
  }
}
