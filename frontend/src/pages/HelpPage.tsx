import { useEffect, useState, type ReactNode } from 'react'
import { useLocation } from 'react-router'

import { useLabels } from '@/api/queries'
import type { SupportEndsBand } from '@/api/types'
import { PageHeader, SearchInput } from '@/components/page/Page'
import { StatusBadge } from '@/components/report/Status'
import { BAND_TONE } from '@/components/report/statusTone'
import { ABBREVIATIONS, TERMS, termAnchor, type TermId } from '@/components/report/terms'
import {
  HELP_GROUPS,
  HELP_SECTIONS,
  HELP_SUBSECTIONS,
  type HelpSection,
  type HelpSubsection,
  type HelpTopic,
} from '@/components/report/tooltips'
import { Button } from '@/components/ui/button'
import { cn } from '@/lib/utils'

/**
 * "How to read the report" (D-49): the rest of what the tooltips leave out, one section per
 * topic with an anchor the tooltips link to. It describes the backend's rules in words and
 * computes nothing. Reached from tooltips and the sidebar footer, never the sidebar itself.
 * M70: each section opens with a short answer; Container images and builds is split into
 * anchored parts; the contents are grouped and, from 1280, stay in view beside the text with
 * the section being read marked; Terms can be filtered.
 */
export function HelpPage() {
  const { hash } = useLocation()
  // A tooltip link lands on its section: the router doesn't scroll to a hash by itself.
  useEffect(() => {
    const id = decodeURIComponent(hash.replace(/^#/, ''))
    if (id) document.getElementById(id)?.scrollIntoView?.()
  }, [hash])
  const current = useCurrentSection()

  return (
    <div className="flex flex-col gap-6">
      <PageHeader title="How to read the report" />
      {/* The text takes the page's width, the contents pinned at the right from 1280;
          paragraphs keep a readable 96ch measure, tables and term lists use the full width. */}
      <div className="grid gap-6 xl:grid-cols-[minmax(0,1fr)_16rem] xl:gap-10">
        <Contents current={current} />
        <div className="flex min-w-0 flex-col gap-6 xl:col-start-1 xl:row-start-1 [&_dd]:max-w-[96ch] [&_p]:max-w-[96ch]">
          <Versions />
          <Statuses />
          <Lifecycle />
          <ReleaseLine />
          <ReadDates />
          <SoftwareSets />
          <BaseImages />
          <WhereToFocus />
          <SupportRoadmapSection />
          <RiskAcceptanceSection />
          <UpgradesDueSection />
          <UnplannedWorkSection />
          <CustomerFacingSection />
          <AssessmentsSection />
          <VulnerabilitiesSection />
          <TermsSection />
        </div>
      </div>
    </div>
  )
}

const SUBSECTIONS_OF = (id: HelpTopic) =>
  (Object.keys(HELP_SUBSECTIONS) as HelpSubsection[]).filter((k) => HELP_SUBSECTIONS[k].parent === id)

/** M70: the grouped contents; a plain list above the text, beside it and sticky from 1280. */
function Contents({ current }: { current: HelpSection | null }) {
  const parent = current && current in HELP_SUBSECTIONS ? HELP_SUBSECTIONS[current as HelpSubsection].parent : current
  const link = (id: HelpSection, title: string, sub = false) => {
    const on = id === current || id === parent
    return (
      <a
        href={`#${id}`}
        aria-current={id === current ? 'location' : undefined}
        className={cn(
          'block text-primary hover:underline xl:border-l-2 xl:pl-2',
          on ? 'xl:border-primary xl:font-medium' : 'xl:border-transparent',
          sub && 'text-xs',
        )}
      >
        {title}
      </a>
    )
  }
  return (
    <nav
      aria-label="On this page"
      className="text-sm xl:sticky xl:top-6 xl:col-start-2 xl:row-start-1 xl:max-h-[calc(100vh-3rem)] xl:self-start xl:overflow-y-auto"
    >
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-1">
        {HELP_GROUPS.map((g) => (
          <div key={g.title} className="flex flex-col gap-1">
            <p id={`toc-${g.title.toLowerCase().replaceAll(' ', '-')}`} className="text-xs font-medium text-text-muted">
              {g.title}
            </p>
            <ul aria-labelledby={`toc-${g.title.toLowerCase().replaceAll(' ', '-')}`} className="flex flex-col gap-1">
              {g.sections.map((id) => {
                const subs = SUBSECTIONS_OF(id)
                return (
                  <li key={id}>
                    {link(id, HELP_SECTIONS[id])}
                    {subs.length > 0 && (
                      // The parts show beside the text, where there is room; above it they'd double the list.
                      <ul className="mt-1 hidden flex-col gap-1 pl-3 xl:flex">
                        {subs.map((k) => (
                          <li key={k}>{link(k, HELP_SUBSECTIONS[k].title, true)}</li>
                        ))}
                      </ul>
                    )}
                  </li>
                )
              })}
            </ul>
          </div>
        ))}
      </div>
    </nav>
  )
}

/** M70: the section or part being read: the last one whose top has passed the top third. */
function useCurrentSection(): HelpSection | null {
  const [current, setCurrent] = useState<HelpSection | null>(null)
  useEffect(() => {
    const ids = [...(Object.keys(HELP_SECTIONS) as HelpSection[]), ...(Object.keys(HELP_SUBSECTIONS) as HelpSection[])]
    const update = () => {
      const line = window.innerHeight / 3
      let best: { id: HelpSection; top: number } | null = null
      for (const id of ids) {
        const top = document.getElementById(id)?.getBoundingClientRect().top
        if (top === undefined || top > line) continue
        // The latest heading above the line wins; a part beats its section when both have passed.
        if (!best || top >= best.top) best = { id, top }
      }
      setCurrent(best?.id ?? null)
    }
    update()
    window.addEventListener('scroll', update, { passive: true })
    window.addEventListener('resize', update)
    return () => {
      window.removeEventListener('scroll', update)
      window.removeEventListener('resize', update)
    }
  }, [])
  return current
}

/** A section: its heading, the short answer in one or two sentences, then the detail. */
function Section({ id, lead, children }: { id: HelpTopic; lead: ReactNode; children?: ReactNode }) {
  return (
    <section aria-labelledby={`${id}-heading`} id={id} className="scroll-mt-6 flex flex-col gap-2 border-t pt-4 text-sm">
      <h2 id={`${id}-heading`} className="text-base font-semibold">
        {HELP_SECTIONS[id]}
      </h2>
      <p className="font-medium">{lead}</p>
      {children}
    </section>
  )
}

/** M70: one anchored part of a long section. */
function Part({ id, children }: { id: HelpSubsection; children: ReactNode }) {
  return (
    <section aria-labelledby={`${id}-heading`} id={id} className="scroll-mt-6 flex flex-col gap-2 pt-2">
      <h3 id={`${id}-heading`} className="font-medium">
        {HELP_SUBSECTIONS[id].title}
      </h3>
      {children}
    </section>
  )
}

function Terms({ items }: { items: [ReactNode, ReactNode][] }) {
  return (
    <dl className="grid grid-cols-[max-content_1fr] gap-x-4 gap-y-2">
      {items.map(([term, desc], n) => (
        <div key={n} className="contents">
          <dt className="font-medium">{term}</dt>
          <dd className="text-text-muted">{desc}</dd>
        </div>
      ))}
    </dl>
  )
}

const Mono = ({ children }: { children: ReactNode }) => <span className="font-mono text-xs">{children}</span>

function Versions() {
  return (
    <Section
      id="versions"
      lead="The Version column shows the recorded version and, after an arrow, a confirmed newer stable release; grey parentheses name a newer release line. An update never implies EOL or a vulnerability."
    >
      <Terms
        items={[
          [<Mono key="a">4.2.7 → 4.2.9 (4.5.6)</Mono>, 'The installed line is maintained, so the update stays in the line. The newest release overall follows in grey parentheses: a newer release line.'],
          [<Mono key="b">8.10 (10.3)</Mono>, 'Already the newest in its line; a newer release line exists, so it counts in Updates available with no arrow.'],
          [<Mono key="c">4.13.20 → 4.20.55 (5.0.3)</Mono>, 'The installed line is no longer supported or maintained, so the update is the oldest newer line that still is.'],
          [<Mono key="d">3.17.0 → 3.18.0</Mono>, 'No newer line is supported or maintained, so the update is the newest release overall.'],
        ]}
      />
      <p>
        TPS decides per installation whether the installed line is maintained: from its support dates when known, else
        from how the project patches older lines. Hover a version for the step that decided.
      </p>
      <p>
        The update target links to its release page when the evidence has one (GitHub, GitLab, endoflife.date), else to
        the source's releases page (release-monitoring.org, Artifact Hub); it opens in a new tab. On a record page and in
        an expanded row, the copy button copies the target version as shown.
      </p>
      <p>
        An image an external Helm chart deploys follows its chart: the arrow is the build the newest chart version in
        the catalog brings, else the tag the newest stable chart on Artifact Hub declares. A listed chart that declares
        no single tag for the image, or isn&apos;t refreshed yet, shows No chart comparison. A custom chart&apos;s
        update is the newest version in the catalog, and its images compare as a container&apos;s do: an external image
        with its registry&apos;s tags (1.30.9 → 1.30.10), a custom image with your team&apos;s builds. The hover says
        which chart version brings the newer tag (&quot;RRDP 1.0.5 brings 1.30.10.&quot;) or that none does yet; when
        the chart&apos;s own update already brings it, it counts once, through the chart.
      </p>
      <Terms
        items={[
          ['Stale', "The version was discovered from a Helm chart whose version or repository has since changed; it counts as Unknown until rediscovered."],
          ['Warning triangle', 'A K3s or RKE2 version missing its +k3sN or +rke2rN revision (advisory).'],
          ['Build numbers', <>Left out of the column (+2) and shown on hover. A leading v is never shown: <Mono>v4.5.6</Mono> reads <Mono>4.5.6</Mono>.</>],
          ['Narrow window', 'The parentheses are left out first; the hover still has them.'],
        ]}
      />
      <p>The hover names where the version came from: chart default, imported values or manifest, or entered by hand. Evidence changes only with Refresh evidence.</p>
    </Section>
  )
}

const BANDS: [SupportEndsBand, string][] = [
  ['red', 'Support has already ended.'],
  ['amber', 'Support ends within 6 calendar months of the assessment date.'],
  ['green', 'Support ends later than that.'],
  ['gray', 'No usable support end date, or the chart context is stale.'],
  [
    'open',
    'The source says the line is still supported and names no end date, such as endoflife.date for nginx 1.30. It is not Unknown: TPS has evidence. It is not Supported either, because no runway is known; nginx ends a stable line when the next one ships. It is never a finding, and the Support roadmap leaves it out because it has no date to place.',
  ],
]

function Statuses() {
  const { label } = useLabels()
  return (
    <Section
      id="statuses"
      lead="Support ends, and the counts rolled up from it, use five statuses. Each has its own shape as well as its colour."
    >
      <Terms
        items={BANDS.map(([band, desc]) => [
          <StatusBadge key={band} tone={BAND_TONE[band]} word={label('SupportEndsBand', band)} />,
          desc,
        ])}
      />
      <p>
        K3s and RKE2 use the earlier of the vendor date and the N−2 rule date; "Kubernetes upstream (fallback)" marks a
        line the vendor table does not list. Extended support dates count only when the catalog marks extended support as
        purchased. Hover a date for its rule and source.
      </p>
      <p>
        A platform, service or instance row shows the date of the installation that sets its status. Software counts each
        product once, at its most-at-risk installation. Rows are ordered by lifecycle urgency, then the earliest support
        end; platforms put the OS layer first. A platform never inherits risk from the services it hosts.
      </p>
    </Section>
  )
}

function Lifecycle() {
  const { label } = useLabels()
  return (
    <Section id="lifecycle" lead="Lifecycle is the upstream support phase, separate from Support ends.">
      <Terms
        items={[
          [label('LifecycleStatus', 'supported'), 'Upstream supports the line.'],
          [label('LifecycleStatus', 'maintenance'), 'Upstream gives maintenance fixes only (endoflife.date end of active support, Rancher Government end of maintenance).'],
          [label('LifecycleStatus', 'extended'), 'Past normal support, inside a paid extended window that the catalog marks as purchased.'],
          [label('LifecycleStatus', 'eol'), 'Upstream support has ended.'],
          [label('LifecycleStatus', 'unknown'), 'No lifecycle evidence. Beside it, the release history may add Likely unsupported or Quiet line.'],
        ]}
      />
      <p>Maintenance and Extended order rows and can trigger Where to focus, so they show on every page.</p>
    </Section>
  )
}

function ReleaseLine() {
  const { label } = useLabels()
  return (
    <Section
      id="release-line"
      lead="With no lifecycle evidence, TPS reads the release history of the installed line when a newer stable line exists. Both results are inferred, not vendor dates, and never change Lifecycle, Support ends or the counts."
    >
      <p>Add support dates to the product in the Catalog to confirm either way.</p>
      <Terms
        items={[
          [label('ReleaseLineTier', 'likely_unsupported'), 'No stable release in the line for 12 months or more (diamond badge). Shown everywhere, because a Where to focus rule acts on it.'],
          [label('ReleaseLineTier', 'quiet'), 'No stable release in the line for 6 months or more. Information only, shown on record pages; its facts stay in the Version hover.'],
        ]}
      />
      <p>
        Helm charts get them from their own chart versions, and software a chart installs from its own releases. They are
        not shown when the history may be incomplete (GitHub releases feed, undated releases), or when the catalog says
        old release lines stay maintained without regular releases.
      </p>
    </Section>
  )
}

function ReadDates() {
  return (
    <Section
      id="read-dates"
      lead="Evidence, vulnerabilities and Jira tickets are read only when you ask: Refresh evidence, Refresh vulnerabilities and a Jira import. Summary's header names when each was last read, and a read that failed keeps the older data, which TPS says instead of hiding."
    >
      <Terms
        items={[
          [
            'Assessed',
            'The date the report was evaluated for. It is rebuilt on the first report read of a new day (UTC) and after every save. If a rebuild fails, the previous report stays and Assessed shows in the warning tone with the reason in its hover.',
          ],
          [
            'Read dates',
            "After Assessed: the latest evidence refresh, Refresh vulnerabilities and Jira import, or Not yet. Panels built on one source give its date in their hover: the CVE counts say when vulnerabilities were read, Unplanned work and By team's Unplanned when Jira was imported.",
          ],
          [
            'Kept from',
            "When a source fails in the last refresh that covered its product, the product keeps the evidence it had. The Catalog's Last refresh then shows \"Kept 2026-12-10\" in the warning tone with the provider's message in its hover, and Missing data lists it under Evidence not updated by the last refresh, with a Refresh evidence action.",
          ],
          [
            'A failed vulnerability read',
            "The product keeps the CVEs of its last clean read; the CVE counts on Summary and Priorities name it in their hover (\"kept from the read of …\"), as the Vulnerabilities page's Failed does.",
          ],
        ]}
      />
      <p>
        These are facts, not reminders: TPS sets no age limit on a read, and the dates never change a band, a finding, a
        count or the order of Where to focus.
      </p>
    </Section>
  )
}

function SoftwareSets() {
  return (
    <Section
      id="software-sets"
      lead="A software set is the software, containers and Helm charts an instance runs. Instances that run the same versions share one set, so a change to it changes each of them."
    >
      <p>An instance whose versions differ gets its own set.</p>
      <p>
        Lists mark a shared set with a layers tag and the number of instances; hover it for their names. Tickets shared
        across instances are counted once and never multiplied.
      </p>
      <p>
        A set can mix software, Helm charts and containers. Each Helm chart is a release, its release name and namespace
        on the platform its instance runs on. Helm keeps one release per name in a namespace, so the same release name
        and namespace twice on one platform can't be saved, whether in one set, in a set two instances share on that
        platform, or in two services. Several releases of one chart are fine with different names or namespaces.
      </p>
      <p>
        On a service's Software tab each set lists what it runs in three sections. Containers are builds of catalog
        images, and what is inside a build comes with it. Helm charts are releases of a catalog chart version, which
        names the images it deploys. Installed directly is software on the host or VM itself, such as a package or a
        binary, outside any container or chart. A new set starts by asking which of the three it runs, or reads a
        compose file. Split an instance off when its versions differ: it starts as a copy, and Same software as puts it
        back.
      </p>
    </Section>
  )
}

function BaseImages() {
  return (
    <Section
      id="base-images"
      lead="A container image is what you upgrade, by its tag; the products inside it hold the support dates and findings. Services run builds of catalog images, and a build's contents come with it."
    >
      <Part id="image-builds">
        <p>
          In the Catalog an image is External, pulled from a registry such as Docker Hub or Quay, or Custom, built by
          your team. Its Builds tab holds one build per tag. An external build records what the tag contains, such as
          Python 3.12.16 with Debian 12 as the distro inside python:3.12.16-slim. A custom build, such as
          arin-irrd4:2026.12.1, names its base build (external or custom), the software your team adds, such as IRRd
          4.2.9, its build stages and an optional build date. The base&apos;s contents come from the base build, never
          copied, so a newer base is recorded once.
        </p>
        <p>
          Builds compare by version, then by build date (for two builds of one version, or tags such as latest). A
          custom image&apos;s newest build is the newest in your catalog, never asked of a registry. A build is never a
          record in the reports.
        </p>
      </Part>
      <Part id="service-containers">
        <p>
          Each software set lists its containers: a name (its Compose service, such as irrd or postgres), an image and a
          default build; an instance can record its own, such as IRRd SEA on arin-irrd4:2026.11.3. A container&apos;s
          software is its build&apos;s contents, through the base chain, each with its own support dates.
        </p>
        <p>
          Instances on one build count once for the set; instances on different builds count apart, and a finding
          names the build, such as IRRd 4.2.8 in arin-irrd4:2026.11.3. A container counts once however many replicas
          run. Tool images run on a Local host platform, such as a workstation or CI runner, which needs no operating
          system or orchestration layer recorded.
        </p>
      </Part>
      <Part id="read-a-file">
        <p>
          Read a Dockerfile, on a custom build, sets the base build from the final FROM line and build stages from the
          others. Read a compose file, in a set&apos;s Containers, lists each service of a docker-compose.yml to tick,
          its image matched to the catalog&apos;s builds. Variables take their defaults, such as{' '}
          <Mono>{'postgres:${PG_TAG:-14.3-bullseye}'}</Mono>; one with no default leaves the service unread, since no
          .env file is read. A service with build and no image is built here: pick its custom build. An image or tag not
          in the catalog links to adding it first. Nothing is pulled, built or run, and the text is not kept.
        </p>
      </Part>
      <Part id="image-findings">
        <p>
          An image has no support dates of its own: its Lifecycle and Support ends come from the products inside it, so
          it never counts in the EOL, Ends soon or Unknown cards; those products count instead. It never reads Unknown
          because added software has no support date.
        </p>
        <p>
          A finding on a product inside an image names the image, such as Debian 11 in postgres:14.3-bullseye, and its
          upgrade target is the image, never the product alone. Where the tag names the product&apos;s version or distro
          (14.18 is PostgreSQL 14.18, bullseye is Debian 11), TPS checks whether a newer tag clears the finding:
          postgres 14.18-bullseye brings 14.18. When no tag of that variant does, it says the image needs a newer line
          or distro; TPS never picks another distro for you. When the tag says nothing about the product, the target is
          the newest tag in its line, with no claim of a fix.
        </p>
      </Part>
      <Part id="image-tags">
        <p>
          The image is what gets upgraded, so its tag is its version. On Refresh evidence TPS reads the tags in each tag
          line in use from Docker Hub, Quay or any other public registry (such as ghcr.io or registry.k8s.io) through
          the standard registry API; nothing is pulled and no login is used. In postgres 15.20-trixie → 15.21-trixie
          (19.0-trixie), 19.0-trixie is the newest line.
        </p>
        <p>
          The distro never changes: a -trixie tag compares only with -trixie tags. A suffix the tag names, such as
          -slim, must match; the plain form is suggested when it exists. A floating tag such as latest or 15 names no
          version to compare. A newer tag is never a finding. A registry that refuses (Docker Hub allows 180 requests a
          minute) is listed in the Refresh evidence results, and the last tags fetched are kept.
        </p>
        <p>
          Some publishers keep one tag per release line and overwrite it on every release: ISC publishes bind9 only as
          9.18, 9.20 and 9.21. A tag less precise than a product inside it, such as 9.18 with BIND 9.18.20, stands for
          that product&apos;s line, so 9.21 is the newer line in parentheses. When the registry lists no more precise
          tag, TPS reads the image&apos;s build steps once per digest (Docker Hub&apos;s layers page, or the
          registry&apos;s config file elsewhere; never a pull): ARG BIND9_VERSION=9.18.50 reads as &quot;Re-pull: ships
          bind9 9.18.50&quot;, the image&apos;s update in the same release line, counted once. An older reading is a
          note only. The Builds editor offers the reading to tick, and a more precise tag to pin when one is listed,
          such as 3.12.16-slim for 3.12-slim. TPS matches each ARG or ENV named NAME_VERSION with a product&apos;s
          name, ID or source; name the variable under Version variables when the guess is wrong.
        </p>
        <p>
          Services that have not re-pulled an overwritten tag still run the old image, so one tag can be several
          builds: record 9.18 once per digest, such as 9.18 @ sha256:aaa1… for BIND 9.18.20 and 9.18 @ sha256:bbb2… for
          9.18.50. Each copy needs its digest, a tag recorded once needs none, and pickers show the digest only when a
          tag repeats. A service, custom build or chart version picks its copy; one with no digest runs the copy
          listed first, and saving the second copy says which ones stay there. Only a copy older than what the tag
          ships now shows Re-pull, and the image still counts once in Updates available.
        </p>
        <p>
          Read from image, on an external build in the Builds editor, reads that one tag now, before the image is
          saved: its current digest, then its build steps. It suggests the versions to set and, for a new build with
          nothing inside, the catalog products its NAME_VERSION variables name to add (bind9 9.18.50), with the distro;
          a variable that matches no catalog product, such as GOSU_VERSION, is listed as not in the catalog with a link
          to add it there; add it, then read again to tick it. It records the digest read on a build
          with none, so a new copy can be told apart. Nothing is stored; a refused read, such as Docker Hub&apos;s rate
          limit, shows in place.
        </p>
        <Terms
          items={[
            ['Overwritten tag', 'A tag the publisher moves to every new release in its line, such as bind9 9.18. Its build steps, not its name, say which version it ships. Services that have not re-pulled run older copies, recorded by digest.'],
            ['Copy of a tag', 'One build of an overwritten tag, told apart by its digest, such as 9.18 @ sha256:aaa1…. A reference with no digest runs the copy listed first.'],
            ['Tags not checked', 'TPS couldn\'t compare the tag: a registry that needs a login, more tags than TPS reads, no tags fetched for its line yet, or a floating tag; the hover says which. The image still counts once in Updates available, unconfirmed, when a product inside it has a newer version.'],
            ['Rebuilt', 'The registry republished the tag since its digest was recorded, usually with distro fixes. A note only.'],
            ['New distro', 'The tag now ships another distro than the build records, read from Docker\'s official-images list or the image\'s build steps. A note only.'],
            ['No longer rebuilt', 'A Docker official image\'s tag, such as postgres 14.3-bullseye, has left the official-images list, so it gets no more fixes. A note only.'],
          ]}
        />
      </Part>
      <Part id="copies-from-a-host">
        <p>
          The registry lists only a tag&apos;s current digest, so an older copy&apos;s digest and contents are read on a
          host that still runs it. When a copy&apos;s Digest is empty, the Builds editor lists the commands with the
          image filled in, each with Copy; TPS shows them and never runs them. Paste the digest as the command prints
          it (<Mono>internetsystemsconsortium/bind9@sha256:…</Mono> or <Mono>docker-pullable://…@sha256:…</Mono>): only
          the <Mono>sha256:…</Mono> part is kept.
        </p>
        <ul className="list-disc space-y-1 pl-5">
          <li>
            A Docker host: <Mono>docker image inspect --format &apos;{'{{index .RepoDigests 0}}'}&apos; internetsystemsconsortium/bind9:9.18</Mono>
          </li>
          <li>
            Compose: the same, with <Mono>$(docker compose images -q &lt;service&gt;)</Mono> as the image.
          </li>
          <li>
            Kubernetes: <Mono>kubectl get pod &lt;pod&gt; -n &lt;namespace&gt; -o jsonpath=&apos;{'{.status.containerStatuses[*].imageID}'}&apos;</Mono>
          </li>
          <li>
            What is inside: <Mono>docker history --no-trunc --format &apos;{'{{.CreatedBy}}'}&apos; internetsystemsconsortium/bind9:9.18</Mono>
            prints the build steps TPS reads from Docker Hub: <Mono>ARG BIND9_VERSION=9.18.20</Mono> is BIND 9.18.20, and{' '}
            <Mono>ADD alpine-minirootfs-3.24.1…</Mono> is Alpine Linux 3.24.
          </li>
        </ul>
        <p>
          Read from image reads only the current copy. Run on an older copy, it keeps the Digest empty and says the
          digest is already on another copy.
        </p>
      </Part>
      <Part id="build-upgrades">
        <p>
          A product inside an image can&apos;t be upgraded apart from it, so a newer version, such as Debian 13 with
          13.8 out, shows only its version, with no arrow; its hover gives the newer version and the image&apos;s newer
          tag. It is not an update of its own, so a container counts once.
        </p>
        <p>
          A custom build upgrades layer by layer. Its row shows your team&apos;s newer build. The base row under it shows
          the base&apos;s newer tag (or newer build): the base&apos;s products come with it, counted once as
          &quot;rebuild arin-irrd4 on python 3.12.17-slim&quot;, and not when your newer build already runs that base.
          Software your team added, such as IRRd, has its own arrow and counts on its own, unless your newer build
          already carries a newer version of it. A finding&apos;s target looks first for your newer build that fixes it
          (&quot;arin-irrd4 2026.12.1 brings 4.2.9&quot;), then the product&apos;s own layer.
        </p>
      </Part>
      <Part id="chart-builds">
        <p>
          A chart in the Catalog is External (Artifact Hub or a chart repository) or Custom (built by your team, such as
          RRDP). Its Versions tab holds each version and the builds it deploys, such as prometheus:v3.17.0 in
          kube-prometheus-stack 58.6.1. For an external chart, Read the chart suggests each version&apos;s images to
          tick; a custom chart&apos;s versions are typed, and its newest version is the update services compare with.
        </p>
        <p>
          A service picks the chart&apos;s version and may pick another build of an image when its values override the
          tag; that build is marked own build, and changing the chart&apos;s version asks for a check of it. Under an
          external chart an image compares with what the newest chart version brings. Under a custom chart it compares
          with its own registry tags, so a newer nginx on Docker Hub shows even while RRDP has no newer version; that
          needs the image&apos;s repository (docker.io/library/nginx). A custom chart has no support dates of its own:
          its Lifecycle and Support ends are its images&apos;, never counted again.
        </p>
        <p>
          Discover components proposes each image as a build: a chart default is saved to the chart&apos;s version, any
          other tag is the service&apos;s own build, and anything not yet in the Catalog is listed apart to add there
          first. New chart version… and New build… save to the Catalog, then the service picks the result, still unsaved.
        </p>
      </Part>
      <Part id="images-on-software">
        <p>
          The Software page lists software, Helm charts and container images in their own sections. An image, such as
          python, and the product inside it, such as Python, are different rows; only a newer tag counts for the image,
          in Updates available and Upgrades due.
        </p>
        <p>
          Expanding an image lists what each build holds, such as Python 3.12.16, Debian 13; expanding the product shows
          the image it runs in, such as in python:3.12.16-slim. An image&apos;s Lifecycle and Support ends add which
          product sets them, such as from Python 3.12.16: the earliest end in the worst band, or, when Unknown, the first
          with no date.
        </p>
      </Part>
      <Part id="image-distro">
        <p>
          Products the catalog marks Operating system, such as RHEL or Debian, are offered first when you pick a
          platform&apos;s operating system or a build&apos;s distro; picking another, or recording an operating system
          as an ordinary layer, asks you to confirm. A floating tag such as -slim hides its distro, and TPS never pulls
          an image to look: Missing data lists a build with no content marked as its distro. Record the distro on the
          build, or pin the codename, such as -slim-bookworm.
        </p>
        <p>
          For Docker Hub&apos;s official python, postgres, golang, node, nginx, debian, ubuntu and alpine images, an
          external build&apos;s Inside suggests what the tag names: postgres:15.20-trixie suggests PostgreSQL 15.20 and
          Debian 13 as the distro. Nothing is added until you tick it. Added rows show the provenance Image tag until you
          type over the version, and saving asks you to check a build whose contents differ from its tag.
        </p>
        <p>
          A tag that names no distro, such as python 3.12-slim or bind9 9.18, gets its distro on Refresh evidence. An
          official image&apos;s tag is looked up in Docker&apos;s official-images list (3.12-slim is 3.12.16-slim-trixie,
          so Debian 13) at no cost; a tag the list no longer names, or any other image, has its build steps read once
          per digest (debian.sh &apos;trixie&apos;, alpine-minirootfs-3.24.1, an ubuntu version label). With no distro
          marked, the build&apos;s Read from the image box offers it to tick, its source in the hover, and says to add
          the distro to the Catalog when it is missing. A marked distro that differs shows New distro on the build:
          &quot;You recorded Debian 12; the tag now ships Debian 13.&quot; It is a note only; nothing changes until you
          save. When Docker Hub has few requests left, distro reads wait for a later refresh and the results say
          Distro not checked this time.
        </p>
      </Part>
    </Section>
  )
}

function WhereToFocus() {
  const { label } = useLabels()
  return (
    <Section
      id="where-to-focus"
      lead="Where to focus, on Priorities, lists the records that need attention, grouped under the first rule below that fires for each, most critical first. Facts only, never effort or staffing."
    >
      <p>
        Each group shows the number of records in it. The table shows the first five; Show all lists every record, ten
        a page. A row reads across: the record's business criticality; Support, its findings counted by kind,
        such as "2 past end", most severe first, then "1 likely unsupported version" when a rule cites one (hover a count
        for the versions and what to upgrade each to); Documentation, the record's assessed level on every row (None and
        Basic in the warning tone; no rule uses it); Observability, filled only when a rule uses it (None or Basic on a
        High or Critical record), "—" otherwise; and the oldest support end with the months past or until it. On a
        narrow screen Documentation and Observability share one Assessment cell.
      </p>
      <p>
        Every rule is always on view. The list pages show how many records match a rule and link to Priorities.
        Assessment gaps are not a rule here: Missing data lists them. Jira tickets are not a rule either: Completed
        work, By team on Summary and each record page&apos;s Jira section show them.
      </p>
      <p>
        Kind, in the heading, narrows the table to platforms or services (All by default). The order stays the same;
        the record count, Show all and the pages describe the narrowed set. It does not change the data gaps line or
        the Support roadmap. Under the table, Every record with upgrade work links to Platforms and Services with their
        Upgrades due filter.
      </p>
      <p>
        The search above Priorities finds a record by its name or by the software behind its row, such as "CentOS 7.9"
        or a likely unsupported "IRRd 4.2". The rule chips (Lifecycle risk, Support unknown, Observability, Other upgrade
        work) show one rule's group. Both narrow Where to focus only, never the data gaps line or the Support roadmap; a
        version search keeps platforms that share a row together, a name search keeps only the platform named.
      </p>
      <p>
        Platforms alike share one row: the same first rule, business criticality and values in every column (the
        versions behind the Support counts with their kind, Documentation and Observability). The row is titled by the versions they share, such as "CentOS 7.9, Docker 26.1", over
        "3 platforms" (hover for their names); its chevron lists each platform with its link and own oldest support end. Services never share
        a row. The headings and group counts stay records; the first five and the pages count rows, and the footer
        gives both.
      </p>
      <p>
        CVEs, after Support, counts the kept CVEs In NVD&apos;s range on the record&apos;s software, each once: a
        service&apos;s service software, or a platform&apos;s own layers (never the services it hosts). The triangle and the
        number after it are the exploited ones, from CISA&apos;s KEV catalog; Can&apos;t tell and the date of the last
        read are in the hover, and each count opens the Vulnerabilities page for that record. Platforms share a row
        only when their CVE counts match too. The counts never move a record or change its rule: In NVD&apos;s range
        is a lead to check, since distro packages often carry a fix without changing the version.
      </p>
      <p>
        Exploited in range, after the rule chips, keeps only the records here with an exploited CVE In NVD&apos;s
        range on their own software; it works with one rule chip. A record with exploited CVEs and no rule here is not
        listed: the Vulnerabilities page shows it. The data gaps line also counts the products these records run that
        are not mapped to NVD, linking to Not checked.
      </p>
      <h3 className="font-medium">The rules, in order</h3>
      <Terms
        items={[
          [label('FocusRule', 'critical_lifecycle'), 'High or Critical business criticality and a finding: support ended, EOL, support ends within 6 months, or Extended.'],
          [label('FocusRule', 'likely_unsupported'), 'High or Critical, no lifecycle evidence, and the installed line has had no stable release for 12 months while a newer line exists. For other criticality it is Other upgrade work.'],
          [label('FocusRule', 'critical_observability'), 'High or Critical with Observability None or Basic. A single point of failure alone is not a rule; the Assessment tab shows it.'],
          [label('FocusRule', 'upgrade_work'), 'Moderate, Low or Not assessed, and the record\'s own software is past its support end or EOL, ends within 6 months, or is on a Likely unsupported line. The last group, ordered past end first, then ends soon, then Likely unsupported, each by the earliest end.'],
        ]}
      />
    </Section>
  )
}

function SupportRoadmapSection() {
  return (
    <Section
      id="support-roadmap"
      lead="The Support roadmap, on Priorities, shows which support ends fall in this calendar quarter and each of the next three, then later. Software already past its support end is in Where to focus instead."
    >
      <p>
        A row with no support end ahead is left out. Each service is a row of its own, counting only its own
        software, never its hosts'. Platforms are grouped by their OS and by their orchestration software (products the
        catalog marks Orchestration, such as OpenShift or Docker); a platform with neither sits under Other platforms, and
        a platform can sit in several rows. A platform row counts only the platforms' own software, never the services
        they host.
      </p>
      <p>
        Each quarter names the versions (major.minor) whose support ends in it, with the date. The first column
        is the current quarter, from today to its end; an end already past is in Where to focus. A service row opens the service; a platform row
        opens Platforms filtered to its software. The row's muted line also counts software with no support date.
      </p>
      <p>
        The quarter chips show one or more quarters only (All shows every column): only the rows with a support end in
        them, and only those ends; the group counts follow. Soonest end sorts services and platforms by their earliest
        support end in the shown quarters.
      </p>
      <p>
        Roadmap at a glance, on Summary, counts records (platforms and services, each once) with software past end, then
        records with a support end in each quarter of the roadmap. Past end opens Where to focus on Priorities; the other
        tiles open the Support roadmap with that quarter picked.
      </p>
    </Section>
  )
}

function RiskAcceptanceSection() {
  return (
    <Section
      id="risk-acceptance"
      lead="A risk acceptance records that a team accepts one or more findings until a date, and why. It is a decision, not evidence: it never changes a finding, a status, a rule, Where to focus's order or any count, and it never hides a finding."
    >
      <p>
        <span className="font-medium">What it covers.</span> Support findings (Support ended, EOL, Ends soon, Extended)
        and Likely unsupported versions, the findings in Where to focus's Support column. Not CVEs and not assessment
        gaps: those are fixed by upgrading or by assessing. Each acceptance has a name, a reason and a required end date
        (Accepted until), and covers the findings ticked for it, on one record or across records and teams.
      </p>
      <p>
        <span className="font-medium">How a finding is kept.</span> By its record, its type and the product's release
        line ("CentOS 7 on irrd.sea"), never its status: Ends soon turning Support ended stays covered, and a patch in
        the same line keeps it. An upgrade that removes the finding makes it No longer needed; a move to another line
        past its end is a new finding, not covered. New findings never join by themselves, even on a covered record.
      </p>
      <p>
        <span className="font-medium">States.</span> Active while the end date is ahead and a finding it covers is still
        there; Ended once the date has passed with a finding still there (the warning tone); Closed when every finding is
        No longer needed. There are no reminders and no limit on renewals.
      </p>
      <p>
        <span className="font-medium">Where it shows.</span> On Priorities only. Where to focus keeps every row in its
        place and adds "Accepted until 2027-06-30" (or "Acceptance ended …") to the row, its hover naming the
        acceptance, the reason, who accepted it, its renewals and the other findings it covers. The Accepted risk panel,
        between the Support roadmap and Where to focus, lists each acceptance that is not Closed by its end date: Ended
        first, then this quarter, the next three and later. Summary never shows acceptances.
      </p>
      <p>
        <span className="font-medium">Accepting and renewing.</span> Accept risk… in a Where to focus row's menu (a
        folded row offers all its platforms or each one), beside Edit on a record page, or in the Platforms or Services
        list after selecting rows (Select all matching takes every page; filtered to one Software, only its findings start
        ticked) opens the steps: tick the findings (Tick only picks one product and release line, such as every CentOS 7.9
        finding), give the name, reason and end date, and review the change. An edit renews it in place, changing the end
        date, the reason or the findings; every save keeps the previous version in its History. Risk acceptances, under
        Manage, lists every one.
      </p>
    </Section>
  )
}

function UpgradesDueSection() {
  const { label } = useLabels()
  return (
    <Section
      id="upgrades-due"
      lead="A record has upgrade work when its own software is past its support end, ends within 6 months, or is on a Likely unsupported line. Updates available is separate: it counts newer releases."
    >
      <p>
        Each installation sits in the first of these bands that holds it, and nothing new is ranked. High or Critical records with it are under Critical with lifecycle
        risk (or Support unknown, version likely unsupported) in Where to focus; the others under Other upgrade
        work.
      </p>
      <Terms
        items={[
          [label('UpgradeBand', 'past_end'), 'Support ended before the assessment date, or the lifecycle phase is EOL without a date.'],
          [label('UpgradeBand', 'ends_soon'), 'Support ends within 6 calendar months of the assessment date.'],
          [label('UpgradeBand', 'likely_unsupported'), 'No lifecycle evidence, and the release line has had no release for 12 months while a newer line exists.'],
        ]}
      />
      <p>
        Platforms and Services offer an Upgrades due filter (in the filter menu, and from Every record with upgrade
        work under Where to focus): the records with upgrade work, whatever their criticality. A service counts only its
        own software, never its hosts', and a platform never counts the services it hosts.
      </p>
      <p>
        A record whose only finding is a newer release has no upgrade work here; the Version column and the Updates
        available card show it. The Software page's Upgrades due filter lists each version instead, adding a fourth band:{' '}
        {label('UpgradeBand', 'update')}, any other version with a newer release in its line or a newer release line.
      </p>
      <p>
        Updates available counts each record (on Software, each product) with an update once, and splits it in two:
      </p>
      <Terms
        items={[
          ['Same release line', <>A newer release, tag or build in the installed line: <Mono key="s">4.2.7 → 4.2.9</Mono>, <Mono key="t">15.20-trixie → 15.21-trixie</Mono>. It counts even when the arrow leaves the line, as for an ended line with a newer release in it.</>],
          ['Newer release line', <>A newer line than the installed one: the arrow when it leaves the line, or the grey parentheses, as in <Mono key="n">8.10 (10.3)</Mono>.</>],
        ]}
      />
      <p>
        One with both, such as <Mono>4.2.7 → 4.2.9 (4.5.6)</Mono>, counts in each, so the two parts can add up to more
        than the total. Each part on the card filters the list to it, as the Updates filter does; on Software the Kind
        chips beside the search narrow to software, Helm charts or container images. A product inside a container image or chart
        counts through its image or chart, never on its own, and an update never implies EOL or a vulnerability.
      </p>
    </Section>
  )
}

function UnplannedWorkSection() {
  return (
    <Section
      id="unplanned-work"
      lead="Unplanned work, on Summary, is the share of resolved Jira tickets whose work type is Unplanned in the latest three months. Counts only, never effort, capacity or staffing."
    >
      <p>
        The three months are the latest group of Completed work by month (the assessment month and the two before),
        shown with the group before it for comparison. Each ticket counts once, however many records it is attributed to; tickets with no matching
        component or no resolved date are left out. It opens Completed work for the same team.
      </p>
      <p>
        By team gives each team's records (platforms and services, Unassigned included), those whose own support ends
        are EOL or Ends soon, and the team's unplanned share in the same three months. A ticket attributed to records of
        two teams counts once for each team, so the rows can add up to more than Unplanned work. Each team opens
        Priorities for that team; Unassigned names its records, each linking to its Details tab to set a team. These are
        counts only: they never stand for effort, capacity or staffing.
      </p>
    </Section>
  )
}

function CustomerFacingSection() {
  return (
    <Section
      id="customer-facing"
      lead="Customer-facing exposure, on Summary, lists the services marked customer-facing, most critical first; Internal-facing exposure under it lists the services marked No. A service's own software and its host platforms are shown side by side, never combined."
    >
      <p>
        Customer-facing is a service field (Yes, No or Not assessed, on the service's Details tab), Not assessed until
        someone answers it. Services marked Yes are ordered most critical first, then by their own support-ends
        status; Internal-facing exposure lists the services marked No in the same way, the first five, then Show all.
        Services still Not assessed are in neither list: each panel links to them on Missing data.
      </p>
      <p>
        Each row has two groups that are never combined, each with Support and CVEs. Service software is what the
        service&apos;s instances run, container contents included: its Support is the worst status among those versions
        and how many versions have it. Host platforms is the platforms those instances run on: its Support counts the
        hosts that have software past its support end ("2 of 2 EOL"). Host software never counts against the
        service, and a service's software never makes its host EOL. The versions and their support ends are in each
        cell's hover.
      </p>
      <p>
        The two CVEs columns count the CVEs on the Vulnerabilities page that are In NVD&apos;s range for the versions
        the service software runs, or for its host platforms&apos; own software, each CVE once; the triangle and number after it
        are the exploited ones in CISA&apos;s KEV catalog. Can&apos;t tell is never counted: its CVEs are named in the
        hover with the date vulnerabilities were last read. Software with no CPE shows as not checked, and software
        never read as Not read yet, never as none. Each count opens the Vulnerabilities page narrowed to that service
        or its hosts. In range is a lead to check, not proof: distro packages often carry a fix without changing the
        version. The two counts are never added together, and they never change a band, a finding or Where to focus.
      </p>
      <p>
        Service software CVEs leave out operating systems, in practice a container build&apos;s distro (Debian 12 under
        python:3.12.16-slim): the hover names it with what it would add (&quot;Not counted: Debian 12, the OS of a
        container image (24 in range, 17 exploited)&quot;). Host platforms CVEs keep the host&apos;s operating system,
        which is its own layer. Why a distro&apos;s count is weak is under Vulnerabilities.
      </p>
    </Section>
  )
}

function AssessmentsSection() {
  return (
    <Section
      id="assessments"
      lead="Each platform and service has one assessment of five ratings, and the Assessments page shows them all in one table. Ratings are compared one at a time and never added into a score."
    >
      <p>
        The five ratings, on each record&apos;s Assessment tab, are Business criticality, Observability,
        Documentation, Staff proficiency and Single point of failure, each Not assessed until someone rates it.
        Coverage counts the records at each level of each rating, Not assessed included; each count opens Records
        filtered to that level.
      </p>
      <p>
        Records are listed most critical first, then by the weakest ratings: Observability, then Documentation, then
        Proficiency, then Single point of failure. Observability
        and Documentation at None or Basic show in the warning tone, the levels Where to focus treats as thin.
        Proficiency is the team's skill on that one record; it is never added up per team. Assessed shows the date of
        the last assessment, or Never; sort by it to see the oldest first. No date is called overdue. The page is
        read-only: the pencil opens the record's Assessment tab.
      </p>
    </Section>
  )
}

/** D-89: the Vulnerabilities page: where the data comes from, the window and floor, and
 *  what it does not claim. */
function VulnerabilitiesSection() {
  return (
    <Section
      id="vulnerabilities"
      lead="The Vulnerabilities page lists known CVEs for the software that runs on your services and platforms, from NVD, with CISA's Known Exploited Vulnerabilities catalog and FIRST's EPSS. Each place a product runs is compared with the version ranges NVD records, so CVEs outside every version you run are hidden until you ask for them."
    >
      <p>
        Which software: every product the Software page lists as installed on a service or a platform, the contents of
        container images and Helm charts included. An image or chart product itself is not looked up; what is inside
        it is. A catalog product nothing runs is left out until something does.
      </p>
      <p>
        Where the data comes from: each product names its CPE, the vendor and product NVD files its CVEs under (such as
        isc:bind), on its Sources tab in the Catalog; Find searches NVD&apos;s CPE dictionary by the product&apos;s
        name and lists candidates to pick. A product marked Operating system is read as one (cpe:2.3:o:…), any other as
        an application (cpe:2.3:a:…). A product with no CPE is listed under Not checked, which never means it has no
        vulnerabilities.
      </p>
      <p>
        What is kept: CVEs published in the 12 months before the refresh whose highest CVSS v4.0 or v3.x base score is
        High (7.0) or Critical (9.0), whether NVD or the CVE Numbering Authority scored it, plus every CVE in CISA&apos;s
        Known Exploited Vulnerabilities catalog whatever its age or score. Only CVEs where NVD marks the product itself
        as vulnerable count: one that names it only as the platform the vulnerable software runs on is left out. A CVE in the window that has no v3 or v4
        score yet is counted as not yet scored, not kept. Rows put products with an exploited CVE first, then the
        highest score, then the newest; each CVE shows its EPSS, the probability of exploitation in the next 30 days.
      </p>
      <p>
        Refresh vulnerabilities is by hand only, on the page or for the products selected there. Without an NVD key, NVD
        allows 5 requests in 30 seconds, so a refresh takes a few minutes and shows its progress; each product&apos;s CVEs
        are replaced only when its read succeeds, and a failed read keeps the CVEs from the read before, with NVD&apos;s
        message in the results drawer. It is separate from Refresh evidence.
      </p>
      <p>
        How your versions are compared: when the page opens, each service instance and platform that runs the product
        (contents of container builds and chart images included) is compared with the CVE&apos;s vulnerable matches in
        NVD, using the version you record, or for an overwritten tag such as bind9 9.18 the version read from the
        image. A saved version change shows at once; no refresh is needed. Each comparison is In NVD&apos;s range,
        Outside NVD&apos;s range, or Can&apos;t tell. Can&apos;t tell means TPS will not guess: there is no version, TPS
        can&apos;t read it, it is less precise than NVD&apos;s bound (3.12 against &quot;before 3.12.5&quot;), NVD lists
        all versions, NVD&apos;s entry names an update, edition or target where your version matches, or the CVE was kept
        before ranges were stored (the next Refresh vulnerabilities stores them).
      </p>
      <p>
        Operating systems: NVD often lists an operating system by its major release only, such as
        enterprise_linux:9.0. For a product marked Operating system, such an exact version stands for its whole major
        line, so RHEL 9.4 is In NVD&apos;s range of enterprise_linux:9.0. Ranges with bounds compare as usual.
      </p>
      <p>
        What shows: CVEs In NVD&apos;s range or Can&apos;t tell on at least one installation. Show outside range adds the
        rest. A row&apos;s Advisories, Highest, Exploited, Newest, the chips&apos; counts and its order follow what is shown;
        Your versions reads &quot;In range on 2 of 5&quot; with the number outside range muted. A CVE in CISA&apos;s KEV
        catalog that is outside every version you run is hidden like the rest, but its row says &quot;1 exploited,
        outside your versions&quot; in muted text after the Exploited count, so it is never silently lost. An expanded product
        lists its first 10 CVEs; Show all lists the rest.
      </p>
      <p>
        Why In range is a lead, not proof: NVD&apos;s ranges can be wrong or incomplete, and distro packages (Debian,
        RHEL, Ubuntu) often carry a fix as a backport without changing the upstream version, so a distro&apos;s package
        can be In NVD&apos;s range and already fixed. Check the vendor&apos;s advisory. TPS never calls a version
        affected, safe, fixed or patched, and never names a version that fixes a CVE beyond NVD&apos;s own bounds.
        Vulnerabilities never change Lifecycle, Support ends, Updates available, a band, a finding, Where to focus or
        any card, and an update is never called a security release. Summary only shows their counts beside each
        exposure row.
      </p>
      <p>
        From Summary, a count opens this page narrowed to one service, one platform, or the platforms a service runs
        on, shown as a chip such as &quot;Hosts of IRRd&quot;. The rows, Not checked and Where you run it show only
        that record&apos;s installations; remove the chip or use Clear all to see everything again.
      </p>
      <p>
        Why a distro&apos;s NVD count is weak: NVD ties a distro&apos;s CPE (debian:debian_linux) to every CVE the distro
        issued an advisory for, whatever package it is in, and an operating system&apos;s version stands for its whole
        major line, so Debian 12 in an image reads dozens of CVEs that say little about what the image holds. So a
        service&apos;s counts on Summary and Where to focus leave its operating systems out; narrowed to a service,
        this page still lists them, with a muted line naming them. A host&apos;s and a platform&apos;s counts keep their
        operating system.
      </p>
    </Section>
  )
}

/** D-50: every term and abbreviation the site uses, each with its own anchor. M70: a filter
 *  narrows both lists by the term, its full name or its explanation. */
function TermsSection() {
  // A link to another term shows it, even when the filter had hidden it: the filter belongs
  // to the hash it was typed under.
  const { hash } = useLocation()
  const [filter, setFilter] = useState({ q: '', hash })
  const q = filter.hash === hash || !hash.startsWith('#term-') ? filter.q : ''
  const setQ = (value: string) => setFilter({ q: value, hash })
  const needle = q.trim().toLowerCase()
  const match = (t: { term: string; full?: string; text: string }) =>
    !needle || [t.term, t.full ?? '', t.text].some((x) => x.toLowerCase().includes(needle))
  const abbreviations = ABBREVIATIONS.filter(match)
  const terms = TERMS.filter(match)
  const total = ABBREVIATIONS.length + TERMS.length
  const shown = abbreviations.length + terms.length
  const list = (items: readonly { id: TermId; term: string; full?: string; text: string }[], label: string) => (
    <dl aria-label={label} className="grid grid-cols-[max-content_1fr] gap-x-4 gap-y-2">
      {items.map((t) => (
        <div key={t.id} className="contents">
          <dt id={termAnchor(t.id)} className="scroll-mt-6 font-medium">
            {t.full ? (
              <abbr title={t.full} className="no-underline">
                {t.term}
              </abbr>
            ) : (
              t.term
            )}
          </dt>
          <dd className="text-text-muted">
            {t.full && <span className="text-text">{t.full}. </span>}
            {t.text}
          </dd>
        </div>
      ))}
    </dl>
  )
  return (
    <Section id="terms" lead="Every term and abbreviation the report uses, each with its own link. Type to narrow the list.">
      <div className="flex flex-wrap items-center gap-3">
        <SearchInput value={q} onChange={setQ} label="Filter terms" placeholder="Filter terms, such as build or SPOF" className="w-72" />
        <span aria-live="polite" className="font-mono text-xs text-text-muted tabular-nums">
          {needle ? `${shown} of ${total}` : `${total} terms`}
        </span>
      </div>
      {shown === 0 ? (
        <div className="flex items-center gap-3 rounded-lg border p-4">
          <span>No term matches &quot;{q.trim()}&quot;.</span>
          <Button size="sm" variant="outline" onClick={() => setQ('')}>
            Clear filter
          </Button>
        </div>
      ) : (
        <>
          {abbreviations.length > 0 && (
            <>
              <h3 className="font-medium">Abbreviations</h3>
              {list(abbreviations, 'Abbreviations')}
            </>
          )}
          {terms.length > 0 && (
            <>
              <h3 className="font-medium">Terms</h3>
              {list(terms, 'Terms')}
            </>
          )}
        </>
      )}
    </Section>
  )
}
