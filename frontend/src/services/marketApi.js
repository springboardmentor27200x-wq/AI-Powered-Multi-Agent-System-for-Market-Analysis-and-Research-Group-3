
export const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL || (import.meta.env.DEV ? "http://127.0.0.1:8000" : "");

export async function searchStocks(query) {
  const params = new URLSearchParams({
    q: query,
    limit: "10",
  });

  const response = await fetch(
    `${API_BASE_URL}/api/market/search?${params.toString()}`
  );

  if (!response.ok) {
    throw new Error("Unable to search stocks.");
  }

  return response.json();
}

export async function getHistoricalData({
  symbol,
  start,
  end,
  interval,
}) {
  const params = new URLSearchParams({
    symbol,
    start,
    end,
    interval,
  });

  const response = await fetch(
    `${API_BASE_URL}/api/market/history?${params.toString()}`
  );

  if (!response.ok) {
    const errorData = await response.json().catch(() => ({}));

    throw new Error(
      typeof errorData.detail === "string" ? errorData.detail : "Unable to retrieve historical stock data."
    );
  }

  return response.json();
}
