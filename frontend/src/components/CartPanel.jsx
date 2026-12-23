import { useState } from "react";
import { ShieldAlert, ShoppingBag, Trash2 } from "lucide-react";
import { api } from "../api/client";

export default function CartPanel({ cart, onCartChange, onOrderPlaced }) {
  const [preview, setPreview] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  async function handleClear() {
    setError("");
    setLoading(true);
    try {
      await api.clearCart();
      setPreview(null);
      await onCartChange();
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  async function handlePreview() {
    setError("");
    setLoading(true);
    try {
      const data = await api.previewOrder();
      setPreview(data);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  async function handlePlaceOrder(highValueConfirmed = false) {
    if (!preview) return;
    setError("");
    setLoading(true);
    try {
      await api.placeOrder(preview.confirmation_id, highValueConfirmed);
      setPreview(null);
      await onCartChange();
      await onOrderPlaced();
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  const items = cart?.items || [];

  return (
    <div className="rounded-2xl border border-neutral-800 bg-neutral-900/60 p-4">
      <div className="mb-3 flex items-center justify-between">
        <div className="flex items-center gap-2">
          <ShoppingBag className="h-4 w-4 text-emerald-400" />
          <h2 className="text-sm font-semibold text-neutral-100">Active Cart</h2>
        </div>
        {items.length > 0 && (
          <button
            type="button"
            onClick={handleClear}
            disabled={loading}
            className="flex items-center gap-1 text-xs text-neutral-400 hover:text-red-400"
          >
            <Trash2 className="h-3.5 w-3.5" />
            Clear
          </button>
        )}
      </div>

      {error && (
        <div className="mb-3 rounded-lg border border-red-500/30 bg-red-500/10 px-3 py-2 text-xs text-red-300">
          {error}
        </div>
      )}

      {items.length === 0 ? (
        <p className="py-6 text-center text-xs text-neutral-500">
          Your cart is empty. Ask Genie to add dishes!
        </p>
      ) : (
        <>
          {cart.restaurant_name && (
            <p className="mb-2 text-xs font-medium text-emerald-400">
              {cart.restaurant_name}
            </p>
          )}

          <div className="space-y-2">
            {items.map((item) => (
              <div
                key={item.id}
                className="flex items-center justify-between rounded-xl border border-neutral-800/80 bg-neutral-950/70 px-3 py-2 text-xs"
              >
                <div>
                  <p className="font-medium text-neutral-100">{item.dish_name}</p>
                  <p className="text-neutral-500">
                    ₹{item.price} × {item.quantity}
                  </p>
                </div>
                <span className="font-semibold text-neutral-200">₹{item.line_total}</span>
              </div>
            ))}
          </div>

          <div className="mt-3 flex items-center justify-between border-t border-neutral-800 pt-3 text-sm font-semibold">
            <span className="text-neutral-300">Total ({cart.item_count} items)</span>
            <span className="text-emerald-400">₹{cart.total_amount}</span>
          </div>

          {!preview ? (
            <button
              type="button"
              onClick={handlePreview}
              disabled={loading}
              className="mt-3 w-full rounded-xl bg-neutral-800 py-2 text-xs font-semibold text-neutral-100 transition hover:bg-neutral-700 disabled:opacity-50"
            >
              {loading ? "Generating preview…" : "Preview Order"}
            </button>
          ) : (
            <div className="mt-3 space-y-2 rounded-xl border border-emerald-500/30 bg-emerald-500/5 p-3 text-xs">
              <div className="flex items-center justify-between text-neutral-300">
                <span>Confirmation ID</span>
                <code className="font-mono text-[11px] text-emerald-300">
                  {preview.confirmation_id.slice(0, 8)}…
                </code>
              </div>

              {preview.requires_high_value_confirm && (
                <div className="flex items-start gap-2 rounded-lg border border-amber-500/30 bg-amber-500/10 p-2 text-amber-300">
                  <ShieldAlert className="mt-0.5 h-3.5 w-3.5 shrink-0" />
                  <span>
                    Order exceeds ₹2,000. Explicit confirmation is required before placing.
                  </span>
                </div>
              )}

              <div className="flex gap-2">
                <button
                  type="button"
                  onClick={() => handlePlaceOrder(preview.requires_high_value_confirm)}
                  disabled={loading}
                  className="flex-1 rounded-lg bg-emerald-500 py-2 font-semibold text-neutral-950 transition hover:bg-emerald-400 disabled:opacity-50"
                >
                  {preview.requires_high_value_confirm
                    ? "Confirm High-Value & Place Order"
                    : "Place Order"}
                </button>
                <button
                  type="button"
                  onClick={() => setPreview(null)}
                  className="rounded-lg border border-neutral-700 px-3 py-2 text-neutral-300 hover:bg-neutral-800"
                >
                  Cancel
                </button>
              </div>
            </div>
          )}
        </>
      )}
    </div>
  );
}
