import { QueryClientProvider, type QueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { BrowserRouter, Navigate, Route, Routes } from 'react-router'

import { AppShell } from '@/components/layout/AppShell'
import { Toaster } from '@/components/ui/sonner'
import { TooltipProvider } from '@/components/ui/tooltip'
import { makeQueryClient } from '@/lib/queryClient'
import { CatalogPage } from '@/pages/CatalogPage'
import { CompletedWorkPage } from '@/pages/CompletedWorkPage'
import { InventoryPage } from '@/pages/InventoryPage'
import { JiraPage } from '@/pages/JiraPage'
import { OverviewPage } from '@/pages/OverviewPage'
import { ServiceMatrixPage } from '@/pages/ServiceMatrixPage'
import { TeamsPage } from '@/pages/TeamsPage'
import { PlatformEditorPage } from '@/pages/edit/PlatformEditorPage'
import { ServiceEditorPage } from '@/pages/edit/ServiceEditorPage'

export function AppRoutes() {
  return (
    <Routes>
      <Route element={<AppShell />}>
        <Route index element={<Navigate to="/overview/platforms" replace />} />
        <Route path="overview" element={<Navigate to="/overview/platforms" replace />} />
        <Route path="overview/:tab" element={<OverviewPage />} />
        <Route path="matrix" element={<ServiceMatrixPage />} />
        <Route path="work" element={<CompletedWorkPage />} />
        <Route path="inventory" element={<InventoryPage />} />
        <Route path="teams" element={<TeamsPage />} />
        <Route path="catalog" element={<CatalogPage />} />
        <Route path="jira" element={<JiraPage />} />
        <Route path="edit/platform/:id" element={<PlatformEditorPage />} />
        <Route path="edit/service/:id" element={<ServiceEditorPage />} />
        <Route path="*" element={<Navigate to="/overview/platforms" replace />} />
      </Route>
    </Routes>
  )
}

export function Providers({ children, client }: { children: React.ReactNode; client?: QueryClient }) {
  const [qc] = useState(() => client ?? makeQueryClient())
  return (
    <QueryClientProvider client={qc}>
      <TooltipProvider>
        {children}
        <Toaster />
      </TooltipProvider>
    </QueryClientProvider>
  )
}

export default function App() {
  return (
    <Providers>
      <BrowserRouter>
        <AppRoutes />
      </BrowserRouter>
    </Providers>
  )
}
