import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { ASSESSMENT, mockApi, renderApp } from "./helpers";

// D-74 (M60): a compose file's services, each ticked by the user, as a set's containers.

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
      containers: [{ name: "irrd", image: { product_id: "arin-irrd4", tag: "2026.11.3" } }],
      installations: [],
      chart_installations: [],
    },
  ],
  instances: [instance("irrd-iad-instance", "IRRd IAD"), instance("irrd-sea-instance", "IRRd SEA", { irrd: "2026.11.3" })],
  meta: { revision: 2, created_by: "u", created_at: "", updated_by: "u", updated_at: "" },
};

const build = (product_id: string, image_name: string, source: string, tag: string) => ({
  product_id, image_name, source, tag, reference: `${image_name}:${tag}`, build_date: null, contents: [], chain_problem: null,
});
const BUILDS = [
  build("arin-irrd4", "arin-irrd4", "custom", "2026.12.1"),
  build("arin-irrd4", "arin-irrd4", "custom", "2026.11.3"),
  build("irrd-web", "irrd-web", "custom", "1.0"),
  build("postgresql-image", "postgres", "external", "14.3-bullseye"),
];

const svc = (s: Record<string, unknown>) => ({
  written: null, image: null, repository: null, pull_name: null, tag: null, digest: null, registry: null,
  product_id: null, product_name: null, existing: null, note: null, ...s,
});
const READ = {
  services: [
    svc({ name: "irrd", written: "arin-irrd4:2026.12.1", image: "arin-irrd4:2026.12.1", repository: "docker.io/library/arin-irrd4",
      pull_name: "arin-irrd4", tag: "2026.12.1", product_id: "arin-irrd4", product_name: "arin-irrd4", state: "differs",
      existing: { product_id: "arin-irrd4", tag: "2026.11.3" } }),
    svc({ name: "postgres", written: "postgres:${PG_TAG:-14.3-bullseye}", image: "postgres:14.3-bullseye",
      repository: "docker.io/library/postgres", pull_name: "postgres", tag: "14.3-bullseye", product_id: "postgresql-image",
      product_name: "PostgreSQL image", state: "new" }),
    svc({ name: "nginx", written: "nginx:1.27.3-alpine", image: "nginx:1.27.3-alpine", repository: "docker.io/library/nginx",
      pull_name: "nginx", tag: "1.27.3-alpine", state: "not_in_catalog" }),
    svc({ name: "cache", written: "postgres:17.2", image: "postgres:17.2", repository: "docker.io/library/postgres",
      pull_name: "postgres", tag: "17.2", product_id: "postgresql-image", product_name: "PostgreSQL image", state: "tag_not_build" }),
    svc({ name: "web", state: "built_here", note: "Built here (build with no image): pick its custom build in the catalog." }),
  ],
  notes: [],
};

test("ticked compose services add containers or update the one of that name", async () => {
  const api = mockApi({
    "GET /services/irrd": () => SERVICE,
    "GET /products": () => [],
    "GET /images/builds": () => BUILDS,
    "POST /services/compose": () => READ,
    "POST /changes/preview": () => ({
      target_type: "service", target_id: "irrd", operation: "upsert", base_revision: 2,
      diffs: [{ path: "x", change_type: "added", old_value: null, new_value: 1 }],
      impacts: [{ code: "x", severity: "warning", message: "check", affected_ids: [] }],
    }),
  });
  renderApp("/edit/service/irrd?tab=software");
  const region = await screen.findByRole("region", { name: "Containers" });
  await userEvent.click(await within(region).findByRole("button", { name: /Read a compose file/ }));
  const dialog = await screen.findByRole("dialog", { name: "Read a compose file" });
  expect(within(dialog).getByRole("button", { name: "Read" })).toBeDisabled();
  await userEvent.type(within(dialog).getByLabelText("Compose file text"), "services: x");
  await userEvent.click(within(dialog).getByRole("button", { name: "Read" }));
  await within(dialog).findByRole("region", { name: "Containers in the compose file" });
  expect(api.find("POST", "/services/compose")[0].body).toEqual({
    text: "services: x",
    containers: [{ name: "irrd", image: { product_id: "arin-irrd4", tag: "2026.11.3" } }],
  });

  // Only new, differing and picked built-here services have a checkbox.
  expect(within(dialog).queryByLabelText("Add nginx")).toBeNull();
  expect(within(dialog).queryByLabelText("Add cache")).toBeNull();
  expect(within(dialog).queryByLabelText("Add web")).toBeNull();
  expect(within(dialog).getByRole("link", { name: "Add nginx in the Catalog" })).toHaveAttribute(
    "href", "/catalog/new?type=image&image=nginx",
  );
  expect(within(dialog).getByRole("link", { name: /Add the build 17.2/ })).toHaveAttribute(
    "href", "/catalog/postgresql-image?tab=builds",
  );
  expect(within(dialog).getByText(/In the draft as arin-irrd4:2026.11.3/)).toBeInTheDocument();
  await userEvent.selectOptions(within(dialog).getByLabelText("Custom build of web"), "irrd-web|1.0");

  await userEvent.click(within(dialog).getByLabelText("Add irrd"));
  await userEvent.click(within(dialog).getByLabelText("Add postgres"));
  await userEvent.click(within(dialog).getByLabelText("Add web"));
  await userEvent.click(within(dialog).getByRole("button", { name: "Add 3 ticked" }));
  await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());

  await userEvent.click(screen.getByRole("button", { name: "Save" }));
  await waitFor(() => expect(api.find("POST", "/changes/preview")).toHaveLength(1));
  const body = api.find("POST", "/changes/preview")[0].body as {
    payload: { component_profiles: { containers: unknown }[]; instances: { container_builds: unknown }[] };
  };
  expect(body.payload.component_profiles[0].containers).toEqual([
    { name: "irrd", image: { product_id: "arin-irrd4", tag: "2026.12.1" } },
    { name: "postgres", image: { product_id: "postgresql-image", tag: "14.3-bullseye" } },
    { name: "web", image: { product_id: "irrd-web", tag: "1.0" } },
  ]);
  // Same image, so SEA's own build of irrd stays.
  expect(body.payload.instances.map((i) => i.container_builds)).toEqual([{}, { irrd: "2026.11.3" }]);
});

test("an empty set's chooser reads a compose file; adding from it shows the sections", async () => {
  const empty = {
    ...SERVICE,
    component_profiles: [{ ...SERVICE.component_profiles[0], containers: [] }],
    instances: [instance("irrd-iad-instance", "IRRd IAD"), instance("irrd-sea-instance", "IRRd SEA")],
  };
  mockApi({
    "GET /services/irrd": () => empty,
    "GET /products": () => [],
    "GET /images/builds": () => BUILDS,
    "POST /services/compose": () => ({ ...READ, services: READ.services.filter((s) => (s as { name?: string }).name === "postgres") }),
  });
  renderApp("/edit/service/irrd?tab=software");
  const chooser = await screen.findByRole("region", { name: "What does this service run?" });
  expect(screen.queryByRole("region", { name: "Containers" })).toBeNull();
  await userEvent.click(within(chooser).getByRole("button", { name: /Read a compose file/ }));
  const dialog = await screen.findByRole("dialog", { name: "Read a compose file" });
  await userEvent.type(within(dialog).getByLabelText("Compose file text"), "services: x");
  await userEvent.click(within(dialog).getByRole("button", { name: "Read" }));
  await userEvent.click(await within(dialog).findByLabelText("Add postgres"));
  await userEvent.click(within(dialog).getByRole("button", { name: "Add ticked" }));
  await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
  const region = await screen.findByRole("region", { name: "Containers" });
  expect(within(region).getByRole("heading", { name: "Containers 1" })).toBeInTheDocument();
  expect(within(region).getByLabelText("Default build of postgres")).toHaveValue("14.3-bullseye");
  expect(screen.queryByRole("region", { name: "What does this service run?" })).toBeNull();
});
