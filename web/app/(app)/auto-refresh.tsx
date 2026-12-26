"use client";

import { useRouter } from "next/navigation";
import { useEffect } from "react";

const EVERY_MS = 60_000;

/** Reads the page again once a minute while somebody looks at it, and at once when they come back to it.
 * What they typed stays. */
export function AutoRefresh() {
  const router = useRouter();
  useEffect(() => {
    let last = Date.now();
    function look() {
      if (document.visibilityState !== "visible" || Date.now() - last < EVERY_MS - 500) return;
      last = Date.now();
      router.refresh();
    }
    const timer = setInterval(look, EVERY_MS);
    document.addEventListener("visibilitychange", look);
    return () => {
      clearInterval(timer);
      document.removeEventListener("visibilitychange", look);
    };
  }, [router]);
  return null;
}
