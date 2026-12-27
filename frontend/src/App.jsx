import { useCallback, useEffect, useState } from "react";
import { LogOut, Sparkles } from "lucide-react";
import { api, getToken, setToken } from "./api/client";
import AuthModal from "./components/AuthModal";
import CartPanel from "./components/CartPanel";
import ChatPanel from "./components/ChatPanel";
import OrderTracker from "./components/OrderTracker";

export default function App() {
  const [user, setUser] = useState(null);
  const [cart, setCart] = useState(null);
  const [orders, setOrders] = useState([]);
  const [checkingAuth, setCheckingAuth] = useState(true);

  const refreshOrders = useCallback(async () => {
    if (!getToken()) return;
    try {
      const ordersData = await api.listOrders();
      setOrders(ordersData);
    } catch {
      // Ignore transient refresh errors
    }
  }, []);

  const refreshCommerce = useCallback(async () => {
    if (!getToken()) return;
    try {
      const [cartData, ordersData] = await Promise.all([api.getCart(), api.listOrders()]);
      setCart(cartData);
      setOrders(ordersData);
    } catch {
      // Ignore transient refresh errors
    }
  }, []);

  const loadSession = useCallback(async () => {
    if (!getToken()) {
      setUser(null);
      setCheckingAuth(false);
      return;
    }
    try {
      const profile = await api.getProfile();
      setUser(profile);
      await refreshCommerce();
    } catch {
      setToken(null);
      setUser(null);
    } finally {
      setCheckingAuth(false);
    }
  }, [refreshCommerce]);

  useEffect(() => {
    loadSession();
  }, [loadSession]);

  const hasActiveOrder = orders.some(
    (o) => o.status !== "DELIVERED" && o.status !== "CANCELLED"
  );

  useEffect(() => {
    if (!user || !hasActiveOrder) return;

    const timer = setInterval(refreshOrders, 15000);
    return () => clearInterval(timer);
  }, [user, hasActiveOrder, refreshOrders]);

  function handleLogout() {
    setToken(null);
    setUser(null);
    setCart(null);
    setOrders([]);
  }

  if (checkingAuth) {
    return (
      <div className="flex h-screen items-center justify-center bg-neutral-950 text-sm text-neutral-400">
        Loading Twiggy Genie…
      </div>
    );
  }

  if (!user) {
    return <AuthModal onAuthenticated={loadSession} />;
  }

  return (
    <div className="flex h-screen flex-col bg-neutral-950 text-neutral-100">
      <header className="flex items-center justify-between border-b border-neutral-800 px-5 py-3">
        <div className="flex items-center gap-2.5">
          <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-emerald-500/15 text-emerald-400">
            <Sparkles className="h-4 w-4" />
          </div>
          <span className="text-sm font-semibold tracking-tight">Twiggy Genie</span>
          <span className="rounded-full bg-neutral-800 px-2.5 py-0.5 text-[11px] text-neutral-300">
            {user.city}
          </span>
          <span className="rounded-full bg-emerald-500/15 px-2.5 py-0.5 text-[11px] font-medium text-emerald-300">
            {user.diet}
          </span>
          {user.allergens?.length > 0 && (
            <span className="rounded-full bg-amber-500/15 px-2.5 py-0.5 text-[11px] text-amber-300">
              No {user.allergens.join(", ")}
            </span>
          )}
        </div>

        <div className="flex items-center gap-3 text-xs text-neutral-400">
          <span>{user.email}</span>
          <button
            type="button"
            onClick={handleLogout}
            className="flex items-center gap-1 rounded-lg border border-neutral-800 px-2.5 py-1.5 text-neutral-300 hover:bg-neutral-900"
          >
            <LogOut className="h-3.5 w-3.5" />
            Sign Out
          </button>
        </div>
      </header>

      <main className="grid flex-1 grid-cols-1 gap-4 overflow-hidden p-4 lg:grid-cols-12">
        <section className="h-full min-h-0 lg:col-span-7">
          <ChatPanel user={user} onCommerceUpdated={refreshCommerce} />
        </section>

        <aside className="flex h-full min-h-0 flex-col gap-4 overflow-y-auto lg:col-span-5">
          <CartPanel
            cart={cart}
            onCartChange={refreshCommerce}
            onOrderPlaced={refreshCommerce}
          />
          <OrderTracker orders={orders} onRefresh={refreshCommerce} />
        </aside>
      </main>
    </div>
  );
}
