import { Route, Routes } from 'react-router-dom'
import { Layout } from './components/Layout'
import { RequireAuth } from './components/RequireAuth'
import { RequireEmailFeatures } from './components/RequireEmailFeatures'
import { RequireGroup } from './components/RequireGroup'
import Dashboard from './pages/Dashboard'
import Discussion from './pages/Discussion'
import ForgotPassword from './pages/ForgotPassword'
import History from './pages/History'
import JoinClub from './pages/JoinClub'
import Login from './pages/Login'
import Register from './pages/Register'
import ResetPassword from './pages/ResetPassword'
import Settings from './pages/Settings'
import VerifyEmail from './pages/VerifyEmail'
import Vote from './pages/Vote'

export default function App() {
  return (
    <Routes>
      {/* Signed-out only, no guard. */}
      <Route path="/register" element={<Register />} />
      <Route path="/login" element={<Login />} />
      {/* These three only work with EMAIL_FEATURES_ENABLED on (see the guard). */}
      <Route element={<RequireEmailFeatures />}>
        <Route path="/verify-email" element={<VerifyEmail />} />
        <Route path="/forgot-password" element={<ForgotPassword />} />
        <Route path="/reset-password" element={<ResetPassword />} />
      </Route>

      <Route element={<RequireAuth />}>
        {/* Signed in, but not scoped to any one club - the post-login gate
            itself, so it sits outside RequireGroup on purpose. */}
        <Route path="/join-club" element={<JoinClub />} />

        <Route element={<RequireGroup />}>
          <Route element={<Layout />}>
            <Route index element={<Dashboard />} />
            <Route path="discussion" element={<Discussion />} />
            <Route path="discussion/:pickId" element={<Discussion />} />
            <Route path="history" element={<History />} />
            <Route path="vote" element={<Vote />} />
            <Route path="settings" element={<Settings />} />
            {/* Unknown URLs fall back to the dashboard rather than a blank page. */}
            <Route path="*" element={<Dashboard />} />
          </Route>
        </Route>
      </Route>
    </Routes>
  )
}
