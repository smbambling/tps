import { QueryClientProvider, type QueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { createBrowserRouter, createRoutesFromElements, Navigate, Route, RouterProvider } from 'react-router'

import { AppShell } from '@/components/layout/AppShell'
import { Toaster } from '@/components/ui/sonner'
import { TooltipProvider } from '@/components/ui/tooltip'
import { makeQueryClient } from '@/lib/queryClient'
import { AcceptancesPage } from '@/pages/AcceptancesPage'
import { AssessmentsPage } from '@/pages/AssessmentsPage'
import { CatalogPage } from '@/pages/CatalogPage'
import { CompletedWorkPage } from '@/pages/CompletedWorkPage'
import { HelpPage } from '@/pages/HelpPage'
import { InventoryPage } from '@/pages/InventoryPage'
import { JiraPage } from '@/pages/JiraPage'
import { MissingDataPage } from '@/pages/MissingDataPage'
import { PrioritiesPage } from '@/pages/PrioritiesPage'
import { SummaryPage } from '@/pages/SummaryPage'
import { PlatformsPage } from '@/pages/PlatformsPage'
import { ServicesPage } from '@/pages/ServicesPage'
import { SoftwarePage } from '@/pages/SoftwarePage'
import { VulnerabilitiesPage } from '@/pages/VulnerabilitiesPage'
import { SettingsPage } from '@/pages/SettingsPage'
import { PlatformDetailPage } from '@/pages/detail/PlatformDetailPage'
import { ProductDetailPage } from '@/pages/detail/ProductDetailPage'
import { ServiceDetailPage } from '@/pages/detail/ServiceDetailPage'
import { AcceptanceEditorPage } from '@/pages/edit/AcceptanceEditorPage'
import { PlatformEditorPage } from '@/pages/edit/PlatformEditorPage'
import { ServiceEditorPage } from '@/pages/edit/ServiceEditorPage'
import { CatalogEditorPage } from '@/pages/edit/CatalogEditorPage'
import { NotFoundPage } from '@/pages/ResultPage'

/** Route table; a data router so editors can guard unsaved changes (useBlocker). */
export const routes = createRoutesFromElements(
  <Route element={<AppShell />}>
    {/* D-53: the report pages, then the list pages (D-47); each record's page sits under its list. */}
    <Route index element={<SummaryPage />} />
    <Route path="priorities" element={<PrioritiesPage />} />
    <Route path="platforms" element={<PlatformsPage />} />
    <Route path="services" element={<ServicesPage />} />
    <Route path="software" element={<SoftwarePage />} />
    <Route path="vulnerabilities" element={<VulnerabilitiesPage />} />
    <Route path="work" element={<CompletedWorkPage />} />
    <Route path="assessments" element={<AssessmentsPage />} />
    <Route path="inventory" element={<InventoryPage />} />
    <Route path="settings" element={<SettingsPage />} />
    <Route path="teams" element={<Navigate to="/settings" replace />} />
    <Route path="catalog" element={<CatalogPage />} />
    <Route path="catalog/:id" element={<CatalogEditorPage />} />
    <Route path="jira" element={<JiraPage />} />
    <Route path="missing-data" element={<MissingDataPage />} />
    {/* D-96: risk acceptances (Manage); `new` is the create steps. */}
    <Route path="acceptances" element={<AcceptancesPage />} />
    <Route path="acceptances/:id" element={<AcceptanceEditorPage />} />
    <Route path="help" element={<HelpPage />} />
    <Route path="platforms/:id" element={<PlatformDetailPage />} />
    <Route path="services/:id" element={<ServiceDetailPage />} />
    <Route path="products/:id" element={<ProductDetailPage />} />
    <Route path="edit/platform/:id" element={<PlatformEditorPage />} />
    <Route path="edit/service/:id" element={<ServiceEditorPage />} />
    <Route path="*" element={<NotFoundPage />} />
  </Route>,
)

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

const router = createBrowserRouter(routes)

export default function App() {
  return (
    <Providers>
      <RouterProvider router={router} />
    </Providers>
  )
}
