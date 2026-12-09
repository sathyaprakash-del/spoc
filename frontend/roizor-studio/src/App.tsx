import { lazy, Suspense, useEffect } from "react";
import { navigate, usePathname } from "@/lib/router";
import { useSession } from "@/lib/session";
import LoginPage from "@/pages/Login";
import OnboardingPage from "@/pages/Onboarding";
import StudioPage from "@/pages/Studio";
import { mediaStarter } from "@/components/studio/MediaStudio";
import ConsolePage from "@/pages/Console";
import { startUseCase, useUseCase } from "@/lib/spec";

/** The reference page loads only when it's opened */
const ComponentsPage = lazy(() => import("@/pages/Components"));

export default function App() {
  const path = usePathname().replace(/\/+$/, "") || "/";
  const session = useSession();
  const { spec } = useUseCase();
  const linkedMedia = new URLSearchParams(window.location.search).get("media-spec") ?? localStorage.getItem("media-share-pending");
  useEffect(() => {
    if (!linkedMedia) return;
    if (!session) {localStorage.setItem("media-share-pending", linkedMedia); return;}
    if (spec?.mediaSpecId !== linkedMedia) startUseCase({...mediaStarter(),mediaSpecId:linkedMedia});
    localStorage.removeItem("media-share-pending");
  }, [linkedMedia, session?.email, spec?.mediaSpecId]);
  // The Studio needs someone signed in, and a use case: without one, the start screen (/new) sets one up.
  // /login is only for signing in
  const to =
    !session && path !== "/login" && path !== "/components"
      ? "/login"
      : session && path === "/login"
        ? "/"
        : session && path === "/" && !spec && !linkedMedia
          ? "/new"
          : null;
  useEffect(() => {
    if (to) navigate(to, { replace: true });
  }, [to]);

  if (path === "/components")
    return (
      <Suspense fallback={null}>
        <ComponentsPage />
      </Suspense>
    );
  if (!session) return <LoginPage />;
  if (path === "/login" || to) return null;
  if (path === "/console") return <ConsolePage />;
  return path === "/new" ? <OnboardingPage /> : <StudioPage />;
}
