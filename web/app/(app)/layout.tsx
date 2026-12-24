import { Suspense } from "react";
import { AppSidebar } from "./app-sidebar";
import { SidebarFrame } from "./sidebar";

/** Every signed-in page: the sidebar beside it, the page on the lighter surface. */
export default function AppLayout({ children }: LayoutProps<"/">) {
  return (
    <div className="app min-h-dvh md:flex">
      <Suspense fallback={<SidebarFrame />}>
        <AppSidebar />
      </Suspense>
      <main id="main" className="min-w-0 flex-1">
        <div className="arrive mx-auto max-w-5xl px-5 pt-7 pb-16 md:px-8 md:pt-12">{children}</div>
      </main>
    </div>
  );
}
