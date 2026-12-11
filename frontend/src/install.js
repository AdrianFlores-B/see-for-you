// "Install the app": lets the user add VeoPorTi to the home screen, where it
// opens full screen like a native app (this is called a Progressive Web App).
import { useEffect, useState } from "react";

// The service worker (public/sw.js) is required for installing. It is only
// registered on the published site: while developing it would hide our edits.
export function registerServiceWorker() {
  if ("serviceWorker" in navigator && import.meta.env.PROD) {
    window.addEventListener("load", () => navigator.serviceWorker.register("/sw.js"));
  }
}

// Chrome and Edge fire "beforeinstallprompt" when the app can be installed.
// We keep that event and show our own button; calling prompt() opens the
// browser's install dialog. (On iPhone there is no such event: the user
// installs from Share > Add to Home Screen.)
export function useInstall() {
  const [offer, setOffer] = useState(null);

  useEffect(() => {
    const keep = (event) => {
      event.preventDefault();
      setOffer(event);
    };
    const done = () => setOffer(null);
    window.addEventListener("beforeinstallprompt", keep);
    window.addEventListener("appinstalled", done);
    return () => {
      window.removeEventListener("beforeinstallprompt", keep);
      window.removeEventListener("appinstalled", done);
    };
  }, []);

  async function install() {
    if (!offer) return;
    offer.prompt();
    await offer.userChoice;
    setOffer(null);
  }

  return { canInstall: offer !== null, install };
}
