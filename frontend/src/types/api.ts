export type DietType = "veg" | "jain" | "eggetarian" | "nonveg";

export interface RegisterRequest {
  email: string;
  password: string;
  full_name?: string;
  city?: string;
  delivery_address?: string;
  diet?: DietType;
  allergens?: string[];
  budget?: number;
}

export interface LoginRequest {
  email: string;
  password: string;
}

export interface TokenResponse {
  access_token: string;
  token_type: string;
}

export interface ProfileResponse {
  user_id: number;
  email: string;
  full_name: string;
  diet: DietType;
  allergens: string[];
  city: string;
  delivery_address: string;
  budget: number;
}

export interface ProfileUpdateRequest {
  full_name?: string;
  diet?: DietType;
  allergens?: string[];
  city?: string;
  delivery_address?: string;
  budget?: number;
}

export interface ChatRequest {
  message: string;
  conversation_id?: number | null;
}

export interface AgentAction {
  tool: string;
  status: string;
  reason?: string;
}

export interface ChatResponse {
  conversation_id: number;
  reply: string;
  actions: AgentAction[];
  requires_confirmation: boolean;
  confirmation_type: "normal" | "high_value" | null;
}

export interface EtaSchema {
  distance_km: number;
  prep_minutes: number;
  travel_minutes: number;
  total_eta_minutes: number;
}

export interface RestaurantOut {
  id: string;
  name: string;
  city: string;
  cuisine: string;
  description: string;
  lat: number;
  lng: number;
  rating: number;
  open_hours: string;
  is_open: boolean;
  is_orderable: boolean;
  price_band: number;
  eta?: EtaSchema | null;
}

export interface RestaurantSearchResponse {
  total: number;
  limit: number;
  offset: number;
  items: RestaurantOut[];
}

export interface RestaurantSearchParams {
  city?: string;
  cuisine?: string;
  name?: string;
  min_rating?: number;
  price_band?: number;
  is_open?: boolean;
  max_eta_minutes?: number;
  delivery_lat?: number;
  delivery_lng?: number;
  limit?: number;
  offset?: number;
}

export interface DishOut {
  id: string;
  restaurant_id: string;
  name: string;
  veg_type: "veg" | "egg" | "nonveg";
  jain_friendly: boolean;
  spice_level: number;
  allergens: string[];
  price: number;
  prep_minutes: number;
  rating: number;
}

export interface MenuResponse {
  restaurant_id: string;
  restaurant_name: string;
  is_open: boolean;
  is_orderable: boolean;
  dishes: DishOut[];
}

export interface CartItemOut {
  id: number;
  dish_id: string;
  dish_name: string;
  quantity: number;
  unit_price: number;
  line_total: number;
}

export interface CartResponse {
  cart_id: number;
  restaurant_id: string | null;
  restaurant_name: string | null;
  items: CartItemOut[];
  subtotal: number;
  delivery_fee: number;
  total: number;
}

export type OrderStatus =
  | "PLACED"
  | "ACCEPTED"
  | "PREPARING"
  | "OUT_FOR_DELIVERY"
  | "DELIVERED"
  | "CANCELLED";

export interface OrderSummary {
  order_id: number;
  restaurant_id: string;
  status: OrderStatus;
  total_amount: number;
  eta_minutes: number;
  created_at: string;
  item_count: number;
}

export interface OrderListResponse {
  total: number;
  limit: number;
  offset: number;
  items: OrderSummary[];
}

export interface OrderStatusHistoryItem {
  status: OrderStatus;
  note: string;
  timestamp: string;
}

export interface OrderTrackResponse {
  order_id: number;
  status: OrderStatus;
  eta_minutes: number;
  history: OrderStatusHistoryItem[];
}

export interface CancelOrderResponse {
  order_id: number;
  status: OrderStatus;
  cancelled_at: string;
}
