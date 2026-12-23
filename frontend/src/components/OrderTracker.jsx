import { useState } from "react";
import { PackageCheck, RefreshCw, XCircle } from "lucide-react";
import { api } from "../api/client";

const STAGES = ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"];

export default function OrderTracker({ orders, onRefresh }) {
  const [busyId, setBusyId] = useState(null);
  const [error, setError] = useState("");

  async function handleCancel(orderId) {
    setError("");
    setBusyId(orderId);
    try {
      await api.cancelOrder(orderId);
      await onRefresh();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusyId(null);
    }
  }

  return (
    <div className="rounded-2xl border border-neutral-800 bg-neutral-900/60 p-4">
      <div className="mb-3 flex items-center justify-between">
        <div className="flex items-center gap-2">
          <PackageCheck className="h-4 w-4 text-emerald-400" />
          <h2 className="text-sm font-semibold text-neutral-100">Orders</h2>
        </div>
        <button
          type="button"
          onClick={onRefresh}
          className="flex items-center gap-1 text-xs text-neutral-400 hover:text-neutral-200"
        >
          <RefreshCw className="h-3.5 w-3.5" />
          Refresh
        </button>
      </div>

      {error && (
        <div className="mb-3 rounded-lg border border-red-500/30 bg-red-500/10 px-3 py-2 text-xs text-red-300">
          {error}
        </div>
      )}

      {!orders || orders.length === 0 ? (
        <p className="py-6 text-center text-xs text-neutral-500">
          No orders placed yet.
        </p>
      ) : (
        <div className="space-y-3">
          {orders.map((order) => {
            const stageIdx = STAGES.indexOf(order.status);
            const isCancelled = order.status === "CANCELLED";
            const canCancel = order.status === "PLACED" || order.status === "ACCEPTED";

            return (
              <div
                key={order.id}
                className="rounded-xl border border-neutral-800/80 bg-neutral-950/70 p-3 text-xs"
              >
                <div className="mb-2 flex items-center justify-between">
                  <span className="font-mono text-[11px] text-neutral-400">
                    #{order.id.slice(0, 8)}
                  </span>
                  <span
                    className={`rounded-full px-2 py-0.5 text-[10px] font-semibold ${
                      isCancelled
                        ? "bg-red-500/15 text-red-300"
                        : order.status === "DELIVERED"
                        ? "bg-emerald-500/15 text-emerald-300"
                        : "bg-sky-500/15 text-sky-300"
                    }`}
                  >
                    {order.status}
                  </span>
                </div>

                {!isCancelled && (
                  <div className="mb-2 grid grid-cols-5 gap-1">
                    {STAGES.map((stage, idx) => (
                      <div
                        key={stage}
                        title={stage}
                        className={`h-1.5 rounded-full ${
                          idx <= stageIdx ? "bg-emerald-400" : "bg-neutral-800"
                        }`}
                      />
                    ))}
                  </div>
                )}

                <div className="space-y-0.5 text-neutral-300">
                  {order.items?.map((item, idx) => (
                    <div key={idx} className="flex justify-between">
                      <span>
                        {item.quantity}× {item.dish_name}
                      </span>
                      <span className="text-neutral-400">
                        ₹{item.unit_price * item.quantity}
                      </span>
                    </div>
                  ))}
                </div>

                <div className="mt-2 flex items-center justify-between border-t border-neutral-800 pt-2">
                  <span className="font-semibold text-neutral-200">
                    ₹{order.total_amount} · ETA {order.eta_minutes}m
                  </span>
                  {canCancel && (
                    <button
                      type="button"
                      onClick={() => handleCancel(order.id)}
                      disabled={busyId === order.id}
                      className="flex items-center gap-1 text-red-400 hover:text-red-300 disabled:opacity-50"
                    >
                      <XCircle className="h-3.5 w-3.5" />
                      Cancel
                    </button>
                  )}
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
