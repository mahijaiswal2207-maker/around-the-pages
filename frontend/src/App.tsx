import { Route, Routes } from 'react-router-dom'
import { Layout } from './components/Layout'
import { RequireSession } from './components/RequireSession'
import Dashboard from './pages/Dashboard'
import Discussion from './pages/Discussion'
import History from './pages/History'
import Join from './pages/Join'
import Settings from './pages/Settings'
import Vote from './pages/Vote'

export default function App() {
  return (
    <Routes>
      <Route path="/join" element={<Join />} />
      <Route element={<RequireSession />}>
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
    </Routes>
  )
}
