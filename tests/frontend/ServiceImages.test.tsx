import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { ASSESSMENT, inst, META, mockApi, renderApp } from "./helpers";

// D-68: container images on service software.

beforeEach(() => sessionStorage.clear());

const blank = {
  provenance: "manual",
  evidence_validity: "unverified",
  owner_chart_installation_id: null,
  owner_image_installation_id: null,
  base_image: null,
  is_os_layer: false,
  recorded_lifecycle_phase: null,
  runtime_dependencies: [],
  assessment: ASSESSMENT,
};

const SERVICE = {
  service_id: "irrd",
  display_name: "IRRd",
  team_id: "unassigned",
  jira_component: null,
  customer_facing: "not_assessed",
  assessment: ASSESSMENT,
  component_profiles: [
    {
      profile_id: "shared",
      display_name: "Shared",
      installations: [
        {
          ...blank,
          installation_id: "irrd",
          product_id: "irrd",
          recorded_version: "4.4.4",
        },
        {
          ...blank,
          installation_id: "pg-image",
          product_id: "postgres-image",
          recorded_version: null,
          base_image: {
            tag: "16.4-bookworm",
            registry: null,
            digest: null,
            role: "final",
            stage_name: null,
          },
        },
        {
          ...blank,
          installation_id: "db",
          product_id: "postgresql",
          recorded_version: "16.4",
          owner_image_installation_id: "pg-image",
        },
      ],
      chart_installations: [],
    },
  ],
  instances: [
    {
      instance_id: "irrd-iad-instance",
      display_name: "irrd-iad",
      hosting_platform_id: "iad-vm",
      component_profile_id: "shared",
      environment: null,
    },
  ],
  meta: {
    revision: 2,
    created_by: "u",
    created_at: "",
    updated_by: "u",
    updated_at: "",
  },
};

const PRODUCTS = [
  {
    product_id: "irrd",
    display_name: "IRRd",
    package_type: "software",
    image_repository: null,
  },
  {
    product_id: "postgresql",
    display_name: "PostgreSQL",
    package_type: "software",
    image_repository: null,
  },
  {
    product_id: "debian",
    display_name: "Debian",
    package_type: "software",
    image_repository: null,
  },
  {
    product_id: "postgres-image",
    display_name: "postgres",
    package_type: "image",
    image_repository: "docker.io/library/postgres",
  },
];

test("the service editor shows Container images without Role or Stage, and a 409 says reload", async () => {
  const api = mockApi({
    "GET /services/irrd": () => SERVICE,
    "GET /products": () => PRODUCTS,
    "POST /changes/preview": () => ({
      target_type: "service",
      target_id: "irrd",
      operation: "upsert",
      base_revision: 2,
      diffs: [
        { path: "x", change_type: "added", old_value: null, new_value: 1 },
      ],
      impacts: [],
    }),
    "POST /changes/save": () => ({
      status: 409,
      body: {
        detail: {
          message: "This record changed. Reload it.",
          current_revision: 3,
        },
      },
    }),
  });
  renderApp("/edit/service/irrd?tab=software");
  const region = await screen.findByRole("region", {
    name: "Container images",
  });
  const pg = await within(region).findByRole("group", {
    name: "Container image postgres:16.4-bookworm",
  });
  expect(within(pg).queryByLabelText("Role")).toBeNull();
  expect(within(pg).queryByLabelText("Stage name")).toBeNull();
  expect(within(pg).getByRole("status")).toHaveTextContent("Pin the distro");
  // The plain software lists only IRRd; PostgreSQL sits inside the image.
  const set = screen.getByRole("region", { name: /^Software on/ });
  const versions = within(set)
    .getAllByLabelText("Version")
    .map((v) => (v as HTMLInputElement).value);
  expect(versions).toEqual(["4.4.4", "16.4"]);
  expect(within(pg).getByLabelText("Version")).toHaveValue("16.4");

  await userEvent.click(
    within(pg).getByRole("button", { name: "Add content" }),
  );
  await userEvent.selectOptions(
    within(pg).getAllByLabelText("Product").at(-1)!,
    "debian",
  );
  expect(
    within(pg).getByLabelText(/^Distro: Tick the product that is the image's operating system/),
  ).toBeInTheDocument();
  await userEvent.click(within(pg).getAllByLabelText("Distro").at(-1)!);
  await userEvent.click(screen.getByRole("button", { name: "Save" }));
  await waitFor(() =>
    expect(api.find("POST", "/changes/preview")).toHaveLength(1),
  );
  const body = api.find("POST", "/changes/preview")[0].body as {
    payload: {
      component_profiles: { installations: Record<string, unknown>[] }[];
    };
  };
  const items = body.payload.component_profiles[0].installations;
  expect(items.find((i) => i.product_id === "debian")).toMatchObject({
    owner_image_installation_id: "pg-image",
    is_os_layer: true,
  });
  expect(items.find((i) => i.installation_id === "pg-image")).toMatchObject({
    base_image: { role: "final" },
  });
  expect(await screen.findByRole("alert")).toHaveTextContent(
    "This record changed. Reload it.",
  );
});

test("Add container image adds a final-role reference to the software set", async () => {
  const plain = {
    ...SERVICE,
    component_profiles: [
      {
        ...SERVICE.component_profiles[0],
        installations: [SERVICE.component_profiles[0].installations[0]],
      },
    ],
  };
  const api = mockApi({
    "GET /services/irrd": () => plain,
    "GET /products": () => PRODUCTS,
    "POST /changes/preview": () => ({
      target_type: "service",
      target_id: "irrd",
      operation: "upsert",
      base_revision: 2,
      diffs: [
        { path: "x", change_type: "added", old_value: null, new_value: 1 },
      ],
      impacts: [
        { code: "x", severity: "warning", message: "check", affected_ids: [] },
      ],
    }),
  });
  renderApp("/edit/service/irrd?tab=software");
  const region = await screen.findByRole("region", {
    name: "Container images",
  });
  expect(within(region).getByText("No container image.")).toBeInTheDocument();
  await userEvent.click(
    within(region).getByRole("button", { name: "Add container image" }),
  );
  await userEvent.type(within(region).getByLabelText("Tag"), "16.4-bookworm");
  await userEvent.click(screen.getByRole("button", { name: "Save" }));
  await waitFor(() =>
    expect(api.find("POST", "/changes/preview")).toHaveLength(1),
  );
  const body = api.find("POST", "/changes/preview")[0].body as {
    payload: {
      component_profiles: { installations: Record<string, unknown>[] }[];
    };
  };
  expect(body.payload.component_profiles[0].installations[1]).toMatchObject({
    product_id: "postgres-image",
    base_image: { tag: "16.4-bookworm", role: "final", stage_name: null },
  });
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

test("the service page OBOM shows the container image over its contents", async () => {
  const instance = {
    ...RISK,
    instance_id: "irrd-iad-instance",
    display_name: "irrd-iad",
    hosting_platform_id: "iad-vm",
    hosting_platform_name: "IAD VM",
    environment: null,
    component_profile_id: "shared",
    profile_shared_with: [],
    installations: [
      inst({
        installation_id: "db",
        recorded_version: "16.4",
        image_installation_id: "pg-image",
      }),
      inst({
        installation_id: "debian",
        product_id: "debian",
        product_display_name: "Debian",
        recorded_version: "12",
        is_os_layer: true,
        image_installation_id: "pg-image",
      }),
      inst({
        installation_id: "irrd",
        product_id: "irrd",
        product_display_name: "IRRd",
        recorded_version: "4.4.4",
      }),
    ],
    base_images: [
      {
        installation_id: "pg-image",
        product_id: "postgres-image",
        product_display_name: "postgres",
        repository: "docker.io/library/postgres",
        tag: "16.4-bookworm",
        registry: null,
        digest: null,
        role: "final",
        stage_name: null,
        reference: "postgres:16.4-bookworm",
        full_reference: "docker.io/library/postgres:16.4-bookworm",
        content_ids: ["db", "debian"],
        distro_installation_id: "debian",
        distro_known: true,
        lifecycle_status: "supported",
        support_ends_band: "green",
        support_end_date: "2028-06-10",
      },
    ],
  };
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
        instances: [instance],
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
  const table = await screen.findByRole("table", { name: "irrd-iad software" });
  const rows = within(table)
    .getAllByRole("row")
    .slice(1)
    .map((r) => r.textContent);
  const ref = within(within(table).getAllByRole("row")[1])
    .getAllByRole("cell")
    .map((c) => c.textContent);
  expect(ref.slice(0, 2)).toEqual(["postgres", "16.4-bookworm"]);
  expect(rows[1]).toContain("PostgreSQL");
  expect(rows[2]).toMatch(/Debian.*distro/);
  expect(rows[3]).toContain("IRRd");
});

test("a finding inside the container image names the image and its target (M52)", async () => {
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
        instances: [],
      },
      findings: [
        {
          code: "support_ended",
          installation_id: "debian",
          product_id: "debian",
          product_display_name: "Debian",
          recorded_version: "11",
          lifecycle_status: "eol",
          support_ends_band: "red",
          support_end_date: "2024-08-14",
          support_end_rule: "vendor",
          instance_ids: ["irrd-iad"],
          instance_names: ["irrd-iad"],
          installation_count: 1,
          image_reference: "postgres:14.3-bullseye",
          image_target: "no -bullseye tag fixes it; the image needs a newer distro",
        },
      ],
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
  const item = (await screen.findByText("postgres:14.3-bullseye")).closest("li")!;
  expect(item).toHaveTextContent(/^Debian11in postgres:14\.3-bullseye.*\(2024-08-14\)on irrd-iad/);
  expect(item).toHaveTextContent(
    "Upgrade target: no -bullseye tag fixes it; the image needs a newer distro",
  );
});

test("Missing data lists a service container image with its instances, linking to the Software tab", async () => {
  const empty = { count: 0, total: 0, records: [] };
  mockApi({
    "GET /report/missing-data": () => ({
      meta: META,
      q: null,
      support_dates: {
        ...empty,
        installation_count: 0,
        installation_total: 0,
        versions: [],
      },
      criticality: empty,
      other_dimensions: empty,
      jira_component: empty,
      customer_facing: empty,
      base_image_distro: {
        count: 1,
        total: 1,
        records: [
          {
            kind: "service",
            record_id: "irrd",
            display_name: "IRRd",
            team_name: "Ops",
            instance_names: ["irrd-iad", "irrd-sea"],
            installation_id: "pg-image",
            reference: "postgres:16.4",
            role: "final",
            stage_name: null,
          },
        ],
      },
    }),
  });
  renderApp("/missing-data");
  const panel = await screen.findByRole("region", {
    name: /^Base image distro unknown/,
  });
  expect(panel).toHaveTextContent("irrd-iad, irrd-sea");
  expect(within(panel).getByRole("link", { name: "IRRd" })).toHaveAttribute(
    "href",
    "/services/irrd",
  );
  expect(
    within(panel).getByRole("link", {
      name: "Record the distro of postgres:16.4 on IRRd",
    }),
  ).toHaveAttribute("href", "/edit/service/irrd?tab=software");
});
