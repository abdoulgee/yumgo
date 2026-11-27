import { Outlet } from 'react-router-dom'

import Footer from './Footer'
import Navbar from './Navbar'
import TrustBar from './TrustBar'
import ScrollToTop from './ScrollToTop'

/** Shared page chrome: header, trust strip, routed content, footer. */
export default function Layout() {
  return (
    <div className="page">
      <ScrollToTop />
      <a className="skip-link" href="#main">
        Skip to main content
      </a>
      <Navbar />
      <TrustBar />
      <main className="page-body" id="main" tabIndex={-1}>
        <Outlet />
      </main>
      <Footer />
    </div>
  )
}
