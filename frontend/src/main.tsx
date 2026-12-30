import { MotionConfig } from "framer-motion";
import { lazy, StrictMode, Suspense } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { PreviewProvider } from "./lib/preview";
import { SessionProvider } from "./lib/session";
import { Landing } from "./pages/Landing";
import { ConfirmEmail, Forgot, Login, Reset, SignUp } from "./pages/Auth";
import { NotFound } from "./pages/NotFound";
import { Shell } from "./ui/Shell";
import "./styles.css";

const VoiceStudio = lazy(() => import("./pages/VoiceStudio"));
const History = lazy(() => import("./pages/History"));
const Billing = lazy(() => import("./pages/Billing"));
const Account = lazy(() => import("./pages/Account"));
const Subtitles = lazy(() => import("./pages/Subtitles"));
const Admin = lazy(() => import("./pages/admin/Admin"));

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <MotionConfig reducedMotion="user">
      <SessionProvider><PreviewProvider><BrowserRouter>
        <Suspense fallback={<main className="min-h-dvh" aria-busy="true" />}>
          <Routes>
            <Route path="/" element={<Landing />} />
            <Route path="/login" element={<Login />} />
            <Route path="/signup" element={<SignUp />} />
            <Route path="/forgot-password" element={<Forgot />} />
            <Route path="/reset-password" element={<Reset />} />
            <Route path="/auth/confirm" element={<ConfirmEmail />} />
            <Route path="/app" element={<Shell />}>
              <Route index element={<VoiceStudio />} />
              <Route path="history" element={<History />} />
              <Route path="subtitles/:id?/:page?" element={<Subtitles />} />
              <Route path="billing" element={<Billing />} />
              <Route path="account" element={<Account />} />
              <Route path="*" element={<NotFound inside />} />
            </Route>
            <Route path="/admin" element={<Shell admin />}>
              <Route index element={<Navigate to="/admin/overview" replace />} />
              <Route path=":page" element={<Admin />} />
            </Route>
            <Route path="*" element={<NotFound />} />
          </Routes>
        </Suspense>
      </BrowserRouter></PreviewProvider></SessionProvider>
    </MotionConfig>
  </StrictMode>,
);
