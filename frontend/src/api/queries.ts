import {
  keepPreviousData,
  useMutation,
  useQuery,
  useQueryClient,
  type QueryClient,
} from '@tanstack/react-query'
import { useCallback } from 'react'

import { api } from './client'
import type {
  AcceptableFindings,
  AcceptanceDetail,
  AcceptanceList,
  AcceptanceState,
  CatalogBuild,
  CustomerFacing,
  CatalogEntry,
  EndoflifeMatch,
  SourceCheck,
  FindSourcesResult,
  SourceKind,
  SoftwareProductDraft,
  ChangePreview,
  ChangeRequest,
  AssessmentsParams,
  AssessmentsView,
  CompletedWorkSort,
  CompletedWorkView,
  FocusKind,
  DuplicateDraft,
  DuplicateRequest,
  HelmAdoptRequest,
  HelmAdoptResult,
  HelmDiscovery,
  ImageContentsProposal,
  ComposeRead,
  ComposeRequest,
  DockerfileRead,
  DockerfileRequest,
  ImageContentsRequest,
  ChartRead,
  ChartVersionImages,
  EnvironmentReplace,
  Environments,
  JiraDrivers,
  JiraImport,
  JiraImportReport,
  JiraStatus,
  JiraGuide,
  JiraProjects,
  JiraProjectsChange,
  JiraUploadBatch,
  Labels,
  Platform,
  PlatformsView,
  ProviderOption,
  RefreshRun,
  CpeCandidates,
  VulnerabilitiesParams,
  VulnerabilitiesView,
  VulnerabilityRun,
  RemoveBatchPreview,
  RemoveBatchRequest,
  RemoveBatchResult,
  SaveResult,
  Service,
  HomeView,
  PrioritiesParams,
  PrioritiesView,
  MissingDataView,
  PlatformDetail,
  ProductDetail,
  ServiceDetail,
  RecordStatuses,
  ServicesView,
  SnapshotMeta,
  SoftwareProduct,
  SoftwareView,
  PackageType,
  PlatformCategory,
  SummaryStatus,
  Team,
  UpdateLine,
  WorkFilter,
} from './types'

export const keys = {
  report: ['report'] as const,
  inventory: ['inventory'] as const,
  labels: ['labels'] as const,
  evidence: ['evidence'] as const,
  jira: ['jira'] as const,
}

export interface PageParams {
  team_id?: string
  page?: number
  status?: SummaryStatus
  q?: string
  /** Platforms and Services only (D-53). */
  criticality?: string
  /** Platforms and Services only (D-53): a product ID, optionally its version line. */
  software?: string
  version?: string
  /** Upgrades due (D-53, D-54): Software per version; Platforms and Services per record. */
  upgrades?: 'true'
  /** Platforms only (D-65): one category, such as Local host. */
  category?: PlatformCategory
  /** D-80: updates in the installed release line or a newer release line only. */
  updates?: UpdateLine
  /** Software only (D-80): products of one kind. */
  kind?: PackageType
  /** Services only: services marked Yes, No or Not assessed (rows only). */
  customer_facing?: CustomerFacing
}

const keep = { placeholderData: keepPreviousData }

export const useReportStatus = () =>
  useQuery({
    queryKey: [...keys.report, 'status'],
    queryFn: () => api<SnapshotMeta>('/report/status'),
  })

export const usePlatformsView = (p: PageParams) =>
  useQuery({
    queryKey: [...keys.report, 'platforms', p],
    queryFn: () => api<PlatformsView>('/report/overview/platforms', { query: { ...p } }),
    ...keep,
  })

export const useServicesView = (p: PageParams) =>
  useQuery({
    queryKey: [...keys.report, 'services', p],
    queryFn: () => api<ServicesView>('/report/overview/services', { query: { ...p } }),
    ...keep,
  })

export const useSoftwareView = (p: PageParams) =>
  useQuery({
    queryKey: [...keys.report, 'software', p],
    queryFn: () => api<SoftwareView>('/report/overview/software', { query: { ...p } }),
    ...keep,
  })

export const useRecordStatuses = () =>
  useQuery({
    queryKey: [...keys.report, 'inventory-status'],
    queryFn: () => api<RecordStatuses>('/report/inventory-status'),
    ...keep,
  })

/** D-48: what the report lacks, from the snapshot (the backend searches). */
export const useMissingData = (q: string) =>
  useQuery({
    queryKey: [...keys.report, 'missing-data', q],
    queryFn: () => api<MissingDataView>('/report/missing-data', { query: { q: q || undefined } }),
    ...keep,
  })

/** Summary (D-53). */
export const useHome = (p: { team_id?: string }) =>
  useQuery({
    queryKey: [...keys.report, 'home', p],
    queryFn: () => api<HomeView>('/report/home', { query: { ...p } }),
    ...keep,
  })

/** Priorities (D-53): the data gaps line and Where to focus. */
export const usePriorities = (p: PrioritiesParams) =>
  useQuery({
    queryKey: [...keys.report, 'priorities', p],
    queryFn: () =>
      api<PrioritiesView>('/report/priorities', {
        query: {
          ...p,
          focus_expanded: p.focus_expanded ? 'true' : undefined,
          focus_exploited: p.focus_exploited ? 'true' : undefined,
          focus_kind: p.focus_kind && p.focus_kind !== 'all' ? p.focus_kind : undefined,
          roadmap_sort: p.roadmap_sort && p.roadmap_sort !== 'default' ? p.roadmap_sort : undefined,
        },
      }),
    ...keep,
  })

// --- D-96: risk acceptances (under the report key: every save rebuilds the snapshot) ---

/** The Manage page: search, State and team, filtered by the backend. */
export const useAcceptances = (p: { q?: string; state?: AcceptanceState; team_id?: string }) =>
  useQuery({
    queryKey: [...keys.report, 'acceptances', p],
    queryFn: () => api<AcceptanceList>('/acceptances', { query: { ...p } }),
    ...keep,
  })

export const useAcceptance = (id: string | undefined) =>
  useQuery({
    queryKey: [...keys.report, 'acceptance', id],
    queryFn: () => api<AcceptanceDetail>(`/acceptances/${encodeURIComponent(id!)}`),
    enabled: !!id,
  })

/** The findings the records can accept (`platform:x`, repeated for a folded row's members). */
export const useAcceptableFindings = (records: string[]) =>
  useQuery({
    queryKey: [...keys.report, 'acceptable-findings', records],
    queryFn: () => {
      const q = new URLSearchParams()
      for (const r of records) q.append('record', r)
      return api<AcceptableFindings>(`/acceptances/findings?${q}`)
    },
    enabled: records.length > 0,
    ...keep,
  })

const detail = <T,>(kind: 'platforms' | 'services' | 'products', id: string) =>
  api<T>(`/report/${kind}/${encodeURIComponent(id)}`)
export const usePlatformDetail = (id: string) =>
  useQuery({ queryKey: [...keys.report, 'platform', id], queryFn: () => detail<PlatformDetail>('platforms', id), ...keep })
export const useServiceDetail = (id: string) =>
  useQuery({ queryKey: [...keys.report, 'service', id], queryFn: () => detail<ServiceDetail>('services', id), ...keep })
export const useProductDetail = (id: string) =>
  useQuery({ queryKey: [...keys.report, 'product', id], queryFn: () => detail<ProductDetail>('products', id), ...keep })

export interface WorkParams {
  q?: string
  sort?: CompletedWorkSort
  work_type?: WorkFilter
  team_id?: string
  /** Kind narrows the table only. */
  kind?: FocusKind
}

/** D-82: Coverage and Records for the filters. */
export const useAssessments = (p: AssessmentsParams) =>
  useQuery({
    queryKey: [...keys.report, 'assessments', p],
    queryFn: () => api<AssessmentsView>('/report/assessments', { query: { ...p } }),
    ...keep,
  })

export const useCompletedWork = (p: WorkParams) =>
  useQuery({
    queryKey: [...keys.report, 'work', p],
    queryFn: () => api<CompletedWorkView>('/report/completed-work', { query: { ...p } }),
    ...keep,
  })

export const useTeams = () =>
  useQuery({ queryKey: [...keys.inventory, 'teams'], queryFn: () => api<Team[]>('/teams') })
export const useProducts = () =>
  useQuery({
    queryKey: [...keys.inventory, 'products'],
    queryFn: () => api<SoftwareProduct[]>('/products'),
  })
export const usePlatforms = () =>
  useQuery({
    queryKey: [...keys.inventory, 'platforms'],
    queryFn: () => api<Platform[]>('/platforms'),
  })
export const useServices = () =>
  useQuery({
    queryKey: [...keys.inventory, 'services'],
    queryFn: () => api<Service[]>('/services'),
  })

export const usePlatform = (id: string | undefined) =>
  useQuery({
    queryKey: [...keys.inventory, 'platforms', id],
    queryFn: () => api<Platform>(`/platforms/${encodeURIComponent(id!)}`),
    enabled: !!id,
  })
export const useService = (id: string | undefined) =>
  useQuery({
    queryKey: [...keys.inventory, 'services', id],
    queryFn: () => api<Service>(`/services/${encodeURIComponent(id!)}`),
    enabled: !!id,
  })

export const useLabels = () => {
  const q = useQuery({
    queryKey: keys.labels,
    queryFn: () => api<Labels>('/labels'),
    staleTime: Infinity,
  })
  const label = useCallback(
    (enumName: string, value: string | null | undefined) =>
      value == null ? '' : (q.data?.[enumName]?.[value] ?? value),
    [q.data],
  )
  const options = useCallback(
    (enumName: string) =>
      Object.entries(q.data?.[enumName] ?? {}).map(([value, text]) => ({ value, label: text })),
    [q.data],
  )
  return { label, options, ready: q.isSuccess }
}

export function invalidateAfterWrite(qc: QueryClient) {
  return Promise.all([
    qc.invalidateQueries({ queryKey: keys.inventory }),
    qc.invalidateQueries({ queryKey: keys.report }),
  ])
}

/** Rebuild only refetches queries: routes and view state are untouched. */
export function useRebuild() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: () => api<SnapshotMeta>('/report/rebuild', { method: 'POST' }),
    onSuccess: () => qc.invalidateQueries({ queryKey: keys.report }),
  })
}

export const useEvidenceStatus = () =>
  useQuery({
    queryKey: [...keys.evidence, 'status'],
    queryFn: () => api<RefreshRun | null>('/evidence/status'),
  })

export const useCatalogSummary = () =>
  useQuery({ queryKey: [...keys.report, 'catalog'], queryFn: () => api<CatalogEntry[]>('/catalog/summary'), ...keep })

export const useEndoflifeSearch = (q: string) =>
  useQuery({
    queryKey: [...keys.evidence, 'endoflife-search', q],
    queryFn: () => api<EndoflifeMatch[]>('/evidence/endoflife/search', { query: { q } }),
    enabled: q.trim().length >= 2,
    staleTime: 60 * 60 * 1000,
    retry: false,
  })

export const checkSource = (draft: SoftwareProductDraft, kind: SourceKind) =>
  api<SourceCheck>('/evidence/check', { method: 'POST', body: { draft, kind } })

export const findSources = (draft: SoftwareProductDraft) =>
  api<FindSourcesResult>('/evidence/find-sources', { method: 'POST', body: { draft } })

export const useEvidenceProviders = () =>
  useQuery({
    queryKey: [...keys.evidence, 'providers'],
    queryFn: () => api<ProviderOption[]>('/evidence/providers'),
    staleTime: Infinity,
  })

/** Manual only (O-2). Like rebuild, it only refetches: routes and view state stay. M71: with
 *  product IDs, only those products are refreshed. */
export function useRefreshEvidence() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (productIds?: string[]) =>
      api<RefreshRun>('/evidence/refresh', {
        method: 'POST',
        ...(productIds ? { body: { product_ids: productIds } } : {}),
      }),
    onSuccess: (run) => {
      qc.setQueryData([...keys.evidence, 'status'], run)
      return qc.invalidateQueries({ queryKey: keys.report })
    },
  })
}

// --- D-89: Vulnerabilities ---

/** The page; polled every 2 s while a refresh runs (here or in another tab), so its progress
 *  and each product's rows show as they are read. */
export const useVulnerabilities = (p: VulnerabilitiesParams, { polling = false } = {}) =>
  useQuery({
    queryKey: ['vulnerabilities', p],
    queryFn: () =>
      api<VulnerabilitiesView>('/vulnerabilities', {
        query: {
          q: p.q,
          exploited: p.exploited ? 'true' : undefined,
          critical: p.critical ? 'true' : undefined,
          outside: p.outside ? 'true' : undefined,
          where: p.where || undefined,
        },
      }),
    refetchInterval: (q) => (polling || q.state.data?.run?.status === 'running' ? 2000 : false),
    ...keep,
  })

/** By hand only (D-89 §5). The request lasts the whole run (minutes: NVD's public limit). */
export function useRefreshVulnerabilities() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (productIds?: string[]) =>
      api<VulnerabilityRun>('/vulnerabilities/refresh', {
        method: 'POST',
        ...(productIds ? { body: { product_ids: productIds } } : {}),
      }),
    // D-91: Summary's and Priorities' CVE counts read the same records.
    onSettled: () =>
      Promise.all([
        qc.invalidateQueries({ queryKey: ['vulnerabilities'] }),
        qc.invalidateQueries({ queryKey: [...keys.report, 'home'] }),
        qc.invalidateQueries({ queryKey: [...keys.report, 'priorities'] }),
      ]),
  })
}

/** Find (D-89 §2): NVD's CPE dictionary searched by name; nothing is set. */
export const findCpe = (productId: string, name: string) =>
  api<CpeCandidates>('/vulnerabilities/cpe-candidates', { query: { product_id: productId || 'new', name } })

export const previewChange = (req: ChangeRequest) =>
  api<ChangePreview>('/changes/preview', { method: 'POST', body: req })
export const saveChange = (req: ChangeRequest) =>
  api<SaveResult>('/changes/save', { method: 'POST', body: req })
export const previewRemoveBatch = (req: RemoveBatchRequest) =>
  api<RemoveBatchPreview>('/changes/remove-batch/preview', { method: 'POST', body: req })
export const saveRemoveBatch = (req: RemoveBatchRequest) =>
  api<RemoveBatchResult>('/changes/remove-batch/save', { method: 'POST', body: req })
export const duplicateDraft = (req: DuplicateRequest) =>
  api<DuplicateDraft>('/changes/duplicate', { method: 'POST', body: req })
export const suggestId = (kind: string, name: string, category?: string, packageType?: string) =>
  api<{ id: string }>('/ids/suggest', { query: { kind, name, category, package_type: packageType } })

// --- Jira (D-26) ---

export const useJiraStatus = () =>
  useQuery({ queryKey: [...keys.jira, 'status'], queryFn: () => api<JiraStatus>('/jira/status') })
export const useJiraImports = () =>
  useQuery({ queryKey: [...keys.jira, 'imports'], queryFn: () => api<JiraImport[]>('/jira/imports') })
export const useJiraDrivers = () =>
  useQuery({ queryKey: [...keys.jira, 'drivers'], queryFn: () => api<JiraDrivers>('/jira/drivers') })

export const useJiraProjects = () =>
  useQuery({ queryKey: [...keys.jira, 'projects'], queryFn: () => api<JiraProjects>('/jira/projects') })
/** D-50: what Jira must have and every query, built by the backend. */
export const useJiraGuide = () =>
  useQuery({ queryKey: [...keys.jira, 'guide'], queryFn: () => api<JiraGuide>('/jira/guide') })
export const previewJiraProjects = (body: JiraProjectsChange) =>
  api<ChangePreview>('/jira/projects/preview', { method: 'POST', body })
export const saveJiraProjects = (body: JiraProjectsChange) =>
  api<SaveResult>('/jira/projects/save', { method: 'POST', body })

export const previewJiraImport = (upload: JiraUploadBatch) =>
  api<JiraImportReport>('/jira/imports/preview', { method: 'POST', body: upload })

/** Upsert by key, then the report rebuilds: Jira and report queries are refetched. */
export function useJiraImport() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (upload: JiraUploadBatch) => api<JiraImport>('/jira/imports', { method: 'POST', body: upload }),
    onSuccess: () =>
      Promise.all([
        qc.invalidateQueries({ queryKey: keys.jira }),
        qc.invalidateQueries({ queryKey: keys.report }),
      ]),
  })
}

// Under the inventory key: service saves change which values are in use.
export const useEnvironments = () =>
  useQuery({ queryKey: [...keys.inventory, 'environments'], queryFn: () => api<Environments>('/settings/environments') })
type EnvironmentsChange = { base_revision: number; values: string[]; service_revisions: Record<string, number> }
export const previewEnvironments = (body: EnvironmentsChange) =>
  api<ChangePreview>('/settings/environments/preview', { method: 'POST', body })
export const saveEnvironments = (body: EnvironmentsChange) =>
  api<SaveResult>('/settings/environments/save', { method: 'POST', body })
export const previewReplaceEnvironment = (body: EnvironmentReplace) =>
  api<ChangePreview>('/settings/environments/replace/preview', { method: 'POST', body })
export const saveReplaceEnvironment = (body: EnvironmentReplace) =>
  api<SaveResult>('/settings/environments/replace/save', { method: 'POST', body })

export const previewDrivers = (body: { base_revision: number; values: string[] }) =>
  api<ChangePreview>('/jira/drivers/preview', { method: 'POST', body })
export const saveDrivers = (body: { base_revision: number; values: string[] }) =>
  api<SaveResult>('/jira/drivers/save', { method: 'POST', body })

// --- Helm (D-27): read-only discovery and adoption drafts ---

export const discoverChart = (body: {
  draft: object
  profile_id: string
  chart_installation_id: string
  values_yaml?: string | null
  manifest_yaml?: string | null
  /** D-44 point 5: an uploaded chart archive (base64), read instead of downloading. */
  archive_base64?: string | null
  archive_name?: string | null
  /** D-44 point 9: bypass the kept read. */
  read_again?: boolean
}) => api<HelmDiscovery>('/helm/discover', { method: 'POST', body })
type ChartTarget = { draft: object; profile_id: string; chart_installation_id: string }
export const keptChartRead = (body: ChartTarget) =>
  api<ChartRead | null>('/helm/kept-read', { method: 'POST', body })
export const adoptChart = (body: HelmAdoptRequest) =>
  api<HelmAdoptResult>('/helm/adopt', { method: 'POST', body })

/** D-76 (M62): an external chart version's images from its archive and Artifact Hub. */
export const chartVersionImages = (body: { product: object; version: string; read_again?: boolean }) =>
  api<ChartVersionImages>('/helm/version-images', { method: 'POST', body })

/** D-86: read one external build's tag now (its digest, then its build steps); read-only. */
export const readFromImage = (body: ImageContentsRequest) =>
  api<ImageContentsProposal>('/images/read', { method: 'POST', body })

/** D-71: the base images a pasted or uploaded Dockerfile names (read-only). */
export const readDockerfile = (body: DockerfileRequest) =>
  api<DockerfileRead>('/images/dockerfile', { method: 'POST', body })

/** D-74 (M60): a compose file's services as containers (read-only; the text is not kept). */
export const readCompose = (body: ComposeRequest) => api<ComposeRead>('/services/compose', { method: 'POST', body })

/** D-73: every catalog build with its contents through the base chain (read-only). */
export const useImageBuilds = () =>
  useQuery({ queryKey: [...keys.inventory, 'image-builds'], queryFn: () => api<CatalogBuild[]>('/images/builds') })

/** D-70: what a known base image's tag says is inside it (read-only). */
export const useImageContents = (body: ImageContentsRequest) =>
  useQuery({
    queryKey: [...keys.inventory, 'image-contents', body],
    queryFn: () => api<ImageContentsProposal>('/images/contents', { method: 'POST', body }),
    enabled: !!body.product_id && !!body.tag.trim(),
    ...keep,
  })
