import { Link, useLocation } from "react-router-dom";
import { useTranslation } from "@/lib/i18n";
import { truncateId } from "@/lib/utils";

interface Crumb {
  label: string;
  path?: string;
}

const routeKeys: Record<string, string> = {
  agents: "nav.agents",
  runs: "nav.runs",
  approvals: "nav.approvals",
  settings: "nav.settings",
};

export function BreadcrumbNav() {
  const { pathname } = useLocation();
  const { t } = useTranslation();

  function buildCrumbs(): Crumb[] {
    if (pathname === "/") return [{ label: t("nav.dashboard") }];

    const parts = pathname.split("/").filter(Boolean);
    const crumbs: Crumb[] = [{ label: t("nav.dashboard"), path: "/" }];

    if (parts[0] === "runs" && parts[1] === "new") {
      crumbs.push({ label: t("nav.runs"), path: "/runs" });
      crumbs.push({ label: t("runs.newRun") });
    } else if (parts[0] === "runs" && parts[1]) {
      crumbs.push({ label: t("nav.runs"), path: "/runs" });
      crumbs.push({ label: truncateId(parts[1], 8) });
    } else if (routeKeys[parts[0]]) {
      crumbs.push({ label: t(routeKeys[parts[0]]) });
    }

    return crumbs;
  }

  const crumbs = buildCrumbs();

  return (
    <nav className="flex items-center gap-1.5 text-sm">
      {crumbs.map((crumb, i) => {
        const isLast = i === crumbs.length - 1;
        return (
          <span key={i} className="flex items-center gap-1.5">
            {i > 0 && <span className="text-muted-foreground">/</span>}
            {isLast || !crumb.path ? (
              <span className={isLast ? "font-medium text-foreground" : "text-muted-foreground"}>
                {crumb.label}
              </span>
            ) : (
              <Link to={crumb.path} className="text-muted-foreground hover:text-foreground transition-colors">
                {crumb.label}
              </Link>
            )}
          </span>
        );
      })}
    </nav>
  );
}
