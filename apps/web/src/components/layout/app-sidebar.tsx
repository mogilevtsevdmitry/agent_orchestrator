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
    <span className="ml-auto flex h-5 min-w-5 items-center justify-center rounded-full bg-destructive text-destructive-foreground text-xs font-medium px-1">
      {count > 99 ? "99+" : count}
    </span>
  );
}

export function AppSidebar() {
  const { t } = useTranslation();
  const approvalsQuery = useApprovals("pending");
  const pendingCount = approvalsQuery.data?.length ?? 0;

  return (
    <aside className="hidden md:flex w-64 flex-col border-r border-border bg-sidebar flex-shrink-0">
      {/* Logo */}
      <div className="flex items-center gap-2.5 px-5 py-4 border-b border-border">
        <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-primary">
          <Bot className="h-4 w-4 text-primary-foreground" />
        </div>
        <span className="text-lg font-semibold tracking-tight">{t("nav.appTitle")}</span>
      </div>

      {/* Navigation */}
      <nav className="flex-1 p-3 space-y-0.5">
        {navItems.map((item) => {
          const Icon = item.icon;
          const isPending = item.path === "/approvals" && pendingCount > 0;

          return (
            <NavLink
              key={item.path}
              to={item.path}
              end={item.path === "/"}
              className={({ isActive }) =>
                cn(
                  "flex items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium transition-colors",
                  isActive
                    ? "bg-sidebar-accent text-sidebar-accent-foreground"
                    : "text-sidebar-foreground hover:bg-sidebar-accent/50 hover:text-sidebar-accent-foreground"
                )
              }
            >
              <Icon className="h-4 w-4 flex-shrink-0" />
              <span>{t(item.labelKey)}</span>
              {isPending && <PendingBadge count={pendingCount} />}
            </NavLink>
          );
        })}
      </nav>
    </aside>
  );
}
