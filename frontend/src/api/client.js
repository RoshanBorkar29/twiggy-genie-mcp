const API_BASE = import.meta.env.VITE_API_URL || "";
const TOKEN_KEY = "twiggy_token";

export function getToken() {
  return localStorage.getItem(TOKEN_KEY);
}

export function setToken(token) {
  if (token) {
    localStorage.setItem(TOKEN_KEY, token);
  } else {
    localStorage.removeItem(TOKEN_KEY);
  }
}

async function apiRequest(path, options = {}) {
  const token = getToken();
  const headers = {
    "Content-Type": "application/json",
    ...(token ? { Authorization: `Bearer ${token}` } : {}),
    ...options.headers,
  };

  const res = await fetch(`${API_BASE}${path}`, { ...options, headers });
  const data = await res.json().catch(() => ({}));

  if (!res.ok) {
    const detail = data?.detail;
    const msg =
      typeof detail === "string"
        ? detail
        : detail?.message || `Request failed (${res.status})`;
    throw new Error(msg);
  }
  return data;
}

export const api = {
  register: (payload) =>
    apiRequest("/api/auth/register", { method: "POST", body: JSON.stringify(payload) }),
  login: (payload) =>
    apiRequest("/api/auth/login", { method: "POST", body: JSON.stringify(payload) }),
  getProfile: () => apiRequest("/api/profile"),
  updateProfile: (payload) =>
    apiRequest("/api/profile", { method: "PUT", body: JSON.stringify(payload) }),

  getCart: () => apiRequest("/api/commerce/cart"),
  clearCart: () => apiRequest("/api/commerce/cart", { method: "DELETE" }),
  previewOrder: () => apiRequest("/api/commerce/orders/preview", { method: "POST" }),
  placeOrder: (confirmation_id, high_value_confirmed = false) =>
    apiRequest("/api/commerce/orders", {
      method: "POST",
      body: JSON.stringify({ confirmation_id, high_value_confirmed }),
    }),
  listOrders: () => apiRequest("/api/commerce/orders"),
  cancelOrder: (orderId) =>
    apiRequest(`/api/commerce/orders/${orderId}/cancel`, { method: "POST" }),
};

export async function streamChat(messages, onEvent) {
  const token = getToken();
  const res = await fetch(`${API_BASE}/api/chat/stream`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    body: JSON.stringify({ messages }),
  });

  if (!res.ok || !res.body) {
    throw new Error(`Chat stream failed (${res.status})`);
  }

  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  while (true) {
    const { value, done } = await reader.read();
    if (done) break;

    buffer += decoder.decode(value, { stream: true });
    const frames = buffer.split(/\r?\n\r?\n/);
    buffer = frames.pop() || "";

    for (const frame of frames) {
      let eventName = "message";
      const dataLines = [];

      for (const line of frame.split(/\r?\n/)) {
        if (line.startsWith("event:")) {
          eventName = line.slice(6).trim();
        } else if (line.startsWith("data:")) {
          dataLines.push(line.slice(5).trim());
        }
      }

      if (dataLines.length > 0) {
        try {
          onEvent(eventName, JSON.parse(dataLines.join("\n")));
        } catch {
          onEvent(eventName, { content: dataLines.join("\n") });
        }
      }
    }
  }
}
