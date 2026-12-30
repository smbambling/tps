import { screen, within } from "@testing-library/react";

import { ASSESSMENT, inst, META, mockApi, renderApp } from "./helpers";

// D-73 (M55): upgrade rules for builds: the build row's newer build (no registry link), the
// base's newer tag on its own row, added software with its own arrow.

beforeEach(() => sessionStorage.clear());

const REF = "build:arin-irrd4:2026.11.3";

const RISK = {
  lifecycle_status: "supported",
  support_ends_band: "green",
  earliest_support_end_date: null,
  has_confirmed_update: true,
  update_count: 3,
  updates: [
    { installation_id: REF, product_display_name: "arin-irrd4", recorded_version: "2026.11.3", update_to: "2026.12.1", update_basis: "upstream", chart_version: null, newer_line_release: null, unconfirmed: false, rebuild_of: null },
    { installation_id: `${REF}#base`, product_display_name: "python", recorded_version: "3.12.15-slim", update_to: "3.12.17-slim", update_basis: "upstream", chart_version: null, newer_line_release: null, unconfirmed: false, rebuild_of: "arin-irrd4" },
    { installation_id: `${REF}/tool`, product_display_name: "Tool", recorded_version: "1.0", update_to: "1.2", update_basis: "upstream", chart_version: null, newer_line_release: null, unconfirmed: false, rebuild_of: null },
  ],
  unknown_evidence_count: 0,
  sort_key: [],
};

const BASE = {
  installation_id: `${REF}#base`,
  product_id: "python-image",
  image_name: "python",
  reference: "python:3.12.15-slim",
  tag: "3.12.15-slim",
  image_source: "external",
  lifecycle_status: "supported",
  support_ends_band: "green",
  support_end_date: "2028-10-31",
  currency_band: "amber",
  tag_provider: "Docker Hub",
  tags_url: "https://hub.docker.com/_/python/tags",
  update_to: "3.12.17-slim",
  newer_line_tag: null,
  tags_not_checked: null,
  update_unconfirmed: false,
  rebuilt: false,
  no_longer_rebuilt: false,
  currency_note: "3.12.17-slim was pushed to Docker Hub on 2026-05-20\nRebuild arin-irrd4 on python 3.12.17-slim",
  rebuild: "rebuild arin-irrd4 on python 3.12.17-slim",
  comes_with: null,
  counted: true,
};

const IMAGE = {
  installation_id: REF,
  product_id: "arin-irrd4",
  product_display_name: "arin-irrd4",
  repository: "harbor.example.com/arin/arin-irrd4",
  tag: "2026.11.3",
  registry: null,
  digest: null,
  role: "final",
  stage_name: null,
  reference: "arin-irrd4:2026.11.3",
  full_reference: "harbor.example.com/arin/arin-irrd4:2026.11.3",
  content_ids: [`${REF}/python`, `${REF}/tool`],
  distro_installation_id: null,
  distro_known: true,
  lifecycle_status: "supported",
  support_ends_band: "green",
  support_end_date: "2028-10-31",
  currency_band: "amber",
  tag_provider: "Your team's builds (catalog)",
  tags_url: null,
  update_to: "2026.12.1",
  update_to_pushed_on: null,
  newer_line_tag: null,
  newer_line_pushed_on: null,
  tags_not_checked: null,
  update_unconfirmed: false,
  rebuilt: false,
  currency_note: "Built by your team: TPS never asks a registry for its tags.\nNo newer build in this line; 2026.12.1 is your team's newest build.",
  build: true,
  image_source: "custom",
  base: BASE,
};

function page() {
  mockApi({
    "GET /report/services/irrd": () => ({
      meta: { ...META, teams: [] },
      service: {
        ...RISK,
        service_id: "irrd",
        display_name: "IRRd",
        team_id: "ops",
        team_name: "Ops",
        jira_component: null,
        assessment: ASSESSMENT,
        instances: [
          {
            ...RISK,
            instance_id: "irrd-sea-instance",
            display_name: "IRRd SEA",
            hosting_platform_id: "vm-host-vm",
            hosting_platform_name: "VM host",
            environment: null,
            component_profile_id: "irrd-software",
            profile_shared_with: [],
            containers: [{ name: "irrd", reference: "arin-irrd4:2026.11.3", own: true, base_image_id: "x", problem: null }],
            installations: [
              inst({
                installation_id: `${REF}/python`,
                product_id: "python",
                product_display_name: "Python",
                recorded_version: "3.12.15",
                update_to: "3.12.17",
                currency_band: "amber",
                image_installation_id: REF,
                image_update: "upgrade_image",
                through_base: true,
                build_origin: "base",
                from_build: "python:3.12.15-slim",
              }),
              inst({
                installation_id: `${REF}/tool`,
                product_id: "tool",
                product_display_name: "Tool",
                recorded_version: "1.0",
                update_to: "1.2",
                currency_band: "amber",
                image_installation_id: REF,
                build_origin: "added",
                from_build: "arin-irrd4:2026.11.3",
              }),
            ],
            base_images: [IMAGE],
          },
        ],
      },
      findings: [],
      focus: [],
      work: {
        record_type: "service",
        record_id: "irrd",
        display_name: "IRRd",
        team_id: "ops",
        ticket_count: 0,
        shared_ticket_count: 0,
        work_mix: [],
        participant_count: 0,
        participants: [],
        driver_counts: {},
        instances: [],
      },
      hosts: [],
    }),
  });
  renderApp("/services/irrd");
}

test("the build row's newer build, the base's newer tag on its own row, added software's own arrow", async () => {
  page();
  const table = await screen.findByRole("table", { name: "IRRd SEA software" });
  const [build, base, python, tool] = within(table).getAllByRole("row").slice(1);

  // The build: the team's newer build, with no registry link.
  expect(build).toHaveTextContent(/2026\.11\.3.*→ 2026\.12\.1/);
  expect(within(build).queryByRole("link", { name: /update available/ })).toBeNull();

  // The base: its own newer tag, linked to the registry's tags page.
  expect(base).toHaveTextContent(/python\s*base/);
  expect(within(base).getByLabelText(/^python:3\.12\.15-slim\. The base build under this custom build/)).toBeInTheDocument();
  const arrow = within(base).getByRole("link", { name: /update available to 3\.12\.17-slim, tags page/ });
  expect(arrow).toHaveAttribute("href", "https://hub.docker.com/_/python/tags");

  // From the base: the version alone; the hover names the base's newer tag.
  expect(python).not.toHaveTextContent("→");
  expect(within(python).getByLabelText(/Upgrade python to 3\.12\.17-slim\./)).toBeInTheDocument();

  // Added: its own arrow.
  expect(tool).toHaveTextContent(/1\.0.*→ 1\.2/);

  // The updates hover names the rebuild.
  expect(
    screen.getAllByRole("button", { name: /python 3\.12\.15-slim → 3\.12\.17-slim, rebuild arin-irrd4/ }).length,
  ).toBeGreaterThan(0);
});
