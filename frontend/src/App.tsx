import { useCallback, useEffect, useState } from "react";
import { api } from "./api";
import { BottomNav, Notice, Spinner, ToastProvider } from "./components/ui";
import { Home } from "./pages/Home";
import { Journal } from "./pages/Journal";
import { MealPage } from "./pages/MealPage";
import { Profile } from "./pages/Profile";
import { Scan } from "./pages/Scan";
import type { Health } from "./types";

function currentRoute(): string {
  return window.location.hash.replace(/^#/, "") || "/";
}

/** Minimal hash router: #/, #/scan, #/journal/2026-11-27, #/meal/<id>, #/profile */
function useRoute(): [string, (to: string) => void] {
  const [route, setRoute] = useState(currentRoute);
  useEffect(() => {
    const onChange = () => {
      setRoute(currentRoute());
      window.scrollTo(0, 0);
    };
    window.addEventListener("hashchange", onChange);
    return () => window.removeEventListener("hashchange", onChange);
  }, []);
  const navigate = useCallback((to: string) => {
    window.location.hash = to;
  }, []);
  return [route, navigate];
}

type ServerState = "checking" | "waking" | "ready" | "down";

export function App() {
  const [route, navigate] = useRoute();
  const [server, setServer] = useState<ServerState>("checking");
  const [health, setHealth] = useState<Health | null>(null);

  const checkServer = useCallback(() => {
    setServer("checking");
    // A free-tier server sleeps when idle: say so if the first answer is slow.
    const timer = window.setTimeout(() => setServer((s) => (s === "checking" ? "waking" : s)), 2500);
    api
      .health()
      .then((h) => {
        setHealth(h);
        setServer("ready");
      })
      .catch(() => setServer("down"))
      .finally(() => window.clearTimeout(timer));
  }, []);

  useEffect(checkServer, [checkServer]);

  const [path, param] = route.split("/").filter(Boolean);
  let page;
  if (path === "scan") page = <Scan navigate={navigate} />;
  else if (path === "journal") page = <Journal key={param ?? "today"} day={param} navigate={navigate} />;
  else if (path === "meal" && param) page = <MealPage key={param} id={param} navigate={navigate} />;
  else if (path === "profile") page = <Profile health={health} />;
  else page = <Home key={route} />;

  return (
    <ToastProvider>
      <div className="app">
        {server === "waking" && (
          <div className="server-banner">
            <Notice>Démarrage du serveur (hébergement gratuit en veille) : cela peut prendre jusqu'à une minute…</Notice>
          </div>
        )}
        {server === "down" && (
          <div className="server-banner">
            <Notice kind="error">
              Serveur injoignable pour le moment.{" "}
              <button className="link" onClick={checkServer}>
                Réessayer
              </button>
            </Notice>
          </div>
        )}
        {health && !health.ai_configured && (
          <div className="server-banner">
            <Notice kind="warning">L'analyse par IA n'est pas configurée sur ce serveur. Le journal reste utilisable.</Notice>
          </div>
        )}
        {/* Pages load their data only once the server answers (it may be waking up). */}
        <main>{server === "ready" ? page : server === "down" ? null : <Spinner label="Connexion au serveur…" />}</main>
        <BottomNav route={route} />
      </div>
    </ToastProvider>
  );
}
