import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { ASSESSMENT, mockApi, renderApp } from "./helpers";

// D-70: base image contents suggested from the tag, each ticked by the user.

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

const PLATFORM = {
  platform_id: "db-image",
  display_name: "db",
  category: "image",
  platform_model: "layered",
  team_id: "unassigned",
  jira_component: null,
  purpose: "",
  assessment: ASSESSMENT,
  installations: [
    {
      ...blank,
      installation_id: "pg-image",
      product_id: "postgres-image",
      base_image: { tag: "15.20-trixie", registry: null, digest: null, role: "final", stage_name: null },
    },
    {
      ...blank,
      installation_id: "postgresql",
      product_id: "postgresql",
      recorded_version: "15.4",
      owner_image_installation_id: "pg-image",
    },
  ],
  meta: { revision: 2, created_by: "u", created_at: "", updated_by: "u", updated_at: "" },
};

const PRODUCTS = [
  { product_id: "postgresql", display_name: "PostgreSQL", package_type: "software", image_repository: null },
  { product_id: "debian", display_name: "Debian", package_type: "software", image_repository: null, operating_system: true },
  { product_id: "postgres-image", display_name: "postgres", package_type: "image", image_repository: "docker.io/library/postgres" },
];

const proposal = (p: Record<string, unknown>) => ({
  product_name: null,
  existing_installation_id: null,
  existing_version: null,
  lifecycle_source: "endoflife:x",
  ...p,
});

const CONTENTS = {
  repository: "docker.io/library/postgres",
  tag: "15.20-trixie",
  known: true,
  proposals: [
    proposal({
      name: "PostgreSQL", version: "15.20", distro: false, reason: "15.20 in the tag",
      product_id: "postgresql", product_name: "PostgreSQL", state: "differs",
      existing_installation_id: "postgresql", existing_version: "15.4",
    }),
    proposal({
      name: "Debian", version: "13", distro: true, reason: "trixie is Debian 13",
      product_id: "debian", product_name: "Debian", state: "new",
    }),
    proposal({ name: "Go", version: "1.23", distro: false, reason: "1.23 in the tag", product_id: null, state: "not_in_catalog" }),
  ],
  notes: [],
};

test("ticked suggestions are added with the Image tag provenance and sent on save", async () => {
  const api = mockApi({
    "GET /platforms/db-image": () => PLATFORM,
    "GET /products": () => PRODUCTS,
    "POST /images/contents": () => CONTENTS,
    "POST /changes/preview": () => ({
      target_type: "platform", target_id: "db-image", operation: "upsert", base_revision: 2,
      diffs: [{ path: "x", change_type: "added", old_value: null, new_value: 1 }],
      impacts: [{ code: "x", severity: "warning", message: "check", affected_ids: [] }],
    }),
  });
  renderApp("/edit/platform/db-image?tab=software");
  const box = await screen.findByRole("group", { name: "Suggested from the tag 15.20-trixie" });
  expect(api.find("POST", "/images/contents")[0].body).toMatchObject({
    product_id: "postgres-image",
    tag: "15.20-trixie",
    contents: [{ installation_id: "postgresql", recorded_version: "15.4" }],
  });
  expect(within(box).getByLabelText("Provenance: Image tag")).toBeInTheDocument();
  expect(within(box).getByText("trixie is Debian 13")).toBeInTheDocument();
  expect(within(box).getByRole("link", { name: "Add Go in the Catalog" })).toHaveAttribute(
    "href", "/catalog/new?name=Go&find=1",
  );
  expect(within(box).queryByLabelText(/^Add Go/)).toBeNull();

  // Nothing is added until ticked.
  expect(within(box).getByRole("button", { name: "Add ticked" })).toBeDisabled();
  expect(screen.getAllByLabelText("Version").map((v) => (v as HTMLInputElement).value)).toEqual(["15.4"]);

  await userEvent.click(within(box).getByLabelText("Add PostgreSQL 15.20"));
  await userEvent.click(within(box).getByLabelText("Add Debian 13 as the distro"));
  await userEvent.click(within(box).getByRole("button", { name: "Add 2 ticked" }));
  expect(screen.getAllByLabelText("Version").map((v) => (v as HTMLInputElement).value)).toEqual(["15.20", "13"]);

  await userEvent.click(screen.getByRole("button", { name: "Save" }));
  await waitFor(() => expect(api.find("POST", "/changes/preview")).toHaveLength(1));
  const items = (api.find("POST", "/changes/preview")[0].body as { payload: { installations: Record<string, unknown>[] } })
    .payload.installations;
  expect(items.find((i) => i.installation_id === "postgresql")).toMatchObject({
    recorded_version: "15.20", provenance: "image-tag", owner_image_installation_id: "pg-image",
  });
  expect(items.find((i) => i.product_id === "debian")).toMatchObject({
    recorded_version: "13", provenance: "image-tag", is_os_layer: true, owner_image_installation_id: "pg-image",
  });
});

test("a version typed over one read from the tag becomes entered by hand", async () => {
  const fromTag = {
    ...PLATFORM,
    installations: [
      PLATFORM.installations[0],
      { ...PLATFORM.installations[1], recorded_version: "15.20", provenance: "image-tag" },
    ],
  };
  const api = mockApi({
    "GET /platforms/db-image": () => fromTag,
    "GET /products": () => PRODUCTS,
    "POST /images/contents": () => ({ ...CONTENTS, proposals: [], notes: ["The tag names no PostgreSQL version, such as 16.4."] }),
    "POST /changes/preview": () => ({
      target_type: "platform", target_id: "db-image", operation: "upsert", base_revision: 2,
      diffs: [{ path: "x", change_type: "added", old_value: null, new_value: 1 }],
      impacts: [{ code: "x", severity: "warning", message: "check", affected_ids: [] }],
    }),
  });
  renderApp("/edit/platform/db-image?tab=software");
  const box = await screen.findByRole("group", { name: "Suggested from the tag 15.20-trixie" });
  expect(within(box).getByText(/names no PostgreSQL version/)).toBeInTheDocument();
  expect(within(box).queryByRole("button", { name: "Add ticked" })).toBeNull();
  const image = screen.getByRole("group", { name: "Base image postgres:15.20-trixie" });
  const table = within(image).getByRole("table");
  expect(within(table).getByLabelText("Provenance: Image tag")).toBeInTheDocument();
  const version = within(table).getByLabelText("Version");
  await userEvent.clear(version);
  await userEvent.type(version, "15.21");
  expect(within(table).queryByLabelText("Provenance: Image tag")).toBeNull();
  await userEvent.click(screen.getByRole("button", { name: "Save" }));
  await waitFor(() => expect(api.find("POST", "/changes/preview")).toHaveLength(1));
  const items = (api.find("POST", "/changes/preview")[0].body as { payload: { installations: Record<string, unknown>[] } })
    .payload.installations;
  expect(items[1]).toMatchObject({ recorded_version: "15.21", provenance: "manual" });
});
