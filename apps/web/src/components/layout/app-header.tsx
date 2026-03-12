import * as DropdownMenu from "@radix-ui/react-dropdown-menu";
import { Sun, Moon, Monitor, Check, PanelLeftClose, PanelLeftOpen } from "lucide-react";
import { useHealth } from "@/hooks/use-health";
import { useTheme } from "@/hooks/use-theme";
import { useTranslation } from "@/lib/i18n";
import { BreadcrumbNav } from "./breadcrumb-nav";
import { cn } from "@/lib/utils";

type Theme = "light" | "dark" | "system";

const themeKeys: { value: Theme; labelKey: string; icon: typeof Sun }[] = [
  { value: "light", labelKey: "header.light", icon: Sun },
  { value: "dark", labelKey: "header.dark", icon: Moon },
  { value: "system", labelKey: "header.system", icon: Monitor },
];

function ThemeIcon({ theme }: { theme: Theme }) {
  if (theme === "light") return <Sun className="h-4 w-4" />;
  if (theme === "dark") return <Moon className="h-4 w-4" />;
  return <Monitor className="h-4 w-4" />;
}

interface AppHeaderProps {
  sidebarCollapsed: boolean;
  onToggleSidebar: () => void;
}

export function AppHeader({ sidebarCollapsed, onToggleSidebar }: AppHeaderProps) {
  const { t } = useTranslation();
  const health = useHealth();
  const { theme, setTheme } = useTheme();
  const isHealthy = health.data?.status === "ok" || health.data?.status === "healthy";
  const SidebarIcon = sidebarCollapsed ? PanelLeftOpen : PanelLeftClose;

  return (
    <header className="h-14 border-b border-border flex items-center justify-between px-6 bg-background flex-shrink-0">
      <div className="flex min-w-0 items-center gap-3">
        <button
          type="button"
          onClick={onToggleSidebar}
          className="hidden rounded-lg p-2 text-muted-foreground transition-colors hover:bg-muted hover:text-foreground md:inline-flex"
        >
          <SidebarIcon className="h-4 w-4" />
        </button>
        <BreadcrumbNav />
      </div>
      <div className="flex items-center gap-3">
        {/* Health indicator */}
        <div className="flex items-center gap-1.5" title={health.isLoading ? t("header.checkingHealth") : isHealthy ? t("header.systemHealthy") : t("header.systemUnhealthy")}>
          <span
            className={cn(
              "h-2 w-2 rounded-full",
              health.isLoading ? "bg-zinc-400" : isHealthy ? "bg-emerald-500" : "bg-red-500"
            )}
          />
          <span className="text-xs text-muted-foreground hidden sm:block">
            {health.isLoading ? t("header.checking") : isHealthy ? t("header.healthy") : t("header.unhealthy")}
          </span>
        </div>

        {/* Theme toggle */}
        <DropdownMenu.Root>
          <DropdownMenu.Trigger asChild>
            <button className="rounded-lg p-2 text-muted-foreground hover:text-foreground hover:bg-muted transition-colors">
              <ThemeIcon theme={theme} />
            </button>
          </DropdownMenu.Trigger>
          <DropdownMenu.Portal>
            <DropdownMenu.Content
              align="end"
              className="z-50 min-w-[140px] rounded-lg border border-border bg-card p-1 shadow-lg data-[state=open]:animate-in data-[state=closed]:animate-out data-[state=closed]:fade-out-0 data-[state=open]:fade-in-0 data-[state=closed]:zoom-out-95 data-[state=open]:zoom-in-95"
            >
              {themeKeys.map((option) => {
                const Icon = option.icon;
                return (
                  <DropdownMenu.Item
                    key={option.value}
                    onClick={() => setTheme(option.value)}
                    className="flex items-center justify-between gap-2 rounded-md px-3 py-2 text-sm cursor-pointer hover:bg-muted outline-none"
                  >
                    <span className="flex items-center gap-2">
                      <Icon className="h-4 w-4" />
                      {t(option.labelKey)}
                    </span>
                    {theme === option.value && <Check className="h-3.5 w-3.5 text-primary" />}
                  </DropdownMenu.Item>
                );
              })}
            </DropdownMenu.Content>
          </DropdownMenu.Portal>
        </DropdownMenu.Root>
      </div>
    </header>
  );
}
