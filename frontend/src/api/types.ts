// Hand-written mirrors of backend/src/tps/schemas/*. Every band, date, sort order and
// finding here is computed by the backend; the UI only renders it.

export type LifecycleStatus = 'supported' | 'maintenance' | 'extended' | 'eol' | 'unknown'
/** D-79: `open` is No end yet (supported, no end date stated). */
export type SupportEndsBand = 'red' | 'amber' | 'green' | 'gray' | 'open'
/** `green` (Supported) is a list filter with no card (D-53). */
export type SummaryStatus = 'red' | 'amber' | 'update' | 'gray' | 'green' | 'open'
export type CurrencyBand = 'amber' | 'green' | 'gray'
export type SupportEndRule = 'vendor' | 'n-minus-2'
export type FindingCode = 'support_ended' | 'eol' | 'support_ends_soon' | 'extended'
export type FocusRule =
  | 'critical_lifecycle'
  | 'likely_unsupported'
  | 'critical_observability'
  | 'upgrade_work'
export type FocusFactCode =
  | 'business_criticality'
  | 'observability_coverage'
  | 'release_line'
export type ReleaseLineTier = 'quiet' | 'likely_unsupported'
/** Upgrades due (D-53), in urgency order. */
export type UpgradeBand = 'past_end' | 'ends_soon' | 'likely_unsupported' | 'update'
export type LineDecisionStep = 'lifecycle' | 'line_history' | 'product_pattern' | 'thin_history' | 'newest_line'
export type WorkFilter = 'all' | 'feature' | 'maintenance' | 'unplanned' | 'maintenance_unplanned'
export type CompletedWorkSort = 'most_tickets' | 'fewest_tickets' | 'name'
export type PlatformCategory = 'physical' | 'vm' | 'cluster' | 'managed' | 'appliance' | 'local_host' | 'other'
export type PackageType = 'software' | 'helm-chart' | 'image'
/** D-80: the list pages' Updates filter. */
export type UpdateLine = 'same_line' | 'newer_line'
/** D-65: a base image's stage in a multi-stage build. */
export type BaseImageRole = 'final' | 'build'
/** D-73: an image product is pulled from a registry (external) or built by the team (custom). */
export type ImageSource = 'external' | 'custom'

/** D-73: a catalog build, by its image product and tag. D-86: `digest` picks one copy of a tag
 * recorded more than once (absent: the copy listed first). */
export interface BuildRef {
  product_id: string
  tag: string
  digest?: string | null
}
/** D-73: an external build's contents or the software a custom build adds. */
export interface BuildSoftware {
  product_id: string
  version: string | null
  /** An external build's distro (one per build). */
  distro: boolean
  provenance: string
}
export interface BuildStage {
  build: BuildRef
  stage_name: string | null
}
/** D-73: one tag of a catalog image product. Never a report record. */
export interface ImageBuild {
  tag: string
  contents: BuildSoftware[]
  base_build: BuildRef | null
  added_software: BuildSoftware[]
  build_stages: BuildStage[]
  build_date: string | null
  digest: string | null
}
/** D-73: a saved build with its full contents, from the base chain or added (read-only). */
export interface CatalogBuild {
  product_id: string
  image_name: string
  source: ImageSource
  tag: string
  /** D-86: the copy's digest when the image records this tag more than once, else null. */
  digest?: string | null
  /** `9.18 @ sha256:aaa1bbb2ccc3…` for a copy, else the tag. */
  label?: string
  reference: string
  build_date: string | null
  contents: {
    product_id: string
    product_name: string
    version: string | null
    distro: boolean
    origin: 'base' | 'added'
    from_build: string
  }[]
  chain_problem: string | null
}
export type PlatformModel = 'layered' | 'integrated'

/** `/labels`: enum class name → value → display label. */
export type Labels = Record<string, Record<string, string>>

// --- Inventory (schemas/inventory.py) ---

export interface AuditMeta {
  revision: number
  created_by: string
  created_at: string
  updated_by: string
  updated_at: string
}

export interface OperationalAssessment {
  business_criticality: string
  observability_coverage: string
  documentation_coverage: string
  staff_proficiency: string
  single_point_of_failure: string
  notes: string | null
  assessed_at: string | null
}

export interface RuntimeDependency {
  dependency_id: string
  product_id: string
  recorded_version: string | null
  provenance: string
  recorded_lifecycle_phase: LifecycleStatus | null
}

export interface SoftwareInstallation {
  installation_id: string
  product_id: string
  recorded_version: string | null
  provenance: string
  evidence_validity: string
  owner_chart_installation_id: string | null
  chart_context?: string | null
  is_os_layer: boolean
  recorded_lifecycle_phase: LifecycleStatus | null
  runtime_dependencies: RuntimeDependency[]
  assessment: OperationalAssessment
}

/** D-76: a service's own build of one image its chart version deploys. */
export interface ChartImageOverride {
  tag: string
  provenance: string
}

export interface ChartInstallation {
  chart_installation_id: string
  product_id: string
  /** D-76: a catalog version of the chart. */
  chart_version: string
  release_name: string
  namespace: string
  repo_url_override: string | null
  /** D-76: image name in the chart → the service's own build; others run the default. */
  image_builds?: Record<string, ChartImageOverride>
}

/** D-76: an image a chart version deploys by default: its name in the chart, a catalog build. */
export interface ChartVersionImage {
  name: string
  build: BuildRef
  subchart: string | null
}

/** D-76: one version of a Helm chart product in the catalog, with the builds it deploys. */
export interface ChartVersion {
  version: string
  images: ChartVersionImage[]
  release_date: string | null
}

export interface TeamDraft {
  team_id: string
  display_name: string
}
export interface Team extends TeamDraft {
  meta: AuditMeta
}

export interface ManualLifecycleEntry {
  version_line: string
  phase: LifecycleStatus | null
  maintenance_from: string | null
  support_end_date: string | null
  source_url: string | null
  note: string | null
}

export interface SoftwareProductDraft {
  product_id: string
  display_name: string
  purpose: string
  package_type: PackageType
  lifecycle_source: string | null
  release_source: string | null
  extended_support_purchased: boolean
  /** D-36 opt-out: old release lines stay maintained without regular releases. */
  old_lines_maintained: boolean
  /** D-44: the project supports only its newest release line (lifecycle entered by hand). */
  newest_line_only: boolean
  /** Required with `newest_line_only`: the project's support policy. */
  newest_line_policy_url: string | null
  /** D-53: a container orchestration product; the Support roadmap groups platforms by it. */
  orchestration: boolean
  /** D-67: an operating system; pickers offer it first for the OS and a base image's distro. */
  operating_system?: boolean
  manual_lifecycle: ManualLifecycleEntry[]
  chart_repo_url: string | null
  chart_name: string | null
  /** D-65: a container image's repository, such as `docker.io/library/python`. */
  image_repository?: string | null
  /** D-89: the NVD CPE vendor and product (`isc:bind`) vulnerabilities are read for (software only). */
  nvd_cpe?: string | null
  /** D-73: external or custom, and the image's builds (images only). */
  image_source?: ImageSource
  builds?: ImageBuild[]
  /** D-76: a Helm chart's versions (charts only). */
  chart_versions?: ChartVersion[]
  /** D-84: an image's build-step variable per content product (`{bind9: 'BIND9_VERSION'}`). */
  version_variables?: Record<string, string>
  candidate_product_ids: string[]
}
export interface SoftwareProduct extends SoftwareProductDraft {
  meta: AuditMeta
}

export interface PlatformDraft {
  platform_id: string
  display_name: string
  category: PlatformCategory
  platform_model: PlatformModel
  team_id: string
  jira_component: string | null
  installations: SoftwareInstallation[]
  assessment: OperationalAssessment
}
export interface Platform extends PlatformDraft {
  meta: AuditMeta
}

export interface ComponentProfile {
  profile_id: string
  display_name: string
  installations: SoftwareInstallation[]
  /** Helm charts of the set; every instance using it runs them (D-42). */
  chart_installations: ChartInstallation[]
  /** D-74: the containers the set runs, each a name and its image's default build. */
  containers: SetContainer[]
}

/** D-74: a container a software set runs: the Compose service's name and a catalog build. */
export interface SetContainer {
  name: string
  image: BuildRef
}

export interface ServiceInstance {
  instance_id: string
  display_name: string
  hosting_platform_id: string
  component_profile_id: string
  /** One value from the Environments list, or null (D-43). */
  environment: string | null
  /** D-74: its own builds, container name → a tag of that container's image; a container
   * not named runs the set's default build. */
  container_builds: Record<string, string>
}

export type CustomerFacing = 'not_assessed' | 'no' | 'yes'

export interface ServiceDraft {
  service_id: string
  display_name: string
  team_id: string
  jira_component: string | null
  /** D-53: Summary's Customer-facing exposure lists the services marked yes. */
  customer_facing: CustomerFacing
  component_profiles: ComponentProfile[]
  instances: ServiceInstance[]
  assessment: OperationalAssessment
}
export interface Service extends ServiceDraft {
  meta: AuditMeta
}

// --- Changes (schemas/changesets.py) ---

export type TargetType = 'platform' | 'service' | 'software_product' | 'team'
/** Previews also cover settings edited outside the inventory pipeline (D-26). */
/** D-96: risk acceptances go through `/changes` too, outside the inventory records. */
export type ChangeTarget = TargetType | 'risk_acceptance'
export type PreviewTarget = ChangeTarget | 'jira_drivers' | 'jira_projects' | 'environments'
export type Operation = 'upsert' | 'remove'

export interface FieldDiff {
  path: string
  change_type: 'added' | 'modified' | 'removed'
  old_value: unknown
  new_value: unknown
}

export interface ImpactWarning {
  code: string
  severity: 'info' | 'warning' | 'blocking'
  message: string
  affected_ids: string[]
}

export interface SharedProfileChoice {
  profile_id: string
  scope: 'all_instances' | 'this_instance'
  instance_id: string | null
}

export interface ChangeRequest {
  target_type: ChangeTarget
  target_id: string
  operation: Operation
  base_revision: number
  payload: object
  shared_profile_choices: SharedProfileChoice[]
}

export interface ChangePreview {
  target_type: PreviewTarget
  target_id: string
  operation: Operation
  base_revision: number
  diffs: FieldDiff[]
  impacts: ImpactWarning[]
}

/** Catalog bulk removal: previewed together, saved in one transaction. */
export interface RemoveBatchRequest {
  changes: ChangeRequest[]
}
export interface RemoveBatchPreview {
  previews: ChangePreview[]
}
export interface RemoveBatchResult {
  results: SaveResult[]
}

export interface SaveResult {
  target_type: PreviewTarget
  target_id: string
  operation: Operation
  revision: number | null
  preview: ChangePreview
}

export type DuplicateKind = 'platform' | 'service' | 'instance'

export interface DuplicateRequest {
  kind: DuplicateKind
  source_id: string
  instance_id?: string | null
  jira_component: 'shared' | 'separate'
  /** kind 'instance': copy from the editor's draft instead of the saved service. */
  draft?: ServiceDraft
}

export interface DuplicateDraft {
  target_type: 'platform' | 'service'
  target_id: string
  base_revision: number
  draft: PlatformDraft | ServiceDraft
  review_paths: string[]
}

// --- Report (schemas/snapshot.py, schemas/report.py) ---

export interface EvaluatedInstallation {
  installation_id: string
  /** `base_image`: a base image use on the Software and product pages only (never counted). */
  kind: 'software' | 'runtime_dependency' | 'chart' | 'base_image'
  parent_installation_id: string | null
  product_id: string
  product_display_name: string
  recorded_version: string | null
  version_complete: boolean
  provenance: string
  evidence_validity: string
  owner_chart_installation_id: string | null
  is_os_layer: boolean
  /** D-73: inside a build a service runs: the build's reference row. */
  image_installation_id?: string | null
  lifecycle_status: LifecycleStatus
  lifecycle_provider: string | null
  /** Derived lifecycle provenance for the hover (D-44 newest-line policy). */
  lifecycle_note?: string | null
  support_ends_band: SupportEndsBand
  support_end_date: string | null
  support_end_rule: SupportEndRule | null
  currency_band: CurrencyBand
  release_provider: string | null
  update_to: string | null
  /** D-39: both releases are kept; `line_maintained` decided which one is `update_to`. */
  release_line?: string | null
  latest_in_line?: string | null
  newest_stable?: string | null
  /** The grey parentheses: the newest release overall when it isn't the arrow target. */
  newer_line_release?: string | null
  line_maintained?: boolean | null
  update_step?: LineDecisionStep | null
  /** The deciding step in words, for the hover. */
  update_reason?: string | null
  /** D-34: a chart-owned component compares with its chart's newest version, not upstream. */
  update_basis?: 'upstream' | 'chart'
  chart_version?: string | null
  chart_pin?: 'values' | 'manual' | null
  currency_note?: string | null
  /** No chart comparison: where the component's releases are published (information only). */
  releases_url?: string | null
  /** D-49: the update target's release page (or its source's releases page), from the backend. */
  update_to_url?: string | null
  /** D-36: release line activity without lifecycle evidence; a fact, never a band. */
  release_line_activity?: ReleaseLineActivity | null
  /** D-72: a content's newer version comes with its image (never counted on its own). */
  image_update?: ImageUpdate | null
  /** D-72: a base image row (Software page) counted once, unconfirmed. */
  update_unconfirmed?: boolean
  /** D-72: a base image row whose tags were not checked, and why. */
  tags_not_checked?: string | null
  /** D-84: a build row's re-pull of the same tag ships this (`bind9 9.18.50`); no arrow. */
  ships?: string | null
  /** D-85: the tag ships another distro than the one recorded (a note only), and its source. */
  distro_note?: string | null
  distro_note_hover?: string | null
  /** M52: a content's image reference, and with a finding its target through the image. */
  image_reference?: string | null
  image_target?: string | null
  /** D-73: a build's content, from the base chain or added, and the build recording it. */
  build_origin?: 'base' | 'added' | null
  from_build?: string | null
  /** M55: `image_update` comes through the build's base, not the image's newer build. */
  through_base?: boolean
  /** D-79: why Support ends reads No end yet; D-78: a custom chart's rollup from its images. */
  support_note?: string | null
  /** D-78: a custom chart's Lifecycle and Support ends roll up from its images (display only). */
  support_from_images?: boolean
  /** D-81: an image's Software row: the content that sets its support band ("Python 3.12.16"). */
  support_from?: string | null
  /** D-80: a newer release in the installed line, a newer line (either or both). */
  same_line_update?: boolean
  newer_line_update?: boolean
  sort_key: unknown[]
}

export interface ReleaseLineActivity {
  line: string
  last_release: string
  last_release_on: string
  months_since: number
  newest_line: string | null
  newest_release: string | null
  newest_release_on: string | null
  tier: ReleaseLineTier | null
  chip: string | null
  note: string | null
}

/** One confirmed update in a rollup's "N updates" list (D-37). */
export interface UpdateItem {
  installation_id: string
  product_display_name: string
  recorded_version: string | null
  /** Null on an unconfirmed image entry (D-72) and on a newer-line-only item (D-80). */
  update_to: string | null
  update_basis: 'upstream' | 'chart'
  chart_version: string | null
  newer_line_release: string | null
  /** D-72: an image whose tags were not checked while a content has a newer version. */
  unconfirmed?: boolean
  /** M55: a custom build's base with a newer tag: the image to rebuild on it. */
  rebuild_of?: string | null
  /** D-80: an update in the installed release line, a newer release line. */
  same_line?: boolean
  newer_line?: boolean
  /** D-84: no newer tag; a re-pull of the same tag ships this (`bind9 9.18.50`). */
  ships?: string | null
}

export interface RiskSummary {
  lifecycle_status: LifecycleStatus
  support_ends_band: SupportEndsBand
  /** The date of the installation that sets the band (D-37); null when Unknown. */
  earliest_support_end_date: string | null
  has_confirmed_update: boolean
  update_count: number
  updates: UpdateItem[]
  unknown_evidence_count: number
  sort_key: unknown[]
}

export interface EvaluatedPlatform extends RiskSummary {
  platform_id: string
  display_name: string
  category: string
  platform_model: string
  expandable: boolean
  team_id: string
  team_name: string
  jira_component: string | null
  installations: EvaluatedInstallation[]
  assessment: OperationalAssessment
}

/** D-73: the build an instance runs (or its chart deploys) as a reference row. Its support
 * end is the earliest of its contents' (backend); it is never a finding itself. */
export interface EvaluatedBaseImage {
  installation_id: string
  product_id: string
  product_display_name: string
  repository: string | null
  tag: string
  digest: string | null
  /** D-86: `9.18 @ sha256:aaa1bbb2ccc3…` when the image records this tag more than once. */
  build_label?: string | null
  reference: string
  full_reference: string
  content_ids: string[]
  distro_installation_id: string | null
  distro_known: boolean
  lifecycle_status: LifecycleStatus
  support_ends_band: SupportEndsBand
  support_end_date: string | null
  /** D-81: the content that sets the support band ("Python 3.12.16"). */
  support_from?: string | null
  /** D-72: the tag's version currency from its registry's tags; never a finding. */
  currency_band: CurrencyBand
  tag_provider: string | null
  tags_url: string | null
  update_to: string | null
  update_to_pushed_on: string | null
  newer_line_tag: string | null
  newer_line_pushed_on: string | null
  tags_not_checked: string | null
  update_unconfirmed: boolean
  /** D-84: what a re-pull of the same tag ships (`bind9 9.18.50`), from its build steps. */
  ships?: string | null
  /** D-85: the tag ships another distro than the one recorded (a note only), and its source. */
  distro_note?: string | null
  distro_note_hover?: string | null
  line_version?: string | null
  rebuilt: boolean
  /** M51b: the Docker official-images list no longer builds this tag; a note only. */
  no_longer_rebuilt?: boolean
  currency_note: string | null
  /** D-73: a catalog build a service instance runs, and its image's source. */
  build?: boolean
  image_source?: ImageSource | null
  /** M55: a custom build's base build, with its own currency. */
  base?: BuildBase | null
  /** D-73 (M56): a build a Helm chart deploys: its chart, provenance and, when the chart is
   * the reference (D-34), the chart's newest version and the pin. */
  owner_chart_installation_id?: string | null
  provenance?: string | null
  stale?: boolean
  /** D-74: the set's container running this build (`irrd`); null for a chart's build. */
  container?: string | null
  update_basis?: 'upstream' | 'chart'
  chart_version?: string | null
  chart_pin?: 'values' | 'manual' | null
  /** D-76: the image's name in the chart version, and whether the service runs its own build. */
  chart_image?: string | null
  chart_override?: boolean
  /** D-78: the custom chart version whose update already brings this image's newer tag. */
  chart_comes_with?: string | null
  /** D-80: same release line and newer release line facts (none when it comes with the chart). */
  same_line_update?: boolean
  newer_line_update?: boolean
}

/** M55 (D-73): the base under a custom build an instance runs. Counted once on its own
 * (`counted`), not when the image's newer build already runs it (`comes_with`). */
export interface BuildBase {
  installation_id: string
  product_id: string
  image_name: string
  reference: string
  tag: string
  image_source: ImageSource
  lifecycle_status: LifecycleStatus
  support_ends_band: SupportEndsBand
  support_end_date: string | null
  currency_band: CurrencyBand
  tag_provider: string | null
  tags_url: string | null
  update_to: string | null
  newer_line_tag: string | null
  tags_not_checked: string | null
  update_unconfirmed: boolean
  /** D-84: what a re-pull of the base's tag ships. */
  ships?: string | null
  /** D-85: the tag ships another distro than the one recorded (a note only), and its source. */
  distro_note?: string | null
  distro_note_hover?: string | null
  line_version?: string | null
  rebuilt: boolean
  no_longer_rebuilt: boolean
  currency_note: string | null
  rebuild: string | null
  comes_with: string | null
  counted: boolean
  same_line_update?: boolean
  newer_line_update?: boolean
}

/** D-72: what a content's newer version says about its image. */
export type ImageUpdate = 'upgrade_image' | 'no_newer_tag' | 'tags_not_checked'

export interface EvaluatedInstance extends RiskSummary {
  instance_id: string
  display_name: string
  hosting_platform_id: string
  hosting_platform_name: string
  environment: string | null
  component_profile_id: string
  profile_shared_with: string[]
  installations: EvaluatedInstallation[]
  /** D-73: the build it runs and its chart's builds; their contents are in `installations`. */
  base_images?: EvaluatedBaseImage[]
  /** D-74: the containers it runs, in its set's order, each with the build it runs. */
  containers?: EvaluatedContainer[]
  /** D-74: instances with one group share a set and run the same builds (one list of rows). */
  software_group?: string
}

/** D-74: a container an instance runs and the build it runs (its own or the set's default). */
export interface EvaluatedContainer {
  name: string
  reference: string
  own: boolean
  /** The build's reference row in `base_images`. */
  base_image_id: string
  /** Why its contents could not all be read (a build or base missing from the catalog). */
  problem?: string | null
}

export interface EvaluatedService extends RiskSummary {
  service_id: string
  display_name: string
  team_id: string
  team_name: string
  jira_component: string | null
  customer_facing: CustomerFacing
  instances: EvaluatedInstance[]
  assessment: OperationalAssessment
}

export interface ReportRollup {
  red_count: number
  amber_count: number
  green_count: number
  gray_count: number
  open_count: number
  confirmed_update_count: number
}

export interface BuildWarning {
  at: string
  message: string
}

export interface SnapshotTeam {
  team_id: string
  display_name: string
}

export interface SnapshotMeta {
  snapshot_id: string
  assessment_date: string
  generated_at: string
  evidence_refreshed_at: string | null
  build_warnings: BuildWarning[]
  teams: SnapshotTeam[]
}

export interface Finding {
  code: FindingCode
  installation_id: string
  product_id: string
  product_display_name: string
  recorded_version: string | null
  lifecycle_status: LifecycleStatus
  support_ends_band: SupportEndsBand
  support_end_date: string | null
  support_end_rule: SupportEndRule | null
  instance_ids: string[]
  /** Display names of `instance_ids`, same order. */
  instance_names: string[]
  installation_count: number
  /** M52 (D-72): the image it is inside, `postgres:14.3-bullseye`. */
  image_reference?: string | null
  /** M52: the upgrade target through the image, worded by the backend. */
  image_target?: string | null
}

export interface AttentionItem {
  item_type: 'platform' | 'service' | 'software'
  item_id: string
  display_name: string
  findings: Finding[]
}

export interface FocusFact {
  code: FocusFactCode
  value: string
}

export interface FocusSuggestion {
  rule: FocusRule
  facts: FocusFact[]
  findings: Finding[]
}

export interface FocusItem {
  item_type: RecordKind
  item_id: string
  display_name: string
  business_criticality: string
  /** D-63: the record's Documentation, shown on every Where to focus row. */
  documentation_coverage: string
  suggestions: FocusSuggestion[]
}

/** D-51: one finding as a short chip; `text` is the full sentence for the hover. */
export interface FocusChip {
  installation_id: string
  label: string
  support_ends_band: SupportEndsBand
  support_end_date: string | null
  text: string
}

/** D-60: the Likely unsupported versions a row's rules cite, "1 likely unsupported version"; one sentence each for the hover. */
export interface FocusLikely {
  count: number
  text: string
  versions: string[]
}

/** D-57: one platform of a folded Where to focus row, with its own oldest end. */
export interface FocusMember {
  item_id: string
  display_name: string
  oldest_end_date: string | null
  oldest_months: number | null
  oldest_past: boolean
}

/** D-51: one record in Where to focus, under its first rule; or platforms alike folded into one row (D-57). Everything is the backend's. */
export interface FocusRow {
  item_type: RecordKind
  item_id: string
  display_name: string
  business_criticality: string
  rule: FocusRule
  chips: FocusChip[]
  oldest_end_date: string | null
  oldest_months: number | null
  oldest_past: boolean
  /** D-53, D-60 Support: the rules' findings counted by kind, most severe first. */
  why: FocusWhy[]
  /** D-60 Support, after the counts: null when no rule cites a Likely unsupported version. */
  likely_unsupported: FocusLikely | null
  /** D-63: the record's Documentation level on every row ("Basic", "Not assessed"); no rule uses it. */
  documentation: string
  /** D-63: Documentation None or Basic, shown in the warning tone. */
  documentation_thin: boolean
  /** D-60: "None" or "Basic (up/down)" only when a rule cites it. */
  observability: string | null
  /** D-63: the narrow Assessment cell, "Basic obs., Basic docs" (Observability only when cited). */
  assessment_short: string
  /** D-57: a folded row's title, the versions its platforms share ("CentOS 7.9, Docker 26.1"); null for one record. */
  fold_label: string | null
  /** D-57: a folded row's platforms in report order, the first named by the row; empty for one record. */
  members: FocusMember[]
  /** D-91 §4: CVEs In NVD's range on the record's own software (a fold: its first platform's); null without stored reads. */
  cves?: CveCounts | null
  /** D-96: risk acceptances (not Closed) covering a finding on the row; display only. */
  acceptances?: RowAcceptance[]
}

/** D-53: "2 past end", its versions for the hover. */
export interface FocusWhy {
  code: FindingCode
  support_ends_band: SupportEndsBand
  count: number
  text: string
  versions: string[]
}

/** D-51: records whose first rule is `rule`; `record_count` counts every page. */
export interface FocusGroup {
  rule: FocusRule
  record_count: number
  rows: FocusRow[]
}

/** One summary card (D-30); every number is the backend's. */
export interface SummaryCard {
  status: SummaryStatus
  count: number
  total: number
  names: string[]
  more: number
  parts: { kind: 'platform' | 'service' | 'software'; count: number }[]
  /** D-80: Updates available's breakdown (null on the other cards); the parts overlap. */
  same_line_count?: number | null
  newer_line_count?: number | null
}

export interface Page {
  page: number
  page_size: number
  total: number
}

/** D-53: the list pages' Software filter, named by the backend. */
export interface SoftwareFilter {
  product_id: string
  product_display_name: string
  version: string | null
}

export interface PlatformsView {
  meta: SnapshotMeta
  summary: SummaryCard[]
  status: SummaryStatus | null
  criticality: string | null
  software: SoftwareFilter | null
  /** Upgrades due only (D-54): records with upgrade work. */
  upgrades: boolean
  /** D-65: platforms of one category only. */
  category?: PlatformCategory | null
  /** Platforms per category for every filter but Category (the Category chips); unused left out. */
  category_counts?: Partial<Record<PlatformCategory, number>>
  /** D-80: updates in the installed line or a newer line only. */
  updates?: UpdateLine | null
  platform_rollup: ReportRollup
  installation_rollup: ReportRollup
  focus_count: number
  page: Page
  rows: EvaluatedPlatform[]
}

export interface ServicesView {
  meta: SnapshotMeta
  summary: SummaryCard[]
  status: SummaryStatus | null
  criticality: string | null
  software: SoftwareFilter | null
  /** Upgrades due only (D-54): records with upgrade work. */
  upgrades: boolean
  /** D-80: updates in the installed line or a newer line only. */
  updates?: UpdateLine | null
  /** Services marked this way only (rows only). */
  customer_facing?: CustomerFacing | null
  /** Services per Customer-facing value for every filter but it; unused left out (its chips). */
  customer_facing_counts?: Partial<Record<CustomerFacing, number>>
  service_rollup: ReportRollup
  installation_rollup: ReportRollup
  focus_count: number
  page: Page
  rows: EvaluatedService[]
  /** Per service on this page (D-45): software by support-ends band, each product once. */
  software_counts: Record<string, ServiceSoftwareCounts>
}

export interface ServiceSoftwareCounts {
  service: ReportRollup
  instances: Record<string, ReportRollup>
}

/** D-81: a product inside the image a Software usage runs. */
export interface ImageContent {
  installation_id: string
  product_id: string
  name: string
  version: string | null
  lifecycle_status: LifecycleStatus
  support_ends_band: SupportEndsBand
  is_os_layer: boolean
}

export interface SoftwareUsage {
  owner_type: 'platform' | 'instance'
  owner_id: string
  owner_display_name: string
  service_id: string | null
  service_display_name: string | null
  team_id: string
  installation: EvaluatedInstallation
  /** D-81: an image's usage: the products inside it, in order (empty otherwise). */
  contents?: ImageContent[]
}

export interface SoftwareRow {
  product_id: string
  display_name: string
  package_type: string
  /** D-81: the Software page section, from the package type. */
  kind_group?: PackageType
  has_source: boolean
  /** Artifact Hub marks the chart deprecated (D-33); a fact, never a band. */
  chart_deprecated: boolean
  chart_page_url: string | null
  /** D-44: "Supported: newest release line only", the project's policy link. */
  newest_line_policy_url?: string | null
  /** D-67: the catalog marks it Operating system. */
  operating_system?: boolean
  installation_count: number
  most_at_risk: EvaluatedInstallation
  installations: SoftwareUsage[]
}

export interface SoftwareView {
  meta: SnapshotMeta
  summary: SummaryCard[]
  status: SummaryStatus | null
  /** Upgrades due only (D-53): each product keeps its installations that need upgrade work. */
  upgrades: boolean
  /** D-80: each product keeps its installations with an update in that line. */
  updates?: UpdateLine | null
  /** D-80: products of one kind only. */
  kind?: PackageType | null
  /** D-81: products per section in the filtered list, in section order; empty sections left out. */
  kind_counts?: Partial<Record<PackageType, number>>
  installation_rollup: ReportRollup
  focus_count: number
  page: Page
  rows: SoftwareRow[]
}

export interface RecordStatus {
  lifecycle_status: LifecycleStatus
  support_ends_band: SupportEndsBand
  earliest_support_end_date: string | null
  has_confirmed_update: boolean
}

export interface RecordStatuses {
  meta: SnapshotMeta
  platforms: Record<string, RecordStatus>
  services: Record<string, RecordStatus>
}

export interface WorkMixEntry {
  work_type: 'feature' | 'maintenance' | 'unplanned' | 'unspecified'
  count: number
  percent: number
}

export interface CompletedWorkRow {
  record_type: 'service' | 'instance' | 'platform'
  record_id: string
  display_name: string
  team_id: string
  ticket_count: number
  shared_ticket_count: number
  work_mix: WorkMixEntry[]
  participant_count: number
  participants: string[]
  driver_counts: Record<string, number>
  instances: CompletedWorkRow[]
}

export interface CompletedWorkView {
  meta: SnapshotMeta
  work_type: WorkFilter
  /** Kind narrows the table only. */
  kind: FocusKind
  sort: CompletedWorkSort
  /** D-53: Completed work by month for the team; search and work type aside. */
  by_month: WorkByMonth
  rows: CompletedWorkRow[]
}

// --- Evidence (schemas/evidence.py) ---

export type SourceKind = 'lifecycle' | 'release'

export interface SourceResult {
  source: string
  /** `chart`: the newest chart version's declared images (D-34); `config`: what overwritten
   * tags ship, from their build steps (D-84). */
  kind: SourceKind | 'chart' | 'tags' | 'config'
  product_ids: string[]
  ok: boolean
  item_count: number
  message: string | null
  advisory: string | null
  /** How the source was read, e.g. the GitHub releases feed when the API quota ran out (D-33). */
  note: string | null
  /** M71: when it was read, on a result kept from an earlier run; null means the run's own time. */
  refreshed_at?: string | null
  /** D-85: the tags (`product:tag`) whose distro was not read this time, and why; never a failure. */
  distro_not_checked?: string[]
  distro_not_checked_reason?: string | null
}

export interface RefreshRun {
  run_id: string
  started_at: string
  finished_at: string
  created_by: string
  /** M71: the products a refresh of selected products covered; null for the whole catalog. */
  product_ids?: string[] | null
  results: SourceResult[]
  failed_count: number
  advisory_count: number
}

export interface ProviderOption {
  provider: string
  label: string
  kinds: SourceKind[]
  takes_key: boolean
  key_hint: string
  description: string
  key_label: string
  /** D-35: package types it serves, and product fields it fills itself. */
  package_types: PackageType[]
  fills: string[]
  /** Its releases come with its support dates ("Same as support dates"). */
  also_release: boolean
}

export interface EndoflifeMatch {
  name: string
  label: string
}

export interface CheckedLine {
  version_line: string
  support_end_date: string | null
  extended_end_date: string | null
  phase: LifecycleStatus | null
}

export interface SourceCheck {
  ok: boolean
  source: string
  kind: SourceKind
  message: string | null
  line_count: number
  lines: CheckedLine[]
  release_count: number
  newest_releases: string[]
  /** Product fields the source provides (D-35), e.g. Artifact Hub's chart repository. */
  fills: Partial<Record<'chart_repo_url' | 'chart_name', string>>
}

/** D-34 Find sources: one suggested source; the user confirms it. */
export interface SourceCandidate {
  provider: string
  provider_label: string
  key: string | null
  lifecycle_source: string | null
  release_source: string | null
  title: string
  read_from: string | null
  homepage: string | null
  /** The source's own page when `homepage` is the project's site (release-monitoring.org). */
  source_url?: string | null
  latest_version: string | null
  note: string | null
  fills: Partial<Record<'chart_repo_url' | 'chart_name', string>>
}

export interface FindSourcesResult {
  candidates: SourceCandidate[]
  unavailable: string[]
}

/** `from_contents` (D-65): a container image, whose contents carry the evidence. */
export type CatalogRefresh = 'ok' | 'failed' | 'advisory' | 'not_refreshed' | 'no_sources' | 'from_contents'

export interface CatalogEntry {
  product_id: string
  display_name: string
  package_type: string
  lifecycle_source: string | null
  release_source: string | null
  usage_count: number
  /** The product's revision: bulk removal sends it (409 when stale). */
  revision: number
  refresh: CatalogRefresh
  refresh_message: string | null
  /** D-92 §2: a failed product's kept evidence was read then (the oldest kept). */
  kept_from?: string | null
  chart_deprecated: boolean
  chart_page_url: string | null
  /** D-67: the catalog marks it Operating system. */
  operating_system?: boolean
  /** D-87: a container image's section columns (null / 0 otherwise). Copies of a tag count each. */
  image_source?: ImageSource | null
  image_repository?: string | null
  build_count?: number
  /** D-87: a Helm chart's section columns (null / 0 otherwise). */
  chart_source?: ImageSource | null
  chart_reference?: string | null
  version_count?: number
}

// --- Jira (schemas/jira.py) ---

export interface JiraUpload {
  filename: string
  content: string
}

export interface JiraRowIssue {
  row: number
  key: string | null
  severity: 'error' | 'warning'
  message: string
}

export interface UnattributedTicket {
  key: string
  components: string[]
  reason: 'no_components' | 'no_matching_component'
}

export interface UnknownDriver {
  value: string
  ticket_count: number
}

export interface JiraUploadBatch {
  files: JiraUpload[]
}

export interface JiraFileReport {
  filename: string
  row_count: number
  ticket_count: number
  file_errors: string[]
  issues: JiraRowIssue[]
}

/** One combined report for every file of an upload (D-50). */
export interface JiraImportReport {
  files: JiraFileReport[]
  row_count: number
  ticket_count: number
  new_count: number
  updated_count: number
  unchanged_count: number
  unattributed: UnattributedTicket[]
  unknown_drivers: UnknownDriver[]
}

export interface JiraImport {
  import_id: string
  imported_at: string
  created_by: string
  report: JiraImportReport
}

export interface JiraStatus {
  ticket_count: number
  last_import: JiraImport | null
  unattributed: UnattributedTicket[]
  unknown_drivers: UnknownDriver[]
}

export interface JiraDrivers {
  values: string[]
  revision: number
  updated_by: string | null
  updated_at: string | null
}

// Jira projects and the Jira page's guidance (D-50): every query is built by the backend.

export interface JiraProject {
  key: string
  purpose: string | null
}

export interface JiraFieldIds {
  work_type: string | null
  drivers: string | null
  implementors: string | null
}

export interface JiraProjects {
  projects: JiraProject[]
  field_ids: JiraFieldIds
  revision: number
  updated_by: string | null
  updated_at: string | null
}

export interface JiraProjectsChange {
  base_revision: number
  projects: JiraProject[]
  field_ids: JiraFieldIds
}

export type JiraFieldKey = 'work_type' | 'drivers' | 'implementors'

export interface JiraSeen {
  project: string
  last_seen: string | null
}

export interface JiraComponentNeed {
  record_type: 'platform' | 'service'
  record_id: string
  display_name: string
  jira_component: string | null
  seen: JiraSeen[]
  not_seen_in: string[]
}

export interface JiraFieldValue {
  value: string
  seen: JiraSeen[]
  not_seen_in: string[]
}

export interface JiraFieldNeed {
  field: JiraFieldKey
  name: string
  field_type: string
  jql_ref: string
  values: JiraFieldValue[]
}

export interface JiraQuery {
  query_id: string
  title: string
  jql: string
}

export interface JiraExportQuery extends JiraQuery {
  first_day: string
  last_day: string
}

export interface JiraGuide {
  assessment_date: string
  projects: JiraProject[]
  components: JiraComponentNeed[]
  fields: JiraFieldNeed[]
  setup_queries: JiraQuery[]
  quality_queries: JiraQuery[]
  export_queries: JiraExportQuery[]
  export_columns: string[]
}

// --- Helm (schemas/helm.py) ---

export type CandidateStatus =
  | 'matched'
  | 'ambiguous'
  | 'unmatched'
  | 'manual-override'
  | 'build-not-in-catalog'
  | 'not-image'

export interface HelmCandidate {
  candidate_id: string
  source: 'chart' | 'subchart' | 'image' | 'manifest'
  path: string
  name: string
  discovered_version: string | null
  version: string | null
  provenance: string
  product_ids: string[]
  status: CandidateStatus
  note: string | null
  /** D-76: the build the chart runs for this image now (the service's own, else the default). */
  existing_version: string | null
  repository: string | null
  /** M56 (D-73): the candidate names a catalog image; false: its tag is not a build yet. */
  build_in_catalog?: boolean | null
}

/** D-33: what Artifact Hub declares for one chart version. Never an installed version. */
export interface ArtifactHubChart {
  key: string
  version: string
  page_url: string
  deprecated: boolean
  images: string[]
  source_links: string[]
}

/** D-32: a catalog product suggested for components that match no product. */
export interface CatalogSuggestion {
  suggestion_id: string
  candidate_ids: string[]
  found: string
  draft: SoftwareProductDraft
  source: 'endoflife' | 'chart-links' | 'image-path' | 'none'
  source_note: string
  declared: boolean | null
  selected: boolean
  selection_note: string | null
  similar_product_ids: string[]
  similar_note: string | null
  /** D-34: an Anitya project on a clear repository match, offered unticked. */
  anitya_source?: string | null
  anitya_note?: string | null
}

export interface HelmDiscovery {
  chart_installation_id: string
  chart_name: string
  chart_version: string
  app_version: string | null
  archive_url: string
  chart_context: string
  candidates: HelmCandidate[]
  warnings: string[]
  artifacthub: ArtifactHubChart | null
  artifacthub_note: string | null
  suggestions: CatalogSuggestion[]
  /** D-44 point 9: where the result came from. */
  read?: ChartRead | null
}

/** D-44 point 9: a kept chart read (download or upload), or the one just made. */
export interface ChartRead {
  origin: 'download' | 'upload'
  source: string
  read_at: string
  digest: string
  /** The kept copy was used; no archive was read this time. */
  kept: boolean
  note?: string | null
}

export interface AdoptSelection {
  candidate: HelmCandidate
  product_id: string
  version_override?: string | null
  /** D-44 point 5: replace a version entered by hand with the discovered one. */
  use_discovered?: boolean
}

export interface HelmAdoptRequest {
  draft: ServiceDraft
  profile_id: string
  chart_installation_id: string
  selections: AdoptSelection[]
}

/** D-76: the service draft and, when the chart's catalog version gains or changes images, the
 * chart product's draft, each saved through its own preview → save. */
export interface HelmAdoptResult {
  draft: ServiceDraft
  review_paths: string[]
  skipped: string[]
  product?: SoftwareProductDraft | null
  product_base_revision?: number | null
  product_review_paths?: string[]
}

/** D-73: platforms and services; a container image is never a record. */
/** D-76 (M62): an image a chart version deploys, suggested for its catalog record. */
export interface SuggestedChartImage {
  suggestion_id: string
  name: string
  source: 'chart' | 'artifacthub'
  path: string | null
  repository: string
  tag: string | null
  subchart: string | null
  provenance: string
  product_id: string | null
  status: 'ready' | 'recorded' | 'build-not-in-catalog' | 'no-image' | 'ambiguous' | 'no-tag'
  selected: boolean
  note: string | null
}

export interface ChartVersionImages {
  version: string
  read: ChartRead | null
  read_note: string | null
  artifacthub_url: string | null
  artifacthub_note: string | null
  suggestions: SuggestedChartImage[]
}

export type RecordKind = 'platform' | 'service'

// --- Home, the leadership view (D-46): every number from domain/home.py ---

export interface HomeStatusCount {
  status: SummaryStatus
  count: number
  platform_count: number
  service_count: number
}

export interface HomeSummary {
  statuses: HomeStatusCount[]
  record_count: number
  platform_count: number
  service_count: number
  installation_count: number
  dated_installation_count: number
}

export interface RecordRef {
  kind: RecordKind
  record_id: string
  display_name: string
}

/** D-53: one product version (major.minor) in a Support roadmap cell or glance tile. */
export interface RoadmapVersion {
  product_id: string
  product_display_name: string
  version: string | null
  support_ends_band: SupportEndsBand
  support_end_date: string | null
  months_past_end: number | null
  /** Platforms of the row (platform rows), instances (service rows), records (tiles). */
  record_count: number
}

export interface RoadmapQuarter {
  /** Stable column key (D-62): "2027-Q1". */
  key: string
  label: string
  first_day: string
  last_day: string
}

export type RoadmapRowKind = 'service' | 'os' | 'orchestration' | 'other'

export interface RoadmapRow {
  kind: RoadmapRowKind
  /** Service ID, product ID, or `other` (Other platforms). */
  key: string
  label: string
  business_criticality: string | null
  records: RecordRef[]
  /** Service rows: versions with no support date. Platform rows: platforms with any. */
  no_date_count: number
  /** One list per `SupportRoadmap.quarters`. */
  quarters: RoadmapVersion[][]
  later: RoadmapVersion[]
}

/** Support roadmap (D-53, D-54), on Priorities: support ends ahead only; rows with none left out. */
/** Support roadmap sort (D-62): today's order, or each group by its earliest shown end. */
export type RoadmapSort = 'default' | 'soonest'

/** One quarter chip (D-62): every column of the timeline, picked or not. */
export interface RoadmapChip {
  /** "2027-Q1", or `later`. */
  key: string
  label: string
  picked: boolean
}

export interface SupportRoadmap {
  /** Every column in order; none picked means All. */
  chips: RoadmapChip[]
  sort: RoadmapSort
  /** The picked quarters only (every one when none is picked). */
  quarters: RoadmapQuarter[]
  /** The later column is shown. */
  later_shown: boolean
  later_label: string
  services: RoadmapRow[]
  platforms: RoadmapRow[]
  /** Platforms in any row. */
  platform_count: number
  /** Services with a row. */
  service_count: number
}

/** Roadmap at a glance (D-53), on Summary: records, each once. */
export interface GlanceTile {
  kind: 'past_end' | 'quarter' | 'later'
  /** The Support roadmap column it opens (D-62); none for Past end. */
  key: string | null
  label: string
  record_count: number
  platform_count: number
  service_count: number
  versions: RoadmapVersion[]
}

export interface WorkMonth {
  month: string
  ticket_count: number
  work_mix: WorkMixEntry[]
}

export interface WorkQuarter {
  first_month: string
  last_month: string
  ticket_count: number
  unplanned_count: number
  unplanned_percent: number
}

export interface WorkByMonth {
  first_month: string
  last_month: string
  ticket_count: number
  months: WorkMonth[]
  quarters: WorkQuarter[]
}

/** A product version in a Customer-facing exposure hover (D-53). */
export interface ExposureVersion {
  name: string
  support_ends_band: SupportEndsBand
  support_end_date: string | null
  /** The hover sentence, worded by the backend (M52 names an image). */
  text: string
}

/** A host platform of a customer-facing service, with its own status only. */
export interface ExposureHost {
  platform_id: string
  display_name: string
  support_ends_band: SupportEndsBand
  /** Its own software past the support end, oldest end first. */
  past_end: ExposureVersion[]
}

/** One customer-facing service: its own software beside its hosts', never combined. */
export interface ExposureRow {
  service_id: string
  display_name: string
  business_criticality: string
  support_ends_band: SupportEndsBand
  /** D-100: the band and count Service software's Support shows (No end yet read as Supported). */
  support_shown_band?: SupportEndsBand
  support_shown_count?: number
  software: ReportRollup
  /** Each own product once, most at risk first. */
  versions: ExposureVersion[]
  hosts: ExposureHost[]
  host_past_end_count: number
  /** D-91 §3: CVEs In NVD's range on its own software and on its hosts' own software. */
  own_cves: CveCounts | null
  host_cves: CveCounts | null
}

/** D-91 §3: counted (in range, exploited, Can't tell apart), not_read (mapped, never read),
 *  not_checked (no product mapped) or no_software (nothing runs there). */
export type CveCountStatus = 'counted' | 'not_read' | 'not_checked' | 'no_software'

export interface CveCounts {
  /** The Vulnerabilities page's `where` for these counts. */
  where: string
  status: CveCountStatus
  in_range: number
  exploited: number
  exploited_ids: string[]
  cant_tell: number
  cant_tell_ids: string[]
  not_checked: number
  not_checked_names: string[]
  not_read: number
  read_at: string | null
  /** D-92 §2: products here whose last read failed; their older CVEs are kept. */
  failed?: FailedRead[]
  /** D-95: a service's operating systems, not counted here. */
  os_left_out?: OsLeftOut[]
  /** D-95: the backend's sentence for the hover ("Not counted: Debian 12, the OS of a container image (24 in range, 17 exploited)."). */
  os_left_out_note?: string | null
}

/** D-95: an operating system a service's CVE counts leave out, with what it would add. */
export interface OsLeftOut {
  product_id: string
  name: string
  place: 'image' | 'instance' | 'both'
  read: boolean
  in_range: number
  exploited: number
}

/** D-92 §2: a product whose last NVD read failed; kept_from is the read kept (null: never read). */
export interface FailedRead {
  display_name: string
  message: string | null
  kept_from: string | null
}

/** D-92 §1, §3: when Summary's sources were last read, and a failed rebuild. */
export interface ReadDates {
  evidence: string | null
  vulnerabilities: string | null
  jira: string | null
  rebuild_failed: boolean
  rebuild_warning: string | null
}

/** Customer-facing exposure (Yes) or Internal-facing exposure (No, D-91 §2). */
export interface CustomerFacingExposure {
  /** By criticality, then the service's own status. */
  rows: ExposureRow[]
  service_count: number
  not_assessed_count: number
}

/** D-98: a Risk by criticality cell's shade on the risk matrix. */
export type MatrixBand = 'low' | 'moderate' | 'high' | 'extreme'

/** D-53: records of one criticality in one support-ends band. */
export interface RiskCell {
  band: SupportEndsBand
  /** D-98: null in the Not assessed row. */
  matrix_band: MatrixBand | null
  count: number
  platform_count: number
  service_count: number
}

export interface RiskRow {
  business_criticality: string
  /** D-98: No end yet, Supported, Unknown, Ends soon, EOL (risk rising to the right). */
  cells: RiskCell[]
  count: number
}

/** Summary (D-53). */
export interface HomeView {
  meta: SnapshotMeta
  summary: HomeSummary
  /** Critical, High, Moderate, Low, then Not assessed. */
  risk_by_criticality: RiskRow[]
  /** Past end, the roadmap's four quarters, then later. */
  glance: GlanceTile[]
  /** D-53: the latest three-month group and the one before, each ticket once. */
  unplanned: UnplannedWork
  /** Teams with records, most EOL then Ends soon records first, Unassigned last. */
  by_team: TeamRow[]
  /** D-53: services marked customer-facing. */
  customer_facing: CustomerFacingExposure
  /** D-91 §2: services with Customer-facing No. */
  internal_facing: CustomerFacingExposure
  read_dates: ReadDates
}

export interface UnplannedWork {
  latest: WorkQuarter
  previous: WorkQuarter
}

export interface TeamRecordRef {
  kind: RecordKind
  record_id: string
  display_name: string
}

/** One By team row (D-53); a ticket counts once per team it is attributed to. */
export interface TeamRow {
  team_id: string
  display_name: string
  record_count: number
  platform_count: number
  service_count: number
  eol_count: number
  ends_soon_count: number
  /** The latest three-month group's tickets for the team. */
  work: WorkQuarter
  /** Unassigned only: its records by name. */
  records: TeamRecordRef[]
}

/** D-53: Missing data's counts for the team. */
export interface DataGaps {
  support_dates: number
  criticality: number
  other_dimensions: number
  jira_component: number
  /** D-73: builds services run with no content marked as the distro. */
  base_image_distro?: number
  total: number
  /** D-91 §4: products the team's records run with no CPE set; not in `total` (they link to Not checked). */
  vulnerabilities_not_checked?: number
}

/** Priorities (D-53). */
export interface PrioritiesView {
  meta: SnapshotMeta
  /** The team's platforms and services. */
  record_count: number
  gaps: DataGaps
  /** "Show all N": every record, paged at `focus_page.page_size`; otherwise the first 5. */
  focus_expanded: boolean
  /** D-99: the Rows per page choices once expanded (10, 25, 50). */
  focus_page_sizes?: number[]
  /** Kind (D-54): narrows Where to focus before its counts and paging. */
  focus_kind: FocusKind
  /** Search (D-61), as the backend applied it. */
  focus_q: string
  /** Rule chip (D-61): one first rule's group. */
  focus_rule: FocusRule | null
  /** Exploited in range (D-91 §4): only records with a KEV CVE In NVD's range on their own software. */
  focus_exploited?: boolean
  /** Records the chip would leave (before it, after the other filters). */
  focus_exploited_count?: number
  /** Records on view across every focus page (D-51). */
  focus_count: number
  /** Rows on view across every focus page: folded platforms count once (D-57). `focus_page` pages these. */
  focus_row_count: number
  focus_page: Page
  focus_groups: FocusGroup[]
  roadmap: SupportRoadmap
  /** D-96: the Accepted risk panel (team only). */
  accepted_risk?: AcceptedRiskPanel | null
  /** Records with upgrade work (the list pages' Upgrades due filter), whatever their rule. */
  upgrade_platform_count: number
  upgrade_service_count: number
}

export type FocusKind = 'all' | 'platform' | 'service'

export interface PrioritiesParams {
  team_id?: string
  focus_page?: number
  focus_expanded?: boolean
  /** D-99: Rows per page once expanded. */
  focus_page_size?: number
  focus_kind?: FocusKind
  focus_q?: string
  focus_rule?: FocusRule
  /** D-91 §4: Exploited in range. */
  focus_exploited?: boolean
  /** Comma-separated column keys (D-62). */
  roadmap_quarters?: string
  roadmap_sort?: RoadmapSort
}

// --- Record detail pages (D-29) ---

export interface HostedInstance {
  service_id: string
  service_display_name: string
  instance_id: string
  instance_display_name: string
  lifecycle_status: LifecycleStatus
  support_ends_band: SupportEndsBand
}

export interface PlatformDetail {
  meta: SnapshotMeta
  platform: EvaluatedPlatform
  findings: Finding[]
  focus: FocusSuggestion[]
  work: CompletedWorkRow
  hosted: HostedInstance[]
}

/** A host platform with its own software, for the OBOM (D-50); never counted for the service. */
export interface ObomHost {
  platform_id: string
  display_name: string
  category: string
  installations: EvaluatedInstallation[]
}

export interface ServiceDetail {
  meta: SnapshotMeta
  service: EvaluatedService
  findings: Finding[]
  focus: FocusSuggestion[]
  work: CompletedWorkRow
  hosts: ObomHost[]
}

export interface ProductDetail {
  meta: SnapshotMeta
  product: SoftwareRow
  findings: Finding[]
}

// --- Environments list (D-43) ---

export interface EnvironmentInstance {
  service_id: string
  service_name: string
  instance_id: string
  instance_name: string
}

export interface EnvironmentUse {
  value: string
  on_list: boolean
  instances: EnvironmentInstance[]
}

export interface Environments {
  values: string[]
  revision: number
  updated_by: string | null
  updated_at: string | null
  in_use: EnvironmentUse[]
  service_revisions: Record<string, number>
}

export interface EnvironmentReplace {
  from_value: string
  to_value: string
  service_revisions: Record<string, number>
}

// --- Missing data (D-48) ---

export interface MissingDatesVersion {
  product_id: string
  product_display_name: string
  version: string | null
  has_source: boolean
  installation_count: number
  records: RecordRef[]
}

export interface MissingAssessment {
  kind: RecordKind
  record_id: string
  display_name: string
  team_name: string
  business_criticality: string
  not_assessed: string[]
}

export interface MissingJira {
  kind: RecordKind
  record_id: string
  display_name: string
  team_name: string
}

/** count: items shown after the search; total: before it. */
export interface MissingGroupCount {
  count: number
  total: number
}

export interface MissingDataView {
  meta: SnapshotMeta
  q: string | null
  support_dates: MissingGroupCount & {
    installation_count: number
    installation_total: number
    versions: MissingDatesVersion[]
  }
  criticality: MissingGroupCount & { records: MissingAssessment[] }
  other_dimensions: MissingGroupCount & { records: MissingAssessment[] }
  jira_component: MissingGroupCount & { records: MissingJira[] }
  /** D-53: services with Customer-facing Not assessed. */
  customer_facing: MissingGroupCount & { records: MissingJira[] }
  /** D-65: base images with no content marked as their distro. */
  base_image_distro: MissingGroupCount & { records: MissingBaseImage[] }
  /** D-92 §2: evidence not updated by the last refresh that covered its product. */
  evidence_kept?: MissingGroupCount & { items: KeptEvidence[] }
}

/** D-92 §2: a source whose read failed kept these items from an earlier read. */
export interface KeptEvidence {
  product_id: string
  display_name: string
  package_type: string
  kind: 'lifecycle' | 'release' | 'chart' | 'tags' | 'config'
  source: string
  kept_from: string
  failed_at: string
  message: string | null
}

export interface MissingBaseImage {
  /** The service running the build (once per software set). */
  record_id: string
  display_name: string
  team_name: string
  /** The service instances running it (one software set). */
  instance_names: string[]
  /** The image, for the Catalog link to its Builds. */
  product_id: string
  tag: string
  reference: string
  /** D-74: the set's container running it; null for a build a chart deploys. */
  container?: string | null
}

/** D-70: one content a known base image's tag suggests (backend `domain/image_contents.py`). */
export interface ContentProposal {
  name: string
  version: string
  distro: boolean
  reason: string
  product_id: string | null
  product_name: string | null
  state: 'new' | 'inside' | 'differs' | 'not_in_catalog'
  existing_installation_id: string | null
  existing_version: string | null
  lifecycle_source: string
}

/** D-84: a content's version as the tag's build steps state it, read on Refresh evidence. */
export interface ConfigProposal {
  product_id: string | null
  product_name: string
  version: string
  variable: string
  instruction: 'ARG' | 'ENV'
  reason: string
  /** D-86: `new`, a catalog product not inside the build yet, which ticking adds; `not_in_catalog`, a variable no product matches (no `product_id`), never ticked. */
  state: 'differs' | 'inside' | 'new' | 'not_in_catalog'
  existing_installation_id: string | null
  existing_version: string | null
  newer: boolean
}

/** D-86: Read from image's result: the tag's current digest, or a message in place. */
export interface ImageRead {
  digest: string | null
  provider_name: string | null
  read_at: string | null
  message: string | null
}

export interface ImageContentsProposal {
  repository: string | null
  tag: string
  known: boolean
  proposals: ContentProposal[]
  notes: string[]
  /** D-84: what the tag's build steps state of its contents, and a more precise tag to pin. */
  read_from_image?: ConfigProposal[]
  pin?: { tag: string; reason: string } | null
  /** D-85: the distro the tag ships, to tick, or a note when a marked distro differs. */
  distro?: DistroProposal | null
  distro_note?: string | null
  distro_note_hover?: string | null
  /** D-86: Read from image's result (absent for the stored reading's suggestions). */
  image_read?: ImageRead | null
}

/** D-85: the distro read from Docker's official-images list or the image's build steps. */
export interface DistroProposal extends ContentProposal {
  source: 'official_images' | 'build_steps'
  /** "Debian 13 from Docker's official-images list (3.12.16-slim-trixie, …)" */
  hover: string
}

/** D-71: one FROM line of a Dockerfile as a base image to tick (backend `domain/dockerfile.py`). */
export interface DockerfileReference {
  line: number
  written: string
  stage_index: number
  stage_name: string | null
  kind: 'image' | 'scratch' | 'stage' | 'unresolved'
  reference: string | null
  repository: string | null
  pull_name: string | null
  tag: string | null
  digest: string | null
  registry: string | null
  role: BaseImageRole | null
  product_id: string | null
  product_name: string | null
  state: 'new' | 'inside' | 'differs' | 'not_in_catalog' | 'no_image'
  existing_installation_id: string | null
  existing_tag: string | null
  note: string | null
}

export interface DockerfileRead {
  references: DockerfileReference[]
  notes: string[]
}

export interface DockerfileRequest {
  text: string
  base_images: { installation_id: string; product_id: string; tag: string; role: BaseImageRole; stage_name: string | null }[]
}

/** D-74 (M60): one compose file service as a container to tick (backend `domain/compose.py`). */
export interface ComposeService {
  name: string
  written: string | null
  image: string | null
  repository: string | null
  pull_name: string | null
  tag: string | null
  digest: string | null
  registry: string | null
  product_id: string | null
  product_name: string | null
  state: 'new' | 'inside' | 'differs' | 'not_in_catalog' | 'tag_not_build' | 'built_here' | 'unread'
  existing: BuildRef | null
  note: string | null
}

export interface ComposeRead {
  services: ComposeService[]
  notes: string[]
}

export interface ComposeRequest {
  text: string
  containers: SetContainer[]
}

export interface ImageContentsRequest {
  product_id: string
  /** The draft's typed repository (read before the image is saved). */
  repository?: string | null
  tag: string
  contents: { installation_id: string; product_id: string; recorded_version: string | null; is_os_layer: boolean }[]
  /** D-84: the draft's build-step variable per content; omitted, the saved product's. */
  version_variables?: Record<string, string>
  /** D-85: the draft build's recorded digest (a reading of another digest is a note). */
  digest?: string | null
}

// --- Assessments (D-82): counts and rows from domain/assessments.py; nothing computed here.

export type AssessmentRating = 'observability' | 'documentation' | 'proficiency' | 'spof'
export type AssessmentSort = 'default' | 'assessed'

export interface CoverageCell {
  /** The rating's level (its enum value), Not assessed last. */
  level: string
  count: number
}

/** One rating's records per level, for every filter but the rating-and-level one. */
export interface CoverageRow {
  rating: AssessmentRating
  cells: CoverageCell[]
}

export interface AssessmentRow {
  record_type: 'platform' | 'service'
  record_id: string
  display_name: string
  team_id: string
  team_name: string
  business_criticality: string
  observability: string
  documentation: string
  proficiency: string
  spof: string
  /** None or Basic (D-60, D-63): the warning tone. */
  observability_thin: boolean
  documentation_thin: boolean
  /** null: "Never". */
  assessed_at: string | null
}

export interface AssessmentsView {
  meta: SnapshotMeta
  kind: FocusKind
  q: string
  criticality: string | null
  rating: AssessmentRating | null
  level: string | null
  sort: AssessmentSort
  /** Records for the filters before rating and level. */
  record_count: number
  coverage: CoverageRow[]
  page: Page
  rows: AssessmentRow[]
}

export interface AssessmentsParams {
  team_id?: string
  kind?: FocusKind
  criticality?: string
  q?: string
  rating?: AssessmentRating
  level?: string
  sort?: AssessmentSort
  page?: number
}

// --- D-89: Vulnerabilities (NVD, CISA KEV, FIRST EPSS) ---

export type Severity = 'low' | 'medium' | 'high' | 'critical'

export interface CvssScore {
  version: string
  score: number
  source: string | null
  primary: boolean
}
export interface KevEntry {
  cve_id: string
  date_added: string
  due_date: string | null
  ransomware: boolean
}
export interface EpssScore {
  cve_id: string
  probability: number
  percentile: number
  scored_on: string | null
}
export interface VulnerabilityRecord {
  cve_id: string
  url: string
  published: string
  description: string
  score: CvssScore | null
  severity: Severity | null
  kev: KevEntry | null
  epss: EpssScore | null
  affected: string[]
  /** D-90: NVD's vulnerable matches; null for a record kept before they were stored. */
  ranges: CpeRange[] | null
}
export interface CpeRange {
  criteria: string
  start_including: string | null
  start_excluding: string | null
  end_including: string | null
  end_excluding: string | null
}
/** D-90: In NVD's range, Outside NVD's range, Can't tell. */
export type RangeState = 'in_range' | 'outside' | 'cant_tell'
export interface InstallationRange {
  installation_id: string
  owner_type: 'platform' | 'instance'
  record: string
  instance: string | null
  version: string | null
  read_from_image: boolean
  state: RangeState
  reason: string | null
}
export interface ShownCve extends VulnerabilityRecord {
  state: RangeState
  installations: InstallationRange[]
}
export interface VulnerabilityRow {
  product_id: string
  display_name: string
  cpe: string
  operating_system: boolean
  services: string[]
  platforms: string[]
  advisory_count: number
  exploited_count: number
  critical_count: number
  highest_score: number | null
  highest_severity: Severity | null
  newest: string | null
  read_at: string | null
  failed: string | null
  not_yet_scored: number
  installation_count: number
  in_range_installations: number
  outside_count: number
  kev_outside: string[]
  cves: ShownCve[]
  /** D-95: under a `service:` filter, an OS Summary and Where to focus leave out of the service's counts. */
  left_out_of_service?: boolean
}
export interface NotCheckedRow {
  product_id: string
  display_name: string
  operating_system: boolean
  services: string[]
  platforms: string[]
}
export interface ProductReadResult {
  product_id: string
  display_name: string
  cpe: string | null
  status: 'ok' | 'failed' | 'not_mapped'
  message: string | null
  kept_count: number
  not_yet_scored: number
  read_count: number
}
export interface VulnerabilityRun {
  run_id: string
  started_at: string
  finished_at: string | null
  created_by: string
  status: 'running' | 'done' | 'stopped'
  product_ids: string[] | null
  total: number
  done: number
  current: string | null
  results: ProductReadResult[]
  failed_count: number
  note: string | null
}
export interface VulnerabilitiesView {
  rows: VulnerabilityRow[]
  not_checked: NotCheckedRow[]
  run: VulnerabilityRun | null
  window_months: number
  floor: Severity
  in_scope: number
  mapped_count: number
  exploited_rows: number
  critical_rows: number
  q: string | null
  exploited: boolean
  critical: boolean
  outside: boolean
  outside_cves: number
  /** D-91 §5: the record filter. */
  where: WhereFilter | null
  /** D-95: under a `service:` filter, the backend's sentence naming the OS rows left out of the service's counts. */
  left_out_note?: string | null
}
export interface WhereFilter {
  /** As in the URL: "service:irrd", "hosts:irrd". */
  value: string
  kind: 'service' | 'platform' | 'hosts'
  record_id: string
  /** The chip: "Service: IRRd", "Hosts of IRRd". */
  label: string
}
export interface VulnerabilitiesParams {
  q?: string
  exploited?: boolean
  critical?: boolean
  outside?: boolean
  where?: string
}
export interface CpeCandidate {
  cpe: string
  part: 'a' | 'o' | 'h'
  title: string
  entries: number
  exact: boolean
}
export interface CpeCandidates {
  query: string
  candidates: CpeCandidate[]
  message: string | null
}

// --- D-96: risk acceptances (schemas/acceptances.py, acceptance_views.py) ---
// States, placement and counts are the backend's (domain/acceptances.py); never computed here.

export type AcceptanceState = 'active' | 'ended' | 'closed'
export type AcceptanceFindingType = 'support' | 'likely_unsupported'
export type AcceptedAs = FindingCode | 'likely_unsupported'

/** A covered finding: record, finding type and the product's release line, never the code. */
export interface FindingKey {
  record_kind: RecordKind
  record_id: string
  finding_type: AcceptanceFindingType
  product_id: string
  line: string
}

/** The `/changes/preview` payload for target `risk_acceptance`. */
export interface RiskAcceptanceDraft {
  acceptance_id: string
  name: string
  reason: string
  accepted_until: string
  findings: FindingKey[]
}

export interface AcceptableFinding {
  key: FindingKey
  code: AcceptedAs
  record_name: string
  team_id: string | null
  label: string
  text: string
  support_ends_band: SupportEndsBand | null
  support_end_date: string | null
  /** Acceptances (not Closed) already covering it, by name. */
  accepted_by: string[]
}

export interface AcceptableFindings {
  meta: SnapshotMeta
  findings: AcceptableFinding[]
  unknown: string[]
}

export interface AcceptanceFinding {
  key: FindingKey
  record_name: string
  label: string
  /** False: No longer needed (the finding is gone). */
  present: boolean
  code: AcceptedAs | null
  accepted_as: AcceptedAs
  text: string
  accepted_while: string | null
}

export interface AcceptanceHistory {
  revision: number
  accepted_until: string
  reason: string
  findings: string[]
  saved_by: string
  saved_at: string
}

export interface AcceptanceSummary {
  acceptance_id: string
  name: string
  reason: string
  accepted_until: string
  state: AcceptanceState
  /** "Accepted until 2027-06-30", "Acceptance ended …", "Closed". */
  text: string
  finding_count: number
  present_count: number
  no_longer_needed_count: number
  record_count: number
  team_ids: string[]
  renewals: number
  first_accepted: string
  created_by: string
  updated_by: string
  updated_at: string
  revision: number
}

export interface AcceptanceDetail extends AcceptanceSummary {
  meta: SnapshotMeta
  findings: AcceptanceFinding[]
  /** Earlier versions, newest first. */
  history: AcceptanceHistory[]
}

export interface AcceptanceList {
  meta: SnapshotMeta
  q: string
  state: AcceptanceState | null
  team_id: string | null
  /** Acceptances for the team before the search and State. */
  total: number
  /** Counts after the search, per state. */
  states: { state: AcceptanceState; count: number }[]
  items: AcceptanceSummary[]
}

/** Where to focus: an acceptance covering a finding on the row (display only). */
export interface RowAcceptance {
  acceptance_id: string
  name: string
  reason: string
  accepted_until: string
  state: 'active' | 'ended'
  text: string
  created_by: string
  updated_by: string
  renewals: number
  first_accepted: string
  record_ids: string[]
  covered: string[]
  others: string[]
}

export interface AcceptedRiskRow {
  acceptance_id: string
  name: string
  accepted_until: string
  state: 'active' | 'ended'
  column_key: string
  text: string
  present_count: number
  record_count: number
}

export interface AcceptedRiskPanel {
  /** `ended`, the four quarters ("2027-Q1"), then `later`. */
  columns: { key: string; label: string }[]
  rows: AcceptedRiskRow[]
  active_count: number
  ended_count: number
}
