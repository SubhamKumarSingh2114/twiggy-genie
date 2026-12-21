import { getAuthToken } from "@/lib/auth";
import type {
  CancelOrderResponse,
  CartResponse,
  ChatRequest,
  ChatResponse,
  LoginRequest,
  MenuResponse,
  OrderListResponse,
  OrderTrackResponse,
  ProfileResponse,
  ProfileUpdateRequest,
  RegisterRequest,
  RestaurantSearchParams,
  RestaurantSearchResponse,
  TokenResponse,
} from "@/types/api";

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

export class ApiError extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(message);
    this.status = status;
  }
}

async function request<T>(path: string, options: RequestInit = {}, auth = false): Promise<T> {
  const headers = new Headers(options.headers);
  if (!headers.has("Content-Type") && options.body) {
    headers.set("Content-Type", "application/json");
  }
  if (auth) {
    const token = getAuthToken();
    if (!token) {
      throw new ApiError("Not authenticated", 401);
    }
    headers.set("Authorization", `Bearer ${token}`);
  }

  const res = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers,
  });

  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    try {
      const data = await res.json();
      if (data?.detail) detail = typeof data.detail === "string" ? data.detail : JSON.stringify(data.detail);
    } catch {
      // ignore non-JSON error body
    }
    throw new ApiError(detail, res.status);
  }

  return res.json() as Promise<T>;
}

export function registerUser(payload: RegisterRequest): Promise<TokenResponse> {
  return request<TokenResponse>("/api/auth/register", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function loginUser(payload: LoginRequest): Promise<TokenResponse> {
  return request<TokenResponse>("/api/auth/login", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function getProfile(): Promise<ProfileResponse> {
  return request<ProfileResponse>("/api/auth/profile", { method: "GET" }, true);
}

export function updateProfile(payload: ProfileUpdateRequest): Promise<ProfileResponse> {
  return request<ProfileResponse>(
    "/api/auth/profile",
    {
      method: "PUT",
      body: JSON.stringify(payload),
    },
    true
  );
}

export function sendChatMessage(payload: ChatRequest): Promise<ChatResponse> {
  return request<ChatResponse>(
    "/api/agent/chat",
    {
      method: "POST",
      body: JSON.stringify(payload),
    },
    true
  );
}

export function searchRestaurants(params: RestaurantSearchParams = {}): Promise<RestaurantSearchResponse> {
  const qs = new URLSearchParams();
  Object.entries(params).forEach(([k, v]) => {
    if (v !== undefined && v !== null && v !== "") {
      qs.set(k, String(v));
    }
  });
  const query = qs.toString();
  return request<RestaurantSearchResponse>(`/api/restaurants${query ? `?${query}` : ""}`, { method: "GET" }, true);
}

export function getRestaurantMenu(restaurantId: string): Promise<MenuResponse> {
  return request<MenuResponse>(`/api/restaurants/${encodeURIComponent(restaurantId)}/menu`, { method: "GET" }, true);
}

export function getCart(): Promise<CartResponse> {
  return request<CartResponse>("/api/cart", { method: "GET" }, true);
}

export function addCartItem(dish_id: string, quantity = 1): Promise<CartResponse> {
  return request<CartResponse>(
    "/api/cart/items",
    {
      method: "POST",
      body: JSON.stringify({ dish_id, quantity }),
    },
    true
  );
}

export function updateCartItem(itemId: number, quantity: number): Promise<CartResponse> {
  return request<CartResponse>(
    `/api/cart/items/${itemId}`,
    {
      method: "PATCH",
      body: JSON.stringify({ quantity }),
    },
    true
  );
}

export function removeCartItem(itemId: number): Promise<CartResponse> {
  return request<CartResponse>(`/api/cart/items/${itemId}`, { method: "DELETE" }, true);
}

export function clearCart(): Promise<CartResponse> {
  return request<CartResponse>("/api/cart", { method: "DELETE" }, true);
}

export function listOrders(limit = 20, offset = 0): Promise<OrderListResponse> {
  return request<OrderListResponse>(`/api/orders?limit=${limit}&offset=${offset}`, { method: "GET" }, true);
}

export function trackOrder(orderId: number): Promise<OrderTrackResponse> {
  return request<OrderTrackResponse>(`/api/orders/${orderId}/track`, { method: "GET" }, true);
}

export function cancelOrder(orderId: number, reason = ""): Promise<CancelOrderResponse> {
  return request<CancelOrderResponse>(
    `/api/orders/${orderId}/cancel`,
    {
      method: "POST",
      body: JSON.stringify({ reason }),
    },
    true
  );
}

export function getConversationHistory(
  conversationId: number
): Promise<{ conversation_id: number; messages: { role: "user" | "assistant"; content: string }[] }> {
  return request(`/api/agent/conversations/${conversationId}`, { method: "GET" }, true);
}
