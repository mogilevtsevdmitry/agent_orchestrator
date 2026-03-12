import { NavLink } from "react-router-dom";
import { BookOpen, Bot, Cable, LayoutDashboard, Play, Settings, ShieldCheck } from "lucide-react";
import { useApprovals } from "@/hooks/use-approvals";
import { useTranslation } from "@/lib/i18n";
import { cn } from "@/lib/utils";

const navItems = [
  { labelKey: "nav.dashboard", icon: LayoutDashboard, path: "/" },
  { labelKey: "nav.agents", icon: Bot, path: "/agents" },
  { labelKey: "nav.runs", icon: Play, path: "/runs" },
  { labelKey: "nav.providers", icon: Cable, path: "/providers" },
  { labelKey: "nav.knowledge", icon: BookOpen, path: "/knowledge" },
  { labelKey: "nav.approvals", icon: ShieldCheck, path: "/approvals" },
  { labelKey: "nav.settings", icon: Settings, path: "/settings" },
];

function PendingBadge({ count }: { count: number }) {
  if (count === 0) return null;
  return (
    <span className="flex h-5 min-w-5 items-center justify-center rounded-full bg-destructive text-destructive-foreground text-xs font-medium px-1">
      {count > 99 ? "99+" : count}
    </span>
  );
}

interface AppSidebarProps {
  collapsed: boolean;
}

export function AppSidebar({ collapsed }: AppSidebarProps) {
  const { t } = useTranslation();
  const approvalsQuery = useApprovals("pending");
  const pendingCount = approvalsQuery.data?.length ?? 0;

  return (
    <aside
      className={cn(
        "hidden md:flex flex-col border-r border-border bg-sidebar flex-shrink-0 transition-[width] duration-200",
        collapsed ? "w-[78px]" : "w-64"
      )}
    >
      <div className={cn("flex items-center border-b border-border py-4", collapsed ? "justify-center px-3" : "gap-2.5 px-5")}>
        <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-primary">
          <Bot className="h-4 w-4 text-primary-foreground" />
        </div>
        {!collapsed && <span className="text-lg font-semibold tracking-tight">{t("nav.appTitle")}</span>}
      </div>

      <nav className={cn("flex-1 space-y-0.5 overflow-y-auto p-3 scrollbar-hidden", collapsed && "px-2")}>
        {navItems.map((item) => {
          const Icon = item.icon;
          const isPending = item.path === "/approvals" && pendingCount > 0;

          return (
            <NavLink
              key={item.path}
              to={item.path}
              end={item.path === "/"}
              title={t(item.labelKey)}
              className={({ isActive }) =>
                cn(
                  "relative flex items-center rounded-lg py-2 text-sm font-medium transition-colors",
                  collapsed ? "justify-center px-2" : "gap-3 px-3",
                  isActive
                    ? "bg-sidebar-accent text-sidebar-accent-foreground"
                    : "text-sidebar-foreground hover:bg-sidebar-accent/50 hover:text-sidebar-accent-foreground"
                )
              }
            >
              <Icon className="h-4 w-4 flex-shrink-0" />
              {!collapsed && <span>{t(item.labelKey)}</span>}
              {isPending && (
                <span className={cn(collapsed ? "absolute right-1.5 top-1.5" : "ml-auto")}>
                  <PendingBadge count={pendingCount} />
                </span>
              )}
            </NavLink>
          );
        })}
      </nav>
    </aside>
  );
}
