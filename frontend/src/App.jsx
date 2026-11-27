import { Route, Routes } from 'react-router-dom'

import ErrorBoundary from './components/ErrorBoundary'
import GuestRoute from './components/GuestRoute'
import Layout from './components/Layout'
import ProtectedRoute from './components/ProtectedRoute'
import AdminLayout from './components/admin/AdminLayout'
import StaffRoute from './components/admin/StaffRoute'
import Contact from './pages/Contact'
import Dashboard from './pages/Dashboard'
import Home from './pages/Home'
import Login from './pages/Login'
import NotFound from './pages/NotFound'
import Register from './pages/Register'
import AdminAudit from './pages/admin/AdminAudit'
import AdminEscrows from './pages/admin/AdminEscrows'
import AdminModeration from './pages/admin/AdminModeration'
import AdminOverview from './pages/admin/AdminOverview'
import AdminSettings from './pages/admin/AdminSettings'
import AdminTransactions from './pages/admin/AdminTransactions'
import AdminUsers from './pages/admin/AdminUsers'
import CreateEscrow from './pages/escrow/CreateEscrow'
import EscrowDetail from './pages/escrow/EscrowDetail'
import InvitePage from './pages/escrow/InvitePage'
import PaymentPolicy from './pages/legal/PaymentPolicy'
import Privacy from './pages/legal/Privacy'
import Terms from './pages/legal/Terms'

export default function App() {
  return (
    <ErrorBoundary>
      <Routes>
        <Route element={<Layout />}>
          <Route index element={<Home />} />

          {/* Public */}
          <Route path="terms" element={<Terms />} />
          <Route path="privacy" element={<Privacy />} />
          <Route path="crypto-payment-policy" element={<PaymentPolicy />} />
          <Route path="contact" element={<Contact />} />

          {/* Signed-out only */}
          <Route element={<GuestRoute />}>
            <Route path="login" element={<Login />} />
            <Route path="register" element={<Register />} />
          </Route>

          {/* Readable signed out so an invited seller can see the terms first;
              accepting still requires an account. */}
          <Route path="invite/:token" element={<InvitePage />} />

          {/* Signed-in only */}
          <Route element={<ProtectedRoute />}>
            <Route path="dashboard" element={<Dashboard />} />
            <Route path="escrows/new" element={<CreateEscrow />} />
            <Route path="escrows/:escrowId" element={<EscrowDetail />} />
          </Route>

          {/* Staff only. The server independently returns 404 on every admin
              endpoint to a non-staff caller — this only hides the UI. */}
          <Route element={<StaffRoute />}>
            <Route path="admin" element={<AdminLayout />}>
              <Route index element={<AdminOverview />} />
              <Route path="transactions" element={<AdminTransactions />} />
              <Route path="escrows" element={<AdminEscrows />} />
              <Route path="users" element={<AdminUsers />} />
              <Route path="moderation" element={<AdminModeration />} />
              <Route path="settings" element={<AdminSettings />} />
              <Route path="audit" element={<AdminAudit />} />
            </Route>
          </Route>

          <Route path="*" element={<NotFound />} />
        </Route>
      </Routes>
    </ErrorBoundary>
  )
}
