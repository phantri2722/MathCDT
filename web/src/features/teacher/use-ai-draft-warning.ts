import { useEffect } from "react";

type HistoryNavigation = Event & {
  navigationType: string;
  destination: { url: string; sameDocument: boolean };
};

export function useAiDraftWarning(dirty: boolean) {
  useEffect(() => {
    if (!dirty) return;
    const message = "Bản nháp giao bài AI chưa được giao. Bạn có muốn rời trang?";
    const locationChanges = (url: URL) => url.pathname !== window.location.pathname;

    function beforeUnload(event: BeforeUnloadEvent) {
      event.preventDefault();
      event.returnValue = "";
    }

    function confirmLink(event: MouseEvent) {
      if (event.defaultPrevented || event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
      const link = event.target instanceof Element ? event.target.closest<HTMLAnchorElement>("a[href]") : null;
      if (!link || (link.target && link.target !== "_self") || link.hasAttribute("download")) return;
      const url = new URL(link.href);
      if (url.origin === window.location.origin && locationChanges(url) && !window.confirm(message)) {
        event.preventDefault();
      }
    }

    function confirmHistory(event: Event) {
      const { navigationType, destination } = event as HistoryNavigation;
      if (event.cancelable && navigationType === "traverse" && destination.sameDocument
        && locationChanges(new URL(destination.url)) && !window.confirm(message)) {
        event.preventDefault();
      }
    }

    const navigation = (window as Window & { navigation?: EventTarget }).navigation;
    window.addEventListener("beforeunload", beforeUnload);
    document.addEventListener("click", confirmLink, true);
    navigation?.addEventListener("navigate", confirmHistory);
    return () => {
      window.removeEventListener("beforeunload", beforeUnload);
      document.removeEventListener("click", confirmLink, true);
      navigation?.removeEventListener("navigate", confirmHistory);
    };
  }, [dirty]);
}
