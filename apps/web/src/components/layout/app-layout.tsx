import { Outlet, useLocation } from "react-router-dom";
import { AppSidebar } from "./app-sidebar";
import { AppHeader } from "./app-header";

export function AppLayout() {
  const location = useLocation();
  const isBuilderRoute = location.pathname === "/runs/new";

  return (
    <div className="flex h-screen bg-background overflow-hidden">
      <AppSidebar />
      <div className="flex flex-1 flex-col overflow-hidden">
        <AppHeader />
        <main className={isBuilderRoute ? "flex-1 overflow-hidden p-0" : "flex-1 overflow-auto p-6"}>
          <Outlet />
        </main>
      </div>
    </div>
  );
}
