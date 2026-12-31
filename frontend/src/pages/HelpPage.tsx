import { useEffect, type ReactNode } from 'react'
import { useLocation } from 'react-router'

import { useLabels } from '@/api/queries'
import type { SupportEndsBand } from '@/api/types'
import { PageHeader } from '@/components/page/Page'
import { StatusBadge } from '@/components/report/Status'
import { BAND_TONE } from '@/components/report/statusTone'
import { ABBREVIATIONS, TERMS, termAnchor, type TermId } from '@/components/report/terms'
import { HELP_SECTIONS, type HelpSection } from '@/components/report/tooltips'

/**
 * "How to read the report" (D-49): the rest of what the tooltips leave out, one section per
 * topic with an anchor the tooltips link to. It describes the backend's rules in words and
 * computes nothing. Reached from tooltips and the sidebar footer, never the sidebar itself.
 */
export function HelpPage() {
  const { hash } = useLocation()
  // A tooltip link lands on its section: the router doesn't scroll to a hash by itself.
  useEffect(() => {
    const id = decodeURIComponent(hash.replace(/^#/, ''))
    if (id) document.getElementById(id)?.scrollIntoView?.()
  }, [hash])

  return (
    <div className="flex max-w-[72ch] flex-col gap-6">
      <PageHeader title="How to read the report" />
      <nav aria-label="On this page">
        <ul className="flex flex-col gap-1 text-sm">
          {(Object.keys(HELP_SECTIONS) as HelpSection[]).map((id) => (
            <li key={id}>
              <a href={`#${id}`} className="text-primary hover:underline">
                {HELP_SECTIONS[id]}
              </a>
            </li>
          ))}
        </ul>
      </nav>
      <Versions />
      <Statuses />
      <Lifecycle />
      <ReleaseLine />
      <SoftwareSets />
      <BaseImages />
      <WhereToFocus />
      <SupportRoadmapSection />
      <UpgradesDueSection />
      <UnplannedWorkSection />
      <CustomerFacingSection />
      <AssessmentsSection />
      <TermsSection />
    </div>
  )
}

function Section({ id, children }: { id: HelpSection; children: ReactNode }) {
  return (
    <section aria-labelledby={`${id}-heading`} id={id} className="scroll-mt-6 flex flex-col gap-2 border-t pt-4 text-sm">
      <h2 id={`${id}-heading`} className="text-base font-semibold">
        {HELP_SECTIONS[id]}
      </h2>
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
    <Section id="versions">
      <p>
        The Version column shows the recorded version and, after an arrow, a confirmed newer stable release. An update
        never implies EOL or a vulnerability.
      </p>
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
    <Section id="statuses">
      <p>Support ends, and the counts rolled up from it, use five statuses. Each has its own shape as well as its colour.</p>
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
    <Section id="lifecycle">
      <p>Lifecycle is the upstream support phase, separate from Support ends.</p>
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
    <Section id="release-line">
      <p>
        With no lifecycle evidence, TPS reads the release history of the installed line when a newer stable line exists.
        Both are inferred facts, not vendor dates, and never change Lifecycle, Support ends or the counts; add support
        dates to confirm.
      </p>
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

function SoftwareSets() {
  return (
    <Section id="software-sets">
      <p>
        A software set is the software, versions and Helm charts an instance runs. Instances that run the same versions
        share one set, so a change to it changes each of them; an instance whose versions differ gets its own set.
      </p>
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
    <Section id="base-images">
      <p>
        In the Catalog, a container image is External, pulled from Docker Hub, Quay or another registry, or Custom,
        built by your team. Its Builds tab holds one build per tag. An external build records what the tag contains,
        such as Python 3.12.16 and Debian 12 as the distro inside python:3.12.16-slim, and the tag's suggestions fill
        most of it in. A custom build, such as arin-irrd4:2026.12.1, names its base build (an external build or another
        custom one), the software your team adds, such as IRRd 4.2.9, its build stages and an optional build date. The
        base's contents come from the base build and are never copied, so a newer base is recorded once. Read a
        Dockerfile on a custom build sets the base build from the final FROM line and build stages from the others.
      </p>
      <p>
        Builds are compared by version first, such as 2026.12.1 after 2026.11.3. An instance's update is the newest
        build in its tag line, else the newest overall: 2026.11.3 → 2026.12.1, or, once a hotfix 2026.11.4 is built,
        2026.11.3 → 2026.11.4 with 2026.12.1 in grey parentheses, while 2026.12.1 stays current. The build date only
        decides between two builds of one version and orders tags with no version, such as latest. A custom image's
        newest build is the newest your catalog holds; TPS never asks a registry for it, so its arrow has no tags page.
        A build is never a record in the reports.
      </p>
      <p>
        A service runs builds in containers: each software set lists the containers its instances run, each a name
        (its Compose service, such as irrd or postgres), an image and a default build, and an instance that runs
        another build of a container's image, such as IRRd SEA on arin-irrd4:2026.11.3 for irrd while IRRd IAD runs
        2026.12.1, records its own. Each container's software is then its build's contents, through the base chain, each
        with its own support dates; the service page names the container over them, its tag marked "tag".
        Instances on one build count once for the set, and list together only while they run the same builds;
        instances on different builds count apart, and a finding names the build, such as IRRd 4.2.8 in
        arin-irrd4:2026.11.3. A container counts once however many replicas run. A custom image's
        tags are never asked of a registry. Tool images run on a Local host platform, such as a workstation or a CI
        runner, which needs no operating system or orchestration layer recorded.
      </p>
      <p>
        Read a compose file in the Containers section lists each service of a docker-compose.yml as a container to
        tick, its name the service's key and its image matched to the catalog's builds. Variables take their defaults,
        such as <Mono>{'postgres:${PG_TAG:-14.3-bullseye}'}</Mono>; one with no default leaves the service unread, since no .env
        file is read. A service with build and no image is built here: pick its custom build. An image not in the
        catalog, or a tag that is not a build yet, has a link to add it first. Nothing is pulled or run, and the text
        is not kept.
      </p>
      <p>
        Each layer of a custom build upgrades its own way. The build's row shows your team's newer build. Under it, the
        base row shows the base's newer tag (or, for a custom base, its newer build): the products from the base come
        with it, so they show their version alone and the base counts once, as "rebuild arin-irrd4 on python
        3.12.17-slim". It doesn't count when your newer build already runs that base. Software your team added, such as
        IRRd, has its own arrow and counts on its own, unless your newer build already carries a newer version of it,
        such as arin-irrd4 2026.12.1 with IRRd 4.2.9: then it comes with that build and counts once. A finding's
        upgrade target looks first for your newer build that fixes it ("arin-irrd4 2026.12.1 brings 4.2.9"), then the
        product's own layer: its own release for added software ("upgrade to 4.5.6"), a rebuild on a newer base for
        the base's products. The image's support still comes only from its contents, and never reads Unknown because
        added software has no support date.
      </p>
      <p>
        The Software page lists software, Helm charts and container images in their own sections, each with its count
        across every page. An image, such as python, and the product inside it, such as Python, are different rows: the
        image is what you upgrade (its tag), the product holds the support dates and findings. Expanding an image lists
        what each of its builds holds, such as Python 3.12.16, Debian 13, and expanding the product shows the image it
        runs in, such as in python:3.12.16-slim. An image&apos;s Lifecycle and Support ends add which product sets them,
        such as from Python 3.12.16: the one with the earliest end in the worst band, or, when Unknown, the first with no
        date.
      </p>
      <p>
        A Helm chart deploys builds too. Each version of a chart in the catalog names the image builds it deploys, such
        as prometheus:v3.17.0 in kube-prometheus-stack 58.6.1, recorded once for every service running it. A service
        picks the chart&apos;s version and may pick another build of an image when its values override the tag. Each
        build&apos;s contents come with it, and it sits in the chart on the service page. Under an external chart its tag
        compares with what the newest chart version brings, counted once; under a custom chart (RRDP) with its own
        registry tags, so a newer nginx on Docker Hub shows even while RRDP has no newer version. That needs the
        image&apos;s repository (docker.io/library/nginx); without it the image shows Tags not checked. A custom image
        under a chart follows your team&apos;s builds. A custom chart has no support dates of its own: its Lifecycle and
        Support ends are its images&apos;, shown on its row and never counted again. Discover components proposes each image a catalog image names as one of
        its builds: a chart default is saved to the chart&apos;s version in the Catalog, another tag is the
        service&apos;s own build. An image whose tag isn&apos;t a build yet, or software that is not an image, is listed
        apart, to add in the Catalog first. When the chart&apos;s version changes, a build you picked asks for a check.
      </p>
      <p>
        A chart in the Catalog is External (published on Artifact Hub or a chart repository) or Custom (built by your
        team, such as RRDP). Its Versions tab holds each version and the builds it deploys. For an external chart, Read
        the chart suggests each version&apos;s images from the chart archive and Artifact Hub, each to tick; a custom
        chart&apos;s versions are typed, and its newest version there is the update services are compared with. In a
        service, the chart&apos;s Version select ends with New chart version… and each Build select with New build…:
        the dialog saves to the Catalog first, then the service picks it, still unsaved. On the service page a build
        marked own build is the service&apos;s own, set by its values.
      </p>
      <p>
        Image platforms, images as their own kind in reports, and software sets that copied an image&apos;s contents
        are gone: a platform never holds a container image, and a software set names the build it runs. Tool images
        are custom images run by services on a Local host platform.
      </p>
      <p>
        On the Software page each image a service runs, such as postgres, is a row marked container image, listing
        the instances that run its builds. Its status comes from the products inside it, so it never counts in the
        EOL, Ends soon or Unknown cards: those products count instead. Only a newer tag counts for it, in Updates
        available and Upgrades due.
      </p>
      <p>
        The image is what gets upgraded, so its tag is its version. On Refresh evidence TPS asks Docker Hub or Quay for
        the tags in each tag line in use, and any other public registry, such as ghcr.io, registry.k8s.io or
        public.ecr.aws, through the standard registry API; nothing is pulled and no login is used. Most registries
        give no push dates, so the hover then says No push date known. postgres 15.20-trixie → 15.21-trixie
        (19.0-trixie) means 15.21-trixie is the newest tag in the 15 line and 19.0-trixie the newest line, information
        only. The distro never changes: a -trixie tag compares only with -trixie tags. A suffix the tag names, such as
        -slim, must match; one it doesn't name is ignored, and the plain form is suggested when it exists. A floating
        tag such as latest or 15 names no version to compare. A newer tag is never a finding: support still comes from
        the products inside the image.
      </p>
      <p>
        A finding on a product inside an image names the image, such as Debian 11 in postgres:14.3-bullseye, and its
        upgrade target is the image, never the product on its own. Where the tag names the product's version or distro
        (14.18 is PostgreSQL 14.18, bullseye is Debian 11), TPS checks whether a newer tag clears the finding:
        postgres 14.18-bullseye brings 14.18. When no tag of that variant does, it says so and that the image needs a
        newer line or distro; TPS never picks another distro for you. When the tag says nothing about the product, the
        target is to upgrade the image, naming the newest tag in its line, without claiming a fix. Tags not checked
        means the image's tags weren't compared.
      </p>
      <p>
        A product inside an image with a newer version, such as Debian 13 with 13.8 out, can't be upgraded apart from
        the image, so its row shows only its version, with no arrow: the image row carries the upgrade. Its hover gives
        the newer version and the image's newer tag, if any. It is not counted as an update of its own, so a container
        counts once. Tags not checked means TPS couldn't compare the tag: a registry that needs a login, more tags
        than TPS reads, no tags fetched for its line yet, or a floating tag; the hover says which. The image then counts once
        in Updates available, unconfirmed, when a product inside it has a newer version.
        Rebuilt means the registry republished the tag since its digest was recorded, usually with distro fixes; it is
        a note only. No longer rebuilt means a Docker official image's tag, such as postgres 14.3-bullseye, is no
        longer in the official-images list, so it gets no more fixes; also a note only. A registry that refuses (for example Docker Hub's limit of 180 requests a minute) is listed in the
        Refresh evidence results, and the last tags fetched are kept.
      </p>
      <p>
        Products the catalog marks Operating system, such as RHEL, Debian or Alpine, are offered first when you pick a
        platform's operating system or a build's distro. Picking another product there, or recording an operating
        system as an ordinary layer, asks you to confirm before saving.
      </p>
      <p>
        A floating tag such as -slim or -alpine hides which distro it is; TPS never pulls an image to look. Missing data
        lists a build a service runs with no content marked as its distro. Record the distro on the build in the
        Catalog, or pin the codename, such as -slim-bookworm.
      </p>
      <p>
        For Docker Hub's official python, postgres, golang, node, nginx, debian, ubuntu and alpine images, an external
        build's Inside reads the tag and suggests what it names: postgres:15.20-trixie suggests PostgreSQL 15.20 and Debian 13 as the distro.
        Nothing is added until you tick a suggestion and add it. Added rows show the provenance Image tag; typing over
        the version makes it entered by hand. Saving asks you to check a build whose contents differ from what its tag
        names. A suggestion whose product is not in the catalog links to adding it there.
      </p>
    </Section>
  )
}

function WhereToFocus() {
  const { label } = useLabels()
  return (
    <Section id="where-to-focus">
      <p>
        Where to focus, on Priorities, is a table of records grouped under the first rule below that fires for each,
        most critical first, with the number of records in each group. It shows the first five; Show all lists every
        record, ten a page. A row reads across: the record's business criticality; Support, its findings counted by kind,
        such as "2 past end", most severe first, then "1 likely unsupported version" when a rule cites one (hover a count
        for the versions and what to upgrade each to); Documentation, the record's assessed level on every row (None and
        Basic in the warning tone; no rule uses it); Observability, filled only when a rule uses it (None or Basic on a
        High or Critical record), "—" otherwise; and the oldest support end with the months past or until it. On a
        narrow screen Documentation and Observability share one Assessment cell. Facts only, never effort or staffing. Every rule is always on view. The list
        pages show how many records match a rule and link to Priorities. Assessment gaps are not a rule here: Missing
        data lists them. Jira tickets are not a rule either: Completed work, By team on Summary and each record page's
        Jira section show them.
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
    <Section id="support-roadmap">
      <p>
        The Support roadmap, on Priorities, shows which support ends fall in the next four calendar quarters, then later:
        what ends next, and when. Software already past its support end is listed in Where to focus, and a row with no
        support end ahead is left out. Each service is a row of its own, counting only its own
        software, never its hosts'. Platforms are grouped by their OS and by their orchestration software (products the
        catalog marks Orchestration, such as OpenShift or Docker); a platform with neither sits under Other platforms, and
        a platform can sit in several rows. A platform row counts only the platforms' own software, never the services
        they host.
      </p>
      <p>
        Each quarter names the versions (major.minor) whose support ends in it, with the date;
        an end later in the current quarter sits in the first column. A service row opens the service; a platform row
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

function UpgradesDueSection() {
  const { label } = useLabels()
  return (
    <Section id="upgrades-due">
      <p>
        A record has upgrade work when its own software is in one of these bands; each installation sits in the first
        band that holds it, and nothing new is ranked. High or Critical records with it are under Critical with lifecycle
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
    <Section id="unplanned-work">
      <p>
        Unplanned work, on Summary, is the share of resolved Jira tickets whose work type is Unplanned in the latest
        three-month group of Completed work by month (the assessment month and the two before), with the group before it
        for comparison. Each ticket counts once, however many records it is attributed to; tickets with no matching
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
    <Section id="customer-facing">
      <p>
        Customer-facing is a service field (Yes, No or Not assessed, on the service's Details tab), Not assessed until
        someone answers it. Customer-facing exposure, on Summary, lists the services marked Yes, most critical first,
        then by their own support-ends status. Services still Not assessed are listed on Missing data.
      </p>
      <p>
        Each row has two columns that are never combined. Own software is the service's own installations, each product
        once at its most-at-risk installation, shown by the service's own status. Host platforms counts the platforms its
        instances run on that have software past its support end ("2 of 2 EOL"). Host software never counts against the
        service, and a service's software never makes its host EOL. The versions and their support ends are in each
        cell's hover.
      </p>
    </Section>
  )
}

function AssessmentsSection() {
  return (
    <Section id="assessments">
      <p>
        Each platform and service has one assessment on its Assessment tab: Business criticality, Observability,
        Documentation, Staff proficiency and Single point of failure, each Not assessed until someone rates it. The
        Assessments page shows every record's ratings in one table, and Coverage counts the records at each level of
        each rating, Not assessed included. Each count opens Records filtered to that level.
      </p>
      <p>
        Records are listed most critical first, then by the weakest ratings: Observability, then Documentation, then
        Proficiency, then Single point of failure, each compared on its own and never added into a score. Observability
        and Documentation at None or Basic show in the warning tone, the levels Where to focus treats as thin.
        Proficiency is the team's skill on that one record; it is never added up per team. Assessed shows the date of
        the last assessment, or Never; sort by it to see the oldest first. No date is called overdue. The page is
        read-only: the pencil opens the record's Assessment tab.
      </p>
    </Section>
  )
}

/** D-50: every term and abbreviation the site uses, each with its own anchor. */
function TermsSection() {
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
    <Section id="terms">
      <h3 className="font-medium">Abbreviations</h3>
      {list(ABBREVIATIONS, 'Abbreviations')}
      <h3 className="font-medium">Terms</h3>
      {list(TERMS, 'Terms')}
    </Section>
  )
}
