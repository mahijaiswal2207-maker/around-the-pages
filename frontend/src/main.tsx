import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter } from 'react-router-dom'
import { ApiError } from './api/client'
import App from './App'
import { AuthProvider } from './AuthProvider'
import { GroupProvider } from './GroupProvider'
import './index.css'

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      // Retrying a 4xx (bad request, forbidden, not found) can never succeed, so only
      // retry network failures and 5xx, and only twice.
      retry: (failureCount, error) =>
        failureCount < 2 && !(error instanceof ApiError && error.status >= 400 && error.status < 500),
      // Deliberately no staleTime: what other members do (start a book, post, vote)
      // is the main thing that changes, so every page refetches when opened or when the
      // tab regains focus. Cached data still shows instantly while that happens. The
      // requests are tiny and there are only a handful of users. (Book search opts in
      // to a long staleTime itself, because that upstream is slow.)
      refetchOnWindowFocus: true,
    },
  },
})

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <AuthProvider>
          <GroupProvider>
            <App />
          </GroupProvider>
        </AuthProvider>
      </BrowserRouter>
    </QueryClientProvider>
  </StrictMode>,
)
