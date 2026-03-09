import { useEffect, useMemo, useRef, useState } from "react";
import { Github, Loader2, Trash2, ExternalLink, FolderGit2 } from "lucide-react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { toast } from "sonner";
import { useTranslation } from "@/lib/i18n";
import {
  useDeleteGitHubConnection,
  useExchangeGitHubOAuthCode,
  useGitHubConnections,
  useGitHubOAuthUrl,
  useGitHubRepositories,
} from "@/hooks/use-github";

const OAUTH_STATE_KEY = "agent-orchestrator-github-oauth-state";

function buildSettingsRedirectUri(): string {
  return `${window.location.origin}/settings`;
}

export function GitHubConnectionsSection() {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();

  const connectionsQuery = useGitHubConnections();
  const oauthUrlMutation = useGitHubOAuthUrl();
  const exchangeMutation = useExchangeGitHubOAuthCode();
  const deleteMutation = useDeleteGitHubConnection();

  const [openReposFor, setOpenReposFor] = useState<string | null>(null);
  const reposQuery = useGitHubRepositories(openReposFor ?? "", !!openReposFor);

  const processingCodeRef = useRef<string | null>(null);

  const oauthCode = searchParams.get("code");
  const oauthState = searchParams.get("state");
  const oauthError = searchParams.get("error");
  const oauthErrorDescription = searchParams.get("error_description");

  const redirectUri = useMemo(() => buildSettingsRedirectUri(), []);

  useEffect(() => {
    if (!oauthError) return;
    const message = oauthErrorDescription
      ? `${t("github.oauthFailed")}: ${oauthErrorDescription}`
      : t("github.oauthDenied");
    toast.error(message);
    navigate("/settings", { replace: true });
  }, [oauthError, oauthErrorDescription, navigate, t]);

  useEffect(() => {
    if (!oauthCode) return;
    if (processingCodeRef.current === oauthCode) return;

    const expectedState = localStorage.getItem(OAUTH_STATE_KEY);
    if (expectedState && oauthState && expectedState !== oauthState) {
      toast.error(t("github.oauthStateMismatch"));
      localStorage.removeItem(OAUTH_STATE_KEY);
      navigate("/settings", { replace: true });
      return;
    }

    processingCodeRef.current = oauthCode;
    localStorage.removeItem(OAUTH_STATE_KEY);

    exchangeMutation
      .mutateAsync({ code: oauthCode, redirect_uri: redirectUri })
      .then(() => {
        toast.success(t("github.connectedSuccess"));
        navigate("/settings", { replace: true });
      })
      .catch((error: unknown) => {
        const message = error instanceof Error ? error.message : t("github.connectFailed");
        toast.error(message);
        navigate("/settings", { replace: true });
      });
  }, [exchangeMutation, navigate, oauthCode, oauthState, redirectUri, t]);

  const handleConnect = async () => {
    const state = crypto.randomUUID();
    localStorage.setItem(OAUTH_STATE_KEY, state);

    try {
      const response = await oauthUrlMutation.mutateAsync({
        redirect_uri: redirectUri,
        state,
      });
      window.location.href = response.authorize_url;
    } catch (error) {
      localStorage.removeItem(OAUTH_STATE_KEY);
      const message = error instanceof Error ? error.message : t("github.oauthFailed");
      toast.error(message);
    }
  };

  const handleDelete = async (connectionId: string) => {
    try {
      await deleteMutation.mutateAsync(connectionId);
      if (openReposFor === connectionId) {
        setOpenReposFor(null);
      }
      toast.success(t("github.disconnected"));
    } catch (error) {
      const message = error instanceof Error ? error.message : t("github.disconnectFailed");
      toast.error(message);
    }
  };

  return (
    <div className="rounded-xl border border-border bg-card p-6">
      <div className="flex items-center justify-between mb-4 gap-3">
        <div className="flex items-center gap-2">
          <Github className="h-5 w-5 text-muted-foreground" />
          <h2 className="text-base font-semibold">{t("github.title")}</h2>
        </div>
        <button
          onClick={handleConnect}
          disabled={oauthUrlMutation.isPending || exchangeMutation.isPending}
          className="inline-flex items-center gap-1.5 rounded-lg bg-primary text-primary-foreground px-3 py-1.5 text-xs font-medium hover:bg-primary/90 transition-colors disabled:opacity-50 disabled:cursor-not-allowed"
        >
          {(oauthUrlMutation.isPending || exchangeMutation.isPending) && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
          {oauthUrlMutation.isPending || exchangeMutation.isPending ? t("github.connecting") : t("github.connect")}
        </button>
      </div>

      <p className="text-sm text-muted-foreground mb-4">{t("github.description")}</p>

      {connectionsQuery.isLoading ? (
        <p className="text-sm text-muted-foreground">{t("shared.loading")}</p>
      ) : !connectionsQuery.data?.length ? (
        <div className="text-center py-8">
          <Github className="h-10 w-10 text-muted-foreground/40 mx-auto mb-3" />
          <p className="text-sm text-muted-foreground">{t("github.noConnections")}</p>
          <p className="text-xs text-muted-foreground mt-1">{t("github.noConnectionsHint")}</p>
        </div>
      ) : (
        <div className="grid gap-3">
          {connectionsQuery.data.map((connection) => {
            const isReposOpen = openReposFor === connection.id;

            return (
              <div key={connection.id} className="rounded-lg border border-border p-4 space-y-3">
                <div className="flex items-start justify-between gap-3">
                  <div className="flex items-start gap-3 min-w-0">
                    {connection.avatar_url ? (
                      <img
                        src={connection.avatar_url}
                        alt={connection.login}
                        className="h-9 w-9 rounded-full border border-border"
                      />
                    ) : (
                      <div className="h-9 w-9 rounded-full bg-muted flex items-center justify-center">
                        <Github className="h-4 w-4 text-muted-foreground" />
                      </div>
                    )}
                    <div className="min-w-0">
                      <p className="text-sm font-medium truncate">{connection.name || connection.login}</p>
                      <p className="text-xs text-muted-foreground truncate">@{connection.login}</p>
                      <p className="text-xs text-muted-foreground mt-1 truncate">
                        {t("github.scope")}: {connection.scope || "-"}
                      </p>
                    </div>
                  </div>
                  <div className="flex items-center gap-1">
                    {connection.html_url && (
                      <a
                        href={connection.html_url}
                        target="_blank"
                        rel="noreferrer"
                        className="inline-flex items-center gap-1 rounded-md border border-border px-2 py-1 text-xs hover:bg-muted transition-colors"
                      >
                        <ExternalLink className="h-3 w-3" />
                        {t("github.openProfile")}
                      </a>
                    )}
                    <button
                      onClick={() => handleDelete(connection.id)}
                      disabled={deleteMutation.isPending}
                      className="inline-flex items-center gap-1 rounded-md border border-destructive/30 text-destructive px-2 py-1 text-xs hover:bg-destructive/10 transition-colors disabled:opacity-50"
                    >
                      <Trash2 className="h-3 w-3" />
                      {t("github.disconnect")}
                    </button>
                  </div>
                </div>

                <div>
                  <button
                    onClick={() => setOpenReposFor(isReposOpen ? null : connection.id)}
                    className="inline-flex items-center gap-1.5 rounded-md border border-border px-2.5 py-1 text-xs hover:bg-muted transition-colors"
                  >
                    <FolderGit2 className="h-3.5 w-3.5" />
                    {isReposOpen ? t("github.hideRepositories") : t("github.showRepositories")}
                  </button>
                </div>

                {isReposOpen && (
                  <div className="rounded-md border border-border bg-background p-3">
                    {reposQuery.isLoading ? (
                      <p className="text-xs text-muted-foreground">{t("github.repositoriesLoading")}</p>
                    ) : !reposQuery.data?.length ? (
                      <p className="text-xs text-muted-foreground">{t("github.noRepositories")}</p>
                    ) : (
                      <ul className="space-y-1.5 max-h-44 overflow-auto">
                        {reposQuery.data.map((repo) => (
                          <li key={`${repo.id}-${repo.full_name}`} className="text-xs flex items-center justify-between gap-3">
                            <a
                              href={repo.html_url}
                              target="_blank"
                              rel="noreferrer"
                              className="font-medium hover:underline truncate"
                            >
                              {repo.full_name}
                            </a>
                            <span className="text-muted-foreground shrink-0">
                              {repo.private ? t("github.privateRepo") : t("github.publicRepo")}
                            </span>
                          </li>
                        ))}
                      </ul>
                    )}
                  </div>
                )}
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
