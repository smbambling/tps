import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { ASSESSMENT, inst, META, mockApi, renderApp } from "./helpers";

// D-73 (M54): services run catalog builds; Local host platforms. D-74 (M59): a set runs
// several containers.

beforeEach(() => sessionStorage.clear());

const instance = (id: string, name: string, container_builds: Record<string, string> = {}) => ({
  instance_id: id,
  display_name: name,
  hosting_platform_id: "vm-host-vm",
  component_profile_id: "irrd-software",
  environment: null,
  container_builds,
});

const SERVICE = {
  service_id: "irrd",
  display_name: "IRRd",
  team_id: "unassigned",
  jira_component: null,
  customer_facing: "not_assessed",
  assessment: ASSESSMENT,
  component_profiles: [
    {
      profile_id: "irrd-software",
      display_name: "Default",
      containers: [],
      installations: [],
      chart_installations: [],
    },
  ],
  instances: [instance("irrd-iad-instance", "IRRd IAD"), instance("irrd-sea-instance", "IRRd SEA")],
  meta: { revision: 2, created_by: "u", created_at: "", updated_by: "u", updated_at: "" },
};

const content = (product_id: string, product_name: string, version: string, origin: string, from_build: string, distro = false) => ({
  product_id,
  product_name,
  version,
  distro,
  origin,
  from_build,
});

const BUILDS = [
  {
    product_id: "arin-irrd4",
    image_name: "arin-irrd4",
    source: "custom",
    tag: "2026.12.1",
    reference: "arin-irrd4:2026.12.1",
    build_date: "2026-12-01",
    contents: [
      content("python", "Python", "3.12.16", "base", "python:3.12.16-slim"),
      content("debian", "Debian", "12", "base", "python:3.12.16-slim", true),
      content("irrd", "IRRd", "4.2.9", "added", "arin-irrd4:2026.12.1"),
    ],
    chain_problem: null,
  },
  {
    product_id: "arin-irrd4",
    image_name: "arin-irrd4",
    source: "custom",
    tag: "2026.11.3",
    reference: "arin-irrd4:2026.11.3",
    build_date: null,
    contents: [],
    chain_problem: null,
  },
  {
    product_id: "postgresql-image",
    image_name: "postgres",
    source: "external",
    tag: "14.3-bullseye",
    reference: "postgres:14.3-bullseye",
    build_date: null,
    contents: [content("postgresql", "PostgreSQL", "14.3", "base", "postgres:14.3-bullseye")],
    chain_problem: null,
  },
];

test("a software set runs containers from the catalog; an instance picks its own build of one", async () => {
  const api = mockApi({
    "GET /services/irrd": () => SERVICE,
    "GET /products": () => [],
    "GET /images/builds": () => BUILDS,
    "POST /changes/preview": () => ({
      target_type: "service",
      target_id: "irrd",
      operation: "upsert",
      base_revision: 2,
      diffs: [{ path: "x", change_type: "added", old_value: null, new_value: 1 }],
      impacts: [
        {
          code: "instance_older_build",
          severity: "warning",
          message: "IRRd SEA runs irrd on 2026.11.3, older than its set's 2026.12.1. Confirm each still runs that build.",
          affected_ids: ["irrd-sea-instance"],
        },
      ],
    }),
  });
  renderApp("/edit/service/irrd?tab=software");
  // D-77: the empty set's chooser adds the first container, then the sections show.
  const chooser = await screen.findByRole("region", { name: "What does this service run?" });
  await waitFor(() => expect(api.find("GET", "/images/builds").length).toBeGreaterThan(0));
  await userEvent.click(within(chooser).getByRole("button", { name: "Add container" }));
  const region = await screen.findByRole("region", { name: "Containers" });
  // A new container takes the first catalog build and its image's name; the name is typed.
  const name = within(region).getByLabelText("Container 1 name");
  expect(name).toHaveValue("arin-irrd4");
  await userEvent.clear(name);
  await userEvent.type(name, "irrd");
  expect(within(region).getByLabelText("Default build of irrd")).toHaveValue("2026.12.1");
  await userEvent.click(within(region).getByRole("button", { name: "Add container" }));
  await userEvent.selectOptions(within(region).getByLabelText("Image of arin-irrd4"), "postgresql-image");
  const pg = within(region).getByLabelText("Container 2 name");
  await userEvent.clear(pg);
  await userEvent.type(pg, "postgres");
  expect(within(region).getByLabelText("Default build of postgres")).toHaveValue("14.3-bullseye");
  // Each default build's contents are the backend's, from the base or added, folded until asked.
  expect(within(region).queryByRole("table", { name: "Inside arin-irrd4:2026.12.1 (irrd)" })).toBeNull();
  expect(within(region).queryByRole("table", { name: "Builds per instance" })).toBeNull();
  expect(within(region).getByText("Both instances run the default builds.")).toBeInTheDocument();
  await userEvent.click(within(region).getByRole("button", { name: "Show what is inside arin-irrd4:2026.12.1" }));
  const inside = within(region).getByRole("table", { name: "Inside arin-irrd4:2026.12.1 (irrd)" });
  expect(within(inside).getAllByRole("row").map((r) => r.textContent)).toEqual([
    "ProductVersionFrom",
    "Python3.12.16python:3.12.16-slim",
    "Debiandistro12python:3.12.16-slim",
    "IRRd4.2.9Added",
  ]);
  await userEvent.click(within(region).getByRole("button", { name: "Pick a build per instance" }));
  const perInstance = within(region).getByRole("table", { name: "Builds per instance" });
  expect(within(perInstance).getAllByRole("columnheader").map((h) => h.textContent)).toEqual([
    "Instance",
    "irrd",
    "postgres",
  ]);
  const sea = within(region).getByLabelText("Build of irrd (IRRd SEA)");
  expect(within(sea).getAllByRole("option").map((o) => o.textContent)).toEqual(["Default (2026.12.1)", "2026.11.3", "New build…"]);
  await userEvent.selectOptions(sea, "2026.11.3");

  await userEvent.click(screen.getByRole("button", { name: "Save" }));
  await waitFor(() => expect(api.find("POST", "/changes/preview")).toHaveLength(1));
  const body = api.find("POST", "/changes/preview")[0].body as {
    payload: { component_profiles: { containers: unknown }[]; instances: { container_builds: unknown }[] };
  };
  expect(body.payload.component_profiles[0].containers).toEqual([
    { name: "irrd", image: { product_id: "arin-irrd4", tag: "2026.12.1" } },
    { name: "postgres", image: { product_id: "postgresql-image", tag: "14.3-bullseye" } },
  ]);
  expect(body.payload.instances.map((i) => i.container_builds)).toEqual([{}, { irrd: "2026.11.3" }]);
  expect(await screen.findByText(/older than its set's 2026.12.1/)).toBeInTheDocument();
});

test("renaming a container keeps its instance builds; another image or removing it drops them", async () => {
  const saved = {
    ...SERVICE,
    component_profiles: [
      {
        ...SERVICE.component_profiles[0],
        containers: [{ name: "irrd", image: { product_id: "arin-irrd4", tag: "2026.12.1" } }],
      },
    ],
    instances: [instance("irrd-iad-instance", "IRRd IAD"), instance("irrd-sea-instance", "IRRd SEA", { irrd: "2026.11.3" })],
  };
  mockApi({
    "GET /services/irrd": () => saved,
    "GET /products": () => [],
    "GET /images/builds": () => BUILDS,
  });
  renderApp("/edit/service/irrd?tab=software");
  const region = await screen.findByRole("region", { name: "Containers" });
  await waitFor(() => expect(within(region).getByLabelText("Image of irrd")).not.toBeDisabled());
  // An instance already on its own build opens Builds per instance.
  expect(within(region).getByRole("button", { name: "Hide builds per instance" })).toHaveAttribute("aria-expanded", "true");
  expect(within(region).getByText("1 of 2 instances runs its own build.")).toBeInTheDocument();
  expect(within(region).getByLabelText("Build of irrd (IRRd SEA)")).toHaveValue("2026.11.3");
  await userEvent.type(within(region).getByLabelText("Container 1 name"), "-4");
  expect(within(region).getByLabelText("Build of irrd-4 (IRRd SEA)")).toHaveValue("2026.11.3");
  await userEvent.selectOptions(within(region).getByLabelText("Image of irrd-4"), "postgresql-image");
  expect(within(region).getByLabelText("Build of irrd-4 (IRRd SEA)")).toHaveValue("");
  await userEvent.click(within(region).getByRole("button", { name: "Remove container irrd-4" }));
  expect(within(region).queryByRole("table", { name: "Builds per instance" })).toBeNull();
  // Removing the last row keeps the sections; the chooser is for a set that never held anything.
  expect(screen.getByRole("region", { name: "Containers" })).toBe(region);
  expect(screen.queryByRole("region", { name: "What does this service run?" })).toBeNull();
});

const RISK = {
  lifecycle_status: "supported",
  support_ends_band: "green",
  earliest_support_end_date: null,
  has_confirmed_update: false,
  update_count: 0,
  updates: [],
  unknown_evidence_count: 0,
  sort_key: [],
};

test("the service page OBOM names each container over its build's contents", async () => {
  const ref = "build:irrd:arin-irrd4:2026.11.3";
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
            containers: [{ name: "irrd", reference: "arin-irrd4:2026.11.3", own: true, base_image_id: ref, problem: null }],
            software_group: "irrd-software|irrd=arin-irrd4:2026.11.3",
            installations: [
              inst({
                installation_id: `${ref}/python`,
                product_id: "python",
                product_display_name: "Python",
                recorded_version: "3.12.15",
                image_installation_id: ref,
                build_origin: "base",
                from_build: "python:3.12.15-slim",
              }),
              inst({
                installation_id: `${ref}/irrd`,
                product_id: "irrd",
                product_display_name: "IRRd",
                recorded_version: "4.2.8",
                image_installation_id: ref,
                build_origin: "added",
                from_build: "arin-irrd4:2026.11.3",
              }),
            ],
            base_images: [
              {
                installation_id: ref,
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
                content_ids: [`${ref}/python`, `${ref}/irrd`],
                distro_installation_id: null,
                distro_known: true,
                lifecycle_status: "supported",
                support_ends_band: "green",
                support_end_date: "2028-06-10",
                currency_band: "gray",
                tag_provider: null,
                tags_url: null,
                update_to: null,
                update_to_pushed_on: null,
                newer_line_tag: null,
                newer_line_pushed_on: null,
                tags_not_checked: null,
                update_unconfirmed: false,
                rebuilt: false,
                currency_note: "Built by your team: TPS never asks a registry for its tags.",
                build: true,
                image_source: "custom",
                container: "irrd",
              },
            ],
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
  const table = await screen.findByRole("table", { name: "IRRd SEA software" });
  expect(screen.getByText("arin-irrd4:2026.11.3")).toBeInTheDocument();
  expect(screen.getByText(/\(its own build\)/)).toBeInTheDocument();
  const rows = within(table).getAllByRole("row").slice(1);
  expect(rows[0]).toHaveTextContent("irrd arin-irrd4");
  // The build's version is its tag, said by a chip; its contents' versions carry none.
  expect(within(rows[0]).getByLabelText("Image tag")).toHaveTextContent("tag");
  expect(within(rows[1]).queryByLabelText("Image tag")).toBeNull();
  expect(screen.getByRole("heading", { name: /runs irrd on arin-irrd4:2026.11.3 \(its own build\)/ })).toBeInTheDocument();
  // Where a content came from (the base or added) is the Catalog's; the report doesn't show it.
  expect(rows[1]).not.toHaveTextContent("from the base");
  expect(rows[2]).not.toHaveTextContent("added");
});

test("Local host is a platform category with no OS required", async () => {
  mockApi({
    "GET /platforms": () => [],
    "GET /teams": () => [],
    "GET /products": () => [],
    "GET /ids/suggest": () => ({ id: "ci-runner-local" }),
  });
  renderApp("/edit/platform/new");
  const category = await screen.findByLabelText("Category");
  await userEvent.selectOptions(category, "local_host");
  expect(screen.getByText(/A workstation or CI runner where tool images run/)).toBeInTheDocument();
});
