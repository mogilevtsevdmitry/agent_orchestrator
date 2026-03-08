import { Link, useLocation } from "react-router-dom";
import { truncateId } from "@/lib/utils";

interface Crumb {
  label: string;
  path?: string;
}

function buildCrumbs(pathname: string): Crumb[] {
  if (pathname === "/") return [{ label: "Dashboard" }];

  const parts = pathname.split("/").filter(Boolean);
  const crumbs: Crumb[] = [{ label: "Dashboard", path: "/" }];

  if (parts[0] === "agents") {
    crumbs.push({ label: "Agents" });
  } else if (parts[0] === "runs") {
    crumbs.push({ label: "Runs", path: "/runs" });
    if (parts[1]) {
      crumbs.push({ label: truncateId(parts[1], 8) });
    } else {
      crumbs[crumbs.length - 1] = { label: "Runs" };
    }
  } else if (parts[0] === "approvals") {
    crumbs.push({ label: "Approvals" });
  } else if (parts[0] === "settings") {
    crumbs.push({ label: "Settings" });
  }

  return crumbs;
}

export function BreadcrumbNav() {
  const { pathname } = useLocation();
  const crumbs = buildCrumbs(pathname);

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
