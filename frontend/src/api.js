const API_BASE_URL = (import.meta.env.VITE_API_URL || "").trim().replace(/\/+$/, "");

export async function apiRequest(path, options = {}) {
  let response;
  try {
    response = await fetch(`${API_BASE_URL}${path}`, {
      ...options,
      credentials: "include",
      headers: {
        "Content-Type": "application/json",
        ...options.headers,
      },
    });
  } catch {
    throw new Error(
      "Cannot reach the API server. Check the backend URL and try again.",
    );
  }

  const body = await response.text();
  let data = null;
  if (body.trim()) {
    try {
      data = JSON.parse(body);
    } catch {
      throw new Error(
        `The API returned a non-JSON response (HTTP ${response.status}). Check the backend logs for the error.`,
      );
    }
  }

  if (!response.ok) {
    const message = data && typeof data.detail === "string"
      ? data.detail
      : `The API returned HTTP ${response.status} without a JSON error. Check the backend logs.`;
    const error = new Error(message);
    error.status = response.status;
    throw error;
  }

  if (data === null) {
    throw new Error(
      `The API returned an empty response (HTTP ${response.status}). Check the backend logs.`,
    );
  }

  return data;
}
